"""Warp kernel equivalent of LocalMap.integrate (vNext Isaac port stage 2; port plan table "Must be rewritten": the torch
path takes ~60.8 M samples per step at 128 envs in ~31 chunks with host syncs).

What is the same as LocalMap.integrate (local_map.py stays byte-unchanged):
- the scalar setup, computed here with the same torch expressions: r = valid ? range : 0, r_free = min(r, max_range),
  hit = valid & range <= max_range & ~dynamic, the march limit r_march, S = ceil(r_march / step), the sample distances
  s_k = (k + 0.5) step (passed to the kernel as an array, so the kernel reads the very same float32 values), the free
  threshold r_free - voxel and the clamped hit range;
- the fixed-step sampling: sample k of a valid ray is free evidence iff s_k < r_free - voxel, at the point
  origin + dir * s_k (float32 multiply, then add), voxel index floor(x / voxel), floor((z - z0) / voxel), the same window
  test and ring-buffer flat index;
- the hit voxel at origin + dir * min(range, max_range);
- the per-frame update: u8 flags instead of int32 counts (only "> 0" is ever read), then the identical element-wise
  log-odds / last_obs_t / n_obs / evidence update (copied below from LocalMap.integrate).
The kernel runs one thread per ray and stops a ray's march at the first sample that fails s_k < threshold (s_k increases,
so every later sample fails too; a NaN threshold stops at once, as torch's comparison is then False).

Floating-point exactness (tests/test_vnext_warp_cpu.py requires 100 % equality on the CPU):
- torch on the CPU divides a float32 tensor by a Python scalar with a true IEEE division (checked 2026-12-01: equal to
  numpy float32 division on 2 M samples, unequal to multiplication by the float32 reciprocal), so div_mode 'true' is
  the CPU default. torch on CUDA is expected to multiply by the float32 reciprocal for a CPU-scalar divisor (the CUDA
  true-division kernel's scalar optimisation, recalled from the PyTorch source, NOT verified here: no GPU use was
  allowed), so div_mode 'auto' picks 'recip' on CUDA. To be confirmed in B0 by running the same equivalence test on the
  GPU with both modes. On the CPU the two modes differ for about 1 in 2 M random samples (probe 2026-12-01).
- Warp compiles CPU kernels with clang -O2 without fast-math (the CPU equality test passes); NVRTC defaults to
  --fmad=true and Warp 1.0 passes no --fmad=false, so on the GPU origin + dir * s may be fused into one FMA and land on
  the other side of a voxel boundary in rare cases. Also a B0 item: count the mismatches on the GPU (a boundary-only
  cause is acceptable within the limit fixed in the B0 preregistration; a non-boundary mismatch is a bug).

Map sizes (MapConfig stays in local_map.py; presets here): M-a 0.10 m 64x64x24 (the bench default, unchanged), M-b 0.15 m
64x64x16, M-c 0.20 m 64x64x12 (the Isaac default, user decision D-2026-12-01-3). Voxel size and dims are free parameters
of MapConfig; nothing here assumes a preset.
"""
from dataclasses import replace
import math
from typing import Optional

import torch

from motar_vnext import local_map as LM

try:                                   # Warp is optional for the rest of motar_vnext (bench, tests)
    import warp as wp
except Exception as _exc:              # pragma: no cover - depends on the environment
    wp = None
    _WARP_IMPORT_ERROR = repr(_exc)
else:
    _WARP_IMPORT_ERROR = None

MAP_PRESETS = {
    "M-a": LM.MapConfig(),
    "M-b": replace(LM.MapConfig(), voxel_m=0.15, dims=(64, 64, 16)),
    "M-c": replace(LM.MapConfig(), voxel_m=0.20, dims=(64, 64, 12)),
}
BENCH_MAP_PRESET = "M-a"
ISAAC_MAP_PRESET = "M-c"              # D-2026-12-01-3 (user, 2026-12-01): 0.20 m voxels, 64x64x12, +-6.4 m, 78x58 depth
DIV_MODES = ("auto", "true", "recip")


def map_config(name: str) -> LM.MapConfig:
    return MAP_PRESETS[name]


def isaac_map_config() -> LM.MapConfig:
    return MAP_PRESETS[ISAAC_MAP_PRESET]


def warp_available() -> bool:
    return wp is not None


