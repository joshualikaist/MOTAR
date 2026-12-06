"""Compact actor observation and asymmetric critic state for the vNext C plan (spec 21.9; Isaac port plan stage 1).

Actor (all deployable; nothing here reads ground truth):
- `actor_map` [2, 32, 32] float32: heading-aligned crop of the local voxel map, 0.2 m cells (covers +-3.2 m, i.e. the whole
  6.4 m map window; corners of the rotated crop outside the window read as unknown). Each cell pools 2 x 2 voxel columns
  (0.1 m) over 3 voxel layers in the band z_est +- 0.15 m (the vehicle body +- the filter's 0.10 m vertical inflation;
  a taller band reads unknown near the vehicle, because upward rays without a return are sky-invalid and a +0.25 m
  layer at 1 m needs a 13 deg upward ray). Channel 0 = any voxel OCCUPIED or STALE_OCCUPIED; channel 1 =
  any voxel UNKNOWN or STALE_FREE (or outside the window); free = both 0 (both 1 is possible).
- `actor_belief` [1, 32, 32] float32: heading-aligned crop of the presence belief pooled to 1 m cells (+-16 m, which holds
  the 10 m detection range of every viewpoint candidate); value q = p * M / (1 + p * M) with M the number of 1 m cells,
  so a uniform belief reads 0.5 and a ruled-out cell 0.
- `actor_vec` [40] float32, fields and scales in ACTOR_VEC_FIELDS (v2, 2026-12-02: the moving target's estimated
  velocity track_vel_H appended; velocities scaled by 2.0 m/s = our horizontal maximum, D-2026-12-01-5).
Why these crops: the spec-literal 3 x 32 x 32 x 8 map (24,576 values) does not fit the 8 GB rollout budget at 128 envs
(port plan VRAM table); 0.2 m keeps every bar (0.20-0.30 m footprint) at >= 1 cell while one crop covers the whole map
window, and 1 m is the belief's native cell, so the belief crop loses nothing at the centre.

Critic = actor_vec + compact ground truth (GT is allowed for the critic, AGENTS.md observation contract): GT target position
and velocity in the true heading frame, GT minimum obstacle clearance, GT 2-D occupancy crop 32 x 32 at 0.2 m (same
geometry as actor_map). The actor map and belief crops are NOT duplicated into the critic state.

Rotations are element-wise sin/cos arithmetic (no einsum, matmul or affine_grid: rl_games enables TF32 globally and a TF32
GPU matmul/grid-sample would make the GPU crop differ from this CPU reference).
Crop index convention: crop[..., i, j] is the cell centred at x_H = (i + 0.5) * res - n * res / 2 (forward positive),
y_H = (j + 0.5) * res - n * res / 2 (left positive), H = heading frame of the estimated yaw.
"""
from __future__ import annotations

import math

import torch

from motar_vnext import local_map as LM

SCHEMA_VERSION = "vnext-obs-v2"   # v2 (2026-12-02, moving target D-2026-12-01-5): + track_vel_H, velocity scale 2.0,
                                  # r_low on the relative closing speed
DTYPE = torch.float32

MAP_CROP_N = 32
MAP_CROP_RES_M = 0.2
MAP_SUB = 2                       # 2 x 2 voxel columns per crop cell (0.1 m voxels)
MAP_Z_HALF_M = 0.15
MAP_Z_SAMPLES = 3
BELIEF_CROP_N = 32
BELIEF_CROP_RES_M = 1.0

# normalisation scales (divide by)
POS_SCALE_M = 10.0
STD_SCALE_M = 5.0
VEL_SCALE_MPS = 2.0               # our horizontal maximum (NAVRL_MAX_VELOCITY) since D-2026-12-01-5; 1.5 in schema v1
VZ_SCALE_MPS = 0.5
YAW_RATE_SCALE = 1.5708
TIME_SCALE_S = 10.0
SUBGOAL_SCALE_M = 5.0
CLEAR_SCALE_M = 3.0

