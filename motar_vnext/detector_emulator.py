"""RGB detector emulator for MOTAR vNext simulation (spec 21.2 A2/A3, 22.3) and the deployable box helpers.

GT isolation contract (spec 21.2; AGENTS.md observation contract): `emulate()` is the ONLY place where ground-truth target
data (pose, extent, line of sight) enters the deployable path. Its output is `DetectorOutput(detected, u, v, w, h, conf,
clipped)` and nothing else; when nothing is detected every numeric field is exactly 0 and `clipped` is False, so a
non-detection carries no information about the target. Everything downstream (pipeline.py: track, belief, modes,
observations) reads only this output. Tests: tests/test_vnext_pipeline.py T-GT1 and the boundary test.

Box model (pinhole; full-resolution RGB intrinsics):
- centre (u0, v0) = projection of the target centre; apparent width w = fx * W_app / Z with W_app = W_ref / s, where s is
  the episode range-scale factor (estimated/true range, log-uniform 1/1.160 .. 1/0.862; spec 21.2 A3: the measured frontal
  box widths 0.165-0.222 m about W_ref = 0.191 m). Hence the deployable r_hat = fx * W_ref / w = Z * s.
- h = w * (target height / target width) of the box model.
- noise [PRIOR, the real detector is UNMEASURED]: centre sigma 1 px + 5 % of w, width log-normal sigma 0.05 (h scaled with
  it), confidence 0.55 + 0.45 * p_d / p_max + N(0, 0.05) clipped to [0, 1].
- reported box = the visible part, clipped to the image; `clipped` = the prop-inclusive extent (0.30 m wide, vehicle team
  11-30; the detector box itself appears not to include the props, spec 22.3) touches the image border. Downstream, a
  clipped box gives no size-based range (spec 22.3).
p_d(range, image position, occluded fraction, edge clip) = p_max * f_size * f_pos * f_occ * f_clip, zero behind the
camera, beyond det_range_m or fully outside the image [PRIOR]:
- f_size: 0 at w <= 6 px, 1 at w >= 10 px (linear); f_pos: 1 inside 70 % of the half-image, falling to 0.8 at the edge;
- f_occ: occluded fraction = share of 9 line-of-sight rays (centre + 8 box corners shrunk to 80 %) blocked by the scene
  without the target; f_occ = clip((visible - 0.3) / 0.5, 0, 1);
- f_clip: clip(visible box area fraction / 0.5, 0, 1).
False positives (rate fp_rate per frame, default 0): a random box with confidence U(0.3, 0.8) when there is no true
detection. Random draws per call are fixed in number (independent of the scene), so a separate generator for the
detector keeps the other noise streams unchanged.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import math

import torch


@dataclass
class DetectorOutput:
    """One box per env (the best detection). Full-resolution RGB pixels."""

    detected: torch.Tensor    # [N] bool
    u: torch.Tensor           # [N] box centre x (px)
    v: torch.Tensor           # [N] box centre y (px)
    w: torch.Tensor           # [N] box width (px)
    h: torch.Tensor           # [N] box height (px)
    conf: torch.Tensor        # [N] confidence in [0, 1]
    clipped: torch.Tensor     # [N] bool, box touches the image edge (spec 22.3)


DETECTOR_FIELDS = ("detected", "u", "v", "w", "h", "conf", "clipped")


@dataclass(frozen=True)
class DetectorConfig:
    w_ref_m: float = 0.191               # spec 21.2 A3 W_ref (geometric mean of the 11-26 box widths, MEASURED)
    clip_width_m: float = 0.30           # prop-inclusive width for the edge-clip flag (vehicle team 11-30, DECLARED)
    det_range_m: float = 10.0
    p_max: float = 0.85                  # [PRIOR] as the previous bench p_detect
    w_lo_px: float = 6.0
    w_hi_px: float = 10.0
    edge_start: float = 0.7
    edge_drop: float = 0.2
    occ_lo: float = 0.3                  # visible fraction at which f_occ reaches 0 ...
    occ_hi: float = 0.8                  # ... and 1
    clip_area_full: float = 0.5
    corner_shrink: float = 0.8
    centre_sigma_px: float = 1.0
    centre_sigma_frac: float = 0.05
    width_log_sigma: float = 0.05
    conf_base: float = 0.55
    conf_gain: float = 0.45
    conf_sigma: float = 0.05
    fp_rate: float = 0.0
    range_scale_range: tuple = (1 / 1.160, 1 / 0.862)    # estimated/true range, per episode, log-uniform
    los_eps_m: float = 0.05


def sample_range_scale(n: int, cfg: DetectorConfig, generator=None, device=None) -> torch.Tensor:
    """Per-episode estimated/true range factor, log-uniform on cfg.range_scale_range (one draw of n uniforms)."""
    lo, hi = cfg.range_scale_range
    return torch.exp(math.log(lo) + torch.rand(n, generator=generator, device=device) * (math.log(hi) - math.log(lo)))


def empty_output(n: int, device=None) -> DetectorOutput:
    z = torch.zeros(n, device=device)
    f = torch.zeros(n, dtype=torch.bool, device=device)
    return DetectorOutput(f, z, z.clone(), z.clone(), z.clone(), z.clone(), f.clone())


def bar_scene_los(scene, max_range_m: float = 12.0, eps_m: float = 0.05):
    """Line-of-sight function for emulate() from an analytic BarScene: blocked [N, M] if a bar / floor / ceiling lies on
    the segment camera -> point (the target itself is removed, so its own body never occludes its corners)."""
    from motar_vnext import scene as S

    def fn(origin, pts):
        sc = replace(scene, target_p=torch.full_like(scene.target_p, 1e4))     # current bars (hooks may replace them)
        rel = pts - origin[:, None, :]
        L = rel.norm(dim=-1)
        d = rel / L.clamp(min=1e-9)[..., None]
        rng, _, _ = S.raycast(sc, origin, d, max_range=max_range_m)
        return rng < (L - eps_m)
    return fn


_CORNERS = torch.tensor([[sx, sy, sz] for sx in (-1.0, 1.0) for sy in (-1.0, 1.0) for sz in (-1.0, 1.0)])


def cam_coords(R_O_C, rel):
    """R^T rel, element-wise. R_O_C [N, 3, 3], rel [N, ..., 3] -> [N, ..., 3]."""
    shp = (R_O_C.shape[0],) + (1,) * (rel.dim() - 2)
    x, y, z = rel.unbind(-1)
    cols = [R_O_C[:, 0, i].view(shp) * x + R_O_C[:, 1, i].view(shp) * y + R_O_C[:, 2, i].view(shp) * z
            for i in range(3)]
    return torch.stack(cols, -1)


def emulate(cfg: DetectorConfig, cam_full, target_p, target_half, cam_origin, R_O_C, los_blocked_fn, range_scale,
            generator=None, active=None, target_q=None) -> DetectorOutput:
    """Synthesise one detector frame. GT enters here and only here.

    target_p / target_half [N, 3] (axis-aligned box, O), cam_origin [N, 3] and R_O_C [N, 3, 3] the TRUE camera pose,
    los_blocked_fn(origin [N, 3], points [N, M, 3]) -> blocked [N, M], range_scale [N] (estimated/true), active [N]
    (False -> no output, e.g. finished episodes)."""
    N = target_p.shape[0]
    dev = target_p.device
    W, H = float(cam_full.width), float(cam_full.height)
    fx, fy, cx, cy = cam_full.fx, cam_full.fy, cam_full.cx, cam_full.cy
    # fixed number of draws per call
    n_det = torch.rand(N, generator=generator, device=dev)
    n_box = torch.randn(N, 3, generator=generator, device=dev)
    n_conf = torch.randn(N, generator=generator, device=dev)
    n_fp = torch.rand(N, generator=generator, device=dev)
    n_fpbox = torch.rand(N, 4, generator=generator, device=dev)
    # line of sight: centre + 8 shrunk corners
    corners = _CORNERS.to(dev)[None] * (target_half[:, None, :] * cfg.corner_shrink)
    if target_q is not None:
        from motar_vnext.realism import rotate
        corners = rotate(target_q[:, None], corners)
    pts = torch.cat([target_p[:, None, :], target_p[:, None, :] + corners], 1)                 # [N, 9, 3]
    occ_frac = los_blocked_fn(cam_origin, pts).float().mean(1)
    # projection
    rel = target_p - cam_origin
    pc = cam_coords(R_O_C, rel)
    z = pc[:, 2]
    front = z > 0.05
    zc = z.clamp(min=0.05)
    u0 = fx * pc[:, 0] / zc + cx
    v0 = fy * pc[:, 1] / zc + cy
    dist = rel.norm(dim=-1)
    w_full = fx * cfg.w_ref_m / (zc * range_scale)
    if target_q is not None:
        full_corners = _CORNERS.to(dev)[None]*target_half[:,None,:]
        full_corners = rotate(target_q[:,None],full_corners)
        pc_corners = cam_coords(R_O_C,target_p[:,None]+full_corners-cam_origin[:,None,:])
        uv = pc_corners[...,:2] / pc_corners[...,2:3].clamp(min=.05)
        wh = (uv.amax(1)-uv.amin(1)).clamp(min=1e-6)
        w_full = fx * wh[:,0] / range_scale
    aspect = target_half[:, 2] / target_half[:, :2].mean(-1).clamp(min=1e-6)
    h_full = w_full * aspect
    if target_q is not None:
        h_full = fy * wh[:,1] / range_scale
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
    # detection probability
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
    # reported (visible) box and flags
    bu = 0.5 * (torch.clamp(ul, min=0.0) + torch.clamp(ur, max=W))
    bv = 0.5 * (torch.clamp(vt, min=0.0) + torch.clamp(vb, max=H))
    hw_clip = 0.5 * fx * cfg.clip_width_m / zc
    if target_q is not None:
        hw_clip = torch.maximum(hw_clip,.5*fx*wh[:,0])
    clip_tp = (ul <= 0.0) | (ur >= W) | (u - hw_clip <= 0.0) | (u + hw_clip >= W) | (vt <= 0.0) | (vb >= H)
    if target_q is not None:
        physical_clip = (fx*uv[...,0].amin(1)+cx<=0) | (fx*uv[...,0].amax(1)+cx>=W)
        physical_clip |= (fy*uv[...,1].amin(1)+cy<=0) | (fy*uv[...,1].amax(1)+cy>=H)
        clip_tp |= physical_clip
    conf_tp = (cfg.conf_base + cfg.conf_gain * p_d / cfg.p_max + cfg.conf_sigma * n_conf).clamp(0.0, 1.0)
    # false positives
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
    return DetectorOutput(detected=tp | fp, u=pick(bu, fbu), v=pick(bv, fbv), w=pick(vis_w, fbw), h=pick(vis_h, fbh),
                          conf=pick(conf_tp, conf_fp), clipped=torch.where(tp, clip_tp, fp & clip_fp))


# ---- deployable helpers (no GT) -------------------------------------------------------------------------------------
def r_hat_box(w_px: torch.Tensor, fx: float, w_ref_m: float = 0.191) -> torch.Tensor:
    """Spec 21.2 A3: r_hat_box = fx * W_ref / w. Under the pinhole model this is the depth Z along the optical axis."""
    return fx * w_ref_m / w_px.clamp(min=1e-3)


def r_low(r_hat: torch.Tensor, v_close: torch.Tensor, t_lat_s: float = 0.2, k: float = 0.862) -> torch.Tensor:
    """Spec 21.2 A3 conservative lower bound for contact decisions: r_low = 0.862 * r_hat - v_close * t_lat."""
    return k * r_hat - v_close * t_lat_s


def bearing_ray_C(u: torch.Tensor, v: torch.Tensor, cam_full) -> torch.Tensor:
    """Unit-z bearing ray [N, 3] in the camera optical frame for pixel (u, v): ((u - cx)/fx, (v - cy)/fy, 1)."""
    return torch.stack([(u - cam_full.cx) / cam_full.fx, (v - cam_full.cy) / cam_full.fy, torch.ones_like(u)], -1)


def box_measurement(det: DetectorOutput, cam_full, origin_O, R_O_C, w_ref_m: float = 0.191, z_override=None):
    """Position measurement [N, 3] in O, Euclidean range estimate [N] and the unit-z ray [N, 3] from a box:
    p = origin + R_O_C (ray * Z), Z = r_hat_box (or z_override [N] where it is finite, e.g. the track prediction for a
    clipped box, spec 22.3). Element-wise rotation (no matmul: TF32-safe)."""
    ray = bearing_ray_C(det.u, det.v, cam_full)
    Z = r_hat_box(det.w, cam_full.fx, w_ref_m)
    if z_override is not None:
        Z = torch.where(torch.isfinite(z_override), z_override, Z)
    pc = ray * Z[:, None]
    p = torch.stack([R_O_C[:, i, 0] * pc[:, 0] + R_O_C[:, i, 1] * pc[:, 1] + R_O_C[:, i, 2] * pc[:, 2]
                     for i in range(3)], -1) + origin_O
    return p, pc.norm(dim=-1), ray
