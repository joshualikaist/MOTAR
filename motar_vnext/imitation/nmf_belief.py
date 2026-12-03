"""Default-OFF experimental NMF teacher belief adapter.

ON requires a digest-bound validated checkpoint receipt and compatible input contract.
Current bench RGB-D/depth, scaled arena and fixed-window transfers are unvalidated:
use requires an explicit DEV override receipt and cannot qualify learned performance.
Synthetic stand-ins require a separate explicit fixture opt-in. Neither is evidence
of an accepted generator or checkpoint. Inputs are estimated pose, measured depth,
detector/track, own map, modes and native belief; active is the simulator-alive
exception used only to freeze terminated environments. The teacher itself remains
privileged. No target GT enters this provider.

Frame unions approximate null evidence at fractional bench cadence; scaled geometry
also changes physical sensing/turn/goal cadence. Window support is fixed at M1/M2
and drops arena support. M2 replays historical misses on the current own map and
restarts a partial frame at detection. These transfers remain DEV, not calibrated.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import hashlib
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

from motar_vnext import belief as B
from motar_vnext import planner_a as PA

UNK, FREE, OCC = 0, 1, 2                 # WM-0 own-map codes (motar_vnext.wm.sensing); checked by load_nmf
NMF_N, NMF_CELL, NMF_DT, NMF_HALF = 60, 0.5, 0.25, 15.0
GEOMETRIES = ("scaled_arena", "window")
OBS_MODES = ("frame_union", "per_step")
OCC_RULES = ("persistent", "any")
_LOADED_MODEL_TOKEN = object()


@dataclass(frozen=True)
class NMFBeliefConfig:
    geometry: str = "scaled_arena"
    obs_mode: str = "frame_union"
    native_mix: float = 0.0              # prob = (1 - mix) NMF + mix native (0 = NMF only)
    m2_init: bool = True                 # re-initialise from the track on RE_SEARCH entry (WM-0 M2 protocol)
    track_sigma_nmf: float = 0.5         # M2 seed sigma in NMF metres (the trained init_track value, both geometries)
    occ_rule: str = "persistent"         # "persistent" (review r1 P1-1) | "any" (every occluder hit, control only)
    occ_persist_s: float = 1.0           # continuous sampled hits must span this long; any no-hit expires evidence
    occ_track_excl_m: float = 1.0        # depth returns this close to an active KF track never count as occupancy
    occ_max_elev_sin: float = 0.17       # only near-horizontal rays (|elevation| <= ~10 deg) count: upward rays carry
                                         # stereo false near depth in the sky (bench realism prior, 0.5-5 m)
    allow_synthetic_fixture: bool = False  # explicit test-only bypass of learned-checkpoint readiness
    dev_compatibility_override: str | None = None  # nonempty receipt/reason; never learned qualification
    replay_max_steps: int = 40           # misses kept since the last detection for the M2 replay (4 s at 10 Hz)

    def validate(self):
        if type(self.allow_synthetic_fixture) is not bool:
            raise ValueError("allow_synthetic_fixture must be boolean")
        if self.dev_compatibility_override is not None and not self.dev_compatibility_override.strip():
            raise ValueError("DEV override needs a nonempty receipt/reason")
        for key in ("track_sigma_nmf", "occ_persist_s", "occ_track_excl_m"):
            if not math.isfinite(float(getattr(self, key))) or getattr(self, key) <= 0:
                raise ValueError(key + " must be finite and positive")
        if not math.isfinite(self.occ_max_elev_sin) or not 0 <= self.occ_max_elev_sin <= 1:
            raise ValueError("occ_max_elev_sin must be in [0, 1]")
        if type(self.replay_max_steps) is not int or self.replay_max_steps < 1:
            raise ValueError("replay_max_steps must be a positive integer")
        if self.geometry not in GEOMETRIES:
            raise ValueError("geometry must be one of %s" % (GEOMETRIES,))
        if self.obs_mode not in OBS_MODES:
            raise ValueError("obs_mode must be one of %s" % (OBS_MODES,))
        if self.occ_rule not in OCC_RULES:
            raise ValueError("occ_rule must be one of %s" % (OCC_RULES,))
        if not 0.0 <= float(self.native_mix) <= 1.0:
            raise ValueError("native_mix must be in [0, 1]")


def overlap_matrix(lo_t: float, cell_t: float, n_t: int, lo_s: float, cell_s: float, n_s: int) -> np.ndarray:
    """[n_t, n_s] fraction of source cell s (edges lo_s + s cell_s) inside target cell t (float64, exact area share)."""
    et = lo_t + cell_t * np.arange(n_t + 1)
    es = lo_s + cell_s * np.arange(n_s + 1)
    ov = np.minimum(et[1:, None], es[None, 1:]) - np.maximum(et[:-1, None], es[None, :-1])
    return np.clip(ov, 0.0, None) / cell_s


class NMFSearchBelief:
    """Belief provider with PresenceBelief.pooled()'s interface, driven by an NMF model (one per-episode state per env)."""

    def __init__(self, num_envs: int, pipe, model, cfg: NMFBeliefConfig = NMFBeliefConfig()):
        cfg.validate()
        self.cfg, self.N, self.model = cfg, int(num_envs), model
        receipt = getattr(model, "nmf_receipt", None)
        if not cfg.allow_synthetic_fixture and (not receipt or receipt.get("status") != "VALIDATED"
                or getattr(model, "_nmf_loader_token", None) is not _LOADED_MODEL_TOKEN):
            raise ValueError("ON requires a validated checkpoint; synthetic tests must explicitly opt in")
        if not cfg.allow_synthetic_fixture:
            _finite_state(model.state_dict())
            if _state_sha(model.state_dict()) != receipt.get("loaded_state_sha256"):
                raise ValueError("model weights changed after validated checkpoint loading")
        self.device = pipe.device
        if self.device.type != "cpu":
            raise ValueError("NMFSearchBelief is a CPU DEV adapter")
        bc = pipe.cfg.belief_cfg
        self.bc = bc
        self.arena_half = float(pipe.cfg.arena_half_m)
        self.dt = float(pipe.cfg.dt)
        if self.N <= 0 or not all(math.isfinite(x) and x > 0 for x in
                                  (self.arena_half, self.dt, bc.half_extent_m, bc.cell_m)):
            raise ValueError("positive finite environment, dt and grid dimensions required")
        self.n_t = int(round(2 * bc.half_extent_m / bc.cell_m))
        if not math.isclose(2 * bc.half_extent_m / bc.cell_m, self.n_t, abs_tol=1e-8):
            raise ValueError("belief grid must contain whole cells")
        self.occl_half, self.occl_cell, self.occl_n = pipe.occl.h, pipe.occl.c, pipe.occl.n
        if (not all(math.isfinite(x) and x > 0 for x in (self.occl_half, self.occl_cell, pipe.occl.rmax))
                or self.occl_n <= 0):
            raise ValueError("invalid occluder dimensions/range")
        if cfg.geometry == "scaled_arena":
            self.cell = 2.0 * self.arena_half / NMF_N
            self.scale = NMF_HALF / self.arena_half              # world metres -> NMF metres
        else:
            self.cell, self.scale = NMF_CELL, 1.0
            if self.arena_half < NMF_HALF:
                raise ValueError("window geometry needs an arena at least as large as the NMF grid")
        self.frame_s = NMF_DT * self.cell / NMF_CELL             # time scales with space: cells per frame preserved
        if self.dt > self.frame_s + 1e-9:
            raise ValueError("dt larger than one NMF frame is unsupported")
        self.compatibility = compatibility_report(pipe, cfg, receipt)
        if self.compatibility["mismatches"] and cfg.dev_compatibility_override is None:
            raise ValueError("unvalidated NMF transfer: " + "; ".join(self.compatibility["mismatches"]))
        self.learned_qualified = bool(receipt and receipt.get("status") == "VALIDATED"
                                      and not cfg.allow_synthetic_fixture
                                      and not self.compatibility["mismatches"]
                                      and cfg.dev_compatibility_override is None)
        # helper grid: the NMF cell size over the whole arena (60 x 60 scaled, 80 x 80 window for a 40 m arena)
        self.seen_grid = B.PresenceBelief(self.N, replace(bc, half_extent_m=self.arena_half, cell_m=self.cell),
                                          device=self.device)
        self.nh = self.seen_grid.n
        if cfg.geometry == "scaled_arena" and self.nh != NMF_N:
            raise ValueError("scaled grid must have %d cells per side" % NMF_N)
        # occluder fine cell -> helper cell (by the fine cell's centre)
        fc = (torch.arange(self.occl_n, dtype=torch.float64) + 0.5) * self.occl_cell - self.occl_half
        hi = torch.floor((fc + self.arena_half) / self.cell).long()
        ok = (hi >= 0) & (hi < self.nh)
        hi = hi.clamp(0, self.nh - 1)
        self._occ_map = (hi[:, None] * self.nh + hi[None, :]).reshape(-1)
        self._occ_ok = (ok[:, None] & ok[None, :]).reshape(-1)
        c = (torch.arange(self.n_t, dtype=torch.float32) + 0.5) * bc.cell_m - bc.half_extent_m
        gx, gy = torch.meshgrid(c, c, indexing="ij")
        self.cxy = torch.stack([gx, gy], -1).reshape(-1, 2)
        self.reset(torch.arange(self.N))
        self._k = 0
        self.stats = dict(m1_inits=0, m2_inits=0, frames=0, observes=0, replayed_steps=0, inactive_frozen_env_steps=0)
        self.wall_s = 0.0
        self.calls = 0

    # ---- state ------------------------------------------------------------------------------------------------------
    def reset(self, env_ids):
        ids = torch.as_tensor(env_ids).reshape(-1).tolist()
        if not hasattr(self, "st"):
            self.steps = torch.zeros(self.N, dtype=torch.long)
            self.replay_overflow = torch.zeros(self.N, dtype=torch.bool)
            self.valid_output = torch.zeros(self.N, dtype=torch.bool)
            self.prob_t = torch.zeros(self.N, self.n_t * self.n_t)
            self.last_seen = torch.zeros(self.N, self.n_t * self.n_t, dtype=torch.bool)
            self._last_occ = torch.zeros(self.N, self.nh * self.nh, dtype=torch.bool)
            self.st = [None] * self.N
            self.free_ever = torch.zeros(self.N, self.nh * self.nh, dtype=torch.bool)
            self.union = torch.zeros(self.N, self.nh * self.nh, dtype=torch.bool)
            self.centre = torch.zeros(self.N, 2, dtype=torch.float64)
            self.need_m1 = torch.ones(self.N, dtype=torch.bool)
            self.snap_xy = torch.zeros(self.N, 2)
            self.snap_v = torch.zeros(self.N, 2)
            self.snap_new = torch.zeros(self.N, dtype=torch.bool)
            self.buf = [[] for _ in range(self.N)]
            self.hit_first = torch.full((self.N, self.nh * self.nh), float("inf"), dtype=torch.float64)
            self.hit_last = torch.full((self.N, self.nh * self.nh), -float("inf"), dtype=torch.float64)
        for i in ids:
            self.st[i] = None
            self.buf[i] = []
        self.free_ever[ids] = False
        self.union[ids] = False
        self.centre[ids] = 0.0
        self.need_m1[ids] = True
        self.snap_new[ids] = False
        self.snap_xy[ids] = 0
        self.snap_v[ids] = 0
        self.steps[ids] = 0
        self.replay_overflow[ids] = False
        self.valid_output[ids] = False
        self.prob_t[ids] = 0
        self.last_seen[ids] = False
        self._last_occ[ids] = False
        self.hit_first[ids] = float("inf")
        self.hit_last[ids] = -float("inf")

    # ---- geometry helpers ----------------------------------------------------------------------------------------------
    def _centre_for(self, xy) -> np.ndarray:
        if self.cfg.geometry == "scaled_arena":
            return np.zeros(2)
        lim = self.arena_half - NMF_HALF
        return np.clip(np.round(np.asarray(xy, dtype=np.float64)), -lim, lim)    # 1 m lattice: exact 2 x 2 pooling

    def _crop(self, flat: torch.Tensor, i: int) -> np.ndarray:
        """Helper-grid vector [nh * nh] of env i -> NMF grid [60, 60] numpy (window crop or identity)."""
        g = flat.reshape(self.nh, self.nh)
        if self.cfg.geometry == "window":
            o = (self.centre[i] - NMF_HALF + self.arena_half) / self.cell
            ox, oy = int(round(float(o[0]))), int(round(float(o[1])))
            g = g[ox:ox + NMF_N, oy:oy + NMF_N]
        return g.numpy()

    def _to_nmf(self, xy, i: int) -> np.ndarray:
        return (np.asarray(xy, dtype=np.float64) - self.centre[i].numpy()) * self.scale

    def _nmf_ij(self, xy_nmf) -> np.ndarray:
        return np.clip(np.floor((np.asarray(xy_nmf) + NMF_HALF) / NMF_CELL).astype(int), 0, NMF_N - 1)

    def _resample(self, marg: np.ndarray, i: int) -> torch.Tensor:
        """NMF marginal [60, 60] (NMF frame) -> teacher grid [n_t * n_t], exact area overlap."""
        lo_s = float(self.centre[i][0]) - NMF_HALF / self.scale, float(self.centre[i][1]) - NMF_HALF / self.scale
        bc = self.bc
        wx = overlap_matrix(-bc.half_extent_m, bc.cell_m, self.n_t, lo_s[0], self.cell, NMF_N)
        wy = overlap_matrix(-bc.half_extent_m, bc.cell_m, self.n_t, lo_s[1], self.cell, NMF_N)
        p = wx @ np.asarray(marg, dtype=np.float64) @ wy.T
        return torch.as_tensor(p.reshape(-1), dtype=torch.float32)

    def _occupancy(self, out, pipe, seen, t, active=None):
        """Consecutive current-step hits only; any no-hit step expires persistence.

        This conservative rule accepts continuously observed static returns without
        treating invisible gaps/revisits as static evidence. It is not a motion proof.
        """
        N = self.N
        if self.cfg.occ_rule == "any":
            occ = torch.zeros(N, self.nh * self.nh)
            occ.index_add_(1, self._occ_map, (pipe.occl.occ & self._occ_ok[None]).float())
            return occ > 0
        occl = pipe.occl
        pts = out.origin_est[:, None, :] + out.dirs * out.rng[..., None]
        ok = out.valid & ~out.dyn & (out.rng <= occl.rmax) & (out.dirs[..., 2].abs() <= self.cfg.occ_max_elev_sin) & (pts[..., 2] >= occl.zb[0]) & (pts[..., 2] <= occl.zb[1])
        near = (pts[..., :2] - pipe.track.x[:, None, :2]).norm(dim=-1) <= self.cfg.occ_track_excl_m
        ok = ok & ~(pipe.track.active[:, None] & near)
        ij = torch.floor((pts[..., :2].double() + self.arena_half) / self.cell).long()
        ok = ok & ((ij >= 0) & (ij < self.nh)).all(-1)
        flat = (ij[..., 0].clamp(0, self.nh - 1) * self.nh + ij[..., 1].clamp(0, self.nh - 1))
        hit = torch.zeros(N, self.nh * self.nh)
        hit.scatter_add_(1, flat, ok.float())
        hit = hit > 0
        tt = torch.as_tensor(t, dtype=torch.float64).expand(N).reshape(N, 1).expand_as(self.hit_first)
        first = torch.where(hit, torch.minimum(self.hit_first, tt), torch.full_like(tt, float("inf")))
        last = torch.where(hit, tt, torch.full_like(tt, -float("inf")))
        act = torch.ones(N, dtype=torch.bool) if active is None else active
        self.hit_first = torch.where(act[:, None], first, self.hit_first)
        self.hit_last = torch.where(act[:, None], last, self.hit_last)
        return (self.hit_last - self.hit_first) >= self.cfg.occ_persist_s - 1e-6

    # ---- NMF calls on one env's state --------------------------------------------------------------------------------
    def _with(self, i, fn, *args, **kwargs):
        self.model.st = self.st[i]
        try:
            fn(*args, **kwargs)
            self.st[i] = self.model.st
        finally:
            self.model.st = None

    def _close_frame(self, i, own):
        if self.cfg.obs_mode == "frame_union":
            self._with(i, self.model.observe, self._crop(self.union[i], i).astype(np.float64), own)
            self.stats["observes"] += 1
        self._with(i, self.model.predict, own)
        self.union[i] = False
        self.stats["frames"] += 1

    def _consume(self, i, sf: torch.Tensor, end_of_frame: bool, own):
        if self.cfg.obs_mode == "per_step":
            self._with(i, self.model.observe, self._crop(sf, i).astype(np.float64), own)
            self.stats["observes"] += 1
        self.union[i] |= sf
        if end_of_frame:
            self._close_frame(i, own)

    # ---- per step ----------------------------------------------------------------------------------------------------
    @torch.no_grad()
    def update(self, out, pipe, active=None):
        """One bench / pipeline step (call after pipe.step, before the sub-goal). Returns self (the provider)."""
        t0 = time.perf_counter()
        N = self.N
        dt = float(pipe.cfg.dt)
        if dt != self.dt:
            raise ValueError("changing dt after initialization is unsupported")
        act = torch.ones(N, dtype=torch.bool) if active is None else active.to(torch.bool).cpu()
        if act.shape != (N,):
            raise ValueError("active must have one value per environment")
        self._k += 1  # diagnostic calls only; episode phase uses per-env active steps
        k = self.steps.clone().double()
        end_of_frame = torch.floor((k + 1) * dt / self.frame_s + 1e-9) > torch.floor(k * dt / self.frame_s + 1e-9)
        H, W = out.extras["depth_hw"]
        depth_z = (out.rng * pipe.dirs_C[None, :, 2]).reshape(N, H, W)
        depth_valid = out.valid.reshape(N, H, W)
        seen = self.seen_grid.seen_cells(pipe.cam, out.origin_est, out.R_est, depth_z, depth_valid,
                                         occluder=pipe.occl)                                        # [N, nh * nh]
        occ = self._occupancy(out, pipe, seen, k.double() * dt, act)
        self._last_occ[act] = occ[act]
        self.free_ever[act] |= seen[act]
        own_h = torch.full((N, self.nh * self.nh), UNK, dtype=torch.int8)
        own_h[self.free_ever] = FREE
        own_h[occ] = OCC
        aij = torch.floor((out.p_est[:, :2].double() + self.arena_half) / self.cell).long().clamp(0, self.nh - 1)
        aflat = aij[:, 0] * self.nh + aij[:, 1]
        ar = torch.arange(N)
        own_h[ar, aflat] = torch.where(occ[ar, aflat], own_h[ar, aflat], torch.full_like(own_h[ar, aflat], FREE))
        det = out.det_valid.clone()
        sf = seen & ~occ & ~det[:, None]
        # last detection with an active track: the M2 seed; the replay buffer restarts
        hit = det & pipe.track.active & act
        self.snap_xy = torch.where(hit[:, None], pipe.track.x[:, :2], self.snap_xy)
        self.snap_v = torch.where(hit[:, None], pipe.track.x[:, 3:5], self.snap_v)
        self.snap_new = self.snap_new | hit
        mode = pipe.modes.mode
        m2 = (pipe.modes.entered & (mode == PA.RE_SEARCH) & self.snap_new) if self.cfg.m2_init else \
            torch.zeros(N, dtype=torch.bool)
        native = pipe.belief.prob()
        prob = self.prob_t.clone()
        for i in range(N):
            if bool(hit[i]):
                self.buf[i] = []
                self.replay_overflow[i] = False
            if not bool(act[i]):
                continue
            if bool(self.need_m1[i]):
                self.centre[i] = torch.as_tensor(self._centre_for(out.p_est[i, :2].tolist()))
                own = self._crop(own_h[i], i)
                a_ij = self._nmf_ij(self._to_nmf(out.p_est[i, :2].tolist(), i))
                self._with(i, self.model.init_prior, own, a_ij, self._crop(seen[i], i).astype(np.float32))
                self.need_m1[i] = False
                self.union[i] = False
                self.stats["m1_inits"] += 1
            elif bool(m2[i]):
                if bool(self.replay_overflow[i]):
                    raise RuntimeError("M2 replay overflow: omitted elapsed evidence cannot be replayed")
                self.centre[i] = torch.as_tensor(self._centre_for(self.snap_xy[i].tolist()))
                own = self._crop(own_h[i], i)
                xy = self._to_nmf(self.snap_xy[i].tolist(), i)
                # velocity in NMF metres per NMF second = physical m/s: space and frame time scale by the same factor
                vxy = self.snap_v[i].double().numpy()
                self._with(i, self.model.init_track, own, xy, vxy, sigma=self.cfg.track_sigma_nmf)
                self.union[i] = False
                for sf_b, eof_b in self.buf[i]:
                    self._consume(i, sf_b, eof_b, own)
                    self.stats["replayed_steps"] += 1
                self.snap_new[i] = False
                self.stats["m2_inits"] += 1
            own = self._crop(own_h[i], i)
            self._consume(i, sf[i], bool(end_of_frame[i]), own)
            if bool(self.snap_new[i]) and not bool(det[i]) and not bool(self.replay_overflow[i]):
                self.buf[i].append((sf[i].clone(), bool(end_of_frame[i])))
                if len(self.buf[i]) > self.cfg.replay_max_steps:
                    self.replay_overflow[i] = True
                    self.buf[i] = []
            self.model.st = self.st[i]
            try:
                marg = self.model.marginal().detach().cpu().numpy()
            finally:
                self.model.st = None
            prob[i] = self._resample(marg, i)
        mix = float(self.cfg.native_mix)
        if mix > 0.0:
            prob[act] = (1.0 - mix) * prob[act] + mix * native[act]
        if not torch.isfinite(prob[act]).all() or (prob[act] < 0).any():
            raise RuntimeError("NMF produced invalid probability")
        if not torch.allclose(prob[act].sum(-1), torch.ones(int(act.sum())), atol=1e-4):
            raise RuntimeError("NMF lost probability support")
        self.stats["inactive_frozen_env_steps"] += int((~act).sum())
        self.prob_t = prob
        self.last_seen[act] = pipe.belief.last_seen[act]
        self.steps[act] += 1
        self.valid_output[act] = True
        self.wall_s += time.perf_counter() - t0
        self.calls += 1
        return self

    def prob(self):
        if not bool(self.valid_output.all()):
            raise RuntimeError("reset environments have no valid output until an active update")
        return self.prob_t

    def pooled(self, pool_m: float = 1.0):
        """Same contract as PresenceBelief.pooled (sum of probability, any-seen)."""
        self.prob()
        k = int(round(pool_m / self.bc.cell_m))
        seen = self.last_seen
        if k <= 1:
            return self.prob_t, self.cxy, seen
        n = self.n_t
        if n % k:
            raise ValueError("belief grid %d is not divisible by the pool factor %d" % (n, k))
        m = n // k
        p = F.avg_pool2d(self.prob_t.view(self.N, 1, n, n), k, stride=k).view(self.N, -1) * (k * k)
        c = (torch.arange(m).float() + 0.5) * (k * self.bc.cell_m) - self.bc.half_extent_m
        gx, gy = torch.meshgrid(c, c, indexing="ij")
        cxy = torch.stack([gx, gy], -1).reshape(-1, 2)
        if seen is not None:
            seen = F.max_pool2d(seen.float().view(self.N, 1, n, n), k, stride=k).view(self.N, -1) > 0.5
        return p, cxy, seen