ACTOR_VEC_FIELDS = (
    ("track_active", 1),          # 0/1
    ("track_confirmed", 1),       # 3 of the last 5 frames detected (spec 21.3)
    ("track_rel_H", 3),           # track position - estimated position, heading frame, / 10 m (0 if inactive)
    ("track_std_H", 3),           # position std along x_H, y_H, z, / 5 m, clipped to 1 (0 if inactive)
    ("track_corr_xy", 1),         # x_H-y_H correlation of the track covariance
    ("r_hat", 1),                 # range from the last box (fx W_ref / w along the ray), / 10 m (0 if inactive)
    ("r_low", 1),                 # 0.862 r_hat - v_close t_lat (spec 21.2 A3), / 10 m; v_close relative to the track (v2)
    ("time_since_det", 1),        # s / 10, clipped to 1 (1 = never)
    ("box_clipped", 1),           # last detection's box touched the image edge (spec 22.3)
    ("ego_vel_B", 3),             # estimated velocity in body FLU / 2.0 m/s
    ("gravity_B", 3),             # unit gravity direction in body FLU
    ("yaw_rate", 1),              # / 1.5708 rad/s
    ("prev_cmd_H", 4),            # previous sent command: vx_H, vy_H / 2.0, vz / 0.5, yaw rate / 1.5708
    ("mode_onehot", 8),           # SEARCH CONFIRM OBSERVE FINAL RE_SEARCH HOLD RECOVER SCAN (SCAN added 2026-12-01,
                                  # D-2026-12-01-2; 7 -> 8 slots, no policy was trained on the 7-slot schema)
    ("subgoal_rel_H", 2),         # sub-goal point - estimated position, heading frame, / 5 m, clipped to +-1
    ("subgoal_heading", 2),       # cos, sin of (sub-goal heading - yaw)
    ("stop_hold_latched", 1),     # the non-learned STOP-HOLD latch is overriding the command
    ("track_vel_H", 3),           # track (CV Kalman) velocity estimate, heading frame, / 2.0 m/s (0 if inactive); v2
)
ACTOR_VEC_DIM = sum(n for _, n in ACTOR_VEC_FIELDS)
ACTOR_MAP_SHAPE = (2, MAP_CROP_N, MAP_CROP_N)
ACTOR_BELIEF_SHAPE = (1, BELIEF_CROP_N, BELIEF_CROP_N)
ACTOR_FLAT_DIM = 2 * MAP_CROP_N ** 2 + BELIEF_CROP_N ** 2 + ACTOR_VEC_DIM

CRITIC_GT_FIELDS = (
    ("gt_target_rel_H", 3),       # GT target - true position, true heading frame, / 10 m
    ("gt_target_vel_H", 3),       # GT target velocity, true heading frame, / 2.0 m/s
    ("gt_min_clear", 1),          # GT min obstacle distance - vehicle radius, clipped [-1, 3] m, / 3 m
    ("gt_occ_crop", MAP_CROP_N * MAP_CROP_N),   # GT 2-D occupancy, true pose, same crop geometry as actor_map
)
CRITIC_DIM = ACTOR_VEC_DIM + sum(n for _, n in CRITIC_GT_FIELDS)

SCHEMA = {
    "actor_map": {"shape": ACTOR_MAP_SHAPE, "dtype": DTYPE},
    "actor_belief": {"shape": ACTOR_BELIEF_SHAPE, "dtype": DTYPE},
    "actor_vec": {"shape": (ACTOR_VEC_DIM,), "dtype": DTYPE},
    "actor_flat": {"shape": (ACTOR_FLAT_DIM,), "dtype": DTYPE},
    "critic": {"shape": (CRITIC_DIM,), "dtype": DTYPE},
}


