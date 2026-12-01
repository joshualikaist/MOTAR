"""vNext body-fixed depth render for Isaac Gym (Isaac port stage 2, docs/evidence/vnext_2026-11-30/07_isaac_port_plan.md).

What it is: a Warp ray cast that renders the depth camera the vNext pipeline consumes (motar_vnext/pipeline.py
SensorFrame.depth_z / depth_valid), followed by the depth model in torch. It replaces, for the vNext wrapper only, the
yaw-only 40 x 24 obstacle render of navrl_detector.py (`_render_obstacle_depth_kernel`, upsampled; evidence/03 Q1).
Nothing in the existing tasks imports this module.

Camera (all DECLARED by the vehicle team; spec 22.1, vehicle reply 1 of 2026-11-30):
- pose from the FULL vehicle attitude (roll, pitch, yaw), not yaw-only; mount (0.075, 0, 0.025) m in body FLU;
- optical axis 1.7 deg ABOVE body x. In motar_vnext/geometry.py's convention positive mount pitch is nose DOWN, so the
  nominal mount pitch is -1.7 deg; an optional per-episode renderer-only randomisation U(-1.5, +1.5) deg about it
  (`mount_pitch_rand_deg`). The pipeline keeps the nominal camera, so a randomised mount is a real extrinsic error;
- intrinsics fx 473.81, fy 473.62, cx 309.48, cy 246.73 at 624 x 468 (EEPROM), scaled by the downsample factor with
  geometry.PinholeCamera.scaled (default 8 -> 78 x 58).

Renderer output per ray: the Euclidean range along the unit ray and a hit kind (NONE, SCENE = bar mesh or analytic box,
FLOOR, CEILING, TARGET). The TARGET kind is the renderer-private target-hit bit: it is for evaluation and the critic only,
never an actor or pipeline input (AGENTS.md observation contract; the dynamic mask comes from the track, port plan risk
14). The target box is in the depth image like any other surface.

Scene sources, all optional and combined (nearest hit wins; ties keep the earlier source, order as listed):
1. the Isaac Warp meshes (warp_env.CONST_WARP_MESH_ID_LIST, one mesh per env, the pattern of navrl_detector.py:407);
   in navrl_bars_env they hold the bars only (no ground plane, no walls; the legacy target is analytic). Vehicle and
   target poses must be given in the frame of the mesh vertices, as navrl_detector._render does (checked in B0);
2. analytic axis-aligned boxes [N, K] (bars without a mesh, and the CPU tests);
3. the floor plane z = floor_z_m (navrl_bars_env has no ground mesh: create_ground_plane = False);
4. an optional ceiling plane;
5. the target, an oriented box (centre, xyzw quaternion, half extents) per env.

Depth model (torch, after the render; `depth_model`):
- no return: a ray steeper than sky_elev_sin upward is sky and stays invalid; any other no-return ray sees distant
  scenery as a FAR return at background_m (bench.py rule; without it gaps between bars stay UNKNOWN forever);
- stereo noise on z: sigma_z = z^2 * sigma_d / (f B), sigma_d 0.1 px, f B 29.88 px m (x1_memory.py numbers);
- MinZ 0.315 m: z below it is invalid (OAK-D MinZ, DECLARED);
- top rows invalid: round(19 / 468 * H) rows (rows 0-18 invalid in all 4,685 field frames, MEASURED);
- measured invalid masks: optional hook (`MeasuredInvalidMasks`, the cams3 mask-library format);
- FAR: a valid return beyond free_max_m (5 m) is kept VALID; the pipeline integrates it as free space up to 5 m and
  writes no hit (PipelineConfig.free_max_m -> LocalMap.integrate(max_range_m), spec 21.2 A1). `far` is reported only.

Pure-torch reference (`camera_pose`, `render_reference`): the analytic ray cast in float64 used by
tests/test_vnext_warp_cpu.py; it is also the CPU fallback. Distances are exact difference arithmetic, no cdist and no
matmul (AGENTS.md TF32 pitfall): camera_pose is element-wise.
"""
from dataclasses import dataclass
import hashlib
import math
from typing import Optional

import numpy as np
import torch
import warp as wp

from motar_vnext import geometry as G

KIND_NONE, KIND_SCENE, KIND_FLOOR, KIND_CEILING, KIND_TARGET = 0, 1, 2, 3, 4
KIND_NAMES = ("NONE", "SCENE", "FLOOR", "CEILING", "TARGET")
_PAR_EPS = 1.0e-12        # a direction component below this is parallel to the slab
_PLANE_EPS = 1.0e-9       # floor / ceiling need |d_z| above this
_BIG = 1.0e30


