"""Sync-free batched building blocks for the GPU bench path (D-2026-12-04-6; GPU port 2026-12-04).

Nothing here changes the CPU reference: every class is a subclass or a new function, and the modules they derive from
stay byte-unchanged (local_map.py is bound by the X1 preregistration; bench / pipeline / filter / emulator sources are
pinned by sealed runners). Each replacement computes the same values as the original:

- SyncFreeLocalMap.recentre / integrate: no `bool(any)` early exits and no boolean-mask gathers; masked samples
  scatter into a dummy slot. Integer counts are order-independent, so the map is bit-identical to LocalMap.
- SyncFreeOccluderMap2D.update: index_put_ into a dummy slot instead of a boolean index.
- DeterministicPresenceBelief.update (2026-12-05): the motion transport's float scatter_add_ (CUDA atomics, run-dependent
  order) replaced by an ordered gather in the CPU scatter order; bit-identical on the CPU, deterministic on CUDA.
- raycast_ew: scene.raycast with the einsum (a bmm on CUDA, TF32-exposed) replaced by the same two products and one
  sum, element-wise; the ray chunk follows an element budget (memory bound independent of N).
- emulate_noise: detector_emulator.emulate with its five noise tensors passed in (counter RNG); with the legacy draws
  it reproduces emulate() exactly (test).
- BatchedPipeline: VNextPipeline with the sync-free maps and a mask-only command(): the STOP-HOLD latch is always
  evaluated and masked (stop_hold only writes `latched`, which is then masked, so this equals the original branch), and
  the student / expert filters are both evaluated and merged per env unless the caller states the mask statically.
- BatchedRouteTarget: GTRouteTarget with one numpy generator per environment (FINDING 2026-12-04: the shared generator
  couples envs) and its state kept on the CPU (the route A* is CPU work; the batched bench copies p / v to the device).
"""
from __future__ import annotations

from dataclasses import replace
import math

import numpy as np
import torch

from motar_vnext import belief as B
from motar_vnext import detector_emulator as DE
from motar_vnext import local_map as LM
from motar_vnext import moving_target as MT
from motar_vnext import pipeline as PL
from motar_vnext import planner_a as PA
from motar_vnext import safety_filter as SF
from motar_vnext import scene as S
from motar_vnext import obs_builder as OB


def assert_tf32_off():
    if torch.backends.cuda.matmul.allow_tf32 or torch.backends.cudnn.allow_tf32:
        raise RuntimeError("TF32 must be off on the batched bench path (AGENTS 'TF32 in distance checks')")


def disable_tf32():
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False