def heading_points(p_xy: torch.Tensor, yaw: torch.Tensor, n: int, res: float, sub: int = 1) -> torch.Tensor:
    """World xy [N, n, n, sub*sub, 2] of the sub-samples of a heading-aligned n x n crop of cell size res centred on
    p_xy [N, 2]. Element-wise rotation x_O = p + c x_H - s y_H, y_O = p + s x_H + c y_H."""
    dev = p_xy.device
    k = torch.arange(n, device=dev, dtype=torch.float32) * res - 0.5 * n * res
    o = (torch.arange(sub, device=dev, dtype=torch.float32) + 0.5) * (res / sub)
    a = (k[:, None] + o[None, :])                                         # [n, sub]
    xh = a[:, None, :, None].expand(n, n, sub, sub).reshape(n, n, sub * sub)
    yh = a[None, :, None, :].expand(n, n, sub, sub).reshape(n, n, sub * sub)
    c, s = torch.cos(yaw)[:, None, None, None], torch.sin(yaw)[:, None, None, None]
    x = p_xy[:, 0, None, None, None] + c * xh[None] - s * yh[None]
    y = p_xy[:, 1, None, None, None] + s * xh[None] + c * yh[None]
    return torch.stack([x, y], -1)


def map_crop(lmap: LM.LocalMap, cls_ring: torch.Tensor, p_est: torch.Tensor, yaw: torch.Tensor) -> torch.Tensor:
    """[N, 2, 32, 32] actor map crop from the ring-layout classes of this step (computed once per step)."""
    N = p_est.shape[0]
    dev = p_est.device
    n, sub, nz = MAP_CROP_N, MAP_SUB, MAP_Z_SAMPLES
    xy = heading_points(p_est[:, :2], yaw, n, MAP_CROP_RES_M, sub)                       # [N, n, n, s2, 2]
    v = lmap.cfg.voxel_m
    zs = p_est[:, 2, None] + (torch.arange(nz, device=dev, dtype=torch.float32) - 0.5 * (nz - 1)) * v   # [N, nz]
    ix = torch.floor(xy[..., 0] / v).long()[..., None].expand(N, n, n, sub * sub, nz)
    iy = torch.floor(xy[..., 1] / v).long()[..., None].expand(N, n, n, sub * sub, nz)
    iz = torch.floor((zs - lmap.cfg.z0_m) / v).long()[:, None, None, None, :].expand(N, n, n, sub * sub, nz)
    org = lmap.origin[:, None, None, None, None, :]
    inwin = lmap._in_window(ix, iy, iz, org)
    env = torch.arange(N, device=dev)[:, None, None, None, None].expand_as(ix)
    fl = lmap._flat(env, ix, iy, iz.clamp(0, lmap.cfg.dims[2] - 1)).clamp(0, cls_ring.numel() - 1)
    c = cls_ring.reshape(-1)[fl]
    occ = inwin & ((c == LM.OCCUPIED) | (c == LM.STALE_OCCUPIED))
    unk = ~inwin | (c == LM.UNKNOWN) | (c == LM.STALE_FREE)
    ch0 = occ.flatten(3).any(-1)
    ch1 = unk.flatten(3).any(-1)
    return torch.stack([ch0, ch1], 1).to(DTYPE)


