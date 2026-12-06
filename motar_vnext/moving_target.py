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

Dense-scene repair candidate (2026-12-02, Claude/Codex): recorded dense-scene lookahead failures included goals in
pockets whose continuation required a rejected reversal, and repeated equivalent tail replacements. The repaired
generator prefers forward-connected goal cells with room for accepted goal anchors, checks a necessary continuation
prefilter, and uses a planning-only backstop behind a continuing start. Bounded fallback draws can route around behind
the start; all actual edges and corners must still pass the same geometry and motion checks. A dead tail is replaced
only together with a planned continuation; growth and geometric backtracking are counted separately and repeated
tail states are rejected. These filters do not prove unbounded route viability: exhausted planning still aborts.
Corners prefer >= corner_speed_floor_mps (soft; relaxed legs are counted), and certified short-edge merging increases
fillet room. Cached-raster A* and vectorised exact slab certificates are compared with the NavRL planner in finite
fixtures. The per-step swept execution certificate and D5 acceleration/velocity-heading limits are unchanged.
Goal-selection changes form a repaired-motion candidate lineage, separate from recorded TM-v1 research results.

Ground truth: obstacle geometry is used here only to move the target (allowed by the observation contract). Nothing in
this module reaches the actor; the pipeline never imports it.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from collections import OrderedDict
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
    goal_exit_m: float = 3.0              # continuation check: free room a goal needs in its forward half-plane
    exit_back_m: float = 0.5              # half-plane tolerance behind a point for the forward-region flood
    lookahead_attempts: int = 64          # tail extensions/replacements per step before an explicit route failure
    relaxed_attempts: int = 2             # attempts per step while the remaining route still exceeds the reserve
    plan_calls_per_draw: int = 48         # A* calls per goal search (cheap prefilters reject the other draws)
    floor_search_calls: int = 16          # once a below-floor leg exists, stop searching after this many A* calls
    backstop_half_m: float = 0.25         # virtual planning box behind a continuing start (never a real obstacle)
    corner_speed_floor_mps: float = 0.35  # preferred: no corner forces the fillet speed below this (soft, counted)
    min_corner_speed_mps: float = 0.2     # hard: legs whose corners force a slower fillet are rejected (no crawl/hover)
    min_final_seg_m: float = 1.25         # a leg's last edge must leave room for the next goal's corner fillet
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
        if not (self.goal_exit_m > 0 and self.exit_back_m >= 0 and self.lookahead_attempts >= 1 and
                self.plan_calls_per_draw >= 1 and self.backstop_half_m >= 0 and self.relaxed_attempts >= 1 and
                0 <= self.min_corner_speed_mps <= self.corner_speed_floor_mps <= self.speed_range[0] and
                self.min_final_seg_m >= 0):
            raise ValueError("invalid continuation-check settings")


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
        self.floor_relaxed = torch.zeros(self.N, dtype=torch.long, device=dev)  # legs accepted below the corner floor
        self._last_relaxed = False
        self._tail_seen = [[] for _ in range(self.N)]
        self.lookahead_growths = torch.zeros(self.N, dtype=torch.long, device=dev)
        self.tail_backtracks = torch.zeros(self.N, dtype=torch.long, device=dev)
        self.reject_counts = {}    # goal-search rejection reasons (diagnostics only)
        self._route_failures = {}  # sticky until the affected envs are successfully reset
        self.plan_wall_s = 0.0
        self.plan_calls = 0
        self._rng = np.random.default_rng(int(seed))
        self._geo = [None] * self.N    # per env: (bars_xy, inflated_half, adm_lo, adm_hi, arena_lo, arena_hi)
        self._geometry_cache_limit = 0  # execution-only opt-in; never memoise stochastic planning
        self._geometry_cache = [OrderedDict() for _ in range(self.N)]
        self.geometry_cache_hits = self.geometry_cache_misses = 0
        self._native_certificate = None
        self._grids = [None] * self.N  # per env: cached planner raster (axes, free, 4-connected component labels)
        self._room_goals = [None] * self.N  # per env: goal-cell coordinates indexed by connected component
        rp = route_planner_module()
        self._rp = rp
        self._planner = rp.DeterministicAStarRoutePlanner(rp.RoutePlannerConfig(
            resolution_m=cfg.resolution_m, tracking_margin_m=cfg.tracking_margin_m, boundary_margin_m=cfg.boundary_margin_m,
            max_expansions=cfg.max_expansions, max_waypoints=min(cfg.max_waypoints, cfg.max_route_pts)))

    # ---- geometry --------------------------------------------------------------------------------------------------
    def _set_geo(self, e, bars_xy, bars_half, arena_lo, arena_hi, support):
        self._geometry_cache[e].clear()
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
        self._grids[e] = None
        self._room_goals[e] = None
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

    def start_has_route_room(self, e, xy, *, speed_mps=None) -> bool:
        """Necessary start-topology check, without sampling, moving the start or consuming any RNG.

        The point must be route-safe and anchored to a component containing a free 3x3 goal cell at least one
        shortest goal leg away. By default use the maximum configured cruise speed, so placement done before speed
        sampling does not admit a component that fails at a faster sampled speed. Actual reset can use its sampled
        speed. This only rules out impossible goal components; actual route/corner planning may still fail explicitly.
        """
        xy = np.asarray(xy, dtype=np.float64).reshape(2)
        speed = self.cfg.speed_range[1] if speed_mps is None else float(speed_mps)
        if not math.isfinite(speed) or speed <= 0:
            raise ValueError("route-room speed must be finite and positive")
        if not np.isfinite(xy).all() or not self.point_safe(e, xy):
            return False
        anchor = self._anchor(e, xy)
        if anchor is None:
            return False
        ax, free, labels = self._grid(e)
        component = int(labels[anchor])
        if self._room_goals[e] is None:
            self._room_goals[e] = {}
        cache = self._room_goals[e]
        if component not in cache:
            cells = np.argwhere(self._goal_cells(free) & (labels == component))
            cache[component] = np.stack([ax[0][cells[:, 0]], ax[1][cells[:, 1]]], -1)
        goals = cache[component]
        minimum = speed * self.cfg.straight_s_range[0]
        return bool(len(goals) and (((goals - xy)**2).sum(-1) >= minimum**2).any())

    # ---- route-planning helpers (2026-12-02 dense-scene repair) ------------------------------------------------------
    def enable_geometry_cache(self, entries=512):
        """Bounded exact memo of pure certificates; no route/RNG/physics changes."""
        if isinstance(entries, bool) or not isinstance(entries, int) or not 0 <= entries <= 2048:
            raise ValueError("geometry cache entries must be an integer in0..2048")
        self._geometry_cache_limit = entries
        for cache in self._geometry_cache:
            cache.clear()

    def enable_native_certificate(self, cache_dir):
        """Opt-in compiled equivalent of the finite bounded slab predicate."""
        from motar_vnext.segment_certificate import load
        self._native_certificate = load(cache_dir)

    @staticmethod
    def _geometry_key(value, dtype=np.float64):
        if value is None:
            return None
        a = np.asarray(value, dtype=dtype)
        return a.shape, a.dtype.str, a.tobytes()

    def _geometry_remember(self, e, key, value):
        cache = self._geometry_cache[e]
        cache[key] = value
        cache.move_to_end(key)
        while len(cache) > self._geometry_cache_limit:
            cache.popitem(last=False)

    @staticmethod
    def _geometry_copy(value):
        if isinstance(value, np.ndarray):
            return value.copy()
        if isinstance(value, tuple):
            return tuple(GTRouteTarget._geometry_copy(x) for x in value)
        return value

    def _seg_ok(self, e, p0, p1, extra=None):
        # Limit keys to small connector batches; large certificates run normally.
        use = self._geometry_cache_limit and np.asarray(p0).size <= 128 and np.asarray(p1).size <= 128
        if not use:
            return self._seg_ok_uncached(e, p0, p1, extra)
        key = ("segment", self._geometry_key(np.asarray(p0).reshape(-1, 2)),
               self._geometry_key(np.asarray(p1).reshape(-1, 2)),
               None if extra is None else tuple(self._geometry_key(x) for x in extra))
        cache = self._geometry_cache[e]
        if key in cache:
            self.geometry_cache_hits += 1
            cache.move_to_end(key)
            return cache[key].copy()
        self.geometry_cache_misses += 1
        value = self._seg_ok_uncached(e, p0, p1, extra)
        self._geometry_remember(e, key, value.copy())
        return value

    def _seg_ok_uncached(self, e, p0, p1, extra=None):
        """Vectorised segment_is_safe: [M, 2] x [M, 2] -> bool [M]. Same contract (strict admissible endpoints, closed
        inflated AABBs, exact slab test with the planner's 1e-12 parallel threshold). extra: (centres, inflated half
        extents) of additional planning-only boxes."""
        bars, _, infl, adm_lo, adm_hi = self._geo[e][:5]
        if extra is not None:
            bars, infl = np.concatenate([bars, extra[0]]), np.concatenate([infl, extra[1]])
        p0 = np.asarray(p0, dtype=np.float64).reshape(-1, 2)
        p1 = np.asarray(p1, dtype=np.float64).reshape(-1, 2)
        ok = ((p0 > adm_lo) & (p0 < adm_hi) & (p1 > adm_lo) & (p1 < adm_hi)).all(-1)
        ok &= np.isfinite(p0).all(-1) & np.isfinite(p1).all(-1)
        if len(bars) == 0 or not ok.any():
            return ok
        lo_b, hi_b = bars - infl, bars + infl
        if self._native_certificate is not None:
            try:
                return self._native_certificate.classify(p0, p1, lo_b, hi_b, adm_lo, adm_hi)
            except ValueError:
                # Unsupported nonfinite/extreme inputs retain the full native
                # NumPy classification rather than assuming a safe result.
                pass
        o = p0[:, None, :]
        d = (p1 - p0)[:, None, :]
        par = np.abs(d) <= 1e-12
        dd = np.where(par, 1.0, d)
        ta, tb = (lo_b - o) / dd, (hi_b - o) / dd
        enter = np.maximum(np.where(par, -np.inf, np.minimum(ta, tb)).max(-1), 0.0)
        leave = np.minimum(np.where(par, np.inf, np.maximum(ta, tb)).min(-1), 1.0)
        out_par = (par & ((o < lo_b) | (o > hi_b))).any(-1)
        return ok & ~(~out_par & (enter <= leave)).any(-1)

    def _grid(self, e):
        """The planner's own raster (DeterministicAStarRoutePlanner.plan: cell centres strictly inside the admissible
        box and outside every closed inflated AABB), cached per env with its 4-connected components. A* moves 8-way
        without corner cutting, so its reachable set from a cell is exactly that cell's 4-connected component."""
        if self._grids[e] is None:
            from scipy import ndimage
            bars, _, infl, adm_lo, adm_hi, lo, hi, _ = self._geo[e]
            res = self.cfg.resolution_m
            shape = np.maximum(1, np.floor((hi - lo) / res).astype(np.int64))
            ax = [lo[k] + (np.arange(int(shape[k]), dtype=np.float64) + 0.5) * res for k in (0, 1)]
            free = ((ax[0] > adm_lo[0]) & (ax[0] < adm_hi[0]))[:, None] & ((ax[1] > adm_lo[1]) & (ax[1] < adm_hi[1]))[None, :]
            for c, ext in zip(bars, infl):
                mx = np.nonzero(np.abs(ax[0] - c[0]) <= ext[0])[0]
                my = np.nonzero(np.abs(ax[1] - c[1]) <= ext[1])[0]
                if len(mx) and len(my):
                    free[mx[0]:mx[-1] + 1, my[0]:my[-1] + 1] = False
            labels, _ = ndimage.label(free)
            self._grids[e] = (ax, free, labels)
        return self._grids[e]

    def _backstop(self, e, start, u):
        """Planning-only virtual box just behind a continuing start (raw half extent backstop_half_m; inflated like a
        bar). A* must then leave forwards or sideways and turn around through free space with feasible corners instead
        of reversing on its incoming leg. It only removes free space: routes stay certified against the real bars.
        Returns (centre [2], inflated half extents [2])."""
        c = self.cfg
        H = c.backstop_half_m + np.asarray(self._geo[e][7], dtype=np.float64) + c.tracking_margin_m
        return start - u * (float(H.max()) + 0.3) / max(abs(u[0]), abs(u[1])), H

    def _free_with(self, e, box):
        ax, free, _ = self._grid(e)
        if box is None:
            return free
        ctr, H = box
        f = free.copy()
        mx = np.nonzero(np.abs(ax[0] - ctr[0]) <= H[0])[0]
        my = np.nonzero(np.abs(ax[1] - ctr[1]) <= H[1])[0]
        if len(mx) and len(my):
            f[mx[0]:mx[-1] + 1, my[0]:my[-1] + 1] = False
        return f

    @staticmethod
    def _goal_cells(free):
        """Cells accepted as goal anchors by _plan_from (a free, interior 3x3 neighbourhood).

        Both the continuation prefilter and goal sampling use this mask; raster reachability alone is insufficient
        in a narrow corridor where no distant cell has room for an accepted goal.
        """
        from scipy import ndimage
        return ndimage.binary_erosion(free, structure=np.ones((3, 3), dtype=bool), border_value=0)

    def _anchor(self, e, p, box=None, free=None):
        if not self._geometry_cache_limit:
            return self._anchor_uncached(e, p, box, free)
        key = ("anchor", self._geometry_key(p),
               None if box is None else tuple(self._geometry_key(x) for x in box),
               self._geometry_key(free, np.bool_))
        cache = self._geometry_cache[e]
        if key in cache:
            self.geometry_cache_hits += 1
            cache.move_to_end(key)
            return cache[key]
        self.geometry_cache_misses += 1
        value = self._anchor_uncached(e, p, box, free)
        self._geometry_remember(e, key, value)
        return value

    def _anchor_uncached(self, e, p, box=None, free=None):
        """Planner._anchor_cell replica: nearest free cell (7x7 neighbourhood) with a certified connector, or None.
        box: optional planning-only box (centre, inflated half [2]) that the planner sees as one more bar."""
        ax = self._grid(e)[0]
        if free is None:
            free = self._free_with(e, box)
        extra = None if box is None else (box[0][None], np.asarray(box[1], dtype=np.float64)[None])
        p = np.asarray(p, dtype=np.float64)
        bi, bj = int(np.argmin(np.abs(ax[0] - p[0]))), int(np.argmin(np.abs(ax[1] - p[1])))
        ii, jj = np.meshgrid(np.arange(bi - 3, bi + 4), np.arange(bj - 3, bj + 4), indexing="ij")
        ii, jj = ii.ravel(), jj.ravel()
        inb = (ii >= 0) & (ii < free.shape[0]) & (jj >= 0) & (jj < free.shape[1])
        ii, jj = ii[inb], jj[inb]
        keep = free[ii, jj]
        ii, jj = ii[keep], jj[keep]
        if len(ii) == 0:
            return None
        pts = np.stack([ax[0][ii], ax[1][jj]], -1)
        d2 = ((pts - p) ** 2).sum(-1)
        order = np.lexsort((jj, ii, d2))
        ok = self._seg_ok(e, np.repeat(p[None], len(order), 0), pts[order], extra)
        if not ok.any():
            return None
        k = order[int(np.argmax(ok))]
        return int(ii[k]), int(jj[k])

    def _forward_region(self, e, p, u, radius, *, forward=True):
        if not self._geometry_cache_limit:
            return self._forward_region_uncached(e, p, u, radius, forward=forward)
        key = ("region", self._geometry_key(p, None), self._geometry_key(u, None), float(radius),
               bool(forward), self.cfg.exit_back_m)
        cache = self._geometry_cache[e]
        if key in cache:
            self.geometry_cache_hits += 1
            cache.move_to_end(key)
            return self._geometry_copy(cache[key])
        self.geometry_cache_misses += 1
        value = self._forward_region_uncached(e, p, u, radius, forward=forward)
        self._geometry_remember(e, key, self._geometry_copy(value))
        return value

    def _forward_region_uncached(self, e, p, u, radius, *, forward=True):
        """Where a continuing route from p (arrival direction u, unit) can go without reversing: the cells connected
        to p's anchor through free cells of the forward half-plane (c - p).u >= -exit_back_m, outside p's backstop,
        within a square window of the given radius. Every cell in it is reachable by the planner with the backstop
        (same raster, same closed-box test), so a goal anchored in it never returns no_path.
        Returns (i0, j0, component mask, distance from p, backstop, backstop-masked free) or None."""
        from scipy import ndimage
        ax = self._grid(e)[0]
        box = self._backstop(e, p, u)
        free = self._free_with(e, box)
        a = self._anchor(e, p, box, free)
        if a is None:
            return None
        res = self.cfg.resolution_m
        r = int(math.ceil(radius / res)) + 1
        i0, i1 = max(0, a[0] - r), min(free.shape[0], a[0] + r + 1)
        j0, j1 = max(0, a[1] - r), min(free.shape[1], a[1] + r + 1)
        X = ax[0][i0:i1, None] - p[0]
        Y = ax[1][None, j0:j1] - p[1]
        sub = free[i0:i1, j0:j1].copy()
        if forward:
            sub &= ((X * u[0] + Y * u[1]) >= -self.cfg.exit_back_m)
        sub[a[0] - i0, a[1] - j0] = True
        lab, _ = ndimage.label(sub)
        return i0, j0, lab == lab[a[0] - i0, a[1] - j0], np.hypot(X, Y), box, free

    def _astar(self, e, start, goal, box=None, free=None):
        if not self._geometry_cache_limit:
            return self._astar_uncached(e, start, goal, box, free)
        key = ("astar", self._geometry_key(start), self._geometry_key(goal),
               None if box is None else tuple(self._geometry_key(x, None) for x in box),
               self._geometry_key(free, np.bool_), self.cfg.max_expansions,
               self._planner.config.max_waypoints)
        cache = self._geometry_cache[e]
        if key in cache:
            self.geometry_cache_hits += 1
            cache.move_to_end(key)
            return self._geometry_copy(cache[key])
        self.geometry_cache_misses += 1
        value = self._astar_uncached(e, start, goal, box, free)
        self._geometry_remember(e, key, self._geometry_copy(value))
        return value

    def _astar_uncached(self, e, start, goal, box=None, free=None):
        """DeterministicAStarRoutePlanner.plan on the cached raster: the same endpoint tests, straight-line shortcut,
        anchor cells, 8-way A* without corner cutting (same neighbour order, heuristic and heap tie-breaking), anchor
        retention and greedy farthest-visible smoothing, with every edge certified by the vectorised exact slab test.
        box: one planning-only box (centre, inflated half [2]), equivalent to passing it to plan() as an extra bar.
        Returns (status, waypoints [K, 2]). tests/test_vnext_route_lookahead.py checks identity with plan()."""
        import heapq
        extra = None if box is None else (box[0][None], np.asarray(box[1], dtype=np.float64)[None])
        start = np.asarray(start, dtype=np.float64)
        goal = np.asarray(goal, dtype=np.float64)
        empty = np.empty((0, 2))
        if not self._seg_ok(e, start, start, extra)[0]:
            return "unsafe_start", empty
        if not self._seg_ok(e, goal, goal, extra)[0]:
            return "unsafe_goal", empty
        if self._seg_ok(e, start, goal, extra)[0]:
            return "ok", np.stack((start, goal))
        ax = self._grid(e)[0]
        if free is None:
            free = self._free_with(e, box)
        sc = self._anchor(e, start, box, free)
        gc = self._anchor(e, goal, box, free)
        if sc is None:
            return "unsafe_start_cell", empty
        if gc is None:
            return "unsafe_goal_cell", empty
        cells = None
        if self._native_certificate is not None:
            try:
                status, cells = self._native_certificate.grid_astar(
                    free, sc, gc, self._rp._NEIGHBORS, self.cfg.max_expansions)
            except ValueError:
                # Unsupported native inputs keep the literal Python search.
                cells = None
            else:
                if status != "ok":
                    return status, empty
        if cells is None:
            n0, n1 = free.shape
            fl = free.tolist()
            g_score = {sc: 0.0}
            parent = {}
            gi, gj = gc
            queue = [(math.hypot(sc[0] - gi, sc[1] - gj), 0.0, sc[0], sc[1])]
            expanded = 0
            nbrs = self._rp._NEIGHBORS
            found = False
            while queue:
                _, cost, i, j = heapq.heappop(queue)
                if cost != g_score.get((i, j), math.inf):
                    continue
                expanded += 1
                if expanded > self.cfg.max_expansions:
                    return "expansion_limit", empty
                if (i, j) == gc:
                    found = True
                    break
                for di, dj, step_cost in nbrs:
                    ii, jj = i + di, j + dj
                    if not (0 <= ii < n0 and 0 <= jj < n1 and fl[ii][jj]):
                        continue
                    if di and dj and (not fl[i + di][j] or not fl[i][j + dj]):
                        continue
                    cand = cost + step_cost
                    if cand < g_score.get((ii, jj), math.inf):
                        g_score[(ii, jj)] = cand
                        parent[(ii, jj)] = (i, j)
                        heapq.heappush(queue, (cand + math.hypot(ii - gi, jj - gj), cand, ii, jj))
            if not found and gc not in g_score:
                return "no_path", empty
            cells = [gc]
            while cells[-1] != sc:
                cells.append(parent[cells[-1]])
            cells.reverse()
        raw = [start]
        for i, j in cells:
            point = np.array([ax[0][i], ax[1][j]])
            if np.linalg.norm(point - raw[-1]) > 1e-9:
                raw.append(point)
        if np.linalg.norm(goal - raw[-1]) > 1e-9:
            raw.append(goal)
        raw = np.asarray(raw)
        smoothed, anchor = [raw[0]], 0
        while anchor < len(raw) - 1:
            q = np.arange(anchor + 1, len(raw))
            ok = self._seg_ok(e, np.repeat(raw[anchor][None], len(q), 0), raw[q], extra)
            if not ok.any():
                return "smoothing_invalid", empty
            cand = int(q[ok].max())
            smoothed.append(raw[cand])
            anchor = cand
        pts = np.asarray(smoothed, dtype=np.float64)
        if pts.shape[0] > self._planner.config.max_waypoints:
            return "waypoint_limit", empty
        return "ok", pts

    def _merge_short_edges(self, e, pts, extra=None, short_m=1.0):
        """Merge the two corners of a short interior edge into one corner at the intersection of the neighbouring
        edges, when both new edges pass the exact certificate. Same total turn, longer edges, so the fillet radius
        (limited by .45 x the shorter edge) and hence the corner speed grow. Endpoints never move."""
        pts = [np.asarray(q, dtype=np.float64) for q in pts]
        changed = True
        while changed and len(pts) >= 4:
            changed = False
            for i in range(1, len(pts) - 2):
                a, b, c, d = pts[i-1], pts[i], pts[i+1], pts[i+2]
                if float(np.linalg.norm(c - b)) >= short_m:
                    continue
                r, t = b - a, d - c
                den = r[0]*t[1] - r[1]*t[0]
                if abs(den) < 1e-9:
                    continue
                w = c - a
                lam = (w[0]*t[1] - w[1]*t[0]) / den        # x = a + lam r
                mu = (w[0]*r[1] - w[1]*r[0]) / den         # x = c + mu t
                if lam < 1.0 or mu > 0.0 or lam > 1.0 + 4.0 / max(float(np.linalg.norm(r)), 1e-9):
                    continue                                  # must lie beyond b and before c, within 4 m
                x = a + lam * r
                if self._seg_ok(e, np.stack([a, x]), np.stack([x, d]), None if extra is None else extra).all():
                    pts[i:i+2] = [x]
                    changed = True
                    break
        return np.asarray(pts)

    def _min_leg_m(self, e):
        return float(self.speed[e]) * self.cfg.straight_s_range[0]

    def _exit_ok(self, e, g, h):
        if not self._geometry_cache_limit:
            return self._exit_ok_uncached(e, g, h)
        key = ("exit", self._geometry_key(g, None), self._geometry_key(h, None), float(self.speed[e]),
               self.cfg.goal_exit_m, self.cfg.straight_s_range[0], self.cfg.exit_back_m)
        cache = self._geometry_cache[e]
        if key in cache:
            self.geometry_cache_hits += 1
            cache.move_to_end(key)
            return cache[key]
        self.geometry_cache_misses += 1
        value = self._exit_ok_uncached(e, g, h)
        self._geometry_remember(e, key, value)
        return value

    def _exit_ok_uncached(self, e, g, h):
        """Necessary continuation prefilter: a forward-reachable cell at least one short leg away must have the
        free 3x3 neighbourhood required of goal anchors. This does not prove outgoing-corner feasibility; the actual
        next-leg search still applies fillet, turn and continuous edge checks and may fail explicitly."""
        n = float(np.linalg.norm(h))
        if n < 1e-9:
            return True
        need = max(self.cfg.goal_exit_m, self._min_leg_m(e))
        reg = self._forward_region(e, np.asarray(g, dtype=np.float64), np.asarray(h) / n, need + 0.5)
        if reg is None:
            return False
        i0, j0, reachable, distance, _, free = reg
        room = self._goal_cells(free)[i0:i0+reachable.shape[0], j0:j0+reachable.shape[1]]
        return bool((reachable & room & (distance >= need)).any())

    def _rej(self, why):
        self.reject_counts[why] = self.reject_counts.get(why, 0) + 1

    def _corner_cap_min(self, poly):
        """Lowest fillet speed cap over the interior vertices of poly, with _load_route's radius and cap formulas."""
        c = self.cfg
        budget = c.tracking_margin_m - c.carrot_m
        d = np.diff(poly, axis=0)
        n = np.linalg.norm(d, axis=1)
        low = float("inf")
        for i in range(1, len(poly) - 1):
            u, w = d[i-1] / max(n[i-1], 1e-12), d[i] / max(n[i], 1e-12)
            theta = abs(math.atan2(u[0]*w[1]-u[1]*w[0], float(np.dot(u, w))))
            if theta < 1e-5:
                continue
            if theta > math.radians(170):
                return 0.0
            radius = min(budget/max(1/math.cos(theta/2)-1, 1e-12), .45*min(n[i-1], n[i])/math.tan(theta/2))
            low = min(low, math.sqrt(.75*c.a_max_mps2*radius), .9*math.radians(c.heading_rate_dps)*radius)
        return low

    def _plan_from(self, e, start_xy, heading_xy=None, *, hard_floor=None):
        """Draw goals and plan from start_xy (a safe point); heading_xy: arrival direction (bearing preference). Returns
        waypoints [K, 2] or None.

        Cheap prefilters run before cached A*: the goal must be route-safe, anchored and in the start's connected free
        component. Continuing searches prefer the forward half-plane, with a bounded fallback outside it that retains
        the backstop and all actual turn/corner checks. Every accepted leg avoids reversals (>150deg) and ends at a goal
        passing the necessary continuation prefilter. Among those, the first leg whose corners all allow
        at least corner_speed_floor_mps (and whose last edge is >= min_final_seg_m) is returned; if the bounded search
        finds none, the leg with the highest corner speed is returned and self._last_relaxed is set (it is slower in a
        corner, never stopped)."""
        import time
        bars, half, infl, adm_lo, adm_hi, lo, hi, sup = self._geo[e]
        c = self.cfg
        t0 = time.perf_counter()
        try:
            start = np.asarray(start_xy, dtype=np.float64)
            hn = None if heading_xy is None else np.asarray(heading_xy, dtype=np.float64)
            if hn is not None and (c.max_turn_deg is None or np.linalg.norm(hn) < 1e-9):
                hn = None
            self._last_relaxed = False
            best, best_key = None, None
            if c.goal_tries <= 0:
                return None
            ax, _, labels = self._grid(e)
            region, box, extra, free = None, None, None, None
            unrestricted = False
            def goal_region(forward):
                reg = self._forward_region(e, start, hn / np.linalg.norm(hn),
                                           float(self.speed[e]) * c.straight_s_range[1] + 1.0, forward=forward)
                if reg is None:
                    return None
                ri, rj, reach, distance, stop, rf = reg
                room = self._goal_cells(rf)[ri:ri+reach.shape[0], rj:rj+reach.shape[1]]
                usable = reach & room & (distance >= self._min_leg_m(e))
                ij = np.argwhere(usable)
                xy = np.stack([ax[0][ij[:, 0] + ri], ax[1][ij[:, 1] + rj]], -1)
                return reg, usable, ij, xy
            if hn is None:
                a0 = self._anchor(e, start)
                if a0 is None:
                    self.plan_fail[e] += 1
                    return None
                comp = labels[a0]
            else:
                data = goal_region(True)
                if data is None:
                    self._rej("start_unanchored")
                    self.plan_fail[e] += 1
                    return None
                if not len(data[2]):
                    data = goal_region(False)
                    unrestricted = True
                    self._rej("forward_region_fallback")
                region, far, far_ij, far_xy = data
                i0, j0, mask, _, box, free = region
                extra = (box[0][None], box[1][None])
                if len(far_ij) == 0:
                    self._rej("region_small")
                    self.plan_fail[e] += 1
                    return None
                tried = set()
            calls = 0
            for k in range(c.goal_tries):
                # Keep the forward preference for the first three quarters of the bounded search. The final
                # quarter may route around behind the start, still outside the backstop, with every actual turn
                # and segment checked below. A valid turn-around is different from reversing the incoming edge.
                if region is not None and not unrestricted and (k >= 3*c.goal_tries//4 or
                                                                  calls >= max(1, 3*c.plan_calls_per_draw//4)):
                    region, far, far_ij, far_xy = goal_region(False)
                    i0, j0, mask, _, box, free = region
                    extra = (box[0][None], box[1][None])
                    unrestricted = True
                    tried = set()
                    self._rej("forward_region_fallback")
                    if not len(far_ij):
                        break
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
                g = start + length * np.array([math.cos(angle), math.sin(angle)])
                if region is not None:
                    # Continuing: a draw that misses the forward region is moved to the nearest region cell centre at
                    # least the shortest leg away (near walls/corners most raw draws fall outside the arena).
                    li, lj = int(np.argmin(np.abs(ax[0] - g[0]))) - i0, int(np.argmin(np.abs(ax[1] - g[1]))) - j0
                    if not (0 <= li < mask.shape[0] and 0 <= lj < mask.shape[1] and far[li, lj]) \
                            or not ((g > adm_lo).all() and (g < adm_hi).all()):
                        q = int(np.argmin(((far_xy - g) ** 2).sum(-1)))
                        g = far_xy[q].copy()
                        li, lj = int(far_ij[q, 0]), int(far_ij[q, 1])
                    if (li, lj) in tried:
                        self._rej("goal_repeat"); continue
                    tried.add((li, lj))
                if not ((g > adm_lo).all() and (g < adm_hi).all()):
                    self._rej("goal_outside"); continue
                if not self._seg_ok(e, g, g, extra)[0]:
                    self._rej("goal_unsafe"); continue
                if region is not None:
                    # Continuing: the goal must be anchored in the forward region (reachable without reversing).
                    gi, gj = int(np.argmin(np.abs(ax[0] - g[0]))) - i0, int(np.argmin(np.abs(ax[1] - g[1]))) - j0
                    if not (-3 <= gi < mask.shape[0] + 3 and -3 <= gj < mask.shape[1] + 3):
                        self._rej("goal_not_forward"); continue
                    ag = self._anchor(e, g, box, free)
                    li, lj = (-1, -1) if ag is None else (ag[0] - i0, ag[1] - j0)
                    if not (0 <= li < mask.shape[0] and 0 <= lj < mask.shape[1] and mask[li, lj]):
                        self._rej("goal_not_forward"); continue
                else:
                    ag = self._anchor(e, g)
                    if ag is None or labels[ag] != comp:
                        self._rej("goal_unreachable"); continue   # A* would only exhaust the start component
                # Goals sit on the planner raster (a free cell centre is route-safe) with a free 3x3 neighbourhood,
                # so the next leg never starts wedged against an inflated corner (tiny first edge, tiny fillet).
                fr = self._grid(e)[1] if free is None else free
                ai, aj = ag
                if not (1 <= ai < fr.shape[0] - 1 and 1 <= aj < fr.shape[1] - 1 and fr[ai-1:ai+2, aj-1:aj+2].all()):
                    self._rej("goal_tight"); continue
                g = np.array([ax[0][ai], ax[1][aj]])
                if calls >= c.plan_calls_per_draw or (best is not None and calls >= c.floor_search_calls):
                    self._rej("call_cap"); break
                calls += 1
                self.plan_calls += 1
                status, wps = self._astar(e, start, g, box, free)
                if status == "ok" and wps.shape[0] >= 2:
                    # Greedy line-of-sight simplification retains the same
                    # inflated certificate while removing grid-scale zigzags.
                    raw = wps
                    simple, j = [raw[0]], 0
                    while j < len(raw)-1:
                        q = np.arange(j+1, len(raw))
                        ok = self._seg_ok(e, np.repeat(raw[j][None], len(q), 0), raw[q], extra)
                        nxt = int(q[ok].max()) if ok.any() else j+1
                        simple.append(raw[nxt]); j = nxt
                    pts = self._merge_short_edges(e, np.asarray(simple), extra)
                    directions = np.diff(pts,axis=0)
                    directions /= np.linalg.norm(directions,axis=1)[:,None]
                    turns = (directions[:-1]*directions[1:]).sum(-1)
                    if hn is not None:
                        turns = np.r_[np.dot(hn,directions[0])/np.linalg.norm(hn),turns]
                    # Corner feasibility at walking pace or better: the fillets of this leg, including the junction
                    # with the incoming edge (heading_xy is that edge), must not force a crawl; the last edge must
                    # leave room for the next junction's fillet. A dense corridor with no such leg is replanned.
                    if (turns < math.cos(math.radians(150))).any():
                        self._rej("reversal_first" if (turns[:1] < math.cos(math.radians(150))).all() and hn is not None
                                  else "reversal_inner")
                        self.plan_fail[e] += 1
                        continue
                    if not self._exit_ok(e, pts[-1], directions[-1]):
                        self._rej("goal_pocket")
                        self.plan_fail[e] += 1
                        continue
                    poly = pts if hn is None else np.concatenate([(start - hn)[None], pts])
                    cap = min(self._corner_cap_min(poly), float(self.speed[e]))
                    if cap < (c.min_corner_speed_mps if hard_floor is None else hard_floor):
                        self._rej("corner_hard")
                        self.plan_fail[e] += 1
                        continue
                    final_ok = float(np.linalg.norm(pts[-1] - pts[-2])) >= c.min_final_seg_m
                    if final_ok and cap >= min(c.corner_speed_floor_mps, float(self.speed[e])):
                        return pts
                    key = (final_ok, cap)
                    if best_key is None or key > best_key:
                        best, best_key = pts, key
                    continue
                self._rej("astar_" + status)
                self.plan_fail[e] += 1
            if best is not None:
                self._last_relaxed = True
            return best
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
            # A completed leg is physical progress. Rebase cycle history with
            # the executed prefix, so later legitimate laps remain available.
            self._tail_seen[e] = [self._route_key(combined)]

    def _reserve_m(self, e):
        """Route that must remain ahead: braking distance at a_max/2 from cruise (v^2/a), 3 m and two control steps."""
        v = float(self.speed[e])
        return v*v/self.cfg.a_max_mps2+3.+2.*v*0.1

    def _remaining_m(self, e):
        return float(self.cum[e,int(self.npts[e])-1])-float(self.s[e])

    def _lookahead_ok(self, e):
        legs = self._legs[e]
        tail = sum(float(np.linalg.norm(np.diff(leg,axis=0),axis=1).sum()) for leg in legs[-3:])
        return self._remaining_m(e) > tail+float(self.speed[e])**2/self.cfg.a_max_mps2+3.

    @staticmethod
    def _route_key(points):
        """Bounded fingerprint of the complete candidate, at the existing 1e-4 tolerance.

        Last-three-leg keys alias genuine appended laps. Full paths distinguish
        those from a shorter replacement returning to an earlier longer path.
        """
        rounded = np.round(np.asarray(points, dtype=np.float64), 4).astype("<f8")
        # Numerically identical signed zeros must not evade cycle rejection.
        rounded[rounded == 0.] = 0.
        return hashlib.sha256(rounded.tobytes()).digest()

    def _extend_once(self, e):
        """Grow the future horizon, backtracking only inside a bounded candidate search.

        A replacement of the last1..3 legs is committed only after enough
        continuation restores and extends the old fillet length. Intermediate
        short paths never become the executed route. Returns 'growth' or False.
        """
        legs = self._legs[e]
        raw = self._raw[e]
        old_length = float(self.cum[e, int(self.npts[e])-1])
        minimum_gain = min(1.0, .25*self._min_leg_m(e))
        _, old_idx, _, _ = self._path_at(self.s)
        prefix = int(old_idx[e])+1
        locked = {name: getattr(self, name)[e, :prefix].clone()
                  for name in ("route", "cum", "curvature", "tangent")}
        initial_rest = (float(self.s[e]) == 0. and float(self.path_speed[e]) == 0. and
                        bool((self.v[e] == 0.).all()))
        def prefix_preserved():
            # A coincident point at a crossing is not preservation of the
            # executed path. Keep completed primitives plus the current origin,
            # curvature and tangent; its endpoint may still change ahead of s.
            if initial_rest:
                # Reset has executed no primitive or heading yet. Its point is
                # still fixed by the separate same-point check below.
                return True
            angle = torch.remainder(self.tangent[e, :prefix]-locked["tangent"]+math.pi, 2*math.pi)-math.pi
            return (int(self.npts[e]) > prefix and
                    float(self.cum[e, prefix]) >= float(self.s[e])-1e-5 and
                    bool((angle.abs() <= 1e-5).all()) and
                    all(torch.allclose(getattr(self, name)[e, :prefix], value, rtol=0., atol=1e-5)
                        for name, value in locked.items() if name != "tangent"))
        compile_rejections = {"target route primitive buffer exhausted or degenerate",
                              "moving target route reversal has no feasible continuing fillet"}
        def complete_replacement(base, back):
            # Search transactionally: shortening an unexecuted suffix is a
            # search operation, not a committed route update. Build enough
            # continuation to restore and extend the old physical horizon.
            budget = [12]
            def visit(candidate, relaxed, depth):
                if depth >= back+2 or budget[0] <= 0:
                    return
                start = candidate[-1][-1] if candidate else legs[-back][0]
                heading = candidate[-1][-1]-candidate[-1][-2] if candidate else None
                for _ in range(2):
                    if budget[0] <= 0:
                        break
                    budget[0] -= 1
                    pts = self._plan_from(e, start, heading_xy=heading)
                    if pts is None:
                        continue
                    chosen = candidate+[pts]
                    chosen_relaxed = relaxed or self._last_relaxed
                    combined = np.concatenate([chosen[0]]+[leg[1:] for leg in chosen[1:]],axis=0)
                    try:
                        self._load_route(e, combined, preserve_s=True)
                        length = float(self.cum[e, int(self.npts[e])-1])
                    except RuntimeError as exc:
                        if str(exc) not in compile_rejections:
                            raise
                        self._rej("candidate_compile")
                        continue
                    finally:
                        self._load_route(e, raw, preserve_s=True)
                        self.routes[e] = count
                    # Require at least two searched legs, as before, plus real
                    # horizon growth. Never expose an intermediate short tail.
                    if depth >= 1 and length >= old_length+minimum_gain:
                        yield chosen, chosen_relaxed, True
                    # Resuming means this complete candidate was rejected.
                    # A longer suffix can change a future junction/speed cap.
                    yield from visit(chosen, chosen_relaxed, depth+1)
            yield from visit(base, False, 0)
        def candidates():
            pts = self._plan_from(e,raw[-1],heading_xy=raw[-1]-raw[-2])
            if pts is not None:
                yield legs+[pts], self._last_relaxed, False
            # The tail is a dead end: replace its last 1..3 legs. A replacement is offered only together with a
            # verified continuation from its own end, so the same dead end cannot be re-selected over and over
            # (the 2026-12-02 failure: one replaced leg kept ending where nothing could follow).
            for back in range(1,min(3,len(legs))+1):
                base = legs[:-back]
                yield from complete_replacement(base, back)
        old_point = self.carrot()[e].clone()
        old_cap = float(self._speed_at(self.s)[e])
        count = int(self.routes[e])
        for candidate, relaxed, continuation_checked in candidates():
            combined = np.concatenate([candidate[0]]+[leg[1:] for leg in candidate[1:]],axis=0)
            if combined.shape == raw.shape and np.allclose(combined, raw, rtol=0.0, atol=1e-5):
                self._rej("tail_repeat")
                continue
            try:
                self._load_route(e,combined,preserve_s=True)
            except BaseException as exc:
                self._load_route(e,raw,preserve_s=True)
                self.routes[e] = count
                if isinstance(exc, RuntimeError) and str(exc) in compile_rejections:
                    self._rej("candidate_compile")
                    continue
                raise
            # A replaced tail must preserve the executed path prefix
            # and leave enough braking envelope for the current speed.
            same = (float((self.carrot()[e]-old_point).norm()) <= 1e-4 and prefix_preserved())
            cap = float(self._speed_at(self.s)[e])
            need = min(float(self.speed[e]),float(self.path_speed[e])+.1)
            gain = float(self.cum[e, int(self.npts[e])-1]) - old_length
            growth = gain >= min(1.0, .25*self._min_leg_m(e))
            key = self._route_key(combined)
            seen = key in self._tail_seen[e]
            if same and cap >= min(old_cap,need)-1e-4 and not seen and growth:
                self._legs[e] = candidate
                self.routes[e] = count+1
                self.floor_relaxed[e] += int(relaxed)
                self._tail_seen[e] = (self._tail_seen[e] + [key])[-128:]
                self.lookahead_growths[e] += 1
                self.tail_backtracks[e] += int(continuation_checked)
                return "growth"
            if seen:
                self._rej("tail_cycle")
            self._load_route(e,raw,preserve_s=True)
            self.routes[e] = count
        return False

    def _extend_routes(self, mov):
        # Aim for three complete GOAL legs ahead (an A* leg may itself contain
        # many vertices). If a sampled goal is a dead end, replace its whole
        # unexecuted leg, rather than trying to turn around at its last corner.
        # The three-leg buffer is a target: while more than the braking reserve
        # remains, a short buffer is refilled over later steps (relaxed_attempts
        # per step). Only when the remaining route falls to the reserve does a
        # failed refill abort the episode (never a stop, hover or fallback).
        for e in mov.nonzero().flatten().tolist():
            self._trim_route(e)
            for attempt in range(self.cfg.lookahead_attempts+1):
                if self._lookahead_ok(e):
                    break
                urgent = self._remaining_m(e) <= self._reserve_m(e)
                if not urgent and attempt >= self.cfg.relaxed_attempts:
                    break
                if attempt == self.cfg.lookahead_attempts:
                    self.active[e] = False
                    self._route_failures[e] = ("route-end replan exhausted goal draws without a valid route "
                                               "(lookahead_attempts=%d)" % self.cfg.lookahead_attempts)
                    break
                if not self._extend_once(e):
                    if not urgent:
                        break
                    # A failed stochastic draw is not exhaustion of the configured lookahead attempt budget.
                    # Retry while urgent; the bounded loop records an explicit failure if no candidate grows it.
                    continue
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
            self.floor_relaxed[e] = 0
            self.lookahead_growths[e] = 0
            self.tail_backtracks[e] = 0
            self._tail_seen[e] = []
            self._set_geo(e, bxy[j], bh[j], alo[j], ahi[j], float(support))
            start = p0[j, :2].double().cpu().numpy()
            safe = self.point_safe(e, start)
            room = safe and self.start_has_route_room(e, start, speed_mps=float(self.speed[e]))
            pts = self._plan_from(e, start) if room else None
            relaxed = pts is not None and self._last_relaxed
            if pts is None and room:
                # The placed start can be wedged; the target starts from rest, so only this first leg may use a
                # slower first corner. Counted in floor_relaxed; later legs keep the hard corner floor.
                pts = self._plan_from(e, start, hard_floor=0.0)
                relaxed = pts is not None
            self.floor_relaxed[e] += int(relaxed)
            if pts is None:
                self.start_fallback[e] = 1
                self._route_failures[e] = ("reset start is not route-safe" if not safe else
                                          "reset start has no reachable goal room" if not room else
                                          "reset exhausted goal draws without a valid route")
            else:
                self._load_route(e, pts)
                self._tail_seen[e] = [self._route_key(pts)]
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
                "start_fallback": self.start_fallback.cpu(), "floor_relaxed": self.floor_relaxed.cpu(),
                "lookahead_growths": self.lookahead_growths.cpu(), "tail_backtracks": self.tail_backtracks.cpu(),
                "plan_calls": int(self.plan_calls),
                "plan_wall_s": float(self.plan_wall_s), "reject_counts": dict(self.reject_counts)}


def route_start_room_mask(candidates_xy, bars_xy, bars_half, arena_lo, arena_hi, support, cfg=None):
    """Simulation placement predicate for candidate starts [N,K,2], returning bool [N,K] on their input device.

    Uses CPU route geometry and the same start_has_route_room predicate as reset. Preserves every candidate, geometry
    and RNG state; callers filter eligibility before their existing hidden-start preference score. This is a necessary
    topology prefilter, not an infinite-route guarantee and not a replacement-position generator.
    """
    cand = torch.as_tensor(candidates_xy)
    if cand.ndim != 3 or cand.shape[-1] != 2:
        raise ValueError("route placement candidates must have shape [N,K,2]")
    n, k = cand.shape[:2]
    centers = torch.as_tensor(bars_xy).detach().cpu().double().numpy()
    half = torch.as_tensor(bars_half).detach().cpu().double().numpy()
    lo = torch.as_tensor(arena_lo).detach().cpu().double().numpy()
    hi = torch.as_tensor(arena_hi).detach().cpu().double().numpy()
    if centers.ndim != 3 or centers.shape[0] != n or centers.shape[-1] != 2 or half.shape != centers.shape:
        raise ValueError("route placement boxes must have matching shape [N,B,2]")
    if lo.shape != (n, 2) or hi.shape != (n, 2):
        raise ValueError("route placement bounds must have shape [N,2]")
    xy = cand.detach().cpu().double().numpy()
    probe = GTRouteTarget(1, cfg or MovingTargetConfig(), seed=0)
    eligible = np.zeros((n, k), dtype=bool)
    for e in range(n):
        probe._set_geo(0, centers[e], half[e], lo[e], hi[e], float(support))
        for j in range(k):
            eligible[e, j] = probe.start_has_route_room(0, xy[e, j])
    return torch.as_tensor(eligible, dtype=torch.bool, device=cand.device)