@dataclass(frozen=True)
class RenderConfig:
    width_full: int = 624
    height_full: int = 468
    fx: float = 473.81                     # vehicle team EEPROM read (2026-11-30, verified); driver says 500.47
    fy: float = 473.62
    cx: float = 309.48
    cy: float = 246.73
    downsample: int = 8                    # 78 x 58
    mount_B: tuple = (0.075, 0.0, 0.025)   # body FLU (DECLARED, photo estimate)
    mount_pitch_deg: float = -1.7          # optical axis 1.7 deg ABOVE body x (geometry.py: positive = nose down)
    mount_pitch_rand_deg: float = 0.0      # option: per-episode U(-x, +x) deg about the nominal, renderer only (1.5)
    far_plane_m: float = 20.0              # ray-cast limit; no hit within it -> NONE (then the depth model's rules)
    floor_z_m: Optional[float] = 0.0
    ceiling_z_m: Optional[float] = None
    hit_eps_m: float = 1.0e-6

    def camera_full(self, mount_pitch_deg: Optional[float] = None) -> G.PinholeCamera:
        """Full-resolution RGB camera (the detector emulator's cam_full)."""
        p = self.mount_pitch_deg if mount_pitch_deg is None else mount_pitch_deg
        return G.PinholeCamera(width=self.width_full, height=self.height_full, fx=self.fx, fy=self.fy, cx=self.cx,
                               cy=self.cy, mount_B=tuple(self.mount_B), mount_pitch_rad=math.radians(p))

    def camera(self) -> G.PinholeCamera:
        """The nominal depth camera at the downsample factor: the pipeline's `cam` (VNextPipeline(cam=...))."""
        return self.camera_full().scaled(self.downsample)


@dataclass(frozen=True)
class DepthModelConfig:
    min_z_m: float = 0.315                 # OAK-D MinZ (DECLARED)
    free_max_m: float = 5.0                # VALID / FAR split (spec 21.2 A1); applied by the pipeline's integrate
    background_m: float = 30.0             # distant scenery for no-return rays below the sky elevation (bench.py)
    sky_elev_sin: float = 0.17             # no-return rays steeper than ~10 deg up = sky (invalid)
    top_invalid_frac: float = 19.0 / 468.0
    stereo_fb_pxm: float = 29.88           # f * B (DECLARED)
    sky_false_p: float = 0.0             # opt-in ray prior, not calibrated from field bins
    stereo_sigma_d_px: float = 0.1         # disparity noise (PROPOSED)


@dataclass
class RenderOutput:
    origin: torch.Tensor      # [N, 3] camera centre (O)
    R_O_C: torch.Tensor       # [N, 3, 3] camera -> O
    dirs_O: torch.Tensor      # [N, P, 3] unit ray directions in O
    range_m: torch.Tensor     # [N, P] Euclidean range along the ray, +inf where kind == NONE
    kind: torch.Tensor        # [N, P] int32 KIND_*; kind == KIND_TARGET is the renderer-private target-hit bit

    @property
    def private_target_hit(self) -> torch.Tensor:
        """Renderer-private (evaluation / critic only; never an actor or pipeline input)."""
        return self.kind == KIND_TARGET


@dataclass
class DepthFrame:
    depth_z: torch.Tensor     # [N, H, W] z along the optical axis, 0 where invalid (OAK-D convention)
    valid: torch.Tensor       # [N, H, W] bool, VALID or FAR class (SensorFrame.depth_valid)
    far: torch.Tensor         # [N, H, W] bool, valid and range > free_max_m (report only)
    range_m: torch.Tensor     # [N, P] range of the (noisy) return, 0 where invalid


# ---- camera ----------------------------------------------------------------------------------------------------------
def unit_rays_C(cam: G.PinholeCamera, device=None) -> torch.Tensor:
    """[P, 3] unit pixel rays in the camera optical frame, row-major (the pipeline's dirs_C, exactly)."""
    rays = cam.pixel_rays_C(device)
    return (rays / rays.norm(dim=-1, keepdim=True)).reshape(-1, 3)


def _quat_rows(q):
    q = q / q.norm(dim=-1, keepdim=True).clamp(min=1e-12)
    x, y, z, w = q.unbind(-1)
    return ((1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)),
            (2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)),
            (2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)))


