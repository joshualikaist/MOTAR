"""Batched robot-centred ring-buffer voxel map (spec section 7; module C of structure R).

Design (spec 7, items 1-10):
- Axes parallel to O, horizontal window centred on the vehicle and moved in integer voxel steps through modular
  indexing (Usenko et al. IROS 2017 circular buffer): no resampling, no copy on recentre. The vertical band is fixed
  in O (z0 .. z0 + Z*voxel).
- Per voxel: clamped log-odds (OctoMap-style clamp keeps the cell updatable), time of the last observation, an
  observation count and evidence flags. MEASURED_PASS / MEASURED_HIT come only from VALID depth.
- Invalid depth NEVER clears space (spec 7-4; the S3-W pipeline reads invalid as free, evidence/03 Q5).
- Per frame, a voxel is updated once: occupied evidence wins over free evidence (no bias from ray count).
- Classes: UNKNOWN (never observed or uncertain), FREE, OCCUPIED, STALE_FREE, STALE_OCCUPIED (age > tau_trust).
- Pixels inside a dynamic-object mask do not write occupancy to this static layer (spec 7-9); the free space in front
  of them is still integrated.
- Predicted evidence (spec 8) is never written here.
Everything is torch, batched over N environments, CPU or CUDA.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

import torch
import torch.nn.functional as F

UNKNOWN, FREE, OCCUPIED, STALE_OCCUPIED, STALE_FREE = 0, 1, 2, 3, 4
EV_PASS, EV_HIT = 1, 2


@dataclass(frozen=True)
class MapConfig:
    voxel_m: float = 0.10
    dims: tuple = (64, 64, 24)          # X, Y, Z (spec 7.7 candidate M-a)
    z0_m: float = 0.0                   # bottom of the vertical band in O
    l_hit: float = 0.85                 # log-odds increments (OctoMap defaults 0.7 / 0.4 probabilities)
    l_miss: float = -0.4
    l_min: float = -2.0                 # clamp ~ [0.12, 0.88]
    l_max: float = 3.5
    t_occ: float = 0.85                 # class thresholds on log-odds
    t_free: float = -0.4
    tau_trust_s: float = 10.0           # spec 21.4 (was 5 s: shorter than one 360 deg turn at 60 deg/s = 6 s)
    step_frac: float = 0.5              # ray-march step as a fraction of the voxel size

    @property
    def extent_m(self):
        return tuple(d * self.voxel_m for d in self.dims)


class LocalMap:
    def __init__(self, num_envs: int, cfg: MapConfig = MapConfig(), device=None):
        self.cfg, self.N, self.device = cfg, int(num_envs), device
        X, Y, Z = cfg.dims
        self.log_odds = torch.zeros(self.N, X, Y, Z, device=device)
        self.last_obs_t = torch.full((self.N, X, Y, Z), -1e9, device=device)
        self.n_obs = torch.zeros(self.N, X, Y, Z, dtype=torch.uint8, device=device)
        self.evidence = torch.zeros(self.N, X, Y, Z, dtype=torch.uint8, device=device)
        self.origin = torch.zeros(self.N, 2, dtype=torch.long, device=device)   # world voxel index of window corner
        self.epoch = torch.zeros(self.N, dtype=torch.long, device=device)
        self._initialised = torch.zeros(self.N, dtype=torch.bool, device=device)

    # ---- indexing ---------------------------------------------------------------------------------------------
    def world_index(self, p_O: torch.Tensor):
        """World voxel indices (ix, iy, iz) of points [..., 3]."""
        v = self.cfg.voxel_m
        ix = torch.floor(p_O[..., 0] / v).long()
        iy = torch.floor(p_O[..., 1] / v).long()
        iz = torch.floor((p_O[..., 2] - self.cfg.z0_m) / v).long()
        return ix, iy, iz

    def _in_window(self, ix, iy, iz, env_shape_origin):
        X, Y, Z = self.cfg.dims
        ox, oy = env_shape_origin[..., 0], env_shape_origin[..., 1]
        return (ix >= ox) & (ix < ox + X) & (iy >= oy) & (iy < oy + Y) & (iz >= 0) & (iz < Z)

    def _flat(self, env, ix, iy, iz):
        X, Y, Z = self.cfg.dims
        bx, by = torch.remainder(ix, X), torch.remainder(iy, Y)
        return ((env * X + bx) * Y + by) * Z + iz

    # ---- reset / recentre ---------------------------------------------------------------------------------------
    def reset(self, env_ids: torch.Tensor, p_O: torch.Tensor):
        """Everything UNKNOWN for env_ids, window centred on p_O [len(env_ids), 3]; epoch + 1 (spec 7-8)."""
        X, Y, _ = self.cfg.dims
        for t in (self.log_odds, self.n_obs, self.evidence):
            t[env_ids] = 0
        self.last_obs_t[env_ids] = -1e9
        ix, iy, _ = self.world_index(p_O)
        self.origin[env_ids, 0] = ix - X // 2
        self.origin[env_ids, 1] = iy - Y // 2
        self.epoch[env_ids] += 1
        self._initialised[env_ids] = True

    def recentre(self, p_O: torch.Tensor):
        """Move every window so the vehicle (p_O [N, 3]) is at its centre; cells that enter the window are cleared."""
        X, Y, _ = self.cfg.dims
        ix, iy, _ = self.world_index(p_O)
        new = torch.stack([ix - X // 2, iy - Y // 2], -1)
        moved = (new != self.origin).any(-1) & self._initialised
        if not bool(moved.any()):
            return
        for axis, size in ((0, X), (1, Y)):
            b = torch.arange(size, device=self.log_odds.device)
            o_old, o_new = self.origin[:, axis:axis + 1], new[:, axis:axis + 1]
            w_old = o_old + torch.remainder(b[None, :] - o_old, size)                # world index held by column b
            w_new = o_new + torch.remainder(b[None, :] - o_new, size)
            stale = (w_old != w_new) & moved[:, None]                                # [N, size]
            if bool(stale.any()):
                shape = [self.N, 1, 1, 1]
                shape[axis + 1] = size
                m = stale.view(*shape)
                self.log_odds.masked_fill_(m, 0.0)
                self.last_obs_t.masked_fill_(m, -1e9)
                self.n_obs.masked_fill_(m, 0)
                self.evidence.masked_fill_(m, 0)
        self.origin = torch.where(self._initialised[:, None], new, self.origin)

    # ---- integration -------------------------------------------------------------------------------------------
    def integrate(self, t: float, origin_O: torch.Tensor, dirs_O: torch.Tensor, range_m: torch.Tensor,
                  valid: torch.Tensor, dynamic: torch.Tensor | None = None, max_range_m: float = 10.0):
        """One depth frame per env. origin_O [N, 3] camera centre; dirs_O [N, P, 3] unit ray directions; range_m
        [N, P] Euclidean range along the ray; valid [N, P] VALID depth class only; dynamic [N, P] pixels inside a
        dynamic-object mask (no static occupancy). Ranges beyond max_range_m integrate free space up to max_range_m
        and no hit."""
        cfg = self.cfg
        N, P, _ = dirs_O.shape
        dev = dirs_O.device
        step = cfg.voxel_m * cfg.step_frac
        r = torch.where(valid, range_m, torch.zeros_like(range_m))
        r_free = torch.clamp(r, max=max_range_m)
        hit = valid & (range_m <= max_range_m)
        if dynamic is not None:
            hit = hit & ~dynamic
        # march no further than the window can hold (half diagonal + one voxel)
        ex, ey, ez = cfg.extent_m
        r_march = min(max_range_m, math.sqrt((ex / 2) ** 2 + (ey / 2) ** 2 + ez ** 2) + cfg.voxel_m)
        S = int(math.ceil(r_march / step))
        s = (torch.arange(S, device=dev, dtype=torch.float32) + 0.5) * step                       # [S]
        total = self.log_odds.numel()
        free_cnt = torch.zeros(total, dtype=torch.int32, device=dev)
        chunk = max(1, int(2_000_000 // max(1, N * S)))                                          # rays per chunk
        for c0 in range(0, P, chunk):
            sl = slice(c0, min(P, c0 + chunk))
            p = sl.stop - sl.start
            # free samples: strictly before the hit voxel (stop one voxel short of the surface)
            free_ok = valid[:, sl, None] & (s[None, None, :] < (r_free[:, sl] - cfg.voxel_m)[..., None])
            pts = origin_O[:, None, None, :] + dirs_O[:, sl, None, :] * s[None, None, :, None]  # [N, p, S, 3]
            ix, iy, iz = self.world_index(pts)
            m = free_ok & self._in_window(ix, iy, iz, self.origin[:, None, None, :])
            if bool(m.any()):
                env = torch.arange(N, device=dev)[:, None, None].expand(N, p, S)
                fl = self._flat(env[m], ix[m], iy[m], iz[m])
                free_cnt.scatter_add_(0, fl, torch.ones_like(fl, dtype=torch.int32))
        hit_cnt = torch.zeros(total, dtype=torch.int32, device=dev)
        hp = origin_O[:, None, :] + dirs_O * range_m.clamp(max=max_range_m)[..., None]           # [N, P, 3]
        hix, hiy, hiz = self.world_index(hp)
        henv = torch.arange(N, device=dev)[:, None].expand(N, P)
        hm = hit & self._in_window(hix, hiy, hiz, self.origin[:, None, :])
        if bool(hm.any()):
            fl = self._flat(henv[hm], hix[hm], hiy[hm], hiz[hm])
            hit_cnt.scatter_add_(0, fl, torch.ones_like(fl, dtype=torch.int32))
        hit_cnt = hit_cnt.view_as(self.log_odds)
        free_cnt = free_cnt.view_as(self.log_odds)
        occ_upd = hit_cnt > 0
        free_upd = (free_cnt > 0) & ~occ_upd
        self.log_odds += occ_upd.float() * cfg.l_hit + free_upd.float() * cfg.l_miss
        self.log_odds.clamp_(cfg.l_min, cfg.l_max)
        seen = occ_upd | free_upd
        self.last_obs_t = torch.where(seen, torch.full_like(self.last_obs_t, float(t)), self.last_obs_t)
        self.n_obs = torch.where(seen, (self.n_obs.int() + 1).clamp(max=255).to(torch.uint8), self.n_obs)
        self.evidence |= (free_upd.to(torch.uint8) * EV_PASS) | (occ_upd.to(torch.uint8) * EV_HIT)

    def mark_self_free(self, t: float, centre_O: torch.Tensor, r_m: float):
        """Cells within r_m of the vehicle centre [N, 3] are physically occupied by the vehicle, so free of obstacles:
        written as FREE evidence (EV_PASS). Deployable (uses the estimated pose); keeps the traversed corridor known."""
        sphere = self._sphere_window(centre_O, r_m)                                  # window order
        X, Y, _ = self.cfg.dims
        dev = centre_O.device
        bx = torch.remainder(self.origin[:, 0:1] + torch.arange(X, device=dev)[None, :], X)
        by = torch.remainder(self.origin[:, 1:2] + torch.arange(Y, device=dev)[None, :], Y)
        ring = torch.zeros_like(sphere)
        n_idx = torch.arange(self.N, device=dev)[:, None, None]
        ring[n_idx, bx[:, :, None], by[:, None, :]] = sphere                         # window -> ring layout
        self.log_odds = torch.where(ring, torch.minimum(self.log_odds, torch.full_like(self.log_odds, self.cfg.t_free)),
                                    self.log_odds)
        self.last_obs_t = torch.where(ring, torch.full_like(self.last_obs_t, float(t)), self.last_obs_t)
        self.n_obs = torch.where(ring, torch.clamp(self.n_obs.int() + 1, max=255).to(torch.uint8), self.n_obs)
        self.evidence |= ring.to(torch.uint8) * EV_PASS

    # ---- queries -----------------------------------------------------------------------------------------------
    def classes(self, t: float) -> torch.Tensor:
        """VoxelState per buffer cell [N, X, Y, Z] (ring layout; use window_order() for spatial operations)."""
        cfg = self.cfg
        age = float(t) - self.last_obs_t
        observed = self.n_obs > 0
        occ = observed & (self.log_odds >= cfg.t_occ)
        free = observed & (self.log_odds <= cfg.t_free)
        stale = age > cfg.tau_trust_s
        c = torch.full_like(self.n_obs, UNKNOWN)
        c = torch.where(free, torch.full_like(c, FREE), c)
        c = torch.where(occ, torch.full_like(c, OCCUPIED), c)
        c = torch.where(free & stale, torch.full_like(c, STALE_FREE), c)
        c = torch.where(occ & stale, torch.full_like(c, STALE_OCCUPIED), c)
        return c

    def query_points(self, t: float, p_O: torch.Tensor) -> torch.Tensor:
        """Class of the voxel containing each point [N, M, 3]; outside the window -> UNKNOWN."""
        N, M, _ = p_O.shape
        ix, iy, iz = self.world_index(p_O)
        inwin = self._in_window(ix, iy, iz, self.origin[:, None, :])
        env = torch.arange(N, device=p_O.device)[:, None].expand(N, M)
        cls = self.classes(t).reshape(-1)
        fl = self._flat(env, ix, iy, iz.clamp(0, self.cfg.dims[2] - 1))
        out = cls[fl.clamp(0, cls.numel() - 1)]
        return torch.where(inwin, out, torch.full_like(out, UNKNOWN))

    def window_order(self, x: torch.Tensor) -> torch.Tensor:
        """Reorder a ring-layout tensor [N, X, Y, Z] into window order (index 0 = window corner) for convolutions."""
        X, Y, _ = self.cfg.dims
        dev = x.device
        bx = torch.remainder(self.origin[:, 0:1] + torch.arange(X, device=dev)[None, :], X)   # [N, X]
        by = torch.remainder(self.origin[:, 1:2] + torch.arange(Y, device=dev)[None, :], Y)
        x = torch.gather(x, 1, bx[:, :, None, None].expand(-1, -1, x.shape[2], x.shape[3]))
        x = torch.gather(x, 2, by[:, None, :, None].expand(-1, x.shape[1], -1, x.shape[3]))
        return x

    def blocked_window(self, t: float, inflate_m: float, unknown_blocks: bool, free_sphere_centre_O=None,
                       free_sphere_r_m: float = 0.0, inflate_z_m: float | None = None) -> torch.Tensor:
        """Window-order boolean [N, X, Y, Z]: OCCUPIED or STALE_OCCUPIED (and, if unknown_blocks, UNKNOWN and
        STALE_FREE), dilated by inflate_m. A small sphere around the vehicle is treated as free before dilation
        (spec 7-4, Oleynikova et al. JFR 2020)."""
        c = self.window_order(self.classes(t))
        # 1e-6 guard: 0.20 + 0.10 = 0.30000000000000004 m must give 3 voxels, not 4 (found 2026-11-30)
        k = int(math.ceil(inflate_m / self.cfg.voxel_m - 1e-6))
        kz = k if inflate_z_m is None else int(math.ceil(inflate_z_m / self.cfg.voxel_m - 1e-6))

        def dilate(m):
            if k <= 0 and kz <= 0:
                return m
            return F.max_pool3d(m.float()[:, None], kernel_size=(2 * k + 1, 2 * k + 1, 2 * kz + 1), stride=1,
                                padding=(k, k, kz))[:, 0] > 0.5

        blocked = dilate((c == OCCUPIED) | (c == STALE_OCCUPIED))
        if unknown_blocks:
            unk = dilate((c == UNKNOWN) | (c == STALE_FREE))
            # the free sphere is applied AFTER dilation: the vehicle's own surroundings are physically free
            if free_sphere_centre_O is not None and free_sphere_r_m > 0:
                unk = unk & ~self._sphere_window(free_sphere_centre_O, free_sphere_r_m)
            blocked = blocked | unk
        return blocked

    def _sphere_window(self, centre_O: torch.Tensor, r_m: float) -> torch.Tensor:
        X, Y, Z = self.cfg.dims
        v = self.cfg.voxel_m
        dev = centre_O.device
        gx = (self.origin[:, 0:1].float() + torch.arange(X, device=dev)[None, :] + 0.5) * v     # [N, X]
        gy = (self.origin[:, 1:2].float() + torch.arange(Y, device=dev)[None, :] + 0.5) * v
        gz = self.cfg.z0_m + (torch.arange(Z, device=dev).float() + 0.5) * v                     # [Z]
        dx = gx[:, :, None, None] - centre_O[:, 0, None, None, None]
        dy = gy[:, None, :, None] - centre_O[:, 1, None, None, None]
        dz = gz[None, None, None, :] - centre_O[:, 2, None, None, None]
        return dx * dx + dy * dy + dz * dz <= r_m * r_m

    def window_lookup(self, grid_window: torch.Tensor, p_O: torch.Tensor) -> torch.Tensor:
        """Value of a window-order grid [N, X, Y, Z] at points [N, M, 3]; outside the window -> True-like 1 for bool
        grids (unknown is unsafe), 0 otherwise."""
        X, Y, Z = self.cfg.dims
        ix, iy, iz = self.world_index(p_O)
        wx, wy = ix - self.origin[:, None, 0], iy - self.origin[:, None, 1]
        inwin = (wx >= 0) & (wx < X) & (wy >= 0) & (wy < Y) & (iz >= 0) & (iz < Z)
        N, M = p_O.shape[:2]
        env = torch.arange(N, device=p_O.device)[:, None].expand(N, M)
        val = grid_window[env, wx.clamp(0, X - 1), wy.clamp(0, Y - 1), iz.clamp(0, Z - 1)]
        if grid_window.dtype == torch.bool:
            return torch.where(inwin, val, torch.ones_like(val))
        return torch.where(inwin, val, torch.zeros_like(val))
