"""Moving target for MOTAR vNext (D-2026-12-01-5): a cooperative quadrotor flying collision-free GT-planned routes.

The user's rule (2026-12-01): the simulated target is the same quadrotor, it moves at a random speed drawn uniformly per
episode in 1.0-1.5 m/s, it plans its own collision-free flight with simulator ground truth (it never hits an obstacle),
and it is cooperative (no evasive manoeuvres; it ignores our vehicle). Hovering-only targets are not the task.

Route planner: the existing GT target route planner of the NavRL lineage,
`aerial_gym/task/navrl_task/target_route_planner.py` (`DeterministicAStarRoutePlanner`, `segment_is_safe`; the planner
behind NAVRL_TARGET_ROUTE_MODE=global_astar_v1), loaded by path so that no aerial_gym package (Isaac Gym) import
happens. It plans on exact obstacle AABBs inflated by the target's conservative xy support (its 3-D half-diagonal, as
`conservative_xy_support_from_box`) plus `tracking_margin_m`, inside the arena shrunk by `boundary_margin_m`, and
certifies every polyline edge with the continuous slab test. The NavRL route mode itself requires the physical 6-DoF
target and a ref5in pursuer; the vNext path instead moves a kinematic target along the same planner's routes (the
virtual-target convention of the legacy task), so the pursuer platform is unchanged.

Route following (collision-free by construction): a carrot moves along the certified polyline and the target flies
straight toward it by a step l = min(u dt, gap), u = min(v, |v_prev| + a_max dt, sqrt(2 a_max x remaining route
length)) and a velocity-vector change <= a_max dt where possible (speed ramp from rest, slowing in turns, a stop at the
route end; v = the episode speed; a_max = 1.0 m/s^2, a gentle cooperative target, see MovingTargetConfig).
The carrot then advances an arc of l (or lead_gain x l if the gap stays <= carrot_m). Invariant: |target - carrot| <=
carrot_m (proof: after the step the gap is gap - l >= 0; an arc of l has a chord <= l, so the gap stays <= its previous
value; requires carrot_m >= v dt). The segment the target flies in one step lies inside the carrot_m ball about a polyline point, so the
target is always within carrot_m of the polyline and its support box clears every obstacle AABB by at least
tracking_margin_m - carrot_m >= 0 (the bench checks the true clearance against the GT scene each step). On reaching the
end of a route the next goal is drawn (uniform in the admissible arena, at least min_goal_dist_m away, a safe point) and
planned from the old goal, which is the carrot position, so the invariant carries over. Turns are rounded by the pursuit
(lateral acceleration of order v^2 / carrot_m at a sharp corner; speed changes are limited to a_max; a cooperative
scripted target, not a dynamics model). The target stops at each route end and leaves from rest on the next route. The
next goal is preferred within max_turn_deg of the arrival heading (straight-line bearing; a patrolling, cooperative
target does not double back onto a follower); after half of goal_tries without such a goal any direction is allowed.

Ground truth: obstacle geometry is used here only to move the target (allowed by the observation contract). Nothing in
this module reaches the actor; the pipeline never imports it.
"""
from __future__ import annotations

from dataclasses import dataclass
import importlib.util
import math
import pathlib
import sys

import numpy as np
import torch

_RP = None


def route_planner_module():
    """target_route_planner.py loaded by path (numpy + torch only; no aerial_gym package import, no isaacgym)."""
    global _RP
    if _RP is None:
        path = pathlib.Path(__file__).resolve().parents[1] / "aerial_gym/task/navrl_task/target_route_planner.py"
        name = "_vnext_target_route_planner"
        mod = sys.modules.get(name)
        if mod is None:
            spec = importlib.util.spec_from_file_location(name, path)
            mod = importlib.util.module_from_spec(spec)
            sys.modules[name] = mod             # dataclasses resolve the module namespace during exec
            spec.loader.exec_module(mod)
        _RP = mod
    return _RP