if wp is not None:
    @wp.kernel
    def _integrate_flags_kernel(
        origins: wp.array(dtype=wp.vec3),
        dirs: wp.array2d(dtype=wp.vec3),
        thr: wp.array2d(dtype=float),
        hit: wp.array2d(dtype=wp.uint8),
        rh: wp.array2d(dtype=float),
        s: wp.array(dtype=float),
        num_s: int,
        win_origin: wp.array2d(dtype=wp.int32),
        voxel: float,
        inv_voxel: float,
        recip: int,
        z0: float,
        X: int,
        Y: int,
        Z: int,
        free_flag: wp.array(dtype=wp.uint8),
        hit_flag: wp.array(dtype=wp.uint8),
    ):
        e, p = wp.tid()
        o = origins[e]
        d = dirs[e, p]
        ox = win_origin[e, 0]
        oy = win_origin[e, 1]
        th = thr[e, p]
        for k in range(num_s):
            sk = s[k]
            if not (sk < th):
                break
            px = o[0] + d[0] * sk
            py = o[1] + d[1] * sk
            pz = o[2] + d[2] * sk
            fx = float(0.0)
            fy = float(0.0)
            fz = float(0.0)
            if recip != 0:
                fx = px * inv_voxel
                fy = py * inv_voxel
                fz = (pz - z0) * inv_voxel
            else:
                fx = px / voxel
                fy = py / voxel
                fz = (pz - z0) / voxel
            ix = int(wp.floor(fx))
            iy = int(wp.floor(fy))
            iz = int(wp.floor(fz))
            if ix >= ox and ix < ox + X and iy >= oy and iy < oy + Y and iz >= 0 and iz < Z:
                bx = ((ix % X) + X) % X
                by = ((iy % Y) + Y) % Y
                free_flag[((e * X + bx) * Y + by) * Z + iz] = wp.uint8(1)
        if hit[e, p] != wp.uint8(0):
            r = rh[e, p]
            hx = o[0] + d[0] * r
            hy = o[1] + d[1] * r
            hz = o[2] + d[2] * r
            gx = float(0.0)
            gy = float(0.0)
            gz = float(0.0)
            if recip != 0:
                gx = hx * inv_voxel
                gy = hy * inv_voxel
                gz = (hz - z0) * inv_voxel
            else:
                gx = hx / voxel
                gy = hy / voxel
                gz = (hz - z0) / voxel
            jx = int(wp.floor(gx))
            jy = int(wp.floor(gy))
            jz = int(wp.floor(gz))
            if jx >= ox and jx < ox + X and jy >= oy and jy < oy + Y and jz >= 0 and jz < Z:
                cx = ((jx % X) + X) % X
                cy = ((jy % Y) + Y) % Y
                hit_flag[((e * X + cx) * Y + cy) * Z + jz] = wp.uint8(1)


_WP_READY = {"init": False}


def _wp_device(device: torch.device) -> str:
    return "cpu" if device.type == "cpu" else "cuda:%d" % (device.index if device.index is not None
                                                           else torch.cuda.current_device())


def _resolve_div(div_mode: str, device: torch.device) -> int:
    if div_mode not in DIV_MODES:
        raise ValueError("div_mode must be one of %s" % (DIV_MODES,))
    if div_mode == "auto":
        return 1 if device.type == "cuda" else 0
    return 1 if div_mode == "recip" else 0