def camera_pose(p_O: torch.Tensor, q_O_B: torch.Tensor, mount_B, mount_pitch_rad: torch.Tensor):
    """Camera centre [N, 3] and R_O_C [N, 3, 3] from the full vehicle attitude, element-wise (TF32-safe).

    Same model as geometry.camera_pose_O (R_O_C = R_O_B R_pitch R_B_C, origin = p + R_O_B mount) with a per-env mount
    pitch [N] (positive = nose down). With R_B_C(pitch) = [[0, -s, c], [-1, 0, 0], [0, -c, -s]]:
    col0 = -R_O_B[:, 1], col1 = -s R_O_B[:, 0] - c R_O_B[:, 2], col2 = c R_O_B[:, 0] - s R_O_B[:, 2]."""
    R = _quat_rows(q_O_B)
    m = [float(v) for v in mount_B]
    origin = torch.stack([p_O[:, i] + R[i][0] * m[0] + R[i][1] * m[1] + R[i][2] * m[2] for i in range(3)], -1)
    c, s = torch.cos(mount_pitch_rad), torch.sin(mount_pitch_rad)
    rows = []
    for i in range(3):
        rows.append(torch.stack([-R[i][1], -s * R[i][0] - c * R[i][2], c * R[i][0] - s * R[i][2]], -1))
    return origin, torch.stack(rows, -2)


def sample_mount_pitch(n: int, cfg: RenderConfig, generator=None, device=None) -> torch.Tensor:
    """[n] mount pitch (rad): nominal, plus U(-r, r) deg when cfg.mount_pitch_rand_deg = r > 0 (one draw of n uniforms
    either way, so the generator's stream does not depend on the option)."""
    u = torch.rand(n, generator=generator, device=device)
    deg = cfg.mount_pitch_deg + (2.0 * u - 1.0) * cfg.mount_pitch_rand_deg
    return torch.deg2rad(deg)


# ---- Warp kernel -----------------------------------------------------------------------------------------------------
@wp.func
def _box_entry_t(ro: wp.vec3, rd: wp.vec3, lo: wp.vec3, hi: wp.vec3, eps: float):
    """Entry distance into an axis-aligned box (the exit distance if the origin is inside); -1 if no hit."""
    tmin = float(-1.0e30)
    tmax = float(1.0e30)
    miss = int(0)
    for i in range(3):
        if wp.abs(rd[i]) < 1.0e-12:
            if ro[i] < lo[i] or ro[i] > hi[i]:
                miss = 1
        else:
            a = (lo[i] - ro[i]) / rd[i]
            b = (hi[i] - ro[i]) / rd[i]
            tmin = wp.max(tmin, wp.min(a, b))
            tmax = wp.min(tmax, wp.max(a, b))
    t = float(-1.0)
    if miss == 0 and tmax >= tmin and tmax > eps:
        if tmin > eps:
            t = tmin
        else:
            t = tmax
    return t


@wp.kernel
def _vnext_depth_kernel(
    mesh_ids: wp.array(dtype=wp.uint64),
    use_mesh: int,
    box_lo: wp.array2d(dtype=wp.vec3),
    box_hi: wp.array2d(dtype=wp.vec3),
    num_boxes: int,
    origins: wp.array(dtype=wp.vec3),
    rot: wp.array(dtype=wp.mat33),
    rays_C: wp.array(dtype=wp.vec3),
    far_plane: float,
    eps: float,
    floor_on: int,
    floor_z: float,
    ceil_on: int,
    ceil_z: float,
    tgt_on: wp.array(dtype=wp.int32),
    tgt_p: wp.array(dtype=wp.vec3),
    tgt_q: wp.array(dtype=wp.quat),
    tgt_half: wp.array(dtype=wp.vec3),
    out_range: wp.array2d(dtype=float),
    out_kind: wp.array2d(dtype=wp.int32),
    out_dir: wp.array2d(dtype=wp.vec3),
):
    """One ray per (env, pixel): body-fixed camera rotation, nearest of mesh / boxes / floor / ceiling / target."""
    e, p = wp.tid()
    ro = origins[e]
    rd = wp.normalize(rot[e] * rays_C[p])
    best = float(far_plane)
    kind = int(0)
    if use_mesh != 0:
        t = float(0.0)
        u = float(0.0)
        v = float(0.0)
        sign = float(0.0)
        normal = wp.vec3()
        face = int(0)
        if wp.mesh_query_ray(mesh_ids[e], ro, rd, best, t, u, v, sign, normal, face):
            if t > eps and t < best:
                best = t
                kind = 1
    for k in range(num_boxes):
        tb = _box_entry_t(ro, rd, box_lo[e, k], box_hi[e, k], eps)
        if tb > eps and tb < best:
            best = tb
            kind = 1
    if floor_on != 0 and rd[2] < -1.0e-9:
        tf = (floor_z - ro[2]) / rd[2]
        if tf > eps and tf < best:
            best = tf
            kind = 2
    if ceil_on != 0 and rd[2] > 1.0e-9:
        tc = (ceil_z - ro[2]) / rd[2]
        if tc > eps and tc < best:
            best = tc
            kind = 3
    if tgt_on[e] != 0:
        qi = wp.quat_inverse(tgt_q[e])
        ro_l = wp.quat_rotate(qi, ro - tgt_p[e])
        rd_l = wp.quat_rotate(qi, rd)
        h = tgt_half[e]
        tt = _box_entry_t(ro_l, rd_l, -h, h, eps)
        if tt > eps and tt < best:
            best = tt
            kind = 4
    if kind == 0:
        best = wp.inf
    out_range[e, p] = best
    out_kind[e, p] = kind
    out_dir[e, p] = rd