# Canonical *input* protocol, not a declaration that the current bench implements it.
WM0_CONTRACT = dict(grid_n=60, cell_m=0.5, arena_half_m=15.0, frame_s=0.25,
                    sensor="wm0_2d_static_own_map", null_evidence="bernoulli_0.85_seen_free_per_frame",
                    generator="wm0_training_bound_by_receipt")


def compatibility_report(pipe, cfg, receipt=None):
    """Inspect observable configuration/declared sensor protocol, never online target GT.

    A matching fixture proves guard acceptance only. Scientific qualification also
    requires a reviewed training receipt; a caller-supplied declaration is no audit.
    """
    bc = pipe.cfg.belief_cfg
    declared = getattr(pipe, "nmf_input_contract", None)
    mismatches = []
    checks = dict(arena_support=math.isclose(float(pipe.cfg.arena_half_m), NMF_HALF),
                  map_resolution=math.isclose(float(bc.cell_m), NMF_CELL),
                  map_extent=math.isclose(float(bc.half_extent_m), NMF_HALF),
                  own_map_dimensions=math.isclose(float(pipe.occl.h), NMF_HALF)
                    and math.isclose(pipe.occl.n * float(pipe.occl.c), 2 * NMF_HALF),
                  own_map_resolution=math.isclose(float(pipe.occl.c), NMF_CELL),
                  sensor_range=math.isclose(float(bc.det_range_m), 10.0)
                    and math.isclose(float(pipe.occl.rmax), 10.0),
                  detector_probability=math.isclose(float(bc.p_detect), 0.85),
                  native_mix=cfg.native_mix == 0.0,
                  frame_cadence=math.isclose(float(pipe.cfg.dt), NMF_DT),
                  null_protocol=cfg.obs_mode == "frame_union",
                  occupancy_protocol=cfg.occ_rule == "persistent",
                  track_sigma=math.isclose(cfg.track_sigma_nmf, 0.5),
                  sensor_generator_protocol=declared == WM0_CONTRACT,
                  checkpoint_contract=receipt is None or receipt.get("contract") == WM0_CONTRACT)
    mismatches.extend(name for name, ok in checks.items() if not ok)
    if cfg.geometry == "scaled_arena" and not checks["arena_support"]:
        mismatches.append("scaled physical cell/frame/sensing/turn/goal cadence unvalidated")
    if cfg.geometry == "window" and not checks["arena_support"]:
        mismatches.append("fixed window omits valid arena support; centre changes only at M1/M2")
    if declared != WM0_CONTRACT:
        mismatches.append("3D noisy depth, dynamic obstacles and detector evidence differ from WM0")
    return dict(checks=checks, mismatches=mismatches, override_receipt=cfg.dev_compatibility_override,
                synthetic_fixture=cfg.allow_synthetic_fixture,
                scope="DEV_NOT_QUALIFIED" if mismatches or cfg.allow_synthetic_fixture
                      or cfg.dev_compatibility_override else "CONTRACT_MATCH_ONLY")


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _contained(path, roots):
    for root in roots:
        try:
            Path(path).resolve().relative_to(root.resolve())
            return True
        except ValueError:
            pass
    return False


