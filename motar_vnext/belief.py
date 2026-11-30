"""Hidden-drone presence belief (spec 6 TargetBelief) and a constant-velocity track (spec 6 ObjectEstimate).

Belief: a coarse 2-D grid over the search region in O (the drone flies in a known altitude band). Updated only from
deployable signals: the depth image decides whether a cell was actually in view and unoccluded; a detector miss there
lowers the cell's probability by (1 - p_detect) (negative information); a detection collapses the belief onto the
track. Invalid depth gives no evidence (the cell is not counted as seen). Motion is a diffusion with a speed bound.
No ground truth is read (the observation contract); GT is used only by the bench for metrics.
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
    drone_speed_bound_mps: float = 0.0 # 0 = hovering target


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

    def reset(self, env_ids, exclude_xy=None, exclude_r_m: float = 1.0):
        """Uniform prior over the region; cells within exclude_r of exclude_xy [len, 2] (e.g. the start) excluded."""
        self.region[env_ids] = True
        if exclude_xy is not None:
            d = (self.centres[None, :, :2] - exclude_xy[:, None, :]).norm(dim=-1)
            self.region[env_ids] = d > exclude_r_m
        self.logp[env_ids] = torch.where(self.region[env_ids], torch.zeros_like(self.logp[env_ids]),
                                         torch.full_like(self.logp[env_ids], -1e9))
        self._normalise(env_ids)

    def _normalise(self, env_ids=None):
        lp = self.logp if env_ids is None else self.logp[env_ids]
        lp = lp - torch.logsumexp(lp, dim=-1, keepdim=True)
        if env_ids is None:
            self.logp = lp
        else:
            self.logp[env_ids] = lp

    def prob(self):
        return self.logp.exp()

    def seen_cells(self, cam, origin_O, R_O_C, depth_z, depth_valid, los_clear_if_invalid=None):
        """[N, Cn] cells that were in view, in detection range and not occluded according to the MEASURED depth.
        Where the depth pixel is invalid (stereo failure or no return), the cell counts as unoccluded only if
        los_clear_if_invalid [N, Cn] (no measured surface on the line of sight in the occluder map) says so; the RGB
        detector's miss is then still negative information."""
        rel = self.centres[None] - origin_O[:, None, :]                            # [N, Cn, 3]
        pc = torch.einsum("nji,ncj->nci", R_O_C, rel)                              # camera frame (R^T rel)
        z = pc[..., 2]
        u = cam.fx * pc[..., 0] / z.clamp(min=1e-6) + cam.cx
        v = cam.fy * pc[..., 1] / z.clamp(min=1e-6) + cam.cy
        inimg = (z > 0.1) & (u >= 0) & (u <= cam.width - 1) & (v >= 0) & (v <= cam.height - 1)
        dist = rel.norm(dim=-1)
        inrange = dist <= self.cfg.det_range_m
        ui, vi = u.round().long().clamp(0, cam.width - 1), v.round().long().clamp(0, cam.height - 1)
        N = depth_z.shape[0]
        env = torch.arange(N, device=depth_z.device)[:, None].expand_as(ui)
        dz = depth_z[env, vi, ui]
        dv = depth_valid[env, vi, ui]
        unocc = dv & (dz >= z - self.cfg.occlusion_tol_m)
        if los_clear_if_invalid is not None:
            unocc = unocc | (~dv & los_clear_if_invalid)
        return inimg & inrange & unocc

    def update(self, seen, detected, dt: float):
        """Negative information on seen cells without a detection; diffusion for a moving drone."""
        self.last_seen = seen
        miss = math.log(max(1e-6, 1.0 - self.cfg.p_detect))
        upd = seen & ~detected[:, None]
        self.logp = self.logp + upd.float() * miss
        if self.cfg.drone_speed_bound_mps > 0:
            alpha = min(1.0, self.cfg.drone_speed_bound_mps * dt / self.cfg.cell_m)
            p = self.prob().view(self.N, 1, self.n, self.n)
            blur = F.avg_pool2d(F.pad(p, (1, 1, 1, 1), mode="replicate"), 3, stride=1)
            p = ((1 - alpha) * p + alpha * blur).view(self.N, -1)
            self.logp = torch.where(self.region, torch.log(p.clamp(min=1e-30)), torch.full_like(p, -1e9))
        self._normalise()

    def collapse_to(self, env_mask, p_xy, sigma_m: float):
        """After a confirmed detection: belief = Gaussian around the track (used for RE-SEARCH after a loss)."""
        d2 = ((self.centres[None, :, :2] - p_xy[:, None, :]) ** 2).sum(-1)
        lp = -0.5 * d2 / max(1e-6, sigma_m) ** 2
        lp = torch.where(self.region, lp, torch.full_like(lp, -1e9))
        self.logp = torch.where(env_mask[:, None], lp, self.logp)
        self._normalise()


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

    def correct(self, t: float, z, meas_sigma, detected):
        """z [N, 3] measured position; meas_sigma [N] isotropic std; detected [N]."""
        new = detected & ~self.active
        self.x[new, :3] = z[new]
        self.x[new, 3:] = 0
        P0 = torch.eye(6, device=self.x.device).repeat(int(new.sum()), 1, 1)
        P0[:, :3, :3] *= (meas_sigma[new] ** 2)[:, None, None]
        P0[:, 3:, 3:] *= 1.0
        self.P[new] = P0
        upd = detected & self.active
        if bool(upd.any()):
            H = torch.zeros(3, 6, device=self.x.device)
            H[:, :3] = torch.eye(3)
            P = self.P[upd]
            R = torch.eye(3, device=self.x.device)[None] * (meas_sigma[upd] ** 2)[:, None, None]
            S = H @ P @ H.T + R
            K = P @ H.T @ torch.linalg.inv(S)
            innov = z[upd] - self.x[upd, :3]
            self.x[upd] = self.x[upd] + (K @ innov[..., None])[..., 0]
            I = torch.eye(6, device=self.x.device)
            self.P[upd] = (I - K @ H) @ P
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
    """Arena-scale coarse 2-D map of measured surfaces, used ONLY for line-of-sight reasoning in search (which belief
    cells a viewpoint can see). Safety decisions never read it (they use the fine LocalMap). Filled from VALID depth hits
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

    def los_blocked(self, from_xy, to_xy, samples: int = 16, skip_end_m: float = 0.4):
        """from_xy [N, Pc, 2], to_xy [Cn, 2] -> [N, Pc, Cn] True if a measured surface lies on the segment (the last
        skip_end_m before the cell is ignored so the target's own surface does not block it)."""
        N, Pc, _ = from_xy.shape
        Cn = to_xy.shape[0]
        fr = (torch.arange(samples, device=from_xy.device).float() + 0.5) / samples
        out = torch.zeros(N, Pc, Cn, dtype=torch.bool, device=from_xy.device)
        for k in range(Pc):
            a = from_xy[:, k, None, None, :]                                           # [N, 1, 1, 2]
            seg = a + (to_xy[None, :, None, :] - a) * fr[None, None, :, None]            # [N, Cn, S, 2]
            L = (to_xy[None, :, :] - from_xy[:, k, None, :]).norm(dim=-1)               # [N, Cn]
            keep = fr[None, None, :] * L[..., None] < (L[..., None] - skip_end_m)
            idx, inside = self._idx(seg)
            env = torch.arange(N, device=seg.device)[:, None, None].expand_as(idx)
            hit = self.occ.view(-1)[(env * self.n * self.n + idx).reshape(-1)].reshape(idx.shape)
            out[:, k] = (hit & inside & keep).any(-1)
        return out