def _wp_device(device) -> str:
    d = torch.device(device)
    return "cpu" if d.type == "cpu" else "cuda:%d" % (d.index if d.index is not None else torch.cuda.current_device())


def boxes_to_warp_meshes(lo: torch.Tensor, hi: torch.Tensor, device="cpu"):
    """One Warp mesh per env from axis-aligned boxes lo / hi [N, K, 3] (12 triangles each; boxes with any lo >= hi are
    skipped). Returns (meshes, ids): keep `meshes` alive while the ids are used. For tests and CPU use; Isaac supplies
    its own meshes (warp_env.CONST_WARP_MESH_ID_LIST)."""
    corners = np.array([[i, j, k] for i in (0, 1) for j in (0, 1) for k in (0, 1)], dtype=np.int64)
    # 12 triangles over the corner index i*4 + j*2 + k
    tri = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5],      # x = lo, x = hi
                    [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6],      # y = lo, y = hi
                    [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]],     # z = lo, z = hi
                   dtype=np.int32)
    lo_n, hi_n = lo.detach().cpu().double().numpy(), hi.detach().cpu().double().numpy()
    meshes, ids = [], []
    for e in range(lo_n.shape[0]):
        pts, idx = [], []
        for k in range(lo_n.shape[1]):
            a, b = lo_n[e, k], hi_n[e, k]
            if np.any(a >= b):
                continue
            v = np.where(corners == 0, a[None, :], b[None, :])
            idx.append(tri + 8 * len(pts))
            pts.append(v)
        if not pts:                       # a degenerate far-away triangle keeps the mesh valid
            pts = [np.array([[1e4, 1e4, 1e4], [1e4 + 1, 1e4, 1e4], [1e4, 1e4 + 1, 1e4]] + [[1e4, 1e4, 1e4]] * 5)]
            idx = [np.array([[0, 1, 2]], dtype=np.int32)]
        P = np.concatenate(pts, 0).astype(np.float32)
        I = np.concatenate(idx, 0).astype(np.int32).reshape(-1)
        m = wp.Mesh(points=wp.array(P, dtype=wp.vec3, device=device), indices=wp.array(I, dtype=wp.int32, device=device))
        meshes.append(m)
        ids.append(m.id)
    return meshes, ids