def source_manifest(source_root, wm0_root):
    """Bind every Python source in both WM dependency trees (including init/helper modules)."""
    result = {}
    for label, root in (("nmf", Path(source_root).resolve()), ("wm0", Path(wm0_root).resolve())):
        base = root / "motar_vnext" / "wm"
        if not base.is_dir():
            raise ValueError("missing dependency source tree: " + str(base))
        for p in sorted(base.rglob("*.py")):
            if not _contained(p, [root]):
                raise ValueError("dependency symlink escapes source root")
            result[label + "/" + p.relative_to(root).as_posix()] = _sha(p)
    return result


def _finite_state(state):
    if not state or any(not isinstance(v, torch.Tensor) or not torch.isfinite(v).all() for v in state.values()):
        raise ValueError("checkpoint must contain only finite tensor weights")


def _state_sha(state):
    h = hashlib.sha256()
    for name, tensor in sorted(state.items()):
        value = tensor.detach().cpu().contiguous()
        h.update(str((name, str(value.dtype), tuple(value.shape))).encode())
        h.update(value.numpy().tobytes())
    return h.hexdigest()


def _check_imports(src, wm0, manifest):
    for name, mod in list(sys.modules.items()):
        if name == "motar_vnext.wm" or name.startswith("motar_vnext.wm."):
            path = getattr(mod, "__file__", None)
            if path is None or not _contained(path, [src, wm0]):
                raise RuntimeError("WM dependency resolved outside given roots: " + name)
            bound = False
            for label, root in (("nmf", src), ("wm0", wm0)):
                if _contained(path, [root]):
                    key = label + "/" + Path(path).resolve().relative_to(root).as_posix()
                    bound |= manifest.get(key) == _sha(path)
            if not bound:
                raise RuntimeError("unbound dependency: " + name)