def xy_support_from_half(half_xyz) -> float:
    """Conservative xy support radius of a box with half extents half_xyz (its 3-D half-diagonal; any yaw / tilt)."""
    h = [float(x) for x in half_xyz]
    return float(math.sqrt(sum(x * x for x in h)))


@dataclass(frozen=True)
class MovingTargetConfig:
    speed_range: tuple = (1.0, 1.5)       # m/s, uniform per episode (user 2026-12-01, D-2026-12-01-5 follow-up)
    resolution_m: float = 0.25            # route grid (NAVRL_TARGET_ROUTE_RESOLUTION_M default)
    tracking_margin_m: float = 0.50       # inflation beyond the support; >= carrot_m keeps the target collision-free
    carrot_m: float = 0.50                # pursuit lead: the target stays within this of the certified polyline
    a_max_mps2: float = 1.0               # speed ramp, turn slow-down, route-end stop (cooperative target) [DESIGN CHOICE]
    lead_gain: float = 2.0                # carrot may advance up to step + this x v dt while the gap stays <= carrot_m
    boundary_margin_m: float = 1.25       # arena shrink (RoutePlannerConfig default)
    min_goal_dist_m: float = 6.0          # NAVRL_TARGET_ROUTE_MIN_GOAL_DISTANCE_M
    goal_tries: int = 32                  # goal candidates per replanning before an explicit route-failure abort
    max_turn_deg: float | None = 90.0     # preferred next-goal bearing change from the arrival heading (None = any)
    max_expansions: int = 50000
    max_waypoints: int = 128
    max_route_pts: int = 160              # padded route buffer

    def validate(self, dt: float):
        lo, hi = self.speed_range
        if not (0.0 < lo <= hi):
            raise ValueError("speed_range must satisfy 0 < lo <= hi")
        if self.carrot_m < hi * dt - 1e-9:
            raise ValueError("carrot_m must be >= v_max x dt (invariant)")
        if self.tracking_margin_m < self.carrot_m:
            raise ValueError("tracking_margin_m must be >= carrot_m (collision-free by construction)")