class WarpDepthRenderer:
    """Batched body-fixed depth render. `mesh_ids` (list of uint64, one per env) and / or analytic boxes."""

    def __init__(self, num_envs: int, cfg: RenderConfig = RenderConfig(), device="cpu", mesh_ids=None,
                 boxes_lo: Optional[torch.Tensor] = None, boxes_hi: Optional[torch.Tensor] = None):
        wp.init()
        self.cfg, self.N = cfg, int(num_envs)
        self.device = torch.device(device)
        self.wp_device = _wp_device(self.device)
        self.cam = cfg.camera()
        self.H, self.W = self.cam.height, self.cam.width
        self.rays_C = unit_rays_C(self.cam, self.device).contiguous()
        self.P = self.rays_C.shape[0]
        self.mount_pitch = torch.full((self.N,), math.radians(cfg.mount_pitch_deg), device=self.device)
        if mesh_ids is not None:
            if len(mesh_ids) != self.N:
                raise ValueError("mesh_ids must hold one mesh per env (%d), got %d" % (self.N, len(mesh_ids)))
            self._mesh_ids = wp.array(list(mesh_ids), dtype=wp.uint64, device=self.wp_device)
            self._use_mesh = 1
        else:
            self._mesh_ids = wp.zeros(self.N, dtype=wp.uint64, device=self.wp_device)
            self._use_mesh = 0
        self.set_boxes(boxes_lo, boxes_hi)
        self.range_m = torch.zeros(self.N, self.P, device=self.device)
        self.kind = torch.zeros(self.N, self.P, dtype=torch.int32, device=self.device)
        self.dirs_O = torch.zeros(self.N, self.P, 3, device=self.device)

    def set_boxes(self, lo: Optional[torch.Tensor], hi: Optional[torch.Tensor]):
        """Analytic boxes [N, K, 3] (None = no boxes), lo < hi on every axis (the slab test of a box with lo > hi hits
        the swapped box: park an inactive box far away instead, as Isaac does at -1000 m). Call again when boxes move."""
        if lo is None:
            self._box_lo = torch.zeros(self.N, 1, 3, device=self.device)
            self._box_hi = torch.zeros(self.N, 1, 3, device=self.device)
            self._num_boxes = 0
        else:
            self._box_lo = lo.to(self.device, torch.float32).contiguous()
            self._box_hi = hi.to(self.device, torch.float32).contiguous()
            self._num_boxes = int(lo.shape[1])

    def reset(self, env_ids: torch.Tensor, generator=None):
        """New episode: resample the renderer's mount pitch (nominal unless mount_pitch_rand_deg > 0)."""
        self.mount_pitch[env_ids] = sample_mount_pitch(int(env_ids.numel()), self.cfg, generator, self.device)

    def render(self, p_O: torch.Tensor, q_O_B: torch.Tensor, target_p=None, target_q=None, target_half=None,
               target_active=None) -> RenderOutput:
        """True vehicle poses p [N, 3], q [N, 4] (xyzw, O <- B) -> RenderOutput. Target: centre [N, 3], xyzw quaternion
        [N, 4] (None = axis-aligned), half extents [N, 3], active [N] bool (None = all active when target_p is given)."""
        N, dev = self.N, self.device
        origin, R = camera_pose(p_O.to(dev, torch.float32), q_O_B.to(dev, torch.float32), self.cfg.mount_B,
                                self.mount_pitch)
        if target_p is None:
            t_on = torch.zeros(N, dtype=torch.int32, device=dev)
            t_p = torch.zeros(N, 3, device=dev)
            t_h = torch.zeros(N, 3, device=dev)
            t_q = torch.zeros(N, 4, device=dev)
            t_q[:, 3] = 1.0
        else:
            t_p = target_p.to(dev, torch.float32)
            t_h = target_half.to(dev, torch.float32)
            if target_q is None:
                t_q = torch.zeros(N, 4, device=dev)
                t_q[:, 3] = 1.0
            else:
                t_q = target_q.to(dev, torch.float32)
                t_q = t_q / t_q.norm(dim=-1, keepdim=True).clamp(min=1e-12)
            t_on = (torch.ones(N, dtype=torch.int32, device=dev) if target_active is None
                    else target_active.to(dev).to(torch.int32))
        origin = origin.contiguous()
        R = R.contiguous()
        cfg = self.cfg
        wp.launch(
            kernel=_vnext_depth_kernel,
            dim=(N, self.P),
            inputs=[
                self._mesh_ids, self._use_mesh,
                wp.from_torch(self._box_lo, dtype=wp.vec3), wp.from_torch(self._box_hi, dtype=wp.vec3),
                self._num_boxes,
                wp.from_torch(origin, dtype=wp.vec3), wp.from_torch(R, dtype=wp.mat33),
                wp.from_torch(self.rays_C, dtype=wp.vec3),
                float(cfg.far_plane_m), float(cfg.hit_eps_m),
                int(cfg.floor_z_m is not None), float(cfg.floor_z_m or 0.0),
                int(cfg.ceiling_z_m is not None), float(cfg.ceiling_z_m or 0.0),
                wp.from_torch(t_on.contiguous(), dtype=wp.int32), wp.from_torch(t_p.contiguous(), dtype=wp.vec3),
                wp.from_torch(t_q.contiguous(), dtype=wp.quat), wp.from_torch(t_h.contiguous(), dtype=wp.vec3),
                wp.from_torch(self.range_m, dtype=wp.float32), wp.from_torch(self.kind, dtype=wp.int32),
                wp.from_torch(self.dirs_O, dtype=wp.vec3),
            ],
            device=self.wp_device,
        )
        return RenderOutput(origin=origin, R_O_C=R, dirs_O=self.dirs_O.clone(), range_m=self.range_m.clone(),
                            kind=self.kind.clone())


# ---- pure-torch reference ------------------------------------------------------------------------------------------
def _slab(ro, rd, lo, hi):
    """Slab intervals. ro [..., 3], rd [..., 3], lo / hi [..., 3] broadcastable -> (tmin, tmax, miss) [...]. Same rules as
    the kernel's _box_entry_t: a parallel component (|d| < 1e-12) misses if the origin is outside that slab and imposes
    no bound otherwise; the interval starts at [-1e30, 1e30]."""
    par = rd.abs() < _PAR_EPS
    rd_s = torch.where(par, torch.ones_like(rd), rd)
    a = (lo - ro) / rd_s
    b = (hi - ro) / rd_s
    lo_t = torch.where(par, torch.full_like(a, -_BIG), torch.minimum(a, b))
    hi_t = torch.where(par, torch.full_like(a, _BIG), torch.maximum(a, b))
    outside = par & ((ro < lo) | (ro > hi))
    tmin = lo_t.amax(-1).clamp(min=-_BIG)
    tmax = hi_t.amin(-1).clamp(max=_BIG)
    return tmin, tmax, outside.any(-1)