def load_nmf(source_root, wm0_root, arm="hyb", checkpoint=None, seed=0, *,
             checkpoint_sha256=None, provenance=None, provenance_sha256=None,
             allow_untrained_synthetic_fixture=False):
    """Load digest-bound strict finite weights, or explicitly opt into untrained test plumbing.

    Provenance is a JSON file with status VALIDATED, arm, checkpoint_sha256,
    sources=source_manifest(...), contract=WM0_CONTRACT and nonempty training,
    generator, sensor, grid and validation records. Digests must be supplied by
    the caller from its reviewed receipt. This validates bindings, not scientific
    adequacy or authenticity of the caller's receipt. No checkpoint is shipped.
    Imports mutate namespace paths; use a dedicated process.
    """
    if checkpoint is None and not allow_untrained_synthetic_fixture:
        raise ValueError("checkpoint required; untrained synthetic fixture must explicitly opt in")
    src, wm0 = Path(source_root).resolve(), Path(wm0_root).resolve()
    manifest = source_manifest(src, wm0)
    receipt = None
    if checkpoint is not None:
        if not checkpoint_sha256 or _sha(checkpoint) != checkpoint_sha256:
            raise ValueError("checkpoint digest missing or mismatched")
        if provenance is None or not provenance_sha256 or _sha(provenance) != provenance_sha256:
            raise ValueError("provenance digest missing or mismatched")
        receipt = json.loads(Path(provenance).read_text())
        if (receipt.get("status") != "VALIDATED" or receipt.get("arm") != arm
                or receipt.get("checkpoint_sha256") != checkpoint_sha256
                or receipt.get("sources") != manifest or receipt.get("contract") != WM0_CONTRACT
                or any(not receipt.get(k) for k in ("training", "generator", "sensor", "grid", "validation"))):
            raise ValueError("incomplete or incompatible checkpoint provenance")
    import motar_vnext
    for root in (wm0, src):
        q = str(root / "motar_vnext")
        if q not in list(motar_vnext.__path__):
            motar_vnext.__path__.append(q)
    import motar_vnext.wm as wm
    for root in (wm0, src):
        q = str(root / "motar_vnext" / "wm")
        if q not in list(wm.__path__):
            wm.__path__.append(q)
    from motar_vnext.wm import sensing as SE
    from motar_vnext.wm.nmf import model as Mo
    _check_imports(src, wm0, manifest)
    if (SE.UNK, SE.FREE, SE.OCC) != (UNK, FREE, OCC):
        raise RuntimeError("WM-0 own-map codes differ from adapter")
    if (Mo.N, Mo.CELL, Mo.DT, Mo.HALF) != (NMF_N, NMF_CELL, NMF_DT, NMF_HALF):
        raise RuntimeError("NMF grid constants differ from adapter")
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(int(seed))
        m = Mo.build(arm)
    _check_imports(src, wm0, manifest)
    if checkpoint is not None:
        state = torch.load(checkpoint, map_location="cpu", weights_only=True)
        _finite_state(state)
        m.load_state_dict(state, strict=True)
        _finite_state(m.state_dict())
        receipt = dict(receipt, provenance_sha256=provenance_sha256,
                       loaded_state_sha256=_state_sha(m.state_dict()))
    else:
        receipt = dict(status="SYNTHETIC_UNTRAINED_NOT_QUALIFIED", sources=manifest, arm=arm)
    m._nmf_loader_token = _LOADED_MODEL_TOKEN
    m.nmf_receipt = receipt
    m.eval()
    return m