def map_crop_band(lmap: LM.LocalMap, cls_ring: torch.Tensor, p_est: torch.Tensor, yaw: torch.Tensor,
                  z_half_m: float = MAP_Z_HALF_M) -> torch.Tensor:
    """[N, 2, 32, 32] actor map crop for any voxel size (2026-12-01; moved from the Isaac stage-3 wrapper's
    map_crop_isaac): the same 32 x 32 heading-aligned cells of 0.2 m (+-3.2 m), 2 x 2 sub-samples per cell and the same
    channels as map_crop (ch 0 any OCCUPIED / STALE_OCCUPIED, ch 1 any UNKNOWN / STALE_FREE / outside the window), over
    exactly the voxel layers that intersect the height band z_est +- z_half_m (layer k counts if its box
    [z0 + k v, z0 + (k+1) v) meets [z - h, z + h]). map_crop (the bench crop, 3 samples at z and z +- one voxel) stays the
    default; pipeline.PipelineConfig.actor_map_crop selects this one."""
    N = p_est.shape[0]
    dev = p_est.device
    n, sub = MAP_CROP_N, MAP_SUB
    v = lmap.cfg.voxel_m
    nz = int(math.ceil(2.0 * z_half_m / v - 1e-9)) + 1                                     # most layers a band meets
    xy = heading_points(p_est[:, :2], yaw, n, MAP_CROP_RES_M, sub)                       # [N, n, n, s2, 2]
    lo = torch.floor((p_est[:, 2] - z_half_m - lmap.cfg.z0_m) / v).long()                # [N]
    hi = torch.floor((p_est[:, 2] + z_half_m - lmap.cfg.z0_m) / v).long()
    iz1 = lo[:, None] + torch.arange(nz, device=dev)[None, :]                             # [N, nz]
    use = (iz1 <= hi[:, None])[:, None, None, None, :]
    ix = torch.floor(xy[..., 0] / v).long()[..., None].expand(N, n, n, sub * sub, nz)
    iy = torch.floor(xy[..., 1] / v).long()[..., None].expand(N, n, n, sub * sub, nz)
    iz = iz1[:, None, None, None, :].expand(N, n, n, sub * sub, nz)
    org = lmap.origin[:, None, None, None, None, :]
    inwin = lmap._in_window(ix, iy, iz, org)
    env = torch.arange(N, device=dev)[:, None, None, None, None].expand_as(ix)
    fl = lmap._flat(env, ix, iy, iz.clamp(0, lmap.cfg.dims[2] - 1)).clamp(0, cls_ring.numel() - 1)
    c = cls_ring.reshape(-1)[fl]
    occ = use & inwin & ((c == LM.OCCUPIED) | (c == LM.STALE_OCCUPIED))
    unk = use & (~inwin | (c == LM.UNKNOWN) | (c == LM.STALE_FREE))
    return torch.stack([occ.flatten(3).any(-1), unk.flatten(3).any(-1)], 1).to(DTYPE)


MAP_CROPS = {"bench": map_crop, "band": map_crop_band}


def belief_crop(prob: torch.Tensor, m: int, cell_m: float, half_extent_m: float, p_est, yaw) -> torch.Tensor:
    """[N, 1, 32, 32] belief crop from a pooled belief prob [N, m*m] (cell cell_m, grid centred on O's origin)."""
    N = p_est.shape[0]
    xy = heading_points(p_est[:, :2], yaw, BELIEF_CROP_N, BELIEF_CROP_RES_M, 1)[..., 0, :]   # [N, n, n, 2]
    ij = torch.floor((xy + half_extent_m) / cell_m).long()
    inside = ((ij >= 0) & (ij < m)).all(-1)
    flat = (ij[..., 0].clamp(0, m - 1) * m + ij[..., 1].clamp(0, m - 1)).reshape(N, -1)
    pv = torch.gather(prob, 1, flat).reshape(N, BELIEF_CROP_N, BELIEF_CROP_N) * float(m * m)
    q = torch.where(inside, pv / (1.0 + pv), torch.zeros_like(pv))
    return q[:, None].to(DTYPE)


def _rot_O_to_H(x, y, yaw):
    c, s = torch.cos(yaw), torch.sin(yaw)
    return c * x + s * y, -s * x + c * y


def _quat_rows(q):
    """Rotation matrix entries of an xyzw quaternion, element-wise (same formula as geometry.quat_to_rotmat)."""
    q = q / q.norm(dim=-1, keepdim=True).clamp(min=1e-12)
    x, y, z, w = q.unbind(-1)
    return ((1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)),
            (2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)),
            (2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)))