def _entry(tmin, tmax, miss, eps):
    hit = ~miss & (tmax >= tmin) & (tmax > eps)
    t = torch.where(tmin > eps, tmin, tmax)
    return torch.where(hit, t, torch.full_like(t, float("inf")))


def _quat_rotate_inv(q, v):
    """Rotate v [..., 3] by the inverse of the unit xyzw quaternion q [..., 4] (R^T v), element-wise."""
    R = _quat_rows(q)
    return torch.stack([R[0][i] * v[..., 0] + R[1][i] * v[..., 1] + R[2][i] * v[..., 2] for i in range(3)], -1)


def render_reference(origin, R_O_C, rays_C, *, boxes_lo=None, boxes_hi=None, far_plane_m=20.0, floor_z_m=0.0,
                     ceiling_z_m=None, target_p=None, target_q=None, target_half=None, target_active=None,
                     eps=1.0e-6, amb_eps_m=None, amb_rel=0.0, chunk=256, dtype=torch.float64):
    """Analytic ray cast (pure torch) with the kernel's rules: boxes, floor, ceiling, target; strict nearest; a hit at or
    beyond far_plane_m is NONE. origin [N, 3], R_O_C [N, 3, 3], rays_C [P, 3] unit. Returns (range [N, P] (+inf for
    NONE), kind [N, P] int32, dirs_O [N, P, 3], ambiguous [N, P] bool or None).

    ambiguous (only with amb_eps_m): the pixel's class can legitimately differ between implementations because, within
    tol = amb_eps_m + amb_rel * r along the ray (r = the nearest surface, or the far plane), (a) a box / target slab
    interval nearly closes (|tmax - tmin| < tol: the ray grazes a silhouette edge), (b) the second-nearest surface is
    within tol of the nearest (a junction, e.g. a bar's foot on the floor), or (c) the nearest surface is within tol of
    the far plane."""
    dev = origin.device
    N, P = origin.shape[0], rays_C.shape[0]
    o = origin.to(dtype)
    R = R_O_C.to(dtype)
    rc = rays_C.to(dtype)
    d = torch.stack([R[:, None, i, 0] * rc[None, :, 0] + R[:, None, i, 1] * rc[None, :, 1]
                     + R[:, None, i, 2] * rc[None, :, 2] for i in range(3)], -1)
    d = d / d.norm(dim=-1, keepdim=True)
    rng = torch.full((N, P), float("inf"), dtype=dtype, device=dev)
    kind = torch.zeros(N, P, dtype=torch.int32, device=dev)
    amb = torch.zeros(N, P, dtype=torch.bool, device=dev) if amb_eps_m is not None else None
    inf = float("inf")
    for c0 in range(0, P, chunk):
        dd = d[:, c0:c0 + chunk]                                              # [N, p, 3]
        p = dd.shape[1]
        cands = []                                                            # (t [N, p], kind)
        every_t = []                                                          # every surface's t [N, p, k]
        slabs = []                                                            # (tmin, tmax, miss) for ambiguity
        if boxes_lo is not None and boxes_lo.shape[1] > 0:
            lo = boxes_lo.to(dtype)[:, None, :, :]
            hi = boxes_hi.to(dtype)[:, None, :, :]
            tmin, tmax, miss = _slab(o[:, None, None, :], dd[:, :, None, :], lo, hi)
            tb = _entry(tmin, tmax, miss, eps)                                # [N, p, K]
            cands.append((tb.amin(-1), KIND_SCENE))
            every_t.append(tb)
            slabs.append((tmin, tmax, miss))
        if floor_z_m is not None:
            dz = dd[..., 2]
            tf = (floor_z_m - o[:, None, 2]) / torch.where(dz < -_PLANE_EPS, dz, torch.full_like(dz, -1.0))
            tf = torch.where((dz < -_PLANE_EPS) & (tf > eps), tf, torch.full_like(tf, inf))
            cands.append((tf, KIND_FLOOR))
            every_t.append(tf[..., None])
        if ceiling_z_m is not None:
            dz = dd[..., 2]
            tc = (ceiling_z_m - o[:, None, 2]) / torch.where(dz > _PLANE_EPS, dz, torch.full_like(dz, 1.0))
            tc = torch.where((dz > _PLANE_EPS) & (tc > eps), tc, torch.full_like(tc, inf))
            cands.append((tc, KIND_CEILING))
            every_t.append(tc[..., None])
        if target_p is not None:
            q = (torch.tensor([0.0, 0.0, 0.0, 1.0], dtype=dtype, device=dev).expand(N, 4) if target_q is None
                 else target_q.to(dtype))
            q = q / q.norm(dim=-1, keepdim=True)
            ro_l = _quat_rotate_inv(q, o - target_p.to(dtype))[:, None, :]    # [N, 1, 3]
            rd_l = _quat_rotate_inv(q[:, None, :], dd)                         # [N, p, 3]
            h = target_half.to(dtype)[:, None, :]
            tmin, tmax, miss = _slab(ro_l, rd_l, -h, h)
            if target_active is not None:
                miss = miss | ~target_active.to(dev)[:, None]
            tt = _entry(tmin, tmax, miss, eps)
            cands.append((tt, KIND_TARGET))
            every_t.append(tt[..., None])
            slabs.append((tmin[..., None], tmax[..., None], miss[..., None]))
        best = torch.full((N, p), float(far_plane_m), dtype=dtype, device=dev)
        bk = torch.zeros(N, p, dtype=torch.int32, device=dev)
        for t, k in cands:
            ok = (t > eps) & (t < best)
            best = torch.where(ok, t, best)
            bk = torch.where(ok, torch.full_like(bk, k), bk)
        rng[:, c0:c0 + p] = torch.where(bk == KIND_NONE, torch.full_like(best, inf), best)
        kind[:, c0:c0 + p] = bk
        if amb is not None:
            nearest = torch.where(bk == KIND_NONE, torch.full_like(best, float(far_plane_m)), best)
            tol = amb_eps_m + amb_rel * nearest                                                     # [N, p]
            allt = torch.cat(every_t, -1) if every_t else torch.full((N, p, 1), inf, dtype=dtype, device=dev)
            two = torch.topk(allt, min(2, allt.shape[-1]), dim=-1, largest=False).values
            a = (two[..., 0] - float(far_plane_m)).abs() < tol             # (c): nearest surface, uncapped, at far
            if two.shape[-1] == 2:
                a = a | (torch.isfinite(two[..., 1]) & ((two[..., 1] - two[..., 0]).abs() < tol))  # (b)
            for tmin, tmax, miss in slabs:                                                           # (a)
                tk = tol[..., None]
                near = ~miss & ((tmax - tmin).abs() < tk) & (tmax > -tk) & (tmin < nearest[..., None] + tk)
                a = a | near.any(-1)
            amb[:, c0:c0 + p] = a
    return rng, kind, d, amb