def integrate_warp(lmap: LM.LocalMap, t: float, origin_O: torch.Tensor, dirs_O: torch.Tensor, range_m: torch.Tensor,
                   valid: torch.Tensor, dynamic: Optional[torch.Tensor] = None, max_range_m: float = 10.0,
                   div_mode: str = "auto"):
    """LocalMap.integrate with the sampling in a Warp kernel (same arguments; mutates lmap)."""
    if wp is None:
        raise RuntimeError("warp is not importable: %s" % _WARP_IMPORT_ERROR)
    if not _WP_READY["init"]:
        wp.init()
        _WP_READY["init"] = True
    cfg = lmap.cfg
    N, P, _ = dirs_O.shape
    dev = dirs_O.device
    X, Y, Z = cfg.dims
    # ---- scalar setup: the same torch expressions as LocalMap.integrate ---------------------------------------------
    step = cfg.voxel_m * cfg.step_frac
    r = torch.where(valid, range_m, torch.zeros_like(range_m))
    r_free = torch.clamp(r, max=max_range_m)
    hit = valid & (range_m <= max_range_m)
    if dynamic is not None:
        hit = hit & ~dynamic
    ex, ey, ez = cfg.extent_m
    r_march = min(max_range_m, math.sqrt((ex / 2) ** 2 + (ey / 2) ** 2 + ez ** 2) + cfg.voxel_m)
    S = int(math.ceil(r_march / step))
    s = (torch.arange(S, device=dev, dtype=torch.float32) + 0.5) * step                       # [S]
    thr = torch.where(valid, r_free - cfg.voxel_m, torch.full_like(r_free, float("-inf")))   # free iff s_k < thr
    rh = range_m.clamp(max=max_range_m)
    # ---- kernel: u8 free / hit flags ---------------------------------------------------------------------------------
    total = lmap.log_odds.numel()
    free_flag = torch.zeros(total, dtype=torch.uint8, device=dev)
    hit_flag = torch.zeros(total, dtype=torch.uint8, device=dev)
    v32 = torch.tensor(cfg.voxel_m, dtype=torch.float32)
    inv = float(torch.tensor(1.0, dtype=torch.float32) / v32)        # float32 reciprocal, as torch CUDA computes it
    wp.launch(
        kernel=_integrate_flags_kernel,
        dim=(N, P),
        inputs=[
            wp.from_torch(origin_O.to(torch.float32).contiguous(), dtype=wp.vec3),
            wp.from_torch(dirs_O.to(torch.float32).contiguous(), dtype=wp.vec3),
            wp.from_torch(thr.to(torch.float32).contiguous(), dtype=wp.float32),
            wp.from_torch(hit.to(torch.uint8).contiguous(), dtype=wp.uint8),
            wp.from_torch(rh.to(torch.float32).contiguous(), dtype=wp.float32),
            wp.from_torch(s.contiguous(), dtype=wp.float32),
            S,
            wp.from_torch(lmap.origin.to(torch.int32).contiguous(), dtype=wp.int32),
            float(cfg.voxel_m), inv, _resolve_div(div_mode, dev), float(cfg.z0_m),
            int(X), int(Y), int(Z),
            wp.from_torch(free_flag, dtype=wp.uint8),
            wp.from_torch(hit_flag, dtype=wp.uint8),
        ],
        device=_wp_device(dev),
    )
    # ---- per-frame update: identical to LocalMap.integrate (flags > 0 == counts > 0) ---------------------------------
    hit_cnt = hit_flag.view_as(lmap.n_obs)
    free_cnt = free_flag.view_as(lmap.n_obs)
    occ_upd = hit_cnt > 0
    free_upd = (free_cnt > 0) & ~occ_upd
    lmap.log_odds += occ_upd.float() * cfg.l_hit + free_upd.float() * cfg.l_miss
    lmap.log_odds.clamp_(cfg.l_min, cfg.l_max)
    seen = occ_upd | free_upd
    lmap.last_obs_t = torch.where(seen, torch.full_like(lmap.last_obs_t, float(t)), lmap.last_obs_t)
    lmap.n_obs = torch.where(seen, (lmap.n_obs.int() + 1).clamp(max=255).to(torch.uint8), lmap.n_obs)
    lmap.evidence |= (free_upd.to(torch.uint8) * LM.EV_PASS) | (occ_upd.to(torch.uint8) * LM.EV_HIT)


def integrate(lmap: LM.LocalMap, t: float, origin_O, dirs_O, range_m, valid, dynamic=None, max_range_m: float = 10.0,
              use_warp: bool = False, div_mode: str = "auto"):
    """Dispatch: the torch reference (LocalMap.integrate) or the Warp kernel (use_warp=True)."""
    if use_warp:
        return integrate_warp(lmap, t, origin_O, dirs_O, range_m, valid, dynamic=dynamic, max_range_m=max_range_m,
                              div_mode=div_mode)
    return lmap.integrate(t, origin_O, dirs_O, range_m, valid, dynamic=dynamic, max_range_m=max_range_m)


class WarpLocalMap(LM.LocalMap):
    """A LocalMap whose integrate() runs the Warp kernel while use_warp is True (default). Everything else (recentre,
    classes, queries) is LocalMap's. Drop-in for VNextPipeline.lmap / X1 arms: construct it in place of LocalMap."""

    def __init__(self, num_envs: int, cfg: LM.MapConfig = LM.MapConfig(), device=None, use_warp: bool = True,
                 div_mode: str = "auto"):
        super().__init__(num_envs, cfg, device=device)
        self.use_warp = bool(use_warp)
        self.div_mode = div_mode

    def integrate(self, t, origin_O, dirs_O, range_m, valid, dynamic=None, max_range_m: float = 10.0):
        if not self.use_warp:
            return super().integrate(t, origin_O, dirs_O, range_m, valid, dynamic=dynamic, max_range_m=max_range_m)
        return integrate_warp(self, t, origin_O, dirs_O, range_m, valid, dynamic=dynamic, max_range_m=max_range_m,
                              div_mode=self.div_mode)