def actor_vector(*, t: float, p_est, q_est, v_est, yaw_rate_est, yaw, track_x, track_P, track_active, track_confirmed,
                 r_hat, t_last_det, clipped, prev_cmd_H, mode, subgoal_xy, subgoal_heading, latched,
                 num_modes: int = 8, t_lat_s: float = 0.2) -> torch.Tensor:
    """[N, ACTOR_VEC_DIM] in the order of ACTOR_VEC_FIELDS (deployable inputs only)."""
    act = track_active.to(DTYPE)
    rel = track_x[:, :3] - p_est
    rx, ry = _rot_O_to_H(rel[:, 0], rel[:, 1], yaw)
    rel_H = torch.stack([rx, ry, rel[:, 2]], -1) / POS_SCALE_M * act[:, None]
    c, s = torch.cos(yaw), torch.sin(yaw)
    Pxx, Pyy, Pxy, Pzz = track_P[:, 0, 0], track_P[:, 1, 1], track_P[:, 0, 1], track_P[:, 2, 2]
    Hxx = c * c * Pxx + 2 * c * s * Pxy + s * s * Pyy
    Hyy = s * s * Pxx - 2 * c * s * Pxy + c * c * Pyy
    Hxy = -c * s * Pxx + (c * c - s * s) * Pxy + c * s * Pyy
    sx, sy, sz = Hxx.clamp(min=0).sqrt(), Hyy.clamp(min=0).sqrt(), Pzz.clamp(min=0).sqrt()
    std_H = (torch.stack([sx, sy, sz], -1) / STD_SCALE_M).clamp(max=1.0) * act[:, None]
    corr = (Hxy / (sx * sy).clamp(min=1e-9)).clamp(-1.0, 1.0) * act
    d = rel[:, :2].norm(dim=-1)
    u = rel[:, :2] / d.clamp(min=1e-6)[:, None]
    v_close = ((v_est[:, :2] - track_x[:, 3:5]) * u).sum(-1).clamp(min=0.0)     # relative closing speed (v2)
    rh = r_hat * act
    rl = (0.862 * r_hat - v_close * t_lat_s) * act
    tsd = ((float(t) - t_last_det) / TIME_SCALE_S).clamp(0.0, 1.0)
    R = _quat_rows(q_est)
    vel_B = torch.stack([R[0][i] * v_est[:, 0] + R[1][i] * v_est[:, 1] + R[2][i] * v_est[:, 2] for i in range(3)], -1)
    grav_B = torch.stack([-R[2][i] for i in range(3)], -1)                     # R^T (0, 0, -1)
    pc = prev_cmd_H / torch.tensor([VEL_SCALE_MPS, VEL_SCALE_MPS, VZ_SCALE_MPS, YAW_RATE_SCALE],
                                   device=p_est.device, dtype=DTYPE)
    onehot = torch.nn.functional.one_hot(mode.clamp(0, num_modes - 1), num_modes).to(DTYPE)
    sgx, sgy = _rot_O_to_H(subgoal_xy[:, 0] - p_est[:, 0], subgoal_xy[:, 1] - p_est[:, 1], yaw)
    sg = (torch.stack([sgx, sgy], -1) / SUBGOAL_SCALE_M).clamp(-1.0, 1.0)
    dh = subgoal_heading - yaw
    sgh = torch.stack([torch.cos(dh), torch.sin(dh)], -1)
    tvx, tvy = _rot_O_to_H(track_x[:, 3], track_x[:, 4], yaw)
    tvel_H = torch.stack([tvx, tvy, track_x[:, 5]], -1) / VEL_SCALE_MPS * act[:, None]
    cols = [act[:, None], track_confirmed.to(DTYPE)[:, None], rel_H, std_H, corr[:, None],
            (rh / POS_SCALE_M)[:, None], (rl / POS_SCALE_M)[:, None], tsd[:, None], clipped.to(DTYPE)[:, None],
            vel_B / VEL_SCALE_MPS, grav_B, (yaw_rate_est / YAW_RATE_SCALE)[:, None], pc, onehot, sg, sgh,
            latched.to(DTYPE)[:, None], tvel_H]
    out = torch.cat([x.to(DTYPE) for x in cols], -1)
    assert out.shape[1] == ACTOR_VEC_DIM
    return out


def pack_actor(obs: dict) -> torch.Tensor:
    """Flat actor input [N, ACTOR_FLAT_DIM] = map (2x32x32) | belief (32x32) | vector."""
    N = obs["actor_vec"].shape[0]
    return torch.cat([obs["actor_map"].reshape(N, -1), obs["actor_belief"].reshape(N, -1), obs["actor_vec"]], -1)


def unpack_actor(flat: torch.Tensor) -> dict:
    N = flat.shape[0]
    a = 2 * MAP_CROP_N ** 2
    b = a + BELIEF_CROP_N ** 2
    return {"actor_map": flat[:, :a].reshape(N, *ACTOR_MAP_SHAPE),
            "actor_belief": flat[:, a:b].reshape(N, *ACTOR_BELIEF_SHAPE), "actor_vec": flat[:, b:]}