# ---- depth model ---------------------------------------------------------------------------------------------------
def top_invalid_rows(cfg: DepthModelConfig, H: int) -> int:
    return int(round(cfg.top_invalid_frac * H))


def depth_model(out: RenderOutput, rays_C: torch.Tensor, H: int, W: int, cfg: DepthModelConfig = DepthModelConfig(),
                stereo_generator=None, invalid_mask: Optional[torch.Tensor] = None) -> DepthFrame:
    """Render output -> the depth frame the pipeline consumes. invalid_mask [N, H, W] bool from a measured-mask hook
    (True = invalid). Stereo noise draws N * P normals per call (fixed count; pass a dedicated generator)."""
    N, P = out.range_m.shape
    dev = out.range_m.device
    none = out.kind == KIND_NONE
    rng = torch.where(none, torch.full_like(out.range_m, float("inf")), out.range_m)
    rng = torch.where(none & (out.dirs_O[..., 2] < cfg.sky_elev_sin), torch.full_like(rng, cfg.background_m), rng)
    if cfg.sky_false_p > 0:
        from motar_vnext.realism import sky_false_ranges
        rng = sky_false_ranges(rng, none & (out.dirs_O[...,2] >= cfg.sky_elev_sin), stereo_generator, cfg.sky_false_p)
    cz = rays_C[:, 2][None, :]
    z = rng * cz
    fin = torch.isfinite(z)
    if cfg.stereo_sigma_d_px > 0:
        noise = torch.randn(N, P, generator=stereo_generator, device=dev)
        z = torch.where(fin, z + noise * z * z * (cfg.stereo_sigma_d_px / cfg.stereo_fb_pxm), z)
    valid = (fin & (z >= cfg.min_z_m)).view(N, H, W)
    top = top_invalid_rows(cfg, H)
    if top > 0:
        valid[:, :top, :] = False
    if invalid_mask is not None:
        valid = valid & ~invalid_mask.to(dev)
    zf = z.view(N, H, W)
    depth_z = torch.where(valid, torch.nan_to_num(zf, posinf=0.0), torch.zeros_like(zf))
    r = torch.where(valid.view(N, P), torch.nan_to_num(z / cz, posinf=0.0), torch.zeros_like(z))
    far = valid & (r.view(N, H, W) > cfg.free_max_m)
    return DepthFrame(depth_z=depth_z, valid=valid, far=far, range_m=r)


