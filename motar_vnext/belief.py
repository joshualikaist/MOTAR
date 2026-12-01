"""Hidden-drone presence belief (spec 6 TargetBelief) and a constant-velocity track (spec 6 ObjectEstimate).

Belief: a coarse 2-D grid over the search region in O (the drone flies in a known altitude band). Updated only from
deployable signals: the depth image decides whether a cell was actually in view and unoccluded; a detector miss there
lowers the cell's probability by (1 - p_detect) (negative information); a detection collapses the belief onto the
track. Motion is a conservative four-neighbour Markov model, bounded by measured occluders. Its nominal jump-distance
rate is the target's speed bound; coarse cell jumps are NOT a hard continuous-time reachable-set bound.
No ground truth is read (the observation contract); GT is used only by the bench for metrics.

Isaac port stage 1 (2026-11-30, docs/evidence/vnext_2026-11-30/07_isaac_port_plan.md): `seen_cells` works on a
detection-range window of cells instead of the whole arena, `OccluderMap2D.los_blocked` is batched with a bounded
transient, `CVTrack.correct` has no host synchronisation, and camera projections are element-wise (no einsum: rl_games
enables TF32, under which a GPU matmul/einsum loses precision). Equivalence with the previous implementation is tested in
tests/test_vnext_pipeline.py.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

import torch
import torch.nn.functional as F


@dataclass(frozen=True)
class BeliefConfig:
    half_extent_m: float = 20.0
    cell_m: float = 1.0
    alt_m: float = 1.5                 # assumed altitude band centre of the hidden drone
    p_detect: float = 0.85             # detector hit probability in view and in range [UNKNOWN for the real detector]
    det_range_m: float = 10.0
    occlusion_tol_m: float = 0.5       # a cell counts as unoccluded if the measured depth reaches within this of it
    drone_speed_bound_mps: float = 1.5 # moving target 1.0-1.5 m/s (D-2026-12-01-5, 2026-12-02); 0 = hovering (pre-2026-12-02)


class PresenceBelief:
    def __init__(self, num_envs: int, cfg: BeliefConfig = BeliefConfig(), device=None):
        self.cfg, self.N = cfg, num_envs
        n = int(round(2 * cfg.half_extent_m / cfg.cell_m))
        self.n = n
        c = (torch.arange(n, device=device).float() + 0.5) * cfg.cell_m - cfg.half_extent_m
        gx, gy = torch.meshgrid(c, c, indexing="ij")
        self.centres = torch.stack([gx, gy, torch.full_like(gx, cfg.alt_m)], -1).reshape(-1, 3)   # [Cn, 3]
        self.logp = torch.zeros(num_envs, n * n, device=device)
        self.region = torch.ones(num_envs, n * n, dtype=torch.bool, device=device)
        # Undirected cardinal edges: no diagonal shortcut through obstacle corners.
        grid = torch.arange(n * n, device=device).reshape(n, n)
        self._edge_a = torch.cat([grid[:-1, :].reshape(-1), grid[:, :-1].reshape(-1)])
        self._edge_b = torch.cat([grid[1:, :].reshape(-1), grid[:, 1:].reshape(-1)])

    def reset(self, env_ids, exclude_xy=None, exclude_r_m: float = 1.0):
        """Uniform prior excluding cells within exclude_r of exclude_xy [len, 2] (e.g. the start).
        For a moving target this is initial evidence only: it may later return to the start. Zero-motion historical
        replays retain the original permanent region exclusion.
        """
        self.region[env_ids] = True
        prior_region = self.region[env_ids]
        if exclude_xy is not None:
            d = (self.centres[None, :, :2] - exclude_xy[:, None, :]).norm(dim=-1)
            prior_region = d > exclude_r_m
            if self.cfg.drone_speed_bound_mps <= 0:
                self.region[env_ids] = prior_region
        self.logp[env_ids] = torch.where(prior_region, torch.zeros_like(self.logp[env_ids]),
                                         torch.full_like(self.logp[env_ids], -1e9))
        self._normalise(env_ids)
        if hasattr(self, "last_seen"):
            self.last_seen[env_ids] = False

    def _normalise(self, env_ids=None):
        lp = self.logp if env_ids is None else self.logp[env_ids]
        lp = lp - torch.logsumexp(lp, dim=-1, keepdim=True)
        if env_ids is None:
            self.logp = lp
        else:
            self.logp[env_ids] = lp

    def prob(self):
        return self.logp.exp()

    def window_cells(self, origin_xy: torch.Tensor, radius_m: float):
        """Flat indices [N, Wn] of the square cell window around origin_xy [N, 2] that holds every cell whose centre is
        within radius_m in xy, and its in-grid mask [N, Wn]. Out-of-grid entries point at index n*n (a dummy slot)."""
        n, c, h = self.n, self.cfg.cell_m, self.cfg.half_extent_m
        R = int(math.ceil(radius_m / c)) + 1
        d = torch.arange(-R, R + 1, device=origin_xy.device)
        ci = torch.floor((origin_xy[:, 0] + h) / c).long()
        cj = torch.floor((origin_xy[:, 1] + h) / c).long()
        ii = ci[:, None, None] + d[None, :, None]
        jj = cj[:, None, None] + d[None, None, :]
        ingrid = ((ii >= 0) & (ii < n) & (jj >= 0) & (jj < n)).reshape(origin_xy.shape[0], -1)
        flat = (ii * n + jj).reshape(origin_xy.shape[0], -1)
        flat = torch.where(ingrid, flat, torch.full_like(flat, n * n))
        return flat, ingrid

    def seen_cells(self, cam, origin_O, R_O_C, depth_z, depth_valid, los_clear_if_invalid=None, occluder=None):
        """[N, Cn] cells that were in view, in detection range and not occluded according to the MEASURED depth.
        Where the depth pixel is invalid (stereo failure or no return), the cell counts as unoccluded only if there is
        no measured surface on the line of sight in the occluder map: either given as los_clear_if_invalid [N, Cn] or
        computed here for the window cells only from `occluder` (an OccluderMap2D); the RGB detector's miss is then
        still negative information.

        Only the cells of a detection-range window around the camera are evaluated (every other cell is beyond
        det_range_m, so not seen); memory is O(N * window) instead of O(N * arena). The camera projection is
        element-wise (R^T rel without einsum)."""
        N = depth_z.shape[0]
        dev = depth_z.device
        flat, ingrid = self.window_cells(origin_O[:, :2], self.cfg.det_range_m)            # [N, Wn]
        cpad = torch.cat([self.centres, torch.zeros(1, 3, device=self.centres.device)], 0)  # dummy slot n*n
        cen = cpad[flat]                                                                    # [N, Wn, 3]
        rel = cen - origin_O[:, None, :]
        rx, ry, rz = rel.unbind(-1)
        pc = [R_O_C[:, 0, i, None] * rx + R_O_C[:, 1, i, None] * ry + R_O_C[:, 2, i, None] * rz for i in range(3)]
        z = pc[2]
        u = cam.fx * pc[0] / z.clamp(min=1e-6) + cam.cx
        v = cam.fy * pc[1] / z.clamp(min=1e-6) + cam.cy
        inimg = (z > 0.1) & (u >= 0) & (u <= cam.width - 1) & (v >= 0) & (v <= cam.height - 1)
        dist = rel.norm(dim=-1)
        inrange = dist <= self.cfg.det_range_m
        ui, vi = u.round().long().clamp(0, cam.width - 1), v.round().long().clamp(0, cam.height - 1)
        env = torch.arange(N, device=dev)[:, None].expand_as(ui)
        dz = depth_z[env, vi, ui]
        dv = depth_valid[env, vi, ui]
        unocc = dv & (dz >= z - self.cfg.occlusion_tol_m)
        if los_clear_if_invalid is not None:
            lc = torch.cat([los_clear_if_invalid, torch.zeros(N, 1, dtype=torch.bool, device=dev)], 1)
            unocc = unocc | (~dv & torch.gather(lc, 1, flat))
        elif occluder is not None:
            clear = ~occluder.los_blocked(origin_O[:, None, :2], cen[..., :2])[:, 0]
            unocc = unocc | (~dv & clear)
        seen_w = inimg & inrange & unocc & ingrid
        out = torch.zeros(N, self.n * self.n + 1, dtype=torch.bool, device=dev)
        out.scatter_(1, flat, seen_w)                       # in-grid indices are unique; out-of-grid go to the dummy
        return out[:, :-1]

    def update(self, seen, detected, dt: float, occluder=None):
        """Negative detector evidence, then measured-obstacle-bounded motion.

        Each substep attempts a cardinal jump with probability speed * dt / cell_m, uniformly among four directions.
        Blocked edges, excluded cells and arena boundaries retain that direction's mass at the source. Unknown space
        remains traversable: ONLY OccluderMap2D's measured hits constrain the graph (no GT or predicted occupancy).
        Fine map cells intersecting a centre-to-centre segment block its edge, even if neither coarse centre is hit.
        This is an approximate coarse Markov model, not learned motion or a hard continuous reachable bound: even a
        small dt permits a one-cell jump. Substeps avoid clipping the nominal motion rate for dt > cell_m / speed.
        """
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
            degree = torch.zeros_like(p).scatter_add_(1, ai, allowed.float()).scatter_add_(1, bi, allowed.float())
            stay = 1.0 - degree * weight
            for _ in range(steps):
                ab = p[:, a] * allowed * weight
                ba = p[:, b] * allowed * weight
                incoming = torch.zeros_like(p).scatter_add_(1, bi, ab).scatter_add_(1, ai, ba)
                p = p * stay + incoming
            # Do not floor positive support: an epsilon floor would seed probability across a sealed wall.
            self.logp = torch.where(self.region, torch.log(p), torch.full_like(p, -1e9))
        self._normalise()

    def collapse_to(self, env_mask, p_xy, sigma_m: float):
        """After detection: Gaussian around the track. This measurement initialisation can seed support on either
        side of measured walls; only subsequent motion transport is obstacle bounded (also true of reseed).
        """
        d2 = ((self.centres[None, :, :2] - p_xy[:, None, :]) ** 2).sum(-1)
        lp = -0.5 * d2 / max(1e-6, sigma_m) ** 2
        lp = torch.where(self.region, lp, torch.full_like(lp, -1e9))
        self.logp = torch.where(env_mask[:, None], lp, self.logp)
        self._normalise()

    def reseed(self, env_mask, p_xy, sigma_m):
        """Belief of the masked envs := Gaussian around p_xy [N, 2] with per-env sigma_m [N] (or a float), restricted to
        the region and normalised. Other envs are left bit-identical (no renormalisation), and there is no host sync
        (spec 21.5 RE_SEARCH: sigma = 1 m + 0.5 m/s x elapsed)."""
        sig = torch.as_tensor(sigma_m, dtype=self.logp.dtype, device=self.logp.device)
        sig = sig.expand(self.N) if sig.dim() == 0 else sig
        d2 = ((self.centres[None, :, :2] - p_xy[:, None, :]) ** 2).sum(-1)
        lp = -0.5 * d2 / sig.clamp(min=1e-6)[:, None] ** 2
        lp = torch.where(self.region, lp, torch.full_like(lp, -1e9))
        lp = lp - torch.logsumexp(lp, dim=-1, keepdim=True)
        self.logp = torch.where(env_mask[:, None], lp, self.logp)

    def pooled(self, pool_m: float = 1.0):
        """(prob [N, m*m], centres_xy [m*m, 2], last_seen [N, m*m] or None) on a grid of pool_m cells (sum of the
        probability, any-seen). Identity (the same tensors) when cell_m >= pool_m, so the 1 m default changes nothing."""
        k = int(round(pool_m / self.cfg.cell_m))
        seen = getattr(self, "last_seen", None)
        if k <= 1:
            return self.prob(), self.centres[:, :2], seen
        if self.n % k:
            raise ValueError("belief grid %d is not divisible by the pool factor %d" % (self.n, k))
        m = self.n // k
        p = F.avg_pool2d(self.prob().view(self.N, 1, self.n, self.n), k, stride=k).view(self.N, -1) * (k * k)
        c = (torch.arange(m, device=self.centres.device).float() + 0.5) * (k * self.cfg.cell_m) - self.cfg.half_extent_m
        gx, gy = torch.meshgrid(c, c, indexing="ij")
        cxy = torch.stack([gx, gy], -1).reshape(-1, 2)
        if seen is not None:
            seen = F.max_pool2d(seen.float().view(self.N, 1, self.n, self.n), k, stride=k).view(self.N, -1) > 0.5
        return p, cxy, seen


class CVTrack:
    """Batched constant-velocity Kalman filter of the drone position (O). Detection confidence is NOT the position
    covariance (spec 6 ObjectEstimate): existence is a separate counter."""

    def __init__(self, num_envs: int, dt: float, q_acc: float = 0.5, device=None):
        self.N, self.dt = num_envs, dt
        self.x = torch.zeros(num_envs, 6, device=device)
        self.P = torch.eye(6, device=device).repeat(num_envs, 1, 1) * 100.0
        self.active = torch.zeros(num_envs, dtype=torch.bool, device=device)
        self.hits = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.t_last = torch.full((num_envs,), -1e9, device=device)
        F_ = torch.eye(6, device=device)
        F_[0, 3] = F_[1, 4] = F_[2, 5] = dt
        self.F = F_
        G = torch.zeros(6, 3, device=device)
        G[:3] = torch.eye(3) * 0.5 * dt * dt
        G[3:] = torch.eye(3) * dt
        self.Q = G @ G.T * q_acc ** 2

    def reset(self, env_ids):
        self.x[env_ids] = 0
        self.P[env_ids] = torch.eye(6, device=self.x.device) * 100.0
        self.active[env_ids] = False
        self.hits[env_ids] = 0
        self.t_last[env_ids] = -1e9

    def predict(self):
        self.x = self.x @ self.F.T
        self.P = self.F @ self.P @ self.F.T + self.Q

    def correct(self, t: float, z, meas_sigma, detected, ray=None, range_sigma=None):
        """z [N, 3] measured position; meas_sigma [N] isotropic std; detected [N].

        Ray-aligned measurement covariance (optional; 2026-12-01, B0 results review: with R = sigma^2 I and the
        axis-separable CV model the x-y covariance stays exactly 0, so the actor's track_corr_xy was constant): with
        ray [N, 3] (the camera-to-measurement direction in O; normalised here) and range_sigma [N], meas_sigma is the
        std ACROSS the ray and range_sigma the std ALONG it, R = s_b^2 I + (s_r^2 - s_b^2) u u^T (= Rot diag(s_r^2,
        s_b^2, s_b^2) Rot^T), also used as the position block of a new track's covariance. range_sigma == meas_sigma
        gives exactly the isotropic update (equivalence test in tests/test_vnext_c1_prereqs.py).

        No host synchronisation: the initialisation and the Kalman update are computed for every env and selected with
        torch.where (the per-matrix arithmetic is the same as the previous masked-subset version; equivalence test in
        tests/test_vnext_pipeline.py). Envs without a detection may carry any finite z / sigma > 0; they are unchanged.
        Matmuls here are 3x3/6x6: run with TF32 off on the GPU (pipeline.tf32_disabled)."""
        dev = self.x.device
        z = torch.where(detected[:, None], z, torch.zeros_like(z))
        sig = torch.where(detected, meas_sigma, torch.ones_like(meas_sigma))
        new = detected & ~self.active
        x_new = torch.cat([z, torch.zeros_like(z)], -1)
        P0 = torch.eye(6, device=dev).repeat(self.N, 1, 1)
        H = torch.zeros(3, 6, device=dev)
        H[:, :3] = torch.eye(3)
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
        S = H @ P @ H.T + R
        K = P @ H.T @ torch.linalg.inv(S)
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

    def expire(self, t: float, memory_s: float):
        gone = self.active & ((float(t) - self.t_last) > memory_s)
        self.active = self.active & ~gone
        self.hits = torch.where(gone, torch.zeros_like(self.hits), self.hits)
        return gone

    def pos_sigma(self):
        return torch.sqrt(torch.diagonal(self.P[:, :3, :3], dim1=-2, dim2=-1).mean(-1).clamp(min=0))


class OccluderMap2D:
    """Arena-scale 2-D map of measured surfaces for search line-of-sight and presence motion.
    Safety decisions never read it (they use the fine LocalMap). Filled from VALID depth hits
    in an altitude band; the target's own pixels are excluded by the caller's mask."""

    def __init__(self, num_envs: int, half_extent_m: float = 20.0, cell_m: float = 0.25, z_band=(0.5, 2.5),
                 max_range_m: float = 10.0, device=None):
        self.N, self.h, self.c, self.zb, self.rmax = num_envs, half_extent_m, cell_m, z_band, max_range_m
        self.n = int(round(2 * half_extent_m / cell_m))
        self.occ = torch.zeros(num_envs, self.n * self.n, dtype=torch.bool, device=device)

    def reset(self, env_ids):
        self.occ[env_ids] = False

    def _idx(self, xy):
        ij = torch.floor((xy + self.h) / self.c).long()
        inside = ((ij >= 0) & (ij < self.n)).all(-1)
        ij = ij.clamp(0, self.n - 1)
        return ij[..., 0] * self.n + ij[..., 1], inside

    def update(self, origin_O, dirs_O, range_m, valid):
        pts = origin_O[:, None, :] + dirs_O * range_m[..., None]
        ok = valid & (range_m <= self.rmax) & (pts[..., 2] >= self.zb[0]) & (pts[..., 2] <= self.zb[1])
        idx, inside = self._idx(pts[..., :2])
        ok = ok & inside
        env = torch.arange(self.N, device=pts.device)[:, None].expand_as(idx)
        flat = (env * self.n * self.n + idx)[ok]
        occ = self.occ.view(-1)
        occ[flat] = True

    def cardinal_segments_blocked(self, from_xy, to_xy):
        """Shared cardinal segments [E, 2] -> measured barriers [N, E], with no endpoint skip.

        A summed-area table queries every fine cell touched by each segment's thin axis-aligned bounding box. The
        small margin includes both sides of a fine-cell boundary, conservatively closing corner touches. Unlike a
        fixed LOS sample count or coarse centre occupancy, a one-cell-thick measured wall cannot disappear between
        belief centres. The caller supplies cardinal edges; diagonal AABBs would be conservative overestimates.
        Outside this map is unknown, so only the clipped, overlapping fine cells constrain motion. Memory is
        O(N * map_cells + N * E), independent of segment length; no tensor scalar is copied to the host.
        """
        eps = self.c * 1e-4
        lo = torch.floor((torch.minimum(from_xy, to_xy) - eps + self.h) / self.c).long()
        hi = torch.floor((torch.maximum(from_xy, to_xy) + eps + self.h) / self.c).long()
        overlap = ((hi >= 0) & (lo < self.n)).all(-1)
        lo, hi = lo.clamp(0, self.n - 1), hi.clamp(0, self.n - 1) + 1
        # int32 is sufficient: an arena table contains at most n*n occupied cells.
        table = self.occ.reshape(self.N, self.n, self.n).cumsum(1, dtype=torch.int32).cumsum(2, dtype=torch.int32)
        table = F.pad(table, (1, 0, 1, 0))
        hits = table[:, hi[:, 0], hi[:, 1]] - table[:, lo[:, 0], hi[:, 1]] \
            - table[:, hi[:, 0], lo[:, 1]] + table[:, lo[:, 0], lo[:, 1]]
        return (hits > 0) & overlap[None]

    def los_blocked(self, from_xy, to_xy, samples: int = 16, skip_end_m: float = 0.4, max_elems: int = 1 << 21):
        """from_xy [N, Pc, 2], to_xy [Cn, 2] (shared) or [N, Cn, 2] (per env) -> [N, Pc, Cn] True if a measured surface
        lies on the segment (the last skip_end_m before the cell is ignored so the target's own surface does not block
        it).

        Batched over viewpoints and cells; the transient is bounded by chunking so that one chunk holds at most
        max_elems segment samples (~40 bytes each, ~80 MB at the default). The chunk count depends on shapes only (no
        host sync). Same sample points and arithmetic as the previous per-viewpoint loop, so the result is identical
        (tests/test_vnext_pipeline.py). A 2-D DDA (exact cell traversal) is the Warp-kernel option for stage 2."""
        N, Pc, _ = from_xy.shape
        per_env = to_xy.dim() == 3
        Cn = to_xy.shape[-2]
        S = int(samples)
        dev = from_xy.device
        fr = (torch.arange(S, device=dev).float() + 0.5) / S
        out = torch.empty(N, Pc, Cn, dtype=torch.bool, device=dev)
        cn_chunk = max(1, min(Cn, max_elems // max(1, N * S)))
        pc_chunk = max(1, min(Pc, max_elems // max(1, N * S * cn_chunk)))
        occ = self.occ.view(-1)
        base = (torch.arange(N, device=dev) * (self.n * self.n))[:, None, None, None]
        for p0 in range(0, Pc, pc_chunk):
            p1 = min(Pc, p0 + pc_chunk)
            a = from_xy[:, p0:p1, None, None, :]                                       # [N, p, 1, 1, 2]
            for c0 in range(0, Cn, cn_chunk):
                c1 = min(Cn, c0 + cn_chunk)
                b = to_xy[:, None, c0:c1, None, :] if per_env else to_xy[None, None, c0:c1, None, :]
                seg = a + (b - a) * fr[None, None, None, :, None]                      # [N, p, c, S, 2]
                L = (b[..., 0, :] - a[..., 0, :]).norm(dim=-1)                        # [N, p, c]
                keep = fr * L[..., None] < (L[..., None] - skip_end_m)
                idx, inside = self._idx(seg)
                hit = occ[(base + idx).reshape(-1)].reshape(idx.shape)
                out[:, p0:p1, c0:c1] = (hit & inside & keep).any(-1)
        return out