# ---- critic (ground truth allowed) ----------------------------------------------------------------------------------
def discs_inside_fn(bar_xy, bar_r, bar_h, z_ref, k_near: int = 48, *, point_chunk_size: int = 0):
    """GT occupancy function for vertical cylinder bars (bench scene): fn(points_xy [N, M, 2]) -> bool [N, M], True
    inside a bar whose top reaches the band z_ref [N] - 0.3 m. Only the k_near bars nearest to the crop centre are
    tested (the crop reaches 4.53 m; at the 205-bar density a 4.53 m disc holds ~8 bars). Exact difference norms.
    Optional point chunks bound the transient [N,points,bars,2] difference while
    preserving the selected bars and the per-point norm/reduction. Zero keeps
    the original unchunked path.
    """
    if type(point_chunk_size) is not int or point_chunk_size < 0:
        raise ValueError('point_chunk_size must be a nonnegative integer')
    def fn(pts, centre_xy):
        d0 = (bar_xy - centre_xy[:, None, :]).norm(dim=-1) - bar_r
        d0 = torch.where(bar_r > 0, d0, torch.full_like(d0, float("inf")))
        k = min(k_near, d0.shape[1])
        idx = torch.topk(d0, k, dim=1, largest=False).indices
        bxy = torch.gather(bar_xy, 1, idx[..., None].expand(-1, -1, 2))
        br = torch.gather(bar_r, 1, idx)
        bh = torch.gather(bar_h, 1, idx)
        tall = (br > 0) & (bh >= (z_ref[:, None] - MAP_Z_HALF_M))
        if point_chunk_size:
            inside = torch.empty(pts.shape[:2], dtype=torch.bool, device=pts.device)
            for start in range(0, pts.shape[1], point_chunk_size):
                stop = start + point_chunk_size
                dd = (pts[:, start:stop, None, :] - bxy[:, None, :, :]).norm(dim=-1)
                inside[:, start:stop] = ((dd <= br[:, None, :]) & tall[:, None, :]).any(-1)
            return inside
        dd = (pts[:, :, None, :] - bxy[:, None, :, :]).norm(dim=-1)              # [N, M, k]
        return ((dd <= br[:, None, :]) & tall[:, None, :]).any(-1)
    return fn


def gt_occupancy_crop(inside_fn, p_true, yaw_true) -> torch.Tensor:
    """[N, 32, 32] GT 2-D occupancy (any of the 2 x 2 sub-samples inside an obstacle), heading-aligned at the TRUE pose."""
    N = p_true.shape[0]
    n, sub = MAP_CROP_N, MAP_SUB
    xy = heading_points(p_true[:, :2], yaw_true, n, MAP_CROP_RES_M, sub)
    occ = inside_fn(xy.reshape(N, -1, 2), p_true[:, :2]).reshape(N, n, n, sub * sub).any(-1)
    return occ.to(DTYPE)


def critic_state(actor_vec, *, gt_target_rel_O, gt_target_vel_O, yaw_true, gt_min_clear_m, gt_occ) -> torch.Tensor:
    """[N, CRITIC_DIM] = actor_vec | GT target rel (H) | GT target vel (H) | GT clearance | GT occupancy crop."""
    N = actor_vec.shape[0]
    rx, ry = _rot_O_to_H(gt_target_rel_O[:, 0], gt_target_rel_O[:, 1], yaw_true)
    vx, vy = _rot_O_to_H(gt_target_vel_O[:, 0], gt_target_vel_O[:, 1], yaw_true)
    rel = torch.stack([rx, ry, gt_target_rel_O[:, 2]], -1) / POS_SCALE_M
    vel = torch.stack([vx, vy, gt_target_vel_O[:, 2]], -1) / VEL_SCALE_MPS
    clr = (gt_min_clear_m.clamp(-1.0, 3.0) / CLEAR_SCALE_M)[:, None]
    out = torch.cat([actor_vec, rel.to(DTYPE), vel.to(DTYPE), clr.to(DTYPE), gt_occ.reshape(N, -1).to(DTYPE)], -1)
    assert out.shape[1] == CRITIC_DIM
    return out