# ---- measured invalid-mask library hook ------------------------------------------------------------------------------
def pool_masks(masks: torch.Tensor, ratio: int, H: int, W: int, pool: str = "all") -> torch.Tensor:
    """Library frames [F, Hl, Wl] -> camera grid [F, H, W]. Camera pixel (r, c) covers library pixels
    [r k, (r + 1) k) x [c k, (c + 1) k), k = ratio = camera downsample / library downsample (an integer; 8 / 2 = 4 for
    the v1 library at 312 x 234). pool 'all': invalid iff every covered library pixel is invalid (the library builder's
    min-valid runtime assumption); 'any': invalid if any is (conservative); 'centre': the pixel at offset k // 2."""
    k = int(ratio)
    F_, Hl, Wl = masks.shape
    if H * k > Hl or W * k > Wl:
        raise ValueError("library %s too small for %d x %d at ratio %d" % (tuple(masks.shape), H, W, k))
    m = masks[:, :H * k, :W * k].reshape(F_, H, k, W, k)
    if pool == "all":
        return m.all(dim=4).all(dim=2)
    if pool == "any":
        return m.any(dim=4).any(dim=2)
    if pool == "centre":
        return m[:, :, k // 2, :, k // 2]
    raise ValueError("pool must be all, any or centre")


class MeasuredInvalidMasks:
    """Measured invalid-mask hook (cams3 library format: tools/cams3_build_mask_library.py; masks bool [F, Hl, Wl]
    True = invalid, scene_start int64 [S + 1]). Each env holds a pointer into the library; per frame the pointer advances
    one recorded frame with probability advance_p and jumps to a uniformly drawn frame with probability jump_p or at
    the end of its scene (navrl_cams3.MeasuredDepth.advance). Three draws of N per call (fixed count)."""

    def __init__(self, masks: torch.Tensor, scene_start, num_envs: int, H: int, W: int, ratio: int,
                 advance_p: float = 0.5, jump_p: float = 0.0, pool: str = "all", generator=None, device="cpu"):
        dev = torch.device(device)
        starts = np.asarray(scene_start, dtype=np.int64)
        if masks.dim() != 3 or starts[0] != 0 or starts[-1] != masks.shape[0] or np.any(np.diff(starts) <= 0):
            raise ValueError("mask library malformed: masks %s, scene_start %s" % (tuple(masks.shape), starts.tolist()))
        self.masks = pool_masks(masks.to(torch.bool), ratio, H, W, pool).to(dev)
        self.scene_end = torch.from_numpy(np.repeat(starts[1:], np.diff(starts))).to(dev)
        self.frames = int(self.masks.shape[0])
        self.advance_p, self.jump_p = float(advance_p), float(jump_p)
        self.gen = generator
        self.N = int(num_envs)
        self.ptr = torch.randint(0, self.frames, (self.N,), generator=self.gen, device=dev)

    @classmethod
    def from_npz(cls, path, sha256: str, num_envs: int, H: int, W: int, ratio: int, **kw):
        with open(path, "rb") as fh:
            data = fh.read()
        got = hashlib.sha256(data).hexdigest()
        if got != sha256:
            raise ValueError("mask library %s: SHA-256 %s, expected %s" % (path, got, sha256))
        with np.load(path) as z:
            masks = torch.from_numpy(np.asarray(z["masks"], dtype=bool))
            starts = np.asarray(z["scene_start"], dtype=np.int64)
        return cls(masks, starts, num_envs, H, W, ratio, **kw)

    def reset(self, env_ids: torch.Tensor):
        self.ptr[env_ids] = torch.randint(0, self.frames, (int(env_ids.numel()),), generator=self.gen,
                                          device=self.ptr.device)

    def step(self) -> torch.Tensor:
        """Advance every pointer one frame and return the current masks [N, H, W]."""
        n, dev = self.N, self.ptr.device
        adv = (torch.rand(n, generator=self.gen, device=dev) < self.advance_p).long()
        nxt = self.ptr + adv
        jump = torch.rand(n, generator=self.gen, device=dev) < self.jump_p
        jump = jump | (nxt >= self.scene_end[self.ptr])
        fresh = torch.randint(0, self.frames, (n,), generator=self.gen, device=dev)
        self.ptr = torch.where(jump, fresh, nxt)
        return self.masks[self.ptr]
