"""Default-OFF opt-in SEARCH / RE_SEARCH belief for the C1' teacher: the WM-0 `opt` chain, GPU-batched (DEV 2026-12-04).

WM-0 `opt` (~/motar_tmp/vnext_20261202_claude/wm0_v4/motar_vnext/wm/beliefs.py, ChainBelief + occupancy_for_arm("opt"))
ported to torch, batched over environments, with the same arithmetic:
- state (cell, heading in 8 bins) on a cell_m grid over the whole arena (default 0.5 m, as WM-0);
- per step: null update b(c) *= (1 - p_d) for every cell seen free this step (seen & not known-occupied & no detection
  this step), renormalise; transport: with probability v_nom dt / step length a cell moves one cell along its heading,
  the move succeeds iff the destination (and, diagonally, both orthogonal neighbours) is not known-occupied, a blocked
  move stays and deflects to h +- 1, h +- 2; heading diffusion dt / turn_tau; arena edges block;
- unknown = free: the only occupancy is the vehicle's OWN measured occluder map (pipe.occl, max-pooled to cell_m), the
  same map the native PresenceBelief uses; no GT, no prediction;
- reachability gating after a loss (RPF-Search eta): mass at cells whose 8-connected geodesic (no corner cutting,
  passable = not known-occupied, the seed cell forced passable) from the last-detection cell exceeds
  v_max (t - t_det) + margin is removed, unless that removes all mass. The geodesic is an exact Bellman-Ford relaxation
  (every edge >= cell_m, so k sweeps are exact for every distance <= (k - 1) cell_m), float64.

Protocol mapping (as the NMF adapter, imitation/nmf_belief.py): M1 = prior at the first active step (uniform over cells
not known-occupied, minus the pipeline's start exclusion, uniform heading). M2 = on RE_SEARCH entry, the belief is
replaced by a track belief seeded at the last detection with an active deployable track (WM-0 set_track: truncated
Gaussian sigma 0.5 m, heading weight exp(kappa cos)) and advanced by every step since that detection (null update,
transport, gating), i.e. WM-0's seed + replay, computed online in a shadow chain. RE_SEARCH -> SEARCH does NOT reseed
(the chain continues, gated). Output: the belief predicted `lookahead_s` ahead without evidence or gating (WM-0's
viewpoint rule uses b_{t+1 s}), heading-marginalised and sum-pooled to the teacher's search_pool_m grid. last_seen is
the native belief's (the teacher's futility memory is unchanged).

Transfer choices (DEV, not calibrated): the bench cadence dt (0.1 s) replaces WM-0's 0.25 s frames (the chain is
parameterised by dt) and p_d is the pipeline's per-step p_detect (0.85, the native belief's value) instead of WM-0's
per-frame 0.85; seen cells use the native seen_cells rule on the cell_m grid with depth reconstructed from out.rng.
Inputs: out (PipelineStep), pipe.occl, pipe.track, pipe.modes, pipe.cam, pipe.belief.last_seen and `active` (the
simulator-alive exception used only to freeze terminated envs). Never the GTView.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import math
import time

import torch
import torch.nn.functional as F

from motar_vnext import belief as B
from motar_vnext import planner_a as PA

DIRS8 = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))   # WM-0 scenes._DIRS8


@dataclass(frozen=True)
class OptBeliefConfig:
    cell_m: float = 0.5                  # WM-0 cell
    p_d: float | None = None             # None = pipe.cfg.belief_cfg.p_detect (per step)
    v_nom: float = 1.25                  # WM-0 ChainBelief defaults
    v_max: float = 1.5
    turn_tau_s: float = 1.5
    track_sigma_m: float = 0.5           # WM-0 seed_track sigma
    track_kappa: float = 4.0
    gate_margin_m: float = 0.75
    lookahead_s: float = 1.0             # WM-0 LOOKAHEAD_FRAMES x dt = 4 x 0.25 s
    start_exclude_r_m: float | None = None   # None = the pipeline's start_exclude_r_m (native prior region)
    sweep_check_every: int = 16          # Bellman-Ford convergence check period (host sync)

    def validate(self):
        for k in ("cell_m", "v_nom", "v_max", "turn_tau_s", "track_sigma_m"):
            v = float(getattr(self, k))
            if not math.isfinite(v) or v <= 0:
                raise ValueError(k + " must be finite and positive")
        for k in ("track_kappa", "gate_margin_m", "lookahead_s"):
            v = float(getattr(self, k))
            if not math.isfinite(v) or v < 0:
                raise ValueError(k + " must be finite and non-negative")
        if self.p_d is not None and not 0.0 < float(self.p_d) < 1.0:
            raise ValueError("p_d must be in (0, 1)")
        if type(self.sweep_check_every) is not int or self.sweep_check_every < 1:
            raise ValueError("sweep_check_every must be a positive integer")


# ---- batched chain primitives (WM-0 ChainBelief arithmetic, leading batch dimension) ------------------------------------
def shift(a: torch.Tensor, di: int, dj: int, fill: float = 0.0) -> torch.Tensor:
    """out[..., i+di, j+dj] = a[..., i, j]; constant fill (WM-0 beliefs._shift / _shift_inf)."""
    out = torch.full_like(a, fill)
    n0, n1 = a.shape[-2:]
    si = slice(max(0, -di), n0 - max(0, di))
    ti = slice(max(0, di), n0 - max(0, -di))
    sj = slice(max(0, -dj), n1 - max(0, dj))
    tj = slice(max(0, dj), n1 - max(0, -dj))
    out[..., ti, tj] = a[..., si, sj]
    return out


def move_probs(v_nom: float, dt: float, cell_m: float) -> list:
    return [min(1.0, v_nom * dt / (cell_m * (math.sqrt(2) if di and dj else 1.0))) for di, dj in DIRS8]


def normalise(b: torch.Tensor, mask: torch.Tensor | None = None) -> torch.Tensor:
    """Per-env b / sum(b) where the sum is > 0 (and mask, if given); other envs unchanged (WM-0 _norm)."""
    s = b.reshape(b.shape[0], -1).sum(-1)
    ok = s > 0
    if mask is not None:
        ok = ok & mask
    div = torch.where(ok, s, torch.ones_like(s))
    return torch.where(ok.view(-1, *([1] * (b.dim() - 1))), b / div.view(-1, *([1] * (b.dim() - 1))), b)


def null_update(b: torch.Tensor, seen_free: torch.Tensor, p_d: float) -> torch.Tensor:
    """b [N, 8, n, n]; seen_free [N, n, n] bool. b *= (1 - p_d) on seen-free cells, renormalise envs with any."""
    upd = b * torch.where(seen_free, torch.full_like(seen_free, 1.0 - p_d, dtype=b.dtype),
                          torch.ones_like(seen_free, dtype=b.dtype))[:, None]
    any_ = seen_free.reshape(seen_free.shape[0], -1).any(-1)
    return normalise(torch.where(any_[:, None, None, None], upd, b), any_)


def pass_masks(free: torch.Tensor) -> torch.Tensor:
    """[N, 8, n, n]: probability that a move along heading h from each cell succeeds (WM-0 ChainBelief.predict `pas`:
    destination free and, diagonally, both orthogonal neighbours free; outside the arena = blocked). free = 1 - p_occ."""
    out = []
    for di, dj in DIRS8:
        pas = shift(free, -di, -dj)                          # pas[i, j] = free[i+di, j+dj]
        if di and dj:
            pas = pas * shift(free, -di, 0) * shift(free, 0, -dj)
        out.append(pas)
    return torch.stack(out, 1)


def predict(b: torch.Tensor, pas: torch.Tensor, move_p: torch.Tensor, q_turn: float, renorm: bool = True) -> torch.Tensor:
    """One step of transport (WM-0 ChainBelief.predict), vectorised over headings: stay (1 - move_p), successful moves
    shifted one cell along their heading, blocked moves deflected 1/4 each to h +- 1, h +- 2, then heading diffusion
    q_turn / 2 to each neighbour bin and renormalisation. Same terms as WM-0; only the summation order differs."""
    mv = b * move_p.view(1, 8, 1, 1)
    go = mv * pas
    blk = mv - go
    moved = torch.zeros_like(b)
    n0, n1 = b.shape[-2:]
    for h, (di, dj) in enumerate(DIRS8):
        moved[:, h, max(0, di):n0 - max(0, -di), max(0, dj):n1 - max(0, -dj)] = \
            go[:, h, max(0, -di):n0 - max(0, di), max(0, -dj):n1 - max(0, dj)]
    defl = 0.25 * (torch.roll(blk, -2, 1) + torch.roll(blk, -1, 1) + torch.roll(blk, 1, 1) + torch.roll(blk, 2, 1))
    new = (b - mv) + moved + defl
    q = q_turn
    new = (1 - q) * new + 0.5 * q * (torch.roll(new, 1, 1) + torch.roll(new, -1, 1))
    return normalise(new) if renorm else new


def track_seed(xy: torch.Tensor, vxy: torch.Tensor, n: int, cell_m: float, half: float, sigma_m: float,
               kappa: float) -> torch.Tensor:
    """WM-0 ChainBelief.set_track for every env: [N, 8, n, n] (normalised)."""
    dt_ = torch.float64
    c = (torch.arange(n, device=xy.device, dtype=dt_) + 0.5) * cell_m - half
    gx, gy = torch.meshgrid(c, c, indexing="ij")
    x = xy.to(dt_)
    d2 = (gx[None] - x[:, 0, None, None]) ** 2 + (gy[None] - x[:, 1, None, None]) ** 2
    pos = torch.where(d2 <= (3 * sigma_m) ** 2, torch.exp(-0.5 * d2 / sigma_m ** 2), torch.zeros_like(d2))
    v = vxy.to(dt_)
    th = torch.atan2(v[:, 1], v[:, 0])
    hb = torch.tensor([math.atan2(dj, di) for di, dj in DIRS8], dtype=dt_, device=xy.device)
    fast = torch.hypot(v[:, 0], v[:, 1]) > 0.2
    hw = torch.where(fast[:, None], torch.exp(kappa * torch.cos(hb[None] - th[:, None])), torch.ones(1, 8, dtype=dt_,
                                                                                                    device=xy.device))
    return normalise(hw[:, :, None, None] * pos[:, None])


def geodesic(passable: torch.Tensor, src_ij: torch.Tensor, cell_m: float, limit: torch.Tensor,
             check_every: int = 16) -> tuple:
    """Exact 8-connected geodesic distance (WM-0 scenes.grid_graph: edge a->b iff both passable and, diagonally, both
    orthogonal neighbours passable; length cell_m or sqrt(2) cell_m) from src_ij [N, 2] (forced passable), float64.
    Jacobi Bellman-Ford: after k sweeps every node whose shortest path has <= k edges is exact; every edge is >= cell_m,
    so k = floor(max(limit) / cell_m) + 1 sweeps make every distance <= limit exact (larger ones are >= the true value,
    hence > limit). Stops early once a sweep changes nothing. Returns (dist [N, n, n], sweeps)."""
    N, n0, n1 = passable.shape
    dev = passable.device
    pas = passable.clone()
    ar = torch.arange(N, device=dev)
    pas[ar, src_ij[:, 0], src_ij[:, 1]] = True
    inf = float("inf")
    D = torch.full((N, n0, n1), inf, dtype=torch.float64, device=dev)
    D[ar, src_ij[:, 0], src_ij[:, 1]] = 0.0
    valid, length = [], []
    for di, dj in DIRS8:
        ok = shift(pas, di, dj, False) & pas                    # [b] passable and source a = b - dir passable
        if di and dj:
            ok = ok & shift(pas, 0, dj, False) & shift(pas, di, 0, False)
        valid.append(ok)
        length.append(cell_m * (math.sqrt(2.0) if di and dj else 1.0))
    lim = float(limit.max()) if limit.numel() else 0.0
    if not math.isfinite(lim):
        k_max = 4 * n0 * n1
    else:
        k_max = int(math.floor(lim / cell_m + 1e-9)) + 1
    k = 0
    while k < k_max:
        Dn = D
        for (di, dj), ok, L in zip(DIRS8, valid, length):
            cand = shift(D, di, dj, inf) + L
            Dn = torch.minimum(Dn, torch.where(ok, cand, torch.full_like(cand, inf)))
        k += 1
        if k % check_every == 0 and torch.equal(Dn, D):
            D = Dn
            break
        D = Dn
    return D, k


class OptSearchBelief:
    """Teacher SEARCH / RE_SEARCH belief provider (PrivilegedTeacher(belief_provider=...); bench.run_batch
    teacher_belief=lambda N, pipe: OptSearchBelief(N, pipe)). Interface: reset(env_ids), update(out, pipe, active)
    -> self, pooled(pool_m) -> (prob [N, m*m], centres [m*m, 2], last_seen [N, m*m] or None)."""

    def __init__(self, num_envs: int, pipe, cfg: OptBeliefConfig = OptBeliefConfig()):
        cfg.validate()
        self.cfg, self.N = cfg, int(num_envs)
        self.device = pipe.device
        self.dt = float(pipe.cfg.dt)
        if not math.isfinite(self.dt) or self.dt <= 0:
            raise ValueError("positive finite dt required")
        self.half = float(pipe.cfg.arena_half_m)
        self.c = float(cfg.cell_m)
        self.n = int(round(2 * self.half / self.c))
        if not math.isclose(self.n * self.c, 2 * self.half, abs_tol=1e-9):
            raise ValueError("arena must contain whole belief cells")
        occl = pipe.occl
        self.k_occ = int(round(self.c / occl.c))
        if (not math.isclose(occl.h, self.half, abs_tol=1e-9) or not math.isclose(self.k_occ * occl.c, self.c,
                                                                                    abs_tol=1e-9)
                or occl.n != self.n * self.k_occ):
            raise ValueError("occluder map must tile the arena in whole sub-cells of the belief cell")
        bc = pipe.cfg.belief_cfg
        self.bc = bc
        self.p_d = float(bc.p_detect if cfg.p_d is None else cfg.p_d)
        if not 0.0 < self.p_d < 1.0:
            raise ValueError("p_d must be in (0, 1)")
        self.excl_r = float(pipe.cfg.start_exclude_r_m if cfg.start_exclude_r_m is None else cfg.start_exclude_r_m)
        self.seen_grid = B.PresenceBelief(self.N, replace(bc, half_extent_m=self.half, cell_m=self.c),
                                          device=self.device)
        if self.seen_grid.n != self.n:
            raise ValueError("seen grid mismatch")
        self.move_p = torch.tensor(move_probs(cfg.v_nom, self.dt, self.c), dtype=torch.float64, device=self.device)
        self.q_turn = min(0.5, self.dt / cfg.turn_tau_s)
        self.look_steps = int(round(cfg.lookahead_s / self.dt))
        c = (torch.arange(self.n, device=self.device, dtype=torch.float64) + 0.5) * self.c - self.half
        gx, gy = torch.meshgrid(c, c, indexing="ij")
        self.cell_xy = torch.stack([gx, gy], -1)                                    # [n, n, 2] float64
        N, n, dev, f64 = self.N, self.n, self.device, torch.float64
        self.b = torch.zeros(N, 8, n, n, dtype=f64, device=dev)
        self.b_trk = torch.zeros(N, 8, n, n, dtype=f64, device=dev)
        self.lost_ij = torch.zeros(N, 2, dtype=torch.long, device=dev)
        self.lost_t = torch.zeros(N, dtype=f64, device=dev)
        self.lost_set = torch.zeros(N, dtype=torch.bool, device=dev)
        self.trk_ij = torch.zeros(N, 2, dtype=torch.long, device=dev)
        self.trk_t = torch.zeros(N, dtype=f64, device=dev)
        self.trk_valid = torch.zeros(N, dtype=torch.bool, device=dev)
        self.need_init = torch.ones(N, dtype=torch.bool, device=dev)
        self.valid_output = torch.zeros(N, dtype=torch.bool, device=dev)
        self.marg = torch.zeros(N, n, n, dtype=f64, device=dev)
        self.last_seen = None
        self.stats = dict(calls=0, m1_inits=0, m2_inits=0, track_seeds=0, gate_calls=0, gate_sweeps=0,
                          gate_noop_all_removed=0)
        self.wall_s = 0.0

    # ---- state -------------------------------------------------------------------------------------------------------
    def reset(self, env_ids):
        ids = torch.as_tensor(env_ids, device=self.device).reshape(-1)
        for x in (self.b, self.b_trk, self.marg, self.lost_t, self.trk_t):
            x[ids] = 0
        for x in (self.lost_ij, self.trk_ij):
            x[ids] = 0
        self.lost_set[ids] = False
        self.trk_valid[ids] = False
        self.need_init[ids] = True
        self.valid_output[ids] = False

    def _cell_of(self, xy: torch.Tensor) -> torch.Tensor:
        return torch.floor((xy.to(torch.float64) + self.half) / self.c).long().clamp(0, self.n - 1)

    # ---- own map ------------------------------------------------------------------------------------------------------
    def own_occupied(self, pipe) -> torch.Tensor:
        """[N, n, n] bool: a belief cell holds a measured occluder hit (pipe.occl, the native belief's occluder map)."""
        k, n = self.k_occ, self.n
        o = pipe.occl.occ.reshape(self.N, 1, n * k, n * k).float()
        return (F.max_pool2d(o, k, stride=k) > 0.5).reshape(self.N, n, n)

    def seen(self, out, pipe) -> torch.Tensor:
        H, W = out.extras["depth_hw"]
        depth_z = (out.rng * pipe.dirs_C[None, :, 2]).reshape(self.N, H, W)
        depth_valid = out.valid.reshape(self.N, H, W)
        s = self.seen_grid.seen_cells(pipe.cam, out.origin_est, out.R_est, depth_z, depth_valid, occluder=pipe.occl)
        return s.reshape(self.N, self.n, self.n)

    # ---- one chain step ------------------------------------------------------------------------------------------------
    def _gate(self, b, passable, src_ij, t_src, set_mask, t_now):
        """WM-0 ChainBelief.gate for envs in set_mask (time t_now): keep geodesic <= v_max (t_now - t_src) + margin."""
        if not bool(set_mask.any()):
            return b
        lim = self.cfg.v_max * torch.clamp(t_now - t_src, min=0.0) + self.cfg.gate_margin_m
        D, k = geodesic(passable, src_ij, self.c, lim[set_mask], self.cfg.sweep_check_every)
        self.stats["gate_calls"] += 1
        self.stats["gate_sweeps"] += k
        keep = D <= lim[:, None, None]
        kept = b * keep[:, None]
        has = kept.reshape(self.N, -1).sum(-1) > 0
        self.stats["gate_noop_all_removed"] += int((set_mask & ~has).sum())
        do = set_mask & has
        return torch.where(do[:, None, None, None], normalise(kept, do), b)

    def _advance(self, b, sf, pas, passable, src_ij, t_src, set_mask, t_now):
        b = null_update(b, sf, self.p_d)
        b = predict(b, pas, self.move_p, self.q_turn)
        return self._gate(b, passable, src_ij, t_src, set_mask, t_now)

    # ---- per step ----------------------------------------------------------------------------------------------------
    @torch.no_grad()
    def update(self, out, pipe, active=None):
        """Call once per pipeline step, after pipe.step() (the teacher calls it). Returns self."""
        t0 = time.perf_counter()
        N, dev = self.N, self.device
        if float(pipe.cfg.dt) != self.dt:
            raise ValueError("changing dt after initialization is unsupported")
        act = torch.ones(N, dtype=torch.bool, device=dev) if active is None else active.to(device=dev,
                                                                                            dtype=torch.bool)
        if act.shape != (N,):
            raise ValueError("active must have one value per environment")
        t = float(out.t)
        t_next = torch.full((N,), t + self.dt, dtype=torch.float64, device=dev)      # WM-0: gate(p, t + dt)
        occ = self.own_occupied(pipe)
        passable = ~occ
        pas = pass_masks(passable.to(torch.float64))                                   # p_occ = known occupied (opt)
        det = out.det_valid.to(dev)
        seen = self.seen(out, pipe)
        sf = seen & ~occ & ~det[:, None, None]
        # M1 prior at the first active step (uniform over non-occupied cells, native start exclusion)
        ini = self.need_init & act
        if bool(ini.any()):
            d2 = ((self.cell_xy[None] - out.p_est[:, None, None, :2].to(torch.float64)) ** 2).sum(-1)
            w = passable.to(torch.float64) * (d2 > self.excl_r ** 2).to(torch.float64)
            prior = normalise(w[:, None].expand(N, 8, self.n, self.n) / 8.0)
            self.b = torch.where(ini[:, None, None, None], prior, self.b)
            self.lost_set = self.lost_set & ~ini
            self.need_init = self.need_init & ~ini
            self.stats["m1_inits"] += int(ini.sum())
        # main chain
        b_main = self._advance(self.b, sf, pas, passable, self.lost_ij, self.lost_t, self.lost_set & act, t_next)
        # shadow track chain: seeded at every detection with an active deployable track, advanced otherwise
        hit = det & pipe.track.active.to(dev) & act
        adv = act & ~hit & self.trk_valid
        b_trk = self._advance(self.b_trk, sf, pas, passable, self.trk_ij, self.trk_t, adv, t_next) \
            if bool(adv.any()) else self.b_trk
        if bool(hit.any()):
            txy = pipe.track.x[:, :2].to(dev, torch.float64)
            txy = txy.clamp(-self.half + 0.5 * self.c, self.half - 0.5 * self.c)        # seed inside the grid
            seed = track_seed(txy, pipe.track.x[:, 3:5].to(dev), self.n, self.c, self.half, self.cfg.track_sigma_m,
                              self.cfg.track_kappa)
            b_trk = torch.where(hit[:, None, None, None], seed, b_trk)
            self.trk_ij = torch.where(hit[:, None], self._cell_of(txy), self.trk_ij)
            self.trk_t = torch.where(hit, torch.full_like(self.trk_t, t), self.trk_t)
            self.trk_valid = self.trk_valid | hit
            self.stats["track_seeds"] += int(hit.sum())
        self.b_trk = torch.where((act & (adv | hit))[:, None, None, None], b_trk, self.b_trk)
        # M2 on RE_SEARCH entry: the shadow (seed at the last detection + every step since) becomes the belief
        m2 = act & pipe.modes.entered.to(dev) & (pipe.modes.mode.to(dev) == PA.RE_SEARCH) & self.trk_valid
        b_main = torch.where(m2[:, None, None, None], self.b_trk, b_main)
        self.lost_ij = torch.where(m2[:, None], self.trk_ij, self.lost_ij)
        self.lost_t = torch.where(m2, self.trk_t, self.lost_t)
        self.lost_set = self.lost_set | m2
        self.trk_valid = self.trk_valid & ~m2
        self.stats["m2_inits"] += int(m2.sum())
        self.b = torch.where(act[:, None, None, None], b_main, self.b)
        # output: look-ahead (transport only, WM-0 ArmState.lookahead), heading marginal
        la = self.b
        for _ in range(self.look_steps):
            la = predict(la, pas, self.move_p, self.q_turn)
        self.marg = torch.where(act[:, None, None], la.sum(1), self.marg)
        self.last_seen = pipe.belief.last_seen
        self.valid_output = self.valid_output | act
        self.stats["calls"] += 1
        self.wall_s += time.perf_counter() - t0
        return self

    def marginal(self) -> torch.Tensor:
        """[N, n, n] float64 heading marginal of the current (not look-ahead) belief."""
        return self.b.sum(1)

    def pooled(self, pool_m: float = 1.0):
        """Same contract as PresenceBelief.pooled: (prob [N, m*m] float32, centres [m*m, 2], last_seen or None). The
        look-ahead marginal is sum-pooled exactly (float64) from the cell_m grid. last_seen is the native belief's and
        must be on the same pooled grid."""
        if not bool(self.valid_output.all()):
            raise RuntimeError("environments without an active update have no output")
        k = int(round(pool_m / self.c))
        if k < 1 or not math.isclose(k * self.c, pool_m, abs_tol=1e-9) or self.n % k:
            raise ValueError("pool_m must be a whole multiple of the belief cell that divides the grid")
        m = self.n // k
        p = self.marg
        if k > 1:
            p = F.avg_pool2d(p[:, None], k, stride=k)[:, 0] * (k * k)
        c = (torch.arange(m, device=self.device).float() + 0.5) * (k * self.c) - self.half
        gx, gy = torch.meshgrid(c, c, indexing="ij")
        cxy = torch.stack([gx, gy], -1).reshape(-1, 2)
        seen = self.last_seen
        if seen is not None and seen.shape[-1] != m * m:
            raise ValueError("native last_seen grid differs from the pooled grid")
        return p.reshape(self.N, -1).to(torch.float32), cxy, seen