# ---- map ------------------------------------------------------------------------------------------------------------
class SyncFreeLocalMap(LM.LocalMap):
    sample_budget = 8_000_000          # ray-march samples per chunk (N * rays * S)

    def recentre(self, p_O: torch.Tensor):
        X, Y, _ = self.cfg.dims
        ix, iy, _ = self.world_index(p_O)
        new = torch.stack([ix - X // 2, iy - Y // 2], -1)
        moved = (new != self.origin).any(-1) & self._initialised
        for axis, size in ((0, X), (1, Y)):
            b = torch.arange(size, device=self.log_odds.device)
            o_old, o_new = self.origin[:, axis:axis + 1], new[:, axis:axis + 1]
            w_old = o_old + torch.remainder(b[None, :] - o_old, size)
            w_new = o_new + torch.remainder(b[None, :] - o_new, size)
            stale = (w_old != w_new) & moved[:, None]
            shape = [self.N, 1, 1, 1]
            shape[axis + 1] = size
            m = stale.view(*shape)
            self.log_odds.masked_fill_(m, 0.0)
            self.last_obs_t.masked_fill_(m, -1e9)
            self.n_obs.masked_fill_(m, 0)
            self.evidence.masked_fill_(m, 0)
        # unconditional: an initialised env that did not move has new == origin (same result as the early return)
        self.origin = torch.where(self._initialised[:, None], new, self.origin)

    def integrate(self, t: float, origin_O: torch.Tensor, dirs_O: torch.Tensor, range_m: torch.Tensor,
                  valid: torch.Tensor, dynamic: torch.Tensor | None = None, max_range_m: float = 10.0):
        cfg = self.cfg
        N, P, _ = dirs_O.shape
        dev = dirs_O.device
        step = cfg.voxel_m * cfg.step_frac
        r = torch.where(valid, range_m, torch.zeros_like(range_m))
        r_free = torch.clamp(r, max=max_range_m)
        hit = valid & (range_m <= max_range_m)
        if dynamic is not None:
            hit = hit & ~dynamic
        ex, ey, ez = cfg.extent_m
        r_march = min(max_range_m, math.sqrt((ex / 2) ** 2 + (ey / 2) ** 2 + ez ** 2) + cfg.voxel_m)
        S_ = int(math.ceil(r_march / step))
        s = (torch.arange(S_, device=dev, dtype=torch.float32) + 0.5) * step
        total = self.log_odds.numel()
        dummy = total                                  # masked samples land here and are dropped
        # only "count > 0" is used: idempotent marks (index_fill_) instead of atomic counts, same result
        free_cnt = torch.zeros(total + 1, dtype=torch.bool, device=dev)
        chunk = max(1, int(self.sample_budget // max(1, N * S_)))
        X, Y, Z = cfg.dims
        v = cfg.voxel_m
        env32 = (torch.arange(N, device=dev, dtype=torch.int32) * (X * Y * Z))[:, None, None]
        ox32, oy32 = self.origin[:, 0].to(torch.int32)[:, None, None], self.origin[:, 1].to(torch.int32)[:, None, None]
        for c0 in range(0, P, chunk):
            sl = slice(c0, min(P, c0 + chunk))
            free_ok = valid[:, sl, None] & (s[None, None, :] < (r_free[:, sl] - cfg.voxel_m)[..., None])
            # per component, the same float expressions as LocalMap.world_index(origin + dirs * s) (int32 indices)
            ix = torch.floor((origin_O[:, None, None, 0] + dirs_O[:, sl, None, 0] * s[None, None, :]) / v).to(torch.int32)
            iy = torch.floor((origin_O[:, None, None, 1] + dirs_O[:, sl, None, 1] * s[None, None, :]) / v).to(torch.int32)
            iz = torch.floor(((origin_O[:, None, None, 2] + dirs_O[:, sl, None, 2] * s[None, None, :]) - cfg.z0_m) / v
                             ).to(torch.int32)
            m = free_ok & (ix >= ox32) & (ix < ox32 + X) & (iy >= oy32) & (iy < oy32 + Y) & (iz >= 0) & (iz < Z)
            fl = env32 + (torch.remainder(ix, X) * Y + torch.remainder(iy, Y)) * Z + iz
            fl = torch.where(m, fl, torch.full_like(fl, dummy)).reshape(-1).long()
            free_cnt.index_fill_(0, fl, True)
        hit_cnt = torch.zeros(total + 1, dtype=torch.bool, device=dev)
        hp = origin_O[:, None, :] + dirs_O * range_m.clamp(max=max_range_m)[..., None]
        hix, hiy, hiz = self.world_index(hp)
        henv = torch.arange(N, device=dev)[:, None]
        hm = hit & self._in_window(hix, hiy, hiz, self.origin[:, None, :])
        fl = self._flat(henv, hix, hiy, hiz)
        fl = torch.where(hm, fl, torch.full_like(fl, dummy)).reshape(-1)
        hit_cnt.index_fill_(0, fl, True)
        occ_upd = hit_cnt[:total].view_as(self.log_odds)
        free_upd = free_cnt[:total].view_as(self.log_odds) & ~occ_upd
        self.log_odds += occ_upd.float() * cfg.l_hit + free_upd.float() * cfg.l_miss
        self.log_odds.clamp_(cfg.l_min, cfg.l_max)
        seen = occ_upd | free_upd
        self.last_obs_t = torch.where(seen, torch.full_like(self.last_obs_t, float(t)), self.last_obs_t)
        self.n_obs = torch.where(seen, (self.n_obs.int() + 1).clamp(max=255).to(torch.uint8), self.n_obs)
        self.evidence |= (free_upd.to(torch.uint8) * LM.EV_PASS) | (occ_upd.to(torch.uint8) * LM.EV_HIT)


class SyncFreeOccluderMap2D(B.OccluderMap2D):
    def update(self, origin_O, dirs_O, range_m, valid):
        pts = origin_O[:, None, :] + dirs_O * range_m[..., None]
        ok = valid & (range_m <= self.rmax) & (pts[..., 2] >= self.zb[0]) & (pts[..., 2] <= self.zb[1])
        idx, inside = self._idx(pts[..., :2])
        ok = ok & inside
        env = torch.arange(self.N, device=pts.device)[:, None].expand_as(idx)
        total = self.N * self.n * self.n
        flat = torch.where(ok, env * self.n * self.n + idx, torch.full_like(idx, total)).reshape(-1)
        buf = torch.cat([self.occ.reshape(-1), torch.zeros(1, dtype=torch.bool, device=pts.device)])
        buf.index_fill_(0, flat, True)
        self.occ = buf[:total].view(self.N, self.n * self.n)


# ---- rays -----------------------------------------------------------------------------------------------------------
RAY_ELEM_BUDGET = 24_000_000           # N * rays * k_near per chunk


def raycast_ew(scene: S.BarScene, origin: torch.Tensor, dirs: torch.Tensor, max_range: float, k_near: int = 96,
               elem_budget: int = RAY_ELEM_BUDGET):
    """scene.raycast with element-wise products instead of einsum (no TF32 exposure) and an element-budget chunk.
    Same arithmetic order per element (d0 * o0 + d1 * o1)."""
    N, P, _ = dirs.shape
    dev = dirs.device
    idx = S._nearest_bars(scene, origin, k_near)
    k = idx.shape[1]
    bxy = torch.gather(scene.bar_xy, 1, idx[..., None].expand(-1, -1, 2))
    br = torch.gather(scene.bar_r, 1, idx)
    bh = torch.gather(scene.bar_h, 1, idx)
    rng = torch.full((N, P), float("inf"), device=dev)
    kind = torch.full((N, P), S.HIT_NONE, dtype=torch.long, device=dev)
    bar_id = torch.full((N, P), -1, dtype=torch.long, device=dev)
    o = origin
    chunk = max(16, int(elem_budget // max(1, N * k)))
    oc = o[:, None, :2] - bxy                                                       # [N, k, 2]
    c = ((oc * oc).sum(-1) - br * br)[:, None, :]
    if scene.target_quad:
        from motar_vnext.realism import quad_range
        q = scene.target_q
        if q is None:
            q = torch.zeros(N, 4, device=dev)
            q[:, 3] = 1
    for s0 in range(0, P, chunk):
        d = dirs[:, s0:s0 + chunk]
        p = d.shape[1]
        best = torch.full((N, p), float("inf"), device=dev)
        bkind = torch.full((N, p), S.HIT_NONE, dtype=torch.long, device=dev)
        bid = torch.full((N, p), -1, dtype=torch.long, device=dev)
        dxy = d[..., :2]
        a = (dxy * dxy).sum(-1)[:, :, None]
        b = 2.0 * (dxy[..., 0:1] * oc[:, None, :, 0] + dxy[..., 1:2] * oc[:, None, :, 1])
        disc = b * b - 4 * a * c
        ok = (disc >= 0) & (a > 1e-12) & (br[:, None, :] > 0)
        sq = torch.sqrt(disc.clamp(min=0))
        t0 = (-b - sq) / (2 * a.clamp(min=1e-12))
        t1 = (-b + sq) / (2 * a.clamp(min=1e-12))
        t = torch.where(t0 > 1e-6, t0, t1)
        z = o[:, None, None, 2] + t * d[..., 2:3]
        ok = ok & (t > 1e-6) & (z >= 0) & (z <= bh[:, None, :])
        t = torch.where(ok, t, torch.full_like(t, float("inf")))
        tmin, targ = t.min(-1)
        hit = torch.isfinite(tmin)
        best = torch.where(hit, tmin, best)
        bkind = torch.where(hit, torch.full_like(bkind, S.HIT_BAR), bkind)
        bid = torch.where(hit, torch.gather(idx, 1, targ), bid)
        if scene.floor:
            tf = -o[:, None, 2] / d[..., 2].clamp(max=-1e-9)
            okf = (d[..., 2] < -1e-9) & (tf > 0) & (tf < best)
            best = torch.where(okf, tf, best)
            bkind = torch.where(okf, torch.full_like(bkind, S.HIT_FLOOR), bkind)
            bid = torch.where(okf, torch.full_like(bid, -1), bid)
        if scene.ceiling_z is not None:
            tc = (scene.ceiling_z - o[:, None, 2]) / d[..., 2].clamp(min=1e-9)
            okc = (d[..., 2] > 1e-9) & (tc > 0) & (tc < best)
            best = torch.where(okc, tc, best)
            bkind = torch.where(okc, torch.full_like(bkind, S.HIT_CEILING), bkind)
            bid = torch.where(okc, torch.full_like(bid, -1), bid)
        lo = (scene.target_p - scene.target_half)[:, None, :]
        hi = (scene.target_p + scene.target_half)[:, None, :]
        inv = 1.0 / torch.where(d.abs() < 1e-12, torch.full_like(d, 1e-12), d)
        ta = (lo - o[:, None, :]) * inv
        tb = (hi - o[:, None, :]) * inv
        tnear = torch.minimum(ta, tb).max(-1).values
        tfar = torch.maximum(ta, tb).min(-1).values
        okt = (tfar >= tnear) & (tfar > 1e-6) & (tnear < best)
        tt = torch.where(tnear > 1e-6, tnear, tfar)
        if scene.target_quad:
            tt = quad_range(o, d, scene.target_p, q, scene.target_half)
            okt = torch.isfinite(tt)
        okt = okt & (tt < best)
        best = torch.where(okt, tt, best)
        bkind = torch.where(okt, torch.full_like(bkind, S.HIT_TARGET), bkind)
        bid = torch.where(okt, torch.full_like(bid, -1), bid)
        far = best > max_range
        best = torch.where(far, torch.full_like(best, float("inf")), best)
        bkind = torch.where(far, torch.full_like(bkind, S.HIT_NONE), bkind)
        bid = torch.where(far, torch.full_like(bid, -1), bid)
        rng[:, s0:s0 + p], kind[:, s0:s0 + p], bar_id[:, s0:s0 + p] = best, bkind, bid
    return rng, kind, bar_id


def bar_scene_los_ew(scene, max_range_m: float = 12.0, eps_m: float = 0.05, raycast_fn=raycast_ew):
    """detector_emulator.bar_scene_los with a selectable raycast (the target removed from the scene)."""
    def fn(origin, pts):
        sc = replace(scene, target_p=torch.full_like(scene.target_p, 1e4))
        rel = pts - origin[:, None, :]
        L = rel.norm(dim=-1)
        d = rel / L.clamp(min=1e-9)[..., None]
        rng, _, _ = raycast_fn(sc, origin, d, max_range=max_range_m)
        return rng < (L - eps_m)
    return fn


_CORNERS_DEV = {}


def _corners(dev):
    t = _CORNERS_DEV.get(str(dev))
    if t is None:
        t = _CORNERS_DEV[str(dev)] = DE._CORNERS.to(dev)
    return t


# ---- detector emulator with injected noise ------------------------------------------------------------------------------
def emulate_noise(cfg: DE.DetectorConfig, cam_full, target_p, target_half, cam_origin, R_O_C, los_blocked_fn, range_scale,
                  noise: dict, active=None, target_q=None) -> DE.DetectorOutput:
    """detector_emulator.emulate with noise = {'n_det' [N], 'n_box' [N,3], 'n_conf' [N], 'n_fp' [N], 'n_fpbox' [N,4]}.
    The body below is the original after its five draws (kept line for line; equivalence test)."""
    dev = target_p.device
    W, H = float(cam_full.width), float(cam_full.height)
    fx, fy, cx, cy = cam_full.fx, cam_full.fy, cam_full.cx, cam_full.cy
    n_det, n_box, n_conf, n_fp, n_fpbox = (noise[k] for k in ("n_det", "n_box", "n_conf", "n_fp", "n_fpbox"))
    corners = _corners(dev)[None] * (target_half[:, None, :] * cfg.corner_shrink)
    if target_q is not None:
        from motar_vnext.realism import rotate
        corners = rotate(target_q[:, None], corners)
    pts = torch.cat([target_p[:, None, :], target_p[:, None, :] + corners], 1)
    occ_frac = los_blocked_fn(cam_origin, pts).float().mean(1)
    rel = target_p - cam_origin
    pc = DE.cam_coords(R_O_C, rel)
    z = pc[:, 2]
    front = z > 0.05
    zc = z.clamp(min=0.05)
    u0 = fx * pc[:, 0] / zc + cx
    v0 = fy * pc[:, 1] / zc + cy
    dist = rel.norm(dim=-1)
    w_full = fx * cfg.w_ref_m / (zc * range_scale)
    if target_q is not None:
        full_corners = _corners(dev)[None] * target_half[:, None, :]
        full_corners = rotate(target_q[:, None], full_corners)
        pc_corners = DE.cam_coords(R_O_C, target_p[:, None] + full_corners - cam_origin[:, None, :])
        uv = pc_corners[..., :2] / pc_corners[..., 2:3].clamp(min=.05)
        wh = (uv.amax(1) - uv.amin(1)).clamp(min=1e-6)
        w_full = fx * wh[:, 0] / range_scale
    aspect = target_half[:, 2] / target_half[:, :2].mean(-1).clamp(min=1e-6)
    h_full = w_full * aspect
    if target_q is not None:
        h_full = fy * wh[:, 1] / range_scale
    sc = torch.exp(cfg.width_log_sigma * n_box[:, 2])
    sig_c = cfg.centre_sigma_px + cfg.centre_sigma_frac * w_full
    u = u0 + n_box[:, 0] * sig_c
    v = v0 + n_box[:, 1] * sig_c
    w = w_full * sc
    h = h_full * sc
    ul, ur, vt, vb = u - 0.5 * w, u + 0.5 * w, v - 0.5 * h, v + 0.5 * h
    vis_w = (torch.clamp(ur, max=W) - torch.clamp(ul, min=0.0)).clamp(min=0.0)
    vis_h = (torch.clamp(vb, max=H) - torch.clamp(vt, min=0.0)).clamp(min=0.0)
    area = (vis_w / w.clamp(min=1e-6)) * (vis_h / h.clamp(min=1e-6))
    f_size = ((w_full - cfg.w_lo_px) / (cfg.w_hi_px - cfg.w_lo_px)).clamp(0.0, 1.0)
    rho = torch.maximum((u0 - cx).abs() / (0.5 * W), (v0 - cy).abs() / (0.5 * H))
    f_pos = 1.0 - cfg.edge_drop * ((rho - cfg.edge_start) / (1.0 - cfg.edge_start)).clamp(0.0, 1.0)
    f_occ = (((1.0 - occ_frac) - cfg.occ_lo) / (cfg.occ_hi - cfg.occ_lo)).clamp(0.0, 1.0)
    f_clip = (area / cfg.clip_area_full).clamp(0.0, 1.0)
    ok = front & (dist <= cfg.det_range_m) & (area > 0)
    p_d = torch.where(ok, cfg.p_max * f_size * f_pos * f_occ * f_clip, torch.zeros_like(f_size))
    tp = n_det < p_d
    if active is not None:
        tp = tp & active
    bu = 0.5 * (torch.clamp(ul, min=0.0) + torch.clamp(ur, max=W))
    bv = 0.5 * (torch.clamp(vt, min=0.0) + torch.clamp(vb, max=H))
    hw_clip = 0.5 * fx * cfg.clip_width_m / zc
    if target_q is not None:
        hw_clip = torch.maximum(hw_clip, .5 * fx * wh[:, 0])
    clip_tp = (ul <= 0.0) | (ur >= W) | (u - hw_clip <= 0.0) | (u + hw_clip >= W) | (vt <= 0.0) | (vb >= H)
    if target_q is not None:
        physical_clip = (fx * uv[..., 0].amin(1) + cx <= 0) | (fx * uv[..., 0].amax(1) + cx >= W)
        physical_clip |= (fy * uv[..., 1].amin(1) + cy <= 0) | (fy * uv[..., 1].amax(1) + cy >= H)
        clip_tp |= physical_clip
    conf_tp = (cfg.conf_base + cfg.conf_gain * p_d / cfg.p_max + cfg.conf_sigma * n_conf).clamp(0.0, 1.0)
    fp = (n_fp < cfg.fp_rate) & ~tp
    if active is not None:
        fp = fp & active
    fu, fv = n_fpbox[:, 0] * W, n_fpbox[:, 1] * H
    fw = 8.0 + 32.0 * n_fpbox[:, 2]
    fh = 0.4 * fw
    fl, fr_, ft, fb = fu - 0.5 * fw, fu + 0.5 * fw, fv - 0.5 * fh, fv + 0.5 * fh
    fbu = 0.5 * (torch.clamp(fl, min=0.0) + torch.clamp(fr_, max=W))
    fbv = 0.5 * (torch.clamp(ft, min=0.0) + torch.clamp(fb, max=H))
    fbw = (torch.clamp(fr_, max=W) - torch.clamp(fl, min=0.0)).clamp(min=0.0)
    fbh = (torch.clamp(fb, max=H) - torch.clamp(ft, min=0.0)).clamp(min=0.0)
    clip_fp = (fl <= 0.0) | (fr_ >= W) | (ft <= 0.0) | (fb >= H)
    conf_fp = 0.3 + 0.5 * n_fpbox[:, 3]
    zero = torch.zeros_like(u)

    def pick(a, b):
        return torch.where(tp, a, torch.where(fp, b, zero))
    return DE.DetectorOutput(detected=tp | fp, u=pick(bu, fbu), v=pick(bv, fbv), w=pick(vis_w, fbw),
                             h=pick(vis_h, fbh), conf=pick(conf_tp, conf_fp),
                             clipped=torch.where(tp, clip_tp, fp & clip_fp))


# ---- belief: deterministic motion transport ---------------------------------------------------------------------------
class DeterministicPresenceBelief(B.PresenceBelief):
    """PresenceBelief whose motion transport sums each cell's incoming mass by an ordered gather instead of
    scatter_add_. On CUDA scatter_add_ adds floats with atomics in a run-dependent order, so two identical CUDA runs
    differed in actor_belief bytes from step 1 (student run plan S0 finding, 2026-12-05). The gather adds the same
    terms in the same order as the CPU scatter_add_ (first the b-side scatter in edge order, then the a-side), starting
    from 0, so it equals the original bit for bit on the CPU (tests/test_vnext_gpu_port.py) and is deterministic on
    CUDA. Everything else is the original update()."""

    def _incidence(self):
        inc = getattr(self, "_inc", None)
        if inc is None:
            a, b = self._edge_a.cpu().tolist(), self._edge_b.cpu().tolist()
            E, C = len(a), self.n * self.n
            lists = [[] for _ in range(C)]
            for e in range(E):
                lists[b[e]].append(e)                 # scatter_add_(1, bi, ab): source column e
            for e in range(E):
                lists[a[e]].append(E + e)             # scatter_add_(1, ai, ba): source column E + e
            K = max(len(x) for x in lists)
            inc = torch.full((C, K), 2 * E, dtype=torch.long)          # padding -> a zero column (adds +0.0 last)
            for c, x in enumerate(lists):
                inc[c, :len(x)] = torch.tensor(x, dtype=torch.long)
            inc = inc.to(self._edge_a.device)
            self._inc = inc
        return inc

    def update(self, seen, detected, dt: float, occluder=None):
        if not math.isfinite(dt) or dt < 0:
            raise ValueError("belief dt must be finite and non-negative")
        self.last_seen = seen
        miss = math.log(max(1e-6, 1.0 - self.cfg.p_detect))
        upd = seen & ~detected[:, None]
        self.logp = self.logp + upd.float() * miss
        travel = self.cfg.drone_speed_bound_mps * dt / self.cfg.cell_m
        if travel > 0:
            a, b = self._edge_a, self._edge_b
            allowed = self.region[:, a] & self.region[:, b]
            if occluder is not None:
                if occluder.N != self.N or occluder.occ.device != self.logp.device:
                    raise ValueError("belief and measured occluder map must have matching environments and device")
                allowed = allowed & ~occluder.cardinal_segments_blocked(self.centres[a, :2], self.centres[b, :2])
            steps = max(1, math.ceil(travel))
            weight = travel / (4.0 * steps)
            p = self.prob()
            ai, bi = a[None].expand(self.N, -1), b[None].expand(self.N, -1)
            # integer-valued floats (<= 4): exact in any order
            degree = torch.zeros_like(p).scatter_add_(1, ai, allowed.float()).scatter_add_(1, bi, allowed.float())
            stay = 1.0 - degree * weight
            inc = self._incidence()
            zcol = torch.zeros_like(p[:, :1])
            for _ in range(steps):
                ab = p[:, a] * allowed * weight
                ba = p[:, b] * allowed * weight
                src = torch.cat([ab, ba, zcol], 1)
                incoming = torch.zeros_like(p)
                for k in range(inc.shape[1]):
                    incoming = incoming + src[:, inc[:, k]]
                p = p * stay + incoming
            self.logp = torch.where(self.region, torch.log(p), torch.full_like(p, -1e9))
        self._normalise()


# ---- pipeline -------------------------------------------------------------------------------------------------------
class BatchedPipeline(PL.VNextPipeline):
    """VNextPipeline with sync-free maps and a mask-only command() (see module docstring)."""

    def __init__(self, num_envs, cfg=PL.PipelineConfig(), cam=None, cam_full=None, device=None):
        super().__init__(num_envs, cfg, cam=cam, cam_full=cam_full, device=device)
        dev = self.device
        lm = SyncFreeLocalMap(self.N, self.cfg.map_cfg, device=dev)
        self.lmap = lm
        self.occ_last_t = torch.full(self.lmap.n_obs.shape, -1e9, device=dev)
        oc = self.occl
        self.occl = SyncFreeOccluderMap2D(self.N, half_extent_m=oc.h, cell_m=oc.c, z_band=oc.zb, max_range_m=oc.rmax,
                                          device=dev)
        self.track = SyncFreeCVTrack(self.N, self.cfg.dt, q_acc=self.cfg.track_q_acc, device=dev)
        if type(self.belief) is B.PresenceBelief:
            self.belief.__class__ = DeterministicPresenceBelief      # deterministic transport (S0 2026-12-05)
        self.mask_hint = None        # 'all' | 'none' | None (= unknown: both filters, merged)

    def _command(self, out, v_des, yaw_rate_des, allow_latch, filter_level, oracle):
        cfg, N = self.cfg, self.N
        pc = cfg.planner_cfg
        fcfg = cfg.filter_cfg if filter_level is None else replace(cfg.filter_cfg, level=filter_level)
        if isinstance(allow_latch, bool):
            latch_enabled = torch.full((N,), allow_latch, dtype=torch.bool, device=out.p_est.device)
            run_latch = allow_latch
        else:
            latch_enabled = torch.as_tensor(allow_latch, dtype=torch.bool, device=out.p_est.device).expand(N)
            run_latch = True                 # stop_hold writes only `latched`, masked below: equal to the original
        if run_latch:
            v_latch, yr_latch = self.modes.stop_hold(v_des, yaw_rate_des, p_est=out.p_est, v_est=out.v_est,
                                                    yaw=out.yaw, track_p=self.track.x[:, :3],
                                                    det_now=out.det_valid, clipped=out.clipped_now,
                                                    r_now=out.r_box_now, track_v=self.track.x[:, 3:])
            self.modes.latched &= latch_enabled
            v_des = torch.where(latch_enabled[:, None], v_latch, v_des)
            yaw_rate_des = torch.where(latch_enabled, yr_latch, yaw_rate_des)
        else:
            self.modes.latched = torch.zeros_like(self.modes.latched)
        v_des = v_des.clone()
        v_des[:, :2] += torch.where(self.modes.latched[:, None], self.track_acc[:, :2] * pc.follow_acc_ff_s,
                                    torch.zeros_like(v_des[:, :2]))
        latch = self.modes.latched.clone()
        teacher_mask = None if oracle is None else oracle.get("teacher_mask")
        if teacher_mask is not None:
            teacher_mask = teacher_mask.to(device=out.p_est.device, dtype=torch.bool)
            if teacher_mask.shape != (N,):
                raise ValueError("teacher_mask must have shape [N]")
            latch = torch.where(teacher_mask, oracle["teacher_latched"], latch)
            if fcfg.level in SF.GT_LEVELS or fcfg.level == "R6_ORACLE_L":
                fcfg = replace(fcfg, level="R6")
        d_rh = PA.mode_in(self.modes.mode, (PA.RECOVER, PA.HOLD))
        if cfg.enforce_recover_hold:
            v_rh, yr_rh = self.motion.recover_hold_command(self.modes.mode, out.p_est, out.yaw, out.subgoal)
            v_des = v_des.clone()
            v_des[:, :2] = torch.where(d_rh[:, None], v_rh[:, :2], v_des[:, :2])
            yaw_rate_des = torch.where(d_rh, yr_rh, yaw_rate_des)
        scan = self.modes.mode == PA.SCAN
        if pc.scan_enable:
            v_des = v_des.clone()
            v_des[:, :2] = torch.where(scan[:, None], torch.zeros_like(v_des[:, :2]), v_des[:, :2])
            yaw_rate_des = torch.where(scan, torch.full_like(yaw_rate_des, PA.scan_rate(pc)), yaw_rate_des)
        sp = v_des[:, :2].norm(dim=-1, keepdim=True)
        v_des = v_des.clone()
        v_des[:, :2] = v_des[:, :2] * torch.clamp(cfg.v_xy_cap_mps / sp.clamp(min=1e-9), max=1.0)
        yaw_rate_des = yaw_rate_des.clamp(-pc.yaw_rate_max, pc.yaw_rate_max)
        mode = self.modes.mode
        trk_mode = PA.mode_in(mode, PA.TRACKING_MODES)
        fin = (mode == PA.FINAL) & latch_enabled
        fx = SF.FilterInputs(t=out.t, p=out.p_est, v=out.v_est, yaw=out.yaw, v_des=v_des,
                             half_fov=self.cam.hfov_rad * 0.5, target_p=self.track.x[:, :3],
                             target_v=self.track.x[:, 3:], target_sigma=self.track.pos_sigma(),
                             target_active=self.track.active & trk_mode & latch_enabled,
                             final_approach=fin, yaw_rate_cmd=yaw_rate_des, sent_cmds_H=self.sent_H,
                             target_keepout_frac=self.modes.keepout_frac)   # None unless the keep-out ramp is on
        lvl = fcfg.level
        if teacher_mask is None and oracle is not None and "teacher_target" in oracle:
            if lvl != "R6_ORACLE" or not fcfg.r6_target_keepout:
                raise ValueError("privileged teacher target requires R6_ORACLE with target keep-out")
            gt = oracle["teacher_target"]
            known = PA.mode_in(mode, (PA.OBSERVE, PA.FINAL)) & self.modes.confirmed
            fx.target_p = torch.where(known[:, None], gt["p"], fx.target_p)
            fx.target_v = torch.where(known[:, None], gt["v"], fx.target_v)
            fx.target_sigma = torch.where(known, torch.zeros_like(fx.target_sigma), fx.target_sigma)
            fx.target_active = known
            fx.final_approach = (mode == PA.FINAL) & known
        if lvl in SF.GT_LEVELS:
            fx.p = oracle["p_true"]
            fx.oracle_scene = oracle["scene"]
            fx.oracle_latency_s = oracle["latency_s"]
        elif lvl in ("R6", "R6_ORACLE_L"):
            fx.grid_map = self.lmap
            fx.map_classes = out.extras.get("cls_filter", out.cls)
            if lvl == "R6_ORACLE_L":
                fx.oracle_latency_s = oracle["latency_s"]
        elif lvl in ("R4", "R5"):
            fx.memory_blocked = out.blocked
            fx.grid_map = self.lmap
        elif lvl == "OFF":
            pass
        else:
            raise ValueError("batched pipeline supports filter levels OFF, R4, R5, R6*, ORACLE*, not %r" % lvl)
        hint = self.mask_hint if teacher_mask is not None else "none"
        need_student = teacher_mask is None or hint != "all"
        need_teacher = teacher_mask is not None and hint != "none"
        if need_student:
            v_cmd, finfo = SF.apply(fcfg, fx)
            if self.filter_hook is not None:
                self.filter_hook(fx, fcfg, v_cmd.clone(), finfo)
        if need_teacher:
            known = oracle["teacher_known"] & self.modes.confirmed & PA.mode_in(mode, (PA.OBSERVE, PA.FINAL))
            gt = oracle["teacher_target"]
            shift = out.p_est - oracle.get("p_true", out.p_est)
            tfx = replace(fx, grid_map=self.lmap, map_classes=out.extras.get("cls_filter", out.cls),
                          target_p=torch.where(known[:, None], gt["p"] + shift, fx.target_p),
                          target_v=torch.where(known[:, None], gt["v"], fx.target_v),
                          target_sigma=torch.where(known, torch.zeros_like(fx.target_sigma), fx.target_sigma),
                          target_active=known | (self.track.active & trk_mode),
                          final_approach=(mode == PA.FINAL) & (known | self.track.active))
            tcfg = SF.teacher_filter_config(fcfg)     # D-2026-12-05-2: teacher F fixes on by default
            tv_cmd, tinfo = SF.apply(tcfg, tfx)
            if self.filter_hook is not None:
                self.filter_hook(tfx, tcfg, tv_cmd.clone(), tinfo)
            if not need_student:
                v_cmd, finfo = tv_cmd, tinfo
            else:
                v_cmd = torch.where(teacher_mask[:, None], tv_cmd, v_cmd)

                def mixed_info(student, expert):
                    merged = {}
                    for key in set(student) | set(expert):
                        a, b = student.get(key), expert.get(key)
                        if isinstance(a, dict) or isinstance(b, dict):
                            merged[key] = mixed_info(a or {}, b or {})
                        elif isinstance(a, torch.Tensor) or isinstance(b, torch.Tensor):
                            a = torch.zeros_like(b) if a is None else a
                            b = torch.zeros_like(a) if b is None else b
                            if a.shape[1:] != b.shape[1:]:
                                # per-candidate R6 detail (the teacher F's candidate set differs, D-2026-12-05-2): no per-env
                                # meaning in a mixed batch; left out (the filter_hook still receives each F's own info)
                                continue
                            mask = teacher_mask.reshape((N,) + (1,) * (a.dim() - 1))
                            merged[key] = torch.where(mask, b, a)
                        else:
                            merged[key] = a if a is not None else b
                    return merged
                finfo = mixed_info(finfo, tinfo)
        v_cmd[:, 2] = cfg.alt_gain * (cfg.alt_ref_m - out.p_est[:, 2])
        self.no_feasible = finfo["reason"] == SF.REASON_NO_FEASIBLE
        self.filter_clear = finfo["nonbrake_feasible"]
        d_override = PA.mode_in(mode, (PA.RECOVER, PA.HOLD))
        finfo["d_override"] = d_override
        finfo["reason_with_d"] = torch.where(d_override & (finfo["reason"] == SF.REASON_NONE),
                                             torch.full_like(finfo["reason"], SF.REASON_RECOVER), finfo["reason"])
        vx, vy = OB._rot_O_to_H(v_cmd[:, 0], v_cmd[:, 1], out.yaw)
        self.prev_cmd_H = torch.stack([vx, vy, v_cmd[:, 2], yaw_rate_des], -1)
        self.sent_H = torch.cat([torch.stack([vx, vy, yaw_rate_des], -1)[:, None], self.sent_H[:, :-1]], 1)
        finfo["v_cmd_H"] = torch.stack([vx, vy, v_cmd[:, 2]], -1)
        finfo["scan"] = scan & torch.full_like(scan, bool(pc.scan_enable))
        finfo["v_des_filtered_in"] = v_des
        finfo["f_intervened"] = finfo["reason"] != SF.REASON_NONE
        finfo["u_f_in"] = torch.cat([v_des[:, :2], v_cmd[:, 2:3], yaw_rate_des[:, None]], -1)
        finfo["u_f_out"] = torch.cat([v_cmd, yaw_rate_des[:, None]], -1)
        finfo["d_scan"] = finfo["scan"]
        finfo["d_latch"] = latch
        finfo["d_recover_hold"] = d_rh
        finfo["d_enforced"] = d_rh & torch.full_like(d_rh, bool(cfg.enforce_recover_hold))
        return v_cmd, yaw_rate_des, finfo


# ---- moving target: one generator per env, CPU state -----------------------------------------------------------------
class _RngDispatch:
    """Stands in for GTRouteTarget._rng: goal draws go to the generator of the env being planned."""

    def __init__(self, owner):
        self.owner = owner
        self.pending_random = None

    def _g(self):
        return self.owner._rngs[self.owner._cur_env]

    def uniform(self, *a, **k):
        return self._g().uniform(*a, **k)

    def choice(self, *a, **k):
        return self._g().choice(*a, **k)

    def random(self, n):
        if self.pending_random is None or len(self.pending_random) != n:
            raise RuntimeError("BatchedRouteTarget.reset must supply the per-env speed draws")
        out, self.pending_random = self.pending_random, None
        return out


class BatchedRouteTarget(MT.GTRouteTarget):
    """GTRouteTarget with per-env numpy generators keyed by (seed, global env id), always on the CPU."""

    def __init__(self, num_envs, cfg=MT.MovingTargetConfig(), seed: int = 0, env_gids=None):
        super().__init__(num_envs, cfg, device="cpu", seed=seed)
        gids = list(range(num_envs)) if env_gids is None else [int(x) for x in env_gids]
        self._rngs = [np.random.default_rng([int(seed) & 0xFFFFFFFF, g, 0x7A11]) for g in gids]
        self._cur_env = 0
        self._rng = _RngDispatch(self)

    def _plan_from(self, e, *a, **k):
        prev, self._cur_env = self._cur_env, e
        try:
            return super()._plan_from(e, *a, **k)
        finally:
            self._cur_env = prev

    def reset_with_speed_u(self, env_ids, p0, bars_xy, bars_half, arena_lo, arena_hi, support, speed_u):
        """reset() with the per-env speed uniforms given (counter RNG, [n] float32 in [0, 1))."""
        self._rng.pending_random = np.asarray(torch.as_tensor(speed_u).detach().cpu().numpy(), dtype=np.float64)
        to_cpu = lambda x: torch.as_tensor(x).detach().cpu()                    # noqa: E731
        return self.reset(to_cpu(env_ids), to_cpu(p0), to_cpu(bars_xy), to_cpu(bars_half), to_cpu(arena_lo),
                          to_cpu(arena_hi), support, generator=None)


# ---- memory-bounded chunk budgets (value-identical: chunking never changes a per-element result) -----------------------
LOS_ELEM_BUDGET = 1 << 24              # OccluderMap2D.los_blocked segment samples per chunk (CPU default 2^21)
SLAB_ELEM_BUDGET = 12_000_000          # safety_filter.slab_distance point x offset elements per chunk

_slab_distance_orig = SF.slab_distance


def slab_distance_budget(slabs, origin, voxel_m, pts_xy, cap_m, outside=None, chunk=2048):
    """SF.slab_distance with the point chunk chosen from an element budget (N x points x offsets)."""
    N = pts_xy.shape[0]
    R = int(math.ceil(cap_m / voxel_m - 1e-9))
    K = (2 * R + 1) ** 2
    ch = max(64, int(SLAB_ELEM_BUDGET // max(1, N * K)))
    return _slab_distance_orig(slabs, origin, voxel_m, pts_xy, cap_m, outside=outside, chunk=ch)


class _SlabBudget:
    """Scoped replacement of SF.slab_distance (the filter and pipeline look it up in the module at call time)."""

    def __enter__(self):
        self.prev = SF.slab_distance
        if SF.slab_distance is _slab_distance_orig:
            SF.slab_distance = slab_distance_budget

    def __exit__(self, *exc):
        SF.slab_distance = self.prev
        return False


def _los_blocked_budget(self, from_xy, to_xy, samples: int = 16, skip_end_m: float = 0.4, max_elems: int = LOS_ELEM_BUDGET):
    execution_limit = getattr(self, 'execution_max_elems', None)
    if execution_limit is not None:
        if type(execution_limit) is not int or execution_limit <= 0:
            raise ValueError('execution_max_elems must be a positive integer')
        budget = min(int(max_elems), execution_limit)
    else:
        budget = max(int(max_elems), LOS_ELEM_BUDGET)
    return B.OccluderMap2D.los_blocked(self, from_xy, to_xy, samples=samples, skip_end_m=skip_end_m,
                                       max_elems=budget)


SyncFreeOccluderMap2D.los_blocked = _los_blocked_budget


def _bp_step(self, frame, build_obs: bool = True):
    with _SlabBudget():
        return PL.VNextPipeline.step(self, frame, build_obs)


def _bp_command(self, out, v_des, yaw_rate_des, allow_latch=True, filter_level=None, oracle=None):
    with _SlabBudget():
        return PL.VNextPipeline.command(self, out, v_des, yaw_rate_des, allow_latch=allow_latch,
                                        filter_level=filter_level, oracle=oracle)


BatchedPipeline.step = _bp_step
BatchedPipeline.command = _bp_command


# ---- teacher: exact GT window occupancy over the bars that can touch the window ---------------------------------------
def gt_window_occupancy_cert(lmap: LM.LocalMap, prims: dict, kmax: int = 64):
    """imitation.teacher.gt_window_occupancy for cylinders, restricted by an exact exclusion certificate: a bar whose
    disc is farther than 1 mm from the window's xy box cannot overlap any cell (every cell lies inside that box, and the
    cell test is dx^2 + dy^2 <= r^2 on the distance to the cell). The remaining bars (at most kmax per env; more sets
    the overflow flag, which the bench raises at its next sync) use the original per-cell formula; the OR over bars is
    a 0/1 matrix product (exact: integer sums <= kmax). Returns (occ [N, X, Y, Z] window order, overflow [N])."""
    from motar_vnext.imitation import teacher as TE
    if prims["kind"] != "cylinder":
        occ, short = TE.gt_window_occupancy(lmap, prims)
        return occ, torch.zeros_like(short)
    X, Y, Z = lmap.cfg.dims
    v = lmap.cfg.voxel_m
    N = lmap.N
    dev = lmap.origin.device
    ax = (lmap.origin[:, 0:1] + torch.arange(X, device=dev)[None, :]).float() * v + 0.5 * v
    ay = (lmap.origin[:, 1:2] + torch.arange(Y, device=dev)[None, :]).float() * v + 0.5 * v
    az = lmap.cfg.z0_m + (torch.arange(Z, device=dev).float() + 0.5) * v
    pxy, r = prims["xy"], prims["r"]
    lox, hix = ax[:, 0] - 0.5 * v, ax[:, -1] + 0.5 * v
    loy, hiy = ay[:, 0] - 0.5 * v, ay[:, -1] + 0.5 * v
    gx = (torch.maximum(lox[:, None] - pxy[..., 0], pxy[..., 0] - hix[:, None])).clamp(min=0.0)
    gy = (torch.maximum(loy[:, None] - pxy[..., 1], pxy[..., 1] - hiy[:, None])).clamp(min=0.0)
    gap = torch.sqrt(gx * gx + gy * gy) - r
    cand = (r > 0) & (gap <= 1e-3)
    overflow = cand.sum(-1) > kmax
    k = min(int(kmax), r.shape[1])
    key = torch.where(cand, gap, torch.full_like(gap, float("inf")))
    idx = torch.topk(key, k, dim=1, largest=False).indices
    g = lambda x: torch.gather(x, 1, idx)                                   # noqa: E731
    ok = g(cand)
    bx, by, br = g(pxy[..., 0]), g(pxy[..., 1]), g(r)
    zl, zh = g(prims["z_lo"]), g(prims["z_hi"])
    zin = (az[None, None, :] + 0.5 * v >= zl[..., None]) & (az[None, None, :] - 0.5 * v <= zh[..., None])   # [N, k, Z]
    dx = ((ax[:, :, None] - bx[:, None, :]).abs() - 0.5 * v).clamp(min=0.0)
    dy = ((ay[:, :, None] - by[:, None, :]).abs() - 0.5 * v).clamp(min=0.0)
    xy_in = ((dx[:, :, None, :] ** 2 + dy[:, None, :, :] ** 2) <= (br ** 2)[:, None, None, :]) & ok[:, None, None, :]
    dt = torch.float16 if dev.type == "cuda" else torch.float32
    occ = torch.bmm(xy_in.reshape(N, X * Y, k).to(dt), zin.to(dt)) > 0.5
    return occ.reshape(N, X, Y, Z), overflow


def batched_teacher_class():
    from motar_vnext.imitation import teacher as TE

    class BatchedTeacher(TE.PrivilegedTeacher):
        """PrivilegedTeacher with gt_window_occupancy_cert (same reach grid; overflow recorded, never truncated)."""

        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self.overflow = torch.zeros(self.N, dtype=torch.bool, device=self.device)

        def reach_grid(self, out, pipe, gt, use_mask):
            fc = pipe.cfg.filter_cfg
            inflate = fc.vehicle_r_m + fc.margin_m
            lmap = pipe.lmap
            k = int(math.ceil(inflate / lmap.cfg.voxel_m - 1e-6))
            kz = int(math.ceil(fc.inflate_z_m / lmap.cfg.voxel_m - 1e-6))
            occ, ovf = gt_window_occupancy_cert(lmap, gt.obstacles(use_mask))
            self.overflow |= ovf & use_mask
            occ = occ & lmap.window_order(lmap.n_obs > 0)
            blk = PL._dilate_bool(occ, k, kz)
            if self.cfg.map_unknown_blocks:
                cls = out.cls
                cls_u = torch.where((cls == LM.OCCUPIED) | (cls == LM.STALE_OCCUPIED), torch.full_like(cls, LM.FREE), cls)
                blk = blk | PL.blocked_grid(lmap, cls_u, inflate, True, free_sphere_centre_O=out.p_est,
                                            free_sphere_r_m=pipe.reach_fs, inflate_z_m=fc.inflate_z_m)
            return blk, torch.zeros(self.N, dtype=torch.bool, device=self.device)
    return BatchedTeacher


# ---- no hidden host syncs: device constants ---------------------------------------------------------------------------
# A small torch.tensor(..., device=cuda) built from Python data is a pageable host-to-device copy followed by a stream
# synchronisation (about 95 per step before this patch, measured with torch.cuda.set_sync_debug_mode). The shared modules
# build such constants on every call. During a batched run they see a torch proxy that builds each constant once per
# device and returns a device-side clone (same values, no host copy); the module files are unchanged.
class _CachedTorch:
    def __init__(self):
        self._cache = {}

    def __getattr__(self, name):
        return getattr(torch, name)

    @staticmethod
    def _on_device(device):
        return device is not None and torch.device(device).type != "cpu"

    def tensor(self, data, *a, **k):
        if isinstance(data, torch.Tensor) or not self._on_device(k.get("device")):
            return torch.tensor(data, *a, **k)
        key = ("tensor", repr(data), repr(a), repr(sorted(k.items(), key=lambda kv: kv[0])))
        t = self._cache.get(key)
        if t is None:
            t = self._cache[key] = torch.tensor(data, *a, **k)
        return t.clone()

    def as_tensor(self, data, dtype=None, device=None):
        if isinstance(data, torch.Tensor) or not self._on_device(device):
            return torch.as_tensor(data, dtype=dtype, device=device)
        if isinstance(data, (bool, int, float)):
            ref = torch.as_tensor(data, dtype=dtype)                      # CPU: the exact dtype / value rule
            return torch.full((), ref.item(), dtype=ref.dtype, device=device)
        key = ("as_tensor", repr(data), repr(dtype), repr(device))
        t = self._cache.get(key)
        if t is None:
            t = self._cache[key] = torch.as_tensor(data, dtype=dtype, device=device)
        return t.clone()


_PROXY = _CachedTorch()


def slab_distance_nosync(slabs, origin, voxel_m, pts_xy, cap_m, outside=None, chunk=2048):
    """safety_filter.slab_distance with the neighbour offsets built on the CPU (the original masks a device tensor with
    a boolean index, a host sync) and an element-budget chunk. Same per-element arithmetic."""
    N, X, Y = slabs[0].shape
    dev = pts_xy.device
    outside = [False] * len(slabs) if outside is None else list(outside)
    R = int(math.ceil(cap_m / voxel_m - 1e-9))
    key = ("slab_off", R, float(voxel_m), float(cap_m), str(dev))
    off = _PROXY._cache.get(key)
    if off is None:
        r = torch.arange(-R, R + 1)
        ox, oy = torch.meshgrid(r, r, indexing="ij")
        ox, oy = ox.reshape(-1), oy.reshape(-1)
        gmin = torch.sqrt(((ox.abs() - 1).clamp(min=0) ** 2 + (oy.abs() - 1).clamp(min=0) ** 2).float()) * voxel_m
        keep = gmin < cap_m
        off = _PROXY._cache[key] = (ox[keep].to(dev, torch.int32), oy[keep].to(dev, torch.int32))
    ox, oy = off                                   # int32 intermediates: same integer values, half the traffic
    org = origin.to(torch.int32)
    K = ox.shape[0]
    chunk = max(64, int(SLAB_ELEM_BUDGET // max(1, N * K)))
    P = pts_xy.shape[1]
    flats = [s.reshape(N, -1) for s in slabs]
    outs = [torch.full((N, P), float(cap_m), device=dev, dtype=pts_xy.dtype) for _ in slabs]
    for c0 in range(0, P, chunk):
        sl = slice(c0, min(P, c0 + chunk))
        px, py = pts_xy[:, sl, 0], pts_xy[:, sl, 1]
        ix = torch.floor(px / voxel_m).to(torch.int32)
        iy = torch.floor(py / voxel_m).to(torch.int32)
        cx = ix[..., None] + ox
        cy = iy[..., None] + oy
        wx = cx - org[:, 0, None, None]
        wy = cy - org[:, 1, None, None]
        inwin = (wx >= 0) & (wx < X) & (wy >= 0) & (wy < Y)
        lin = (wx.clamp(0, X - 1) * Y + wy.clamp(0, Y - 1)).reshape(N, -1).long()
        gx = ((px[..., None] - (cx.to(px.dtype) + 0.5) * voxel_m).abs() - 0.5 * voxel_m).clamp(min=0.0)
        gy = ((py[..., None] - (cy.to(py.dtype) + 0.5) * voxel_m).abs() - 0.5 * voxel_m).clamp(min=0.0)
        d = torch.sqrt(gx * gx + gy * gy)
        for k, fl in enumerate(flats):
            val = fl.gather(1, lin).reshape(d.shape)
            val = torch.where(inwin, val, torch.full_like(val, bool(outside[k])))
            dk = torch.where(val, d, torch.full_like(d, float(cap_m))).amin(-1)
            outs[k][:, sl] = dk.clamp(max=cap_m)
    return outs


class SyncFreeCVTrack(B.CVTrack):
    """CVTrack.correct with H built on the device (the original copies a CPU eye(3) into a CUDA tensor)."""

    def correct(self, t, z, meas_sigma, detected, ray=None, range_sigma=None):
        dev = self.x.device
        z = torch.where(detected[:, None], z, torch.zeros_like(z))
        sig = torch.where(detected, meas_sigma, torch.ones_like(meas_sigma))
        new = detected & ~self.active
        x_new = torch.cat([z, torch.zeros_like(z)], -1)
        P0 = torch.eye(6, device=dev).repeat(self.N, 1, 1)
        H = torch.zeros(3, 6, device=dev)
        H[:, :3] = torch.eye(3, device=dev)
        P = self.P
        R = torch.eye(3, device=dev)[None] * (sig ** 2)[:, None, None]
        if ray is None:
            P0[:, :3, :3] *= (sig ** 2)[:, None, None]
        else:
            u = ray / ray.norm(dim=-1, keepdim=True).clamp(min=1e-9)
            u = torch.where(detected[:, None], u, torch.zeros_like(u))
            s_r = torch.where(detected, range_sigma, sig)
            R = R + (s_r ** 2 - sig ** 2)[:, None, None] * (u[:, :, None] * u[:, None, :])
            P0[:, :3, :3] = R
        S_ = H @ P @ H.T + R
        K = P @ H.T @ torch.linalg.inv_ex(S_)[0]          # inv_ex: same inverse, no host-side singularity check
        innov = z - self.x[:, :3]
        x_upd = self.x + (K @ innov[..., None])[..., 0]
        I = torch.eye(6, device=dev)
        P_upd = (I - K @ H) @ P
        upd = detected & self.active
        self.x = torch.where(new[:, None], x_new, torch.where(upd[:, None], x_upd, self.x))
        self.P = torch.where(new[:, None, None], P0, torch.where(upd[:, None, None], P_upd, self.P))
        self.active = self.active | detected
        self.hits = torch.where(detected, self.hits + 1, self.hits)
        self.t_last = torch.where(detected, torch.full_like(self.t_last, float(t)), self.t_last)


_R_B_C_orig = None


def _R_B_C_cached(self, device=None):
    key = ("R_B_C", float(self.mount_pitch_rad), str(device))
    t = _PROXY._cache.get(key)
    if t is None:
        t = _PROXY._cache[key] = _R_B_C_orig(self, device)
    return t.clone()


class device_constants:
    """Scoped: torch proxy in the shared modules, sync-free slab distance, cached camera mount rotation. CUDA only
    (on the CPU nothing is replaced)."""

    MODULES = ("motar_vnext.realism", "motar_vnext.safety_filter", "motar_vnext.geometry", "motar_vnext.pipeline",
               "motar_vnext.obs_builder", "motar_vnext.detector_emulator", "motar_vnext.planner_a",
               "motar_vnext.belief", "motar_vnext.local_map", "motar_vnext.outcome_reward",
               "motar_vnext.imitation.teacher", "motar_vnext.imitation.privilege", "motar_vnext.imitation.actions")

    def __init__(self, device):
        self.on = torch.device(device).type == "cuda"

    def __enter__(self):
        global _R_B_C_orig
        if not self.on:
            return self
        import importlib
        from motar_vnext import geometry as G
        self._saved = []
        for name in self.MODULES:
            m = importlib.import_module(name)
            self._saved.append((m, "torch", m.torch))
            m.torch = _PROXY
        self._saved.append((SF, "slab_distance", SF.slab_distance))
        SF.slab_distance = slab_distance_nosync
        _R_B_C_orig = _R_B_C_orig or G.PinholeCamera.R_B_C
        self._saved.append((G.PinholeCamera, "R_B_C", G.PinholeCamera.R_B_C))
        G.PinholeCamera.R_B_C = _R_B_C_cached
        return self

    def __exit__(self, *exc):
        if self.on:
            for obj, name, val in reversed(self._saved):
                setattr(obj, name, val)
        return False
