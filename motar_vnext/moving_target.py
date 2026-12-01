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

Route following: exact circular tangent fillets remain within margin-carrot of the inflated polyline. The carrot follower's
actual vector acceleration is bounded by a_max, including route transitions. Because velocity projection changes the
old carrot invariant, every executed swept step is independently certified against the original obstacle boxes plus
target support and arena margins. A failed certificate aborts explicitly; it never creates a stationary fallback.
The target plans several legs ahead and flows through goal fillets without stopping. These are cooperative kinematic motion priors, not a physical dynamics model.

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
    tracking_margin_m: float = 0.75       # inflation beyond the support; >= carrot_m keeps the target collision-free
    carrot_m: float = 0.50                # pursuit lead: the target stays within this of the certified polyline
    a_max_mps2: float = 1.0               # TOTAL vector acceleration, including corners (D-2026-12-02-5)
    heading_rate_dps: float = 45.0
    straight_s_range: tuple = (3.5, 9.0)  # goal-leg duration prior; obstacle detours may subdivide a leg
    lead_gain: float = 2.0                # carrot may advance up to step + this x v dt while the gap stays <= carrot_m
    boundary_margin_m: float = 1.25       # arena shrink (RoutePlannerConfig default)
    min_goal_dist_m: float = 6.0          # NAVRL_TARGET_ROUTE_MIN_GOAL_DISTANCE_M
    goal_tries: int = 512                  # goal candidates per replanning before an explicit route-failure abort
    max_turn_deg: float | None = 90.0     # preferred next-goal bearing change from the arrival heading (None = any)
    max_expansions: int = 50000
    max_waypoints: int = 128
    max_route_pts: int = 4096              # padded route buffer

    def validate(self, dt: float):
        if not math.isfinite(dt) or dt <= 0:
            raise ValueError("target dt must be finite and strictly positive")
        lo, hi = self.speed_range
        if not (0.0 < lo <= hi):
            raise ValueError("speed_range must satisfy 0 < lo <= hi")
        if self.carrot_m < hi * dt - 1e-9:
            raise ValueError("carrot_m must be >= v_max x dt (invariant)")
        if not (0 < self.heading_rate_dps <= 45 and 0 < self.a_max_mps2 <= 1):
            raise ValueError("target rate/acceleration exceed D-2026-12-02-5")
        if not (0 < self.straight_s_range[0] <= self.straight_s_range[1]):
            raise ValueError("invalid straight-leg duration prior")
        if self.tracking_margin_m <= self.carrot_m:
            raise ValueError("tracking_margin_m must exceed carrot_m (positive fillet budget)")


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
        self.curvature = torch.zeros_like(self.cum)
        self.tangent = torch.zeros_like(self.cum)
        self.node_cap = torch.zeros_like(self.cum)
        self.seg_cap = torch.zeros_like(self.cum)
        self.path_speed = torch.zeros(self.N, device=dev)
        self._raw = [None] * self.N
        self._legs = [None] * self.N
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
        # Batched exact slab certificates avoid per-environment GPU/CPU copies
        # and Python loops over every bar at every control step.
        count=len(bars_xy)
        if not hasattr(self,"cert_xy"):
            self.cert_xy=torch.zeros(self.N,max(1,count),2,dtype=torch.float64,device=self.device)
            self.cert_half=torch.zeros_like(self.cert_xy)
            self.cert_active=torch.zeros(self.N,max(1,count),dtype=torch.bool,device=self.device)
            self.cert_lo=torch.zeros(self.N,2,dtype=torch.float64,device=self.device)
            self.cert_hi=torch.zeros_like(self.cert_lo)
        if count>self.cert_xy.shape[1]:
            extra=count-self.cert_xy.shape[1]
            self.cert_xy=torch.cat([self.cert_xy,torch.zeros(self.N,extra,2,dtype=torch.float64,device=self.device)],1)
            self.cert_half=torch.cat([self.cert_half,torch.zeros(self.N,extra,2,dtype=torch.float64,device=self.device)],1)
            self.cert_active=torch.cat([self.cert_active,torch.zeros(self.N,extra,dtype=torch.bool,device=self.device)],1)
        self.cert_active[e]=False
        self.cert_xy[e,:count]=torch.as_tensor(bars_xy,device=self.device)
        self.cert_half[e,:count]=torch.as_tensor(bars_half+sup[None,:],device=self.device)
        self.cert_active[e,:count]=True
        self.cert_lo[e]=torch.as_tensor(adm_lo,device=self.device)
        self.cert_hi[e]=torch.as_tensor(adm_hi,device=self.device)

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
                # Time-normalised ETH leg prior, rather than a uniform goal
                # anywhere in the arena (which made sparse routes too straight).
                length = float(self.speed[e]) * self._rng.uniform(*c.straight_s_range)
                if hn is None:
                    angle = self._rng.uniform(-math.pi, math.pi)
                else:
                    # Cooperative continuing turn: magnitude 25--85deg. Boundary
                    # avoidance can use any bearing in the second half of draws.
                    base = math.atan2(hn[1], hn[0])
                    turn = self._rng.uniform(25, 85) * self._rng.choice([-1, 1])
                    angle = base + math.radians(turn) if k < c.goal_tries//2 else self._rng.uniform(-math.pi, math.pi)
                g = np.asarray(start_xy) + length * np.array([math.cos(angle), math.sin(angle)])
                if not ((g > adm_lo).all() and (g < adm_hi).all()):
                    continue
                if not self._rp.segment_is_safe(g, g, adm_lo, adm_hi, bars, infl):
                    continue
                self.plan_calls += 1
                plan = self._planner.plan(start_xy, g, bars, half, lo, hi, sup)
                if plan.valid and plan.waypoints_xy.shape[0] >= 2:
                    # Greedy line-of-sight simplification retains the same
                    # inflated certificate while removing grid-scale zigzags.
                    raw = plan.waypoints_xy
                    simple, j = [raw[0]], 0
                    while j < len(raw)-1:
                        nxt = j+1
                        for q in range(len(raw)-1,j,-1):
                            if self._rp.segment_is_safe(raw[j],raw[q],adm_lo,adm_hi,bars,infl):
                                nxt=q
                                break
                        simple.append(raw[nxt]); j=nxt
                    pts = np.asarray(simple)
                    directions = np.diff(pts,axis=0)
                    directions /= np.linalg.norm(directions,axis=1)[:,None]
                    turns = (directions[:-1]*directions[1:]).sum(-1)
                    if hn is not None:
                        turns = np.r_[np.dot(hn,directions[0])/np.linalg.norm(hn),turns]
                    if (turns < math.cos(math.radians(150))).any():
                        self.plan_fail[e] += 1
                        continue
                    return pts
                self.plan_fail[e] += 1
            return None
        finally:
            self.plan_wall_s += time.perf_counter() - t0

    def _load_route(self, e, pts, *, preserve_s=False):
        """Circular tangent fillets within margin-carrot, with a backward speed envelope.

        Each primitive is an exact line/circle (not a polygonal approximation).
        Fillet displacement from the certified polyline is <= rounding budget.
        Half the acceleration budget is tangential; .75 is lateral, leaving
        numerical headroom for the TOTAL vector cap and finite-step chord speeds.
        """
        raw = np.asarray(pts, dtype=np.float64)
        self._raw[e] = raw
        points, curves, angles, lengths = [raw[0]], [], [], []
        def add(end, curve=0., angle=None, length=None):
            start = points[-1]
            d = end-start
            if np.linalg.norm(d) < 1e-8:
                return
            points.append(end)
            curves.append(curve)
            angles.append(math.atan2(d[1], d[0]) if angle is None else angle)
            lengths.append(float(np.linalg.norm(d)) if length is None else length)
        budget = self.cfg.tracking_margin_m-self.cfg.carrot_m
        for i in range(1, len(raw)-1):
            vin, vout = raw[i]-raw[i-1], raw[i+1]-raw[i]
            dl, dr = np.linalg.norm(vin), np.linalg.norm(vout)
            u, w = vin/max(dl,1e-12), vout/max(dr,1e-12)
            turn = math.atan2(u[0]*w[1]-u[1]*w[0], np.dot(u,w))
            theta = abs(turn)
            if theta < 1e-5:
                continue
            # A reversal has no nonzero tangent fillet and must be replanned,
            # never converted into a hover/pivot.
            if theta > math.radians(170):
                raise RuntimeError("moving target route reversal has no feasible continuing fillet")
            radius = min(budget/max(1/math.cos(theta/2)-1,1e-12),
                         .45*min(dl,dr)/math.tan(theta/2))
            cut = radius*math.tan(theta/2)
            entry, exit = raw[i]-u*cut, raw[i]+w*cut
            add(entry)
            add(exit, math.copysign(1/radius,turn), math.atan2(u[1],u[0]), radius*theta)
        add(raw[-1])
        k = len(points)
        if k > self.cfg.max_route_pts or k < 2:
            raise RuntimeError("target route primitive buffer exhausted or degenerate")
        caps = np.full(k-1, float(self.speed[e]))
        for j, curve in enumerate(curves):
            if abs(curve)>1e-9:
                caps[j] = min(caps[j], math.sqrt(.75*self.cfg.a_max_mps2/abs(curve)),
                              .9*math.radians(self.cfg.heading_rate_dps)/abs(curve))
        nodes = np.r_[caps[0], np.minimum(caps[:-1],caps[1:]), caps[-1]]
        # No terminal zero: the next route is planned before this endpoint
        # becomes reachable. This envelope anticipates every interior corner.
        at = .5*self.cfg.a_max_mps2
        for j in range(k-2,-1,-1):
            nodes[j] = min(nodes[j], math.sqrt(nodes[j+1]**2+2*at*lengths[j]))
        for j in range(1,k):
            nodes[j] = min(nodes[j], math.sqrt(nodes[j-1]**2+2*at*lengths[j-1]))
        def put(buf, values, tail):
            buf[e] = tail
            buf[e,:len(values)] = torch.as_tensor(np.asarray(values),device=self.device,dtype=buf.dtype)
        put(self.route, points, torch.as_tensor(points[-1],device=self.device))
        cum = np.r_[0., np.cumsum(lengths)]
        put(self.cum,cum,cum[-1]); put(self.curvature,curves,0.)
        put(self.tangent,angles,0.); put(self.seg_cap,caps,caps[-1])
        put(self.node_cap,nodes,nodes[-1])
        self.npts[e] = k
        if not preserve_s:
            self.s[e] = 0.
            self._legs[e] = [raw]
        self.routes[e] += 1

    def _trim_route(self,e):
        """Rebase completed goal legs, retaining the current exact primitive."""
        while len(self._legs[e]) > 4:
            legs,raw = self._legs[e],self._raw[e]
            first_length = float(np.linalg.norm(np.diff(legs[0],axis=0),axis=1).sum())
            if float(self.s[e]) <= first_length+2.:
                break
            point,idx,_,_ = self._path_at(self.s)
            j=int(idx[e]); old_s=float(self.s[e]); count=int(self.routes[e])
            endpoint=self.route[e,j+1].clone()
            curve,theta=float(self.curvature[e,j]),float(self.tangent[e,j])
            remaining=float(self.cum[e,j+1])-old_s
            newlegs=legs[1:]
            combined=np.concatenate([newlegs[0]]+[leg[1:] for leg in newlegs[1:]],axis=0)
            self._load_route(e,combined,preserve_s=True)
            found=False
            for q in range(int(self.npts[e])-1):
                angle=math.remainder(float(self.tangent[e,q])-theta,2*math.pi)
                if (float((self.route[e,q+1]-endpoint).norm())<1e-5 and
                    abs(float(self.curvature[e,q])-curve)<1e-5 and abs(angle)<1e-5 and
                    remaining<=float(self.cum[e,q+1]-self.cum[e,q])+1e-6):
                    self.s[e]=float(self.cum[e,q+1])-remaining
                    if float((self.carrot()[e]-point[e]).norm())<1e-4:
                        found=True
                        break
            self.routes[e]=count
            if not found:
                self.s[e]=old_s
                self._load_route(e,raw,preserve_s=True)
                self.routes[e]=count
                break
            self._legs[e]=newlegs

    def _extend_routes(self, mov):
        # Keep three complete GOAL legs ahead (an A* leg may itself contain
        # many vertices). If a sampled goal is a dead end, replace its whole
        # unexecuted leg, rather than trying to turn around at its last corner.
        for e in mov.nonzero().flatten().tolist():
            self._trim_route(e)
            for attempt in range(24):
                legs = self._legs[e]
                raw = self._raw[e]
                total = float(self.cum[e,int(self.npts[e])-1])
                tail = sum(float(np.linalg.norm(np.diff(leg,axis=0),axis=1).sum()) for leg in legs[-3:])
                if total-float(self.s[e]) > tail+float(self.speed[e])**2/self.cfg.a_max_mps2+3.:
                    break
                pts = self._plan_from(e,raw[-1],heading_xy=raw[-1]-raw[-2])
                candidates = [(legs+[pts])] if pts is not None else []
                if pts is None:
                    for back in range(1,min(3,len(legs))+1):
                        base = legs[:-back]
                        start = legs[-back][0]
                        heading = base[-1][-1]-base[-1][-2] if base else None
                        pts = self._plan_from(e,start,heading_xy=heading)
                        if pts is not None:
                            candidates.append(base+[pts])
                accepted = False
                old_point = self.carrot()[e].clone()
                old_cap = float(self._speed_at(self.s)[e])
                count = int(self.routes[e])
                for candidate in candidates:
                    combined = np.concatenate([candidate[0]]+[leg[1:] for leg in candidate[1:]],axis=0)
                    self._load_route(e,combined,preserve_s=True)
                    # A replaced tail must preserve the executed path prefix
                    # and leave enough braking envelope for the current speed.
                    same = float((self.carrot()[e]-old_point).norm()) <= 1e-4
                    cap = float(self._speed_at(self.s)[e])
                    need = min(float(self.speed[e]),float(self.path_speed[e])+.1)
                    if same and cap >= min(old_cap,need)-1e-4:
                        self._legs[e] = candidate
                        self.routes[e] = count+1
                        accepted = True
                        break
                    self._load_route(e,raw,preserve_s=True)
                    self.routes[e] = count
                if not accepted:
                    self.active[e] = False
                    self._route_failures[e] = "route-end replan exhausted goal draws without a valid route"
                    break
            else:
                self._route_failures[e] = "continuous route lookahead exhausted tail resampling"
        self._raise_if_route_failed()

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
            self.path_speed[e] = 0.0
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

    def _path_at(self, s):
        K = self.route.shape[1]
        idx = torch.searchsorted(self.cum,s[:,None].contiguous(),right=True)[:,0]-1
        idx = torch.minimum(idx.clamp(0,K-2),self.npts-2)
        ar = torch.arange(self.N,device=self.device)
        ds = (s-self.cum[ar,idx]).clamp(min=0)
        length = self.cum[ar,idx+1]-self.cum[ar,idx]
        ds = torch.minimum(ds,length)
        theta, curve = self.tangent[ar,idx],self.curvature[ar,idx]
        # Midpoint/sinc form is stable at curvature=0 and exact for a circle.
        half = curve*ds*.5
        chord = ds*torch.sinc(half/math.pi)
        offset = chord[:,None]*torch.stack([torch.cos(theta+half),torch.sin(theta+half)],-1)
        return self.route[ar,idx]+offset,idx,ds,length

    def carrot(self):
        return self._path_at(self.s)[0]

    def _carrot_at(self,s):
        return self._path_at(s)[0]

    def _speed_at(self,s):
        _,idx,ds,length = self._path_at(s)
        ar = torch.arange(self.N,device=self.device)
        a = .5*self.cfg.a_max_mps2
        return torch.minimum(self.seg_cap[ar,idx],torch.minimum(
            torch.sqrt(self.node_cap[ar,idx]**2+2*a*ds),
            torch.sqrt(self.node_cap[ar,idx+1]**2+2*a*(length-ds))))

    def _certify_steps(self,start,end):
        """Batched float64 equivalent of segment_is_safe on support-inflated AABBs."""
        a,b=start.double(),end.double()
        d=(b-a)[:,None,:]
        o=a[:,None,:]
        lo,hi=self.cert_xy-self.cert_half,self.cert_xy+self.cert_half
        par=d.abs()<1e-12
        dd=torch.where(par,torch.ones_like(d),d)
        ta,tb=(lo-o)/dd,(hi-o)/dd
        tmin=torch.where(par,torch.full_like(ta,-float("inf")),torch.minimum(ta,tb)).amax(-1)
        tmax=torch.where(par,torch.full_like(tb,float("inf")),torch.maximum(ta,tb)).amin(-1)
        miss=(par & ((o<lo)|(o>hi))).any(-1)
        hit=~miss&(tmax>=tmin)&(tmax>=0)&(tmin<=1)&self.cert_active
        inside=((a>self.cert_lo)&(a<self.cert_hi)&(b>self.cert_lo)&(b<self.cert_hi)).all(-1)
        return inside&~hit.any(-1)

    def step(self, dt: float, alive=None):
        """Advance along continuous fillets, never stop at a sampled goal.

        Reported velocity is actual displacement/dt. Both D5 limits are checked
        on that velocity, not just on an internal desired speed or yaw state.
        """
        self._raise_if_route_failed()
        dt = float(dt)
        self.cfg.validate(dt)
        mov = self.active if alive is None else (self.active & alive)
        self._extend_routes(mov)
        probe = self.s+self.speed*dt
        cap = torch.minimum(self._speed_at(self.s),self._speed_at(probe))
        # A short fillet can lie entirely BETWEEN the two samples above.
        # Include every intervening node, so anticipation never skips it.
        ahead = (self.cum>=self.s[:,None]) & (self.cum<=probe[:,None])
        cap = torch.minimum(cap,torch.where(ahead,self.node_cap,torch.full_like(self.node_cap,float("inf"))).amin(-1))
        du = .5*self.cfg.a_max_mps2*dt
        u = self.path_speed+(cap-self.path_speed).clamp(-du,du)
        ds = .5*(u+self.path_speed)*dt
        new_s = self.s+ds
        new_xy = self._carrot_at(new_s)
        xy = self.p[:,:2]
        v = (new_xy-xy)/dt
        prev = self.v[:,:2]
        acc = (v-prev).norm(dim=-1)/dt
        turn = torch.atan2(prev[:,0]*v[:,1]-prev[:,1]*v[:,0],(prev*v).sum(-1)).abs()/dt
        moving_before = prev.norm(dim=-1)>1e-5
        safe = self._certify_steps(xy,new_xy)
        ar = torch.arange(self.N,device=self.device)
        beyond = new_s>self.cum[ar,self.npts-1]+1e-6
        bad = mov & (~safe | beyond | ~torch.isfinite(v).all(-1) | (acc>self.cfg.a_max_mps2+1e-3) |
                     (moving_before & (turn>math.radians(self.cfg.heading_rate_dps)+1e-4)))
        for e in bad.nonzero().flatten().tolist():
            self._route_failures[e] = ("fillet execution certificate failed: clearance=%s, acceleration=%.6f, heading_dps=%.6f" %
                (bool(safe[e]),float(acc[e]),math.degrees(float(turn[e]))))
        self._raise_if_route_failed()
        self.p = torch.cat([torch.where(mov[:,None],new_xy,xy),self.p[:,2:]],-1)
        self.v = torch.cat([torch.where(mov[:,None],v,torch.zeros_like(v)),torch.zeros_like(self.v[:,2:])],-1)
        self.s = torch.where(mov,new_s,self.s)
        self.path_speed = torch.where(mov,u,self.path_speed)
        return self.p,self.v

    def records(self) -> dict:
        return {"speed": self.speed.cpu(), "plan_fail": self.plan_fail.cpu(), "routes": self.routes.cpu(),
                "start_fallback": self.start_fallback.cpu(), "plan_calls": int(self.plan_calls),
                "plan_wall_s": float(self.plan_wall_s)}