class GTRouteTarget:
    """Batched moving target (N envs). reset() per env subset with the obstacle AABBs; step(dt) moves every active env.

    Positions are xy in the frame of the given obstacles / arena (the caller's frame); altitude is held at reset's z.
    Records per env: plan_fail (goal draws without a plan), routes (planned routes), start_fallback (legacy field name:
    rejected route initialization). Invalid starts and exhausted planning attempts abort explicitly, never return a
    stationary fallback for normal episode scoring. Velocities are the realised displacement / dt."""

    def __init__(self, num_envs: int, cfg: MovingTargetConfig = MovingTargetConfig(), device=None, seed: int = 0):
        self.cfg, self.N = cfg, int(num_envs)
        self.device = torch.device(device) if device is not None else torch.device("cpu")
        dev = self.device
        self.p = torch.zeros(self.N, 3, device=dev)
        self.v = torch.zeros(self.N, 3, device=dev)
        self.speed = torch.zeros(self.N, device=dev)
        self.route = torch.zeros(self.N, cfg.max_route_pts, 2, device=dev)
        self.cum = torch.zeros(self.N, cfg.max_route_pts, device=dev)        # arc length at each route point
        self.npts = torch.ones(self.N, dtype=torch.long, device=dev)
        self.s = torch.zeros(self.N, device=dev)                               # carrot arc length
        self.active = torch.zeros(self.N, dtype=torch.bool, device=dev)        # moving (route-safe start)
        self.plan_fail = torch.zeros(self.N, dtype=torch.long, device=dev)
        self.routes = torch.zeros(self.N, dtype=torch.long, device=dev)
        self.start_fallback = torch.zeros(self.N, dtype=torch.long, device=dev)
        self._route_failures = {}  # sticky until the affected envs are successfully reset
        self.plan_wall_s = 0.0
        self.plan_calls = 0
        self._rng = np.random.default_rng(int(seed))
        self._geo = [None] * self.N    # per env: (bars_xy, inflated_half, adm_lo, adm_hi, arena_lo, arena_hi)
        rp = route_planner_module()
        self._rp = rp
        self._planner = rp.DeterministicAStarRoutePlanner(rp.RoutePlannerConfig(
            resolution_m=cfg.resolution_m, tracking_margin_m=cfg.tracking_margin_m, boundary_margin_m=cfg.boundary_margin_m,
            max_expansions=cfg.max_expansions, max_waypoints=min(cfg.max_waypoints, cfg.max_route_pts)))

    # ---- geometry --------------------------------------------------------------------------------------------------
    def _set_geo(self, e, bars_xy, bars_half, arena_lo, arena_hi, support):
        bars_xy = np.asarray(bars_xy, dtype=np.float64).reshape(-1, 2)
        bars_half = np.asarray(bars_half, dtype=np.float64).reshape(-1, 2)
        keep = (bars_half > 0).all(-1)                       # inactive obstacles (zero size) are not obstacles
        bars_xy, bars_half = bars_xy[keep], bars_half[keep]
        sup = np.array([support, support], dtype=np.float64)
        lo = np.asarray(arena_lo, dtype=np.float64)
        hi = np.asarray(arena_hi, dtype=np.float64)
        infl = bars_half + sup[None, :] + self.cfg.tracking_margin_m
        adm_lo = lo + self.cfg.boundary_margin_m + sup
        adm_hi = hi - self.cfg.boundary_margin_m - sup
        self._geo[e] = (bars_xy, bars_half, infl, adm_lo, adm_hi, lo, hi, sup)

    def point_safe(self, e, xy) -> bool:
        bars, _, infl, adm_lo, adm_hi = self._geo[e][:5]
        xy = np.asarray(xy, dtype=np.float64)
        return bool(self._rp.segment_is_safe(xy, xy, adm_lo, adm_hi, bars, infl))

    def _plan_from(self, e, start_xy, heading_xy=None):
        """Draw goals and plan from start_xy (a safe point); heading_xy: arrival direction (bearing preference). Returns
        waypoints [K, 2] or None."""
        import time
        bars, half, infl, adm_lo, adm_hi, lo, hi, sup = self._geo[e]
        c = self.cfg
        t0 = time.perf_counter()
        try:
            hn = None if heading_xy is None else np.asarray(heading_xy, dtype=np.float64)
            if hn is not None and (c.max_turn_deg is None or np.linalg.norm(hn) < 1e-9):
                hn = None
            for k in range(c.goal_tries):
                g = adm_lo + self._rng.random(2) * (adm_hi - adm_lo)
                if np.linalg.norm(g - start_xy) < c.min_goal_dist_m:
                    continue
                if hn is not None and k < c.goal_tries // 2:
                    dg = g - start_xy
                    cosang = float(np.dot(dg, hn) / (np.linalg.norm(dg) * np.linalg.norm(hn)))
                    if cosang < math.cos(math.radians(c.max_turn_deg)):
                        continue
                if not self._rp.segment_is_safe(g, g, adm_lo, adm_hi, bars, infl):
                    continue
                self.plan_calls += 1
                plan = self._planner.plan(start_xy, g, bars, half, lo, hi, sup)
                if plan.valid and plan.waypoints_xy.shape[0] >= 2:
                    return plan.waypoints_xy
                self.plan_fail[e] += 1
            return None
        finally:
            self.plan_wall_s += time.perf_counter() - t0

    def _load_route(self, e, pts):
        pts = torch.as_tensor(np.asarray(pts, dtype=np.float32), device=self.device)
        k = int(pts.shape[0])
        seg = (pts[1:] - pts[:-1]).norm(dim=-1)
        cum = torch.cat([torch.zeros(1, device=self.device), torch.cumsum(seg, 0)])
        self.route[e] = pts[-1]
        self.route[e, :k] = pts
        self.cum[e] = cum[-1]
        self.cum[e, :k] = cum
        self.npts[e] = k
        self.s[e] = 0.0
        self.routes[e] += 1

    # ---- API -------------------------------------------------------------------------------------------------------
    def _raise_if_route_failed(self):
        if self._route_failures:
            ids = sorted(self._route_failures)
            reasons = "; ".join("env %d: %s" % (e, self._route_failures[e]) for e in ids)
            raise RuntimeError("moving target route failure (env IDs %s): %s; stationary fallback forbidden" %
                               (ids, reasons))

    def reset(self, env_ids, p0, bars_xy, bars_half, arena_lo, arena_hi, support, generator=None):
        """env_ids [n] (long); p0 [n, 3] start positions (the placed target); bars_xy / bars_half [n, K, 2] obstacle AABB
        centres and half extents (zero half = inactive); arena_lo / arena_hi [n, 2]; support: float xy support radius.
        generator: torch.Generator for the per-episode speed (else the module RNG). Raises RuntimeError for an unsafe
        start or exhausted goal draws; step remains blocked until failed envs are successfully reset."""
        ids = [int(i) for i in torch.as_tensor(env_ids).flatten().tolist()]
        lo_s, hi_s = self.cfg.speed_range
        n = len(ids)
        if generator is not None:
            u = torch.rand(n, generator=generator, device=generator.device).to(self.device)
        else:
            u = torch.as_tensor(self._rng.random(n), dtype=torch.float32, device=self.device)
        p0 = torch.as_tensor(p0, dtype=torch.float32, device=self.device).reshape(n, 3)
        bxy = torch.as_tensor(bars_xy).detach().cpu().double().numpy()
        bh = torch.as_tensor(bars_half).detach().cpu().double().numpy()
        alo = torch.as_tensor(arena_lo).detach().cpu().double().numpy()
        ahi = torch.as_tensor(arena_hi).detach().cpu().double().numpy()
        for j, e in enumerate(ids):
            self.active[e] = False
            self._route_failures[e] = "route reset incomplete"
            self.speed[e] = lo_s + (hi_s - lo_s) * u[j]
            self.p[e] = p0[j]
            self.v[e] = 0.0
            self.plan_fail[e] = 0
            self.routes[e] = 0
            self.start_fallback[e] = 0
            self._set_geo(e, bxy[j], bh[j], alo[j], ahi[j], float(support))
            start = p0[j, :2].double().cpu().numpy()
            safe = self.point_safe(e, start)
            pts = self._plan_from(e, start) if safe else None
            if pts is None:
                self.start_fallback[e] = 1
                self._route_failures[e] = ("reset start is not route-safe" if not safe else
                                           "reset exhausted goal draws without a valid route")
            else:
                self._load_route(e, pts)
                self.active[e] = True
                self._route_failures.pop(e, None)
        self._raise_if_route_failed()

    def carrot(self):
        """Carrot points [N, 2] at arc length s (piecewise-linear interpolation on the padded route)."""
        K = self.route.shape[1]
        idx = torch.searchsorted(self.cum, self.s[:, None].contiguous(), right=True)[:, 0] - 1
        idx = idx.clamp(0, K - 2)
        ar = torch.arange(self.N, device=self.device)
        c0, c1 = self.cum[ar, idx], self.cum[ar, idx + 1]
        w = ((self.s - c0) / (c1 - c0).clamp(min=1e-9)).clamp(0.0, 1.0)
        return self.route[ar, idx] + w[:, None] * (self.route[ar, idx + 1] - self.route[ar, idx])

    def _carrot_at(self, s):
        old = self.s
        self.s = s
        c = self.carrot()
        self.s = old
        return c

    def step(self, dt: float, alive=None):
        """Move every active env one step of dt. Returns (p [N, 3], v [N, 3])."""
        self._raise_if_route_failed()
        c = self.cfg
        mov = self.active if alive is None else (self.active & alive)
        dt = float(dt)
        car = self.carrot()
        xy = self.p[:, :2]
        gap = car - xy
        d = gap.norm(dim=-1)
        total = self.cum[torch.arange(self.N, device=self.device), (self.npts - 1).clamp(min=0)]
        remain = (total - self.s).clamp(min=0.0) + d
        # speed along the carrot direction: <= the episode speed, a stop at the route end, and a velocity-vector change
        # <= a_max dt where possible (|u dir - v_prev| <= a_max dt; else the closest u >= 0, i.e. slowing in turns)
        dirn = gap / d.clamp(min=1e-9)[:, None]
        vp = self.v[:, :2]
        b = (vp * dirn).sum(-1)
        disc = b * b - (vp * vp).sum(-1) + (c.a_max_mps2 * dt) ** 2
        sq = disc.clamp(min=0.0).sqrt()
        u_cap = torch.minimum(self.speed, torch.sqrt(2.0 * c.a_max_mps2 * remain))
        u = torch.where(disc >= 0, torch.maximum(torch.minimum(u_cap, b + sq), (b - sq).clamp(min=0.0)),
                        b.clamp(min=0.0))
        u = torch.minimum(u, u_cap)
        u = torch.maximum(u, torch.minimum(remain / dt, torch.full_like(u, c.a_max_mps2 * dt)))  # no stall short of the end
        stepl = torch.minimum(u * dt, d)
        new_xy = xy + gap / d.clamp(min=1e-9)[:, None] * stepl[:, None]
        new_xy = torch.where((d > 1e-9)[:, None], new_xy, xy)
        # carrot advance: the largest candidate that keeps the gap <= carrot_m; the last (= the step) always does
        vdt = self.speed * dt
        s_new = torch.minimum(self.s + stepl, total)
        taken = torch.zeros_like(mov)
        for extra in (c.lead_gain * vdt, vdt, 0.5 * vdt):
            s_c = torch.minimum(self.s + stepl + extra, total)
            ok = ((self._carrot_at(s_c) - new_xy).norm(dim=-1) <= c.carrot_m) & ~taken
            s_new = torch.where(ok, s_c, s_new)
            taken = taken | ok
        new_xy = torch.where(mov[:, None], new_xy, xy)
        self.s = torch.where(mov, s_new, self.s)
        v_xy = (new_xy - xy) / float(dt)
        self.p = torch.cat([new_xy, self.p[:, 2:]], -1)
        self.v = torch.cat([v_xy, torch.zeros_like(self.v[:, 2:])], -1)
        # end of a route (target arrived at the goal, where it has slowed to a stop): plan the next one from the goal
        done = mov & (self.s >= total - 1e-6) & ((self.carrot() - new_xy).norm(dim=-1) < 1e-3)
        if bool(done.any()):
            for e in done.nonzero().flatten().tolist():
                k = int(self.npts[e])
                goal = self.route[e, k - 1].double().cpu().numpy()
                prev = self.route[e, max(k - 2, 0)].double().cpu().numpy()
                self._route_failures[e] = "route-end replan incomplete"
                pts = self._plan_from(e, goal, heading_xy=goal - prev)
                if pts is not None:
                    self._load_route(e, pts)
                    self._route_failures.pop(e, None)
                else:
                    self.active[e] = False
                    self.v[e] = 0.0
                    self._route_failures[e] = "route-end replan exhausted goal draws without a valid route"
            self._raise_if_route_failed()
        return self.p, self.v

    def records(self) -> dict:
        return {"speed": self.speed.cpu(), "plan_fail": self.plan_fail.cpu(), "routes": self.routes.cpu(),
                "start_fallback": self.start_fallback.cpu(), "plan_calls": int(self.plan_calls),
                "plan_wall_s": float(self.plan_wall_s)}
