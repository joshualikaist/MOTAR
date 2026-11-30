"""X1 memory benchmark (spec 7.7 and section 17 row X1; review r2 N-P2-10, N-P2-11). CPU, pure torch.

Preregistration: docs/plans/prereg_vnext_x1_v1_2026-11-30.md and its amendment 1
(docs/plans/prereg_vnext_x1_v1_amendment1_2026-11-30.md: primary metric in the 1.0 m stopping envelope, zero-event and
episode-level rules, post-jump Stage B, gated known-bad controls at claim scale). Runner: tools/vnext_x1_run.py.

What it measures: for open-loop scripted trajectories (no planner) through the analytic bar scene, how often the
planner/filter grid of the local map (local_map.LocalMap.blocked_window) presents ground-truth-occupied space in the
vehicle's reachable disc as traversable (false-free rate, FFR), under an injected VIO error (drift, yaw drift, jumps)
and four jump-handling arms. GT occupancy is exact bar geometry, never voxelised.

Reused, not duplicated: scene.random_bar_scene / raycast (GT geometry and depth), geometry.PinholeCamera /
camera_pose_O (body-fixed camera), local_map.LocalMap (integration, classes, blocked_window, window_lookup). The depth
model follows bench.py (background / sky rule, top rows, 8x8 blobs, MinZ) because bench.py inlines it; the differences
are listed in Sensor.

Frames: O is the simulation world. The estimated frame is O_est = rigid error transform of O about the episode start
p0 (the VIO origin, spec 5.1): x_est = p0 + Rz(psi_e) (x - p0) + delta.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field, replace
import math
import time

import torch

from motar_vnext import geometry as G
from motar_vnext import local_map as LM
from motar_vnext import scene as S

TRAJ_TYPES = ("FWD_TURN", "STRAFE", "ORBIT_LOOK_IN")
EGO_ARMS = ("E0", "E1", "E2", "E1X10")      # E1X10: drift and yaw walk x 10 (ungated stress arm, amendment 1)
DRIFT_STRESS = 10.0
HANDLING = ("NONE", "STALE", "REPOSE_EST", "REPOSE_ORACLE")
MAP_CANDIDATES = {                       # spec 7.7 (z0 = 0, vertical band 0-2.4 m)
    "a": dict(voxel_m=0.10, dims=(64, 64, 24)),
    "b": dict(voxel_m=0.15, dims=(64, 64, 16)),
    "c": dict(voxel_m=0.20, dims=(64, 64, 12)),
}
TAUS_S = (5.0, 10.0, 20.0)
DOWNSAMPLES = (8, 4)                     # 78 x 58 and 156 x 117 from 624 x 468
FOV_BIN_NAMES = ("0-2", "2-5", "5-10", "10-20", "20+", "never")
CLASS_NAMES = ("UNKNOWN", "FREE", "OCCUPIED", "STALE_OCCUPIED", "STALE_FREE")
PREREG_SEED_BASE = 61001
PREREG_ENVS = 32
PREREG_EPISODE_S = 30.0
# independent generator streams per episode: seed + offset (pairing across cells, batch-size independence)
SEED_STREAMS = {"ego": 1_000_003, "jump": 2_000_003, "imu": 3_000_003, "blob": 4_000_003, "stereo": 5_000_003}
BOOT_SEED = 61000
BOOT_N = 2000
FFR_THRESHOLD = 0.01
MAX_EVENT_EPISODES = 1                     # amendment 1: at most 1 episode with any false-free point (design choice)
CONTROL_MIN_EVENT_EPISODES = 3             # amendment 1: a known-bad control must show >= 3 event episodes
COVERAGE_MIN_BARS_PER_TYPE = 10            # amendment 1: distinct bars entering the 1.0 m disc, per trajectory type
                                           # (dev smoke: 2.0 per episode, about 22 per type expected at 32 episodes)
COVERAGE_MIN_JUMP_EPISODES = 20            # amendment 1: Stage B episodes with >= 1 post-jump evaluation
CONTROL_UNKNOWN_FREE = "CONTROL_unknown_free"
CONTROL_FS60 = "CONTROL_free_sphere_060"   # gated known-bad (amendment 1); was the ungated DIAG_E1_Ma_tau10_d8_fs60
INFO_DRIFT = "INFO_E1x10_Ma_tau10_d8"      # ungated drift-stress arm (amendment 1)


@dataclass(frozen=True)
class X1Config:
    # episode and vehicle response (bench.py priors; the scripted command passes through a first-order lag)
    episode_s: float = 30.0
    dt: float = 0.1
    substeps: int = 5
    alt_m: float = 1.5
    tau_v_s: float = 0.25               # midpoint of the bench prior 0.15-0.35 s (PROPOSED; vehicle response UNKNOWN)
    a_max_mps2: float = 6.0             # bench.py
    # scripted trajectories (parent design 2026-11-30; yaw rate 90 deg/s = vNext cap, user 2026-11-30)
    fwd_speed_mps: float = 1.0
    fwd_s: float = 5.0
    turn_deg: float = 90.0
    turn_rate_dps: float = 90.0
    strafe_speed_mps: float = 0.8
    strafe_left_s: float = 4.0
    strafe_fwd_s: float = 3.0
    orbit_r_m: float = 2.5
    orbit_speed_mps: float = 0.8
    orbit_k_radial: float = 1.0         # radial correction gain (1/s) that keeps the lagged vehicle on the circle
    # scene (S3-W density: 205 bars in 40 x 40 m, bars_h3_thin radii)
    num_bars: int = 205
    arena_half_m: float = 20.0
    bar_r_range: tuple = (0.10, 0.15)
    bar_h_m: float = 3.0
    clear_m: float = 0.35               # bars whose surface comes within 0.35 m (vehicle 0.20 + 0.15) are removed
    # sensor (bench.py model + stereo noise)
    mount_pitch_deg: float = -1.7       # optical axis 1.7 deg ABOVE body x (ESTIMATED, spec 22.1); geometry: + = down
    top_invalid_frac: float = 19.0 / 468.0
    blob_invalid_p: float = 0.10
    blob_full_px: int = 64              # invalid blob = 64 x 64 full-resolution pixels (bench: 8 x 8 at downsample 8)
    background_m: float = 30.0
    sky_elev_sin: float = 0.17
    stereo_fb_pxm: float = 29.88        # f * B (DECLARED)
    stereo_sigma_d_px: float = 0.1      # disparity noise (PROPOSED; the Isaac depth model uses 0.125 px)
    raycast_max_m: float = 20.0
    raycast_k_near: int = 64
    raycast_exact_m: float = 8.8        # bars nearer than this can change a pixel's class (upward rays leave z = 3 m)
    free_max_m: float = 5.0             # VALID / FAR split (spec 21.2 A1), passed as integrate(max_range_m)
    min_range_m: float = 0.315          # MinZ (DECLARED)
    # ego (VIO) error
    rho_range: tuple = (0.002, 0.007)   # drift as a fraction of distance travelled (DECLARED hand-held 0.2-0.7 %)
    yaw_rw_deg_sqrt_min: float = 1.0    # yaw random walk (INFERRED)
    jump_rate_hz: float = 1.0 / 15.0    # PROPOSED (two jumps seen in hand-held outdoor tests; rate not measured)
    jump_m_range: tuple = (0.7, 1.2)    # around the DECLARED 0.73 / 1.19 m
    imu_sigma_mps: float = 0.05         # IMU-propagated velocity noise of the jump detector (bench idealisation)
    jump_detect_m: float = 0.30         # spec 21.3
    buffer_frames: int = 30             # 3 s (spec 21.4)
    self_free_r_m: float = 0.20
    # metric contract (N-P2-10)
    eval_every: int = 5
    eval_start_s: float = 3.0
    r_env_m: float = 1.5
    r_excl_m: float = 0.25
    grid_m: float = 0.05
    z_offsets: tuple = (-0.1, 0.0, 0.1)
    inflate_m: float = 0.30
    inflate_z_m: float = 0.10
    free_sphere_r_m: float = 0.20       # gate cells: the vehicle's own radius (parent decision 2026-11-30, option 3)
    sphere_zone_r_m: float = 0.60       # diagnostic split radius: the free sphere the R4/R5 filter and planner A use
    free_clear_m: float = 0.30
    r_primary_m: float = 1.0            # amendment 1: primary disc = the stopping envelope derived in prereg section 4
    cs_clear_m: float = 0.22            # amendment 1: configuration-space GT, clearance < vehicle 0.20 + 0.02 (ORACLE)
    post_jump_s: float = 5.0            # amendment 1: Stage B window after each true jump
    gt_k_near: int = 32
    fov_bin_edges_s: tuple = (2.0, 5.0, 10.0, 20.0)


def n_steps(cfg: X1Config) -> int:
    return int(round(cfg.episode_s / cfg.dt))


def map_config(key: str, tau_s: float = 10.0) -> LM.MapConfig:
    c = MAP_CANDIDATES[key]
    return LM.MapConfig(voxel_m=c["voxel_m"], dims=tuple(c["dims"]), z0_m=0.0, tau_trust_s=float(tau_s))


# ---------------------------------------------------------------------------------------------------------------------
# cells
# ---------------------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class CellSpec:
    cell_id: str
    stage: str               # "A" | "control" | "e0" | "B" | "info" (ungated)
    ego: str                 # E0 | E1 | E2 | E1X10
    map_key: str
    tau_s: float
    downsample: int
    handling: str
    unknown_blocks: bool
    role: str                # candidate | control | reference | handling | oracle | info
    free_sphere_r_m: float = 0.20   # blocked_window free sphere: 0.20 m, except the 0.60 m known-bad control


def preregistered_cells() -> list:
    cells = []
    for mk in ("a", "b", "c"):
        for tau in TAUS_S:
            for ds in DOWNSAMPLES:
                cells.append(CellSpec("A_M%s_tau%d_d%d" % (mk, int(tau), ds), "A", "E1", mk, tau, ds, "NONE", True,
                                      "candidate"))
    cells.append(CellSpec(CONTROL_UNKNOWN_FREE, "control", "E1", "a", 10.0, 8, "NONE", False, "control"))
    # gated known-bad at claim scale (amendment 1): the 0.60 m free sphere of the current R4/R5 filter and planner A
    cells.append(CellSpec(CONTROL_FS60, "control", "E1", "a", 10.0, 8, "NONE", True, "control", free_sphere_r_m=0.60))
    cells.append(CellSpec("E0_reference", "e0", "E0", "a", 10.0, 8, "NONE", True, "reference"))
    for h in HANDLING:
        cells.append(CellSpec("B_%s" % h, "B", "E2", "a", 10.0, 8, h, True,
                              "oracle" if h == "REPOSE_ORACLE" else "handling"))
    # ungated drift stress (amendment 1): rho and the yaw walk x 10, reported for information only
    cells.append(CellSpec(INFO_DRIFT, "info", "E1X10", "a", 10.0, 8, "NONE", True, "info"))
    return cells


# ---------------------------------------------------------------------------------------------------------------------
# trajectories and episodes
# ---------------------------------------------------------------------------------------------------------------------
def scripted_trajectory(kind: str, yaw0: float, sign: float, cfg: X1Config) -> dict:
    """Open-loop script -> first-order velocity response (tau_v, a_max) integrated with substeps, as bench.py.

    Returns p [T+1, 3] (state at the start of each step), yaw [T+1], acc [T+1, 3] (last substep acceleration, which
    sets roll and pitch as in the bench), sub_xy [T*substeps+1, 2] (every substep position, for bar clearance) and the
    orbit centre (ORBIT_LOOK_IN). The whole path is shifted so its bounding box is centred on (0, 0)."""
    T, dt, ns = n_steps(cfg), cfg.dt, cfg.substeps
    h = dt / ns
    k_fwd = int(round(cfg.fwd_s / dt))
    k_turn = int(round(cfg.turn_deg / cfg.turn_rate_dps / dt))
    k_left = int(round(cfg.strafe_left_s / dt))
    k_sfwd = int(round(cfg.strafe_fwd_s / dt))
    turn = math.radians(cfg.turn_deg)
    rate = math.radians(cfg.turn_rate_dps)
    px = py = vx = vy = ax = ay = 0.0
    cx = cy = 0.0
    if kind == "ORBIT_LOOK_IN":
        cx, cy = cfg.orbit_r_m * math.cos(yaw0), cfg.orbit_r_m * math.sin(yaw0)
    P, Y, A, SUB = [], [], [], [(0.0, 0.0)]
    for k in range(T + 1):
        if kind == "FWD_TURN":                      # forward along heading, then hover and yaw 90 deg; repeat
            n, ph = divmod(k, k_fwd + k_turn)
            yaw = yaw0 + sign * (n * turn + rate * max(0, ph - k_fwd) * dt)
            vcx, vcy = (cfg.fwd_speed_mps * math.cos(yaw), cfg.fwd_speed_mps * math.sin(yaw)) if ph < k_fwd \
                else (0.0, 0.0)
        elif kind == "STRAFE":                      # heading fixed; left (out of view), then forward; repeat
            n, ph = divmod(k, k_left + k_sfwd)
            yaw = yaw0
            d = yaw0 + 0.5 * math.pi if ph < k_left else yaw0
            vcx, vcy = cfg.strafe_speed_mps * math.cos(d), cfg.strafe_speed_mps * math.sin(d)
        elif kind == "ORBIT_LOOK_IN":               # circle, camera facing the centre
            rx, ry = px - cx, py - cy
            r = math.hypot(rx, ry)
            th = math.atan2(ry, rx)
            yaw = math.atan2(-ry, -rx)
            corr = cfg.orbit_k_radial * (cfg.orbit_r_m - r)
            vcx = cfg.orbit_speed_mps * sign * -math.sin(th) + corr * math.cos(th)
            vcy = cfg.orbit_speed_mps * sign * math.cos(th) + corr * math.sin(th)
        else:
            raise ValueError("unknown trajectory %r" % kind)
        P.append((px, py))
        Y.append(yaw)
        A.append((ax, ay))
        if k == T:
            break
        for _ in range(ns):
            bx, by = (vcx - vx) / cfg.tau_v_s, (vcy - vy) / cfg.tau_v_s
            an = math.hypot(bx, by)
            s = min(1.0, cfg.a_max_mps2 / an) if an > 1e-12 else 1.0
            ax, ay = bx * s, by * s
            vx += ax * h
            vy += ay * h
            px += vx * h
            py += vy * h
            SUB.append((px, py))
    sub = torch.tensor(SUB, dtype=torch.float64)
    mid = 0.5 * (sub.min(0).values + sub.max(0).values)
    p = torch.zeros(T + 1, 3, dtype=torch.float64)
    p[:, :2] = torch.tensor(P, dtype=torch.float64) - mid
    p[:, 2] = cfg.alt_m
    acc = torch.zeros(T + 1, 3, dtype=torch.float64)
    acc[:, :2] = torch.tensor(A, dtype=torch.float64)
    centre = torch.tensor([cx, cy], dtype=torch.float64) - mid
    return {"p": p.float(), "yaw": torch.tensor(Y, dtype=torch.float64).float(), "acc": acc.float(),
            "sub_xy": (sub - mid).float(), "centre_xy": centre.float()}


def attitude_quat(acc: torch.Tensor, yaw: torch.Tensor) -> torch.Tensor:
    """Roll and pitch from the horizontal acceleration (bench.py), body-fixed camera follows them."""
    a_H = G.world_to_heading(acc, yaw)
    pitch = torch.atan2(a_H[..., 0], torch.full_like(a_H[..., 0], 9.81))
    roll = -torch.atan2(a_H[..., 1], torch.full_like(a_H[..., 1], 9.81))
    return G.quat_from_euler(roll, pitch, yaw)


@dataclass
class Episode:
    seed: int
    index: int
    kind: str
    p: torch.Tensor            # [T+1, 3]
    yaw: torch.Tensor          # [T+1]
    q: torch.Tensor            # [T+1, 4]
    bar_xy: torch.Tensor       # [K, 2]
    bar_r: torch.Tensor        # [K]
    bar_h: torch.Tensor        # [K]
    bars_removed: int
    min_clear_m: float
    path_m: torch.Tensor       # [T+1] cumulative distance travelled
    rho: float
    drift_dir: torch.Tensor    # [3] horizontal unit vector
    psi: torch.Tensor          # [T+1] yaw error (E1, E2)
    jump_vec: torch.Tensor     # [T+1, 3] estimate jump applied at step k (E2)
    imu_noise: torch.Tensor    # [T+1, 3]
    centre_xy: torch.Tensor = field(default=None)

    def delta(self, ego: str) -> torch.Tensor:
        """Translation error [T+1, 3] of the ego arm."""
        if ego not in EGO_ARMS:
            raise ValueError("unknown ego arm %r" % ego)
        if ego == "E0":
            return torch.zeros_like(self.p)
        d = self.rho * self.path_m[:, None] * self.drift_dir[None, :]
        if ego == "E1X10":
            d = d * DRIFT_STRESS
        if ego == "E2":
            d = d + torch.cumsum(self.jump_vec, 0)
        return d

    def psi_of(self, ego: str) -> torch.Tensor:
        if ego == "E0":
            return torch.zeros_like(self.psi)
        return self.psi * DRIFT_STRESS if ego == "E1X10" else self.psi

    def jumps_of(self, ego: str) -> torch.Tensor:
        return self.jump_vec if ego == "E2" else torch.zeros_like(self.jump_vec)


def build_episode(seed: int, index: int, cfg: X1Config) -> Episode:
    """One episode from its own seed: layout + trajectory (seed), ego error (seed + stream offsets). The trajectory
    type is TRAJ_TYPES[index % 3]. Independent of the batch it is run in."""
    T = n_steps(cfg)
    g = torch.Generator().manual_seed(int(seed))
    sc = S.random_bar_scene(1, cfg.num_bars, cfg.arena_half_m, cfg.bar_r_range, height=cfg.bar_h_m, generator=g)
    yaw0 = float((torch.rand(1, generator=g) * 2 - 1) * math.pi)
    sign = 1.0 if float(torch.rand(1, generator=g)) < 0.5 else -1.0
    kind = TRAJ_TYPES[index % 3]
    tr = scripted_trajectory(kind, yaw0, sign, cfg)
    bar_xy, bar_r, bar_h = sc.bar_xy[0], sc.bar_r[0].clone(), sc.bar_h[0]
    sub = tr["sub_xy"]
    d = torch.full_like(bar_r, float("inf"))
    for c0 in range(0, sub.shape[0], 512):                                     # exact norms, chunked
        dd = (bar_xy[:, None, :] - sub[None, c0:c0 + 512, :]).norm(dim=-1).min(1).values
        d = torch.minimum(d, dd)
    surf = d - bar_r
    active = bar_r > 0
    remove = active & (surf < cfg.clear_m)
    bar_r = torch.where(remove, torch.zeros_like(bar_r), bar_r)
    keep = bar_r > 0
    min_clear = float(surf[keep].min()) if bool(keep.any()) else float("inf")
    p = tr["p"]
    step_len = torch.zeros(T + 1)
    step_len[1:] = (p[1:] - p[:-1]).norm(dim=-1)
    ge = torch.Generator().manual_seed(int(seed) + SEED_STREAMS["ego"])
    ang = float(torch.rand(1, generator=ge)) * 2 * math.pi
    rho = cfg.rho_range[0] + float(torch.rand(1, generator=ge)) * (cfg.rho_range[1] - cfg.rho_range[0])
    sig = math.radians(cfg.yaw_rw_deg_sqrt_min) * math.sqrt(cfg.dt / 60.0)
    inc = torch.randn(T + 1, generator=ge) * sig
    inc[0] = 0.0
    gj = torch.Generator().manual_seed(int(seed) + SEED_STREAMS["jump"])
    flag = torch.rand(T + 1, generator=gj) < cfg.jump_rate_hz * cfg.dt
    flag[0] = False
    size = cfg.jump_m_range[0] + torch.rand(T + 1, generator=gj) * (cfg.jump_m_range[1] - cfg.jump_m_range[0])
    jang = torch.rand(T + 1, generator=gj) * 2 * math.pi
    jv = torch.stack([torch.cos(jang), torch.sin(jang), torch.zeros_like(jang)], -1) * (size * flag.float())[:, None]
    gi = torch.Generator().manual_seed(int(seed) + SEED_STREAMS["imu"])
    imu = torch.randn(T + 1, 3, generator=gi) * cfg.imu_sigma_mps
    return Episode(seed=int(seed), index=int(index), kind=kind, p=p, yaw=tr["yaw"],
                   q=attitude_quat(tr["acc"], tr["yaw"]),
                   bar_xy=bar_xy, bar_r=bar_r, bar_h=bar_h, bars_removed=int(remove.sum()), min_clear_m=min_clear,
                   path_m=torch.cumsum(step_len, 0), rho=rho,
                   drift_dir=torch.tensor([math.cos(ang), math.sin(ang), 0.0]), psi=torch.cumsum(inc, 0),
                   jump_vec=jv, imu_noise=imu, centre_xy=tr["centre_xy"])


def batch_scene(eps: list) -> S.BarScene:
    N = len(eps)
    far = torch.tensor([1e4, 1e4, 1.5]).expand(N, 3).clone()                   # no target in X1
    return S.BarScene(torch.stack([e.bar_xy for e in eps]), torch.stack([e.bar_r for e in eps]),
                      torch.stack([e.bar_h for e in eps]), far, torch.tensor([0.10, 0.10, 0.04]).expand(N, 3).clone())


# ---------------------------------------------------------------------------------------------------------------------
# ego error transform
# ---------------------------------------------------------------------------------------------------------------------
def _bc(v: torch.Tensor, ndim: int) -> torch.Tensor:
    """[N] or [N, 3] -> broadcastable against [N, ..., (3)] of ndim dims."""
    if v.dim() == 1:
        return v.view(v.shape[0], *([1] * (ndim - 2)))
    return v.view(v.shape[0], *([1] * (ndim - 2)), v.shape[-1])


def rotate_z(x: torch.Tensor, psi: torch.Tensor) -> torch.Tensor:
    """Rotate vectors x [N, ..., 3] about z by psi [N]."""
    c, s = _bc(torch.cos(psi), x.dim()), _bc(torch.sin(psi), x.dim())
    return torch.stack([c * x[..., 0] - s * x[..., 1], s * x[..., 0] + c * x[..., 1], x[..., 2]], -1)


def to_est(x: torch.Tensor, p0: torch.Tensor, psi: torch.Tensor, delta: torch.Tensor) -> torch.Tensor:
    """x_est = p0 + Rz(psi) (x - p0) + delta for points x [N, ..., 3]; p0, delta [N, 3]; psi [N]."""
    p0b, db = _bc(p0, x.dim()), _bc(delta, x.dim())
    return p0b + rotate_z(x - p0b, psi) + db


def from_est(x_est: torch.Tensor, p0: torch.Tensor, psi: torch.Tensor, delta: torch.Tensor) -> torch.Tensor:
    p0b, db = _bc(p0, x_est.dim()), _bc(delta, x_est.dim())
    return p0b + rotate_z(x_est - p0b - db, -psi)


def rotz_mat(psi: torch.Tensor) -> torch.Tensor:
    c, s = torch.cos(psi), torch.sin(psi)
    z, o = torch.zeros_like(psi), torch.ones_like(psi)
    return torch.stack([torch.stack([c, -s, z], -1), torch.stack([s, c, z], -1), torch.stack([z, z, o], -1)], -2)


def jump_estimate(p_est: torch.Tensor, p_est_prev: torch.Tensor, p_true: torch.Tensor, p_true_prev: torch.Tensor,
                  psi: torch.Tensor, imu_noise: torch.Tensor, dt: float) -> torch.Tensor:
    """J_hat = (p_est(t) - p_est(t - dt)) - v_imu dt, v_imu = Rz(psi) (step-mean true velocity) + noise (bench
    idealisation of the IMU-propagated velocity in the VIO frame)."""
    v_imu = rotate_z((p_true - p_true_prev) / dt, psi) + imu_noise
    return (p_est - p_est_prev) - v_imu * dt


# ---------------------------------------------------------------------------------------------------------------------
# sensor
# ---------------------------------------------------------------------------------------------------------------------
class Sensor:
    """Depth model of bench.py (lines ~181-200) at a given downsample, plus stereo noise. Differences from the bench:
    - per-episode generators (blob mask, stereo noise) so that every cell sees the same images (pairing);
    - the invalid blob is 64 x 64 full-resolution pixels at every resolution (bench: 8 x 8 pixels at downsample 8),
      drawn on the same 8 x 10 block grid, so the two resolutions see the same blob pattern;
    - stereo z noise sigma_z = z^2 sigma_d / (f B) (absent from the bench);
    - raycast k_near 64 with a recorded exactness check (raycast_exact_m)."""

    def __init__(self, downsample: int, cfg: X1Config):
        self.cfg = cfg
        self.cam = G.PinholeCamera(mount_pitch_rad=math.radians(cfg.mount_pitch_deg)).scaled(downsample)
        rays = self.cam.pixel_rays_C()
        self.dirs_C = (rays / rays.norm(dim=-1, keepdim=True)).reshape(-1, 3)    # [P, 3]
        self.H, self.W = self.cam.height, self.cam.width
        self.P = self.H * self.W
        self.top_rows = int(round(cfg.top_invalid_frac * self.H))
        self.blob_px = max(1, cfg.blob_full_px // downsample)
        full = G.PinholeCamera()
        self.blob_grid = (int(math.ceil(full.height / cfg.blob_full_px)), int(math.ceil(full.width / cfg.blob_full_px)))

    def render(self, scene: S.BarScene, p: torch.Tensor, q: torch.Tensor, blob_gens: list, stereo_gens: list):
        cfg = self.cfg
        N = p.shape[0]
        origin, R = G.camera_pose_O(self.cam, p, q)
        dirs = torch.einsum("nij,pj->npi", R, self.dirs_C)
        rng, _, _ = S.raycast(scene, origin, dirs, max_range=cfg.raycast_max_m, k_near=cfg.raycast_k_near)
        no_ret = ~torch.isfinite(rng)
        rng = torch.where(no_ret & (dirs[..., 2] < cfg.sky_elev_sin), torch.full_like(rng, cfg.background_m), rng)
        cz = self.dirs_C[:, 2][None, :]
        z = rng * cz
        fin = torch.isfinite(z)
        if cfg.stereo_sigma_d_px > 0:
            noise = torch.stack([torch.randn(self.P, generator=g) for g in stereo_gens])
            z = torch.where(fin, z + noise * z * z * (cfg.stereo_sigma_d_px / cfg.stereo_fb_pxm), z)
        valid = fin & (z >= cfg.min_range_m)
        valid = valid.view(N, self.H, self.W)
        if self.top_rows > 0:
            valid[:, :self.top_rows, :] = False
        if cfg.blob_invalid_p > 0:
            gh, gw = self.blob_grid
            blk = torch.stack([torch.rand(gh, gw, generator=g) < cfg.blob_invalid_p for g in blob_gens])
            blk = blk.repeat_interleave(self.blob_px, 1).repeat_interleave(self.blob_px, 2)[:, :self.H, :self.W]
            valid = valid & ~blk
        rng = torch.where(fin, z / cz, torch.full_like(z, float("inf")))
        # exactness of the k_near raycast: the k-th nearest active bar surface (bars beyond it are not tested)
        dk = (scene.bar_xy - origin[:, None, :2]).norm(dim=-1) - scene.bar_r
        dk = torch.where(scene.bar_r > 0, dk, torch.full_like(dk, float("inf")))
        k = min(cfg.raycast_k_near, dk.shape[1])
        kth = torch.kthvalue(dk, k, dim=1).values if k == cfg.raycast_k_near else torch.full((N,), float("inf"))
        return origin, R, torch.nan_to_num(rng, posinf=1e3), valid.view(N, -1), kth


# ---------------------------------------------------------------------------------------------------------------------
# map arm with jump handling
# ---------------------------------------------------------------------------------------------------------------------
class MapArm:
    """One LocalMap plus its jump handling. handling:
    NONE          no reaction;
    STALE         on a trigger, every cell's last_obs_t = -inf (all evidence becomes STALE_*; log-odds kept);
    REPOSE_EST    NanoMap-style: buffer of the last `buffer_frames` frames (range, valid mask, estimated camera pose,
                  estimated vehicle position); on a trigger the buffered poses are shifted by the correction, the map
                  is reset (epoch + 1) and the buffer is re-integrated at its own timestamps; older evidence is lost;
    REPOSE_ORACLE the same, triggered by the true jump with the true jump vector (oracle, reference only)."""

    def __init__(self, num_envs: int, map_cfg: LM.MapConfig, handling: str, dirs_C: torch.Tensor, cfg: X1Config):
        if handling not in HANDLING:
            raise ValueError("unknown handling %r" % handling)
        self.N, self.map_cfg, self.handling, self.cfg = num_envs, map_cfg, handling, cfg
        self.map = LM.LocalMap(num_envs, map_cfg)
        self.dirs_C = dirs_C
        self.buf = deque(maxlen=cfg.buffer_frames) if handling.startswith("REPOSE") else None
        self.update_s = 0.0
        self.handle_s = 0.0
        self.n_steps = 0
        self.n_handled = torch.zeros(num_envs, dtype=torch.long)

    def reset(self, p_est: torch.Tensor):
        self.map.reset(torch.arange(self.N), p_est)
        if self.buf is not None:
            self.buf.clear()

    def _integrate(self, m: LM.LocalMap, t, origin_est, R_est, rng, valid, p_est, recentre: bool = True):
        if recentre:
            m.recentre(p_est)
        dirs = torch.einsum("nij,pj->npi", R_est, self.dirs_C)
        m.integrate(t, origin_est, dirs, rng, valid, dynamic=None, max_range_m=self.cfg.free_max_m)
        m.mark_self_free(t, p_est, self.cfg.self_free_r_m)

    def step(self, t: float, origin_est, R_est, rng, valid, p_est, trigger: torch.Tensor, correction: torch.Tensor):
        h0 = time.perf_counter()
        if self.handling == "STALE" and bool(trigger.any()):
            self.map.last_obs_t[trigger] = -1e9
            self.n_handled += trigger.long()
        elif self.buf is not None and bool(trigger.any()):
            self._repose(trigger, correction, p_est)
            self.n_handled += trigger.long()
        h1 = time.perf_counter()
        self._integrate(self.map, t, origin_est, R_est, rng, valid, p_est)
        h2 = time.perf_counter()
        if self.buf is not None:
            self.buf.append({"t": float(t), "origin": origin_est.clone(), "R": R_est.clone(), "rng": rng,
                             "valid": valid, "p_est": p_est.clone()})
        self.handle_s += h1 - h0
        self.update_s += h2 - h1
        self.n_steps += 1

    def _repose(self, trigger: torch.Tensor, corr: torch.Tensor, p_est_now: torch.Tensor):
        ids = trigger.nonzero().flatten()
        for fr in self.buf:                       # buffered poses -> current estimated frame (translation only)
            fr["origin"][ids] += corr[ids]
            fr["p_est"][ids] += corr[ids]
        sub = LM.LocalMap(int(ids.numel()), self.map_cfg)
        sub.reset(torch.arange(int(ids.numel())), p_est_now[ids])
        for fr in self.buf:
            # the window stays centred on the current estimate (buffered evidence outside it is clipped)
            self._integrate(sub, fr["t"], fr["origin"][ids], fr["R"][ids], fr["rng"][ids], fr["valid"][ids],
                            fr["p_est"][ids], recentre=False)
        m = self.map
        m.log_odds[ids] = sub.log_odds
        m.last_obs_t[ids] = sub.last_obs_t
        m.n_obs[ids] = sub.n_obs
        m.evidence[ids] = sub.evidence
        m.origin[ids] = sub.origin
        m.epoch[ids] += 1
        m._initialised[ids] = True


def arm_trigger(handling: str, detected: torch.Tensor, j_hat: torch.Tensor, true_flag: torch.Tensor,
                true_vec: torch.Tensor):
    if handling == "REPOSE_ORACLE":
        return true_flag, true_vec
    if handling in ("STALE", "REPOSE_EST"):
        return detected, j_hat
    return torch.zeros_like(detected), torch.zeros_like(j_hat)


# ---------------------------------------------------------------------------------------------------------------------
# metric contract
# ---------------------------------------------------------------------------------------------------------------------
def reach_offsets(cfg: X1Config) -> torch.Tensor:
    """Vehicle-centred lattice [M, 3]: horizontal 0.05 m grid, r_excl < r <= r_env, at the z offsets."""
    n = int(round(cfg.r_env_m / cfg.grid_m))
    ax = torch.arange(-n, n + 1, dtype=torch.float64) * cfg.grid_m
    gx, gy = torch.meshgrid(ax, ax, indexing="ij")
    r = torch.sqrt(gx * gx + gy * gy)
    keep = (r <= cfg.r_env_m + 1e-9) & (r > cfg.r_excl_m + 1e-9)
    xy = torch.stack([gx[keep], gy[keep]], -1)
    return torch.cat([torch.cat([xy, torch.full((xy.shape[0], 1), float(z), dtype=torch.float64)], -1)
                      for z in cfg.z_offsets]).float()


def gt_occupancy(scene: S.BarScene, p_true: torch.Tensor, pts: torch.Tensor, k_near: int):
    """Exact GT for points [N, M, 3]: occupied = inside a bar cylinder (horizontal distance to the axis <= r and
    0 <= z <= h); surf = horizontal clearance to the nearest bar surface (negative inside); kth = surface distance of
    the k-th nearest bar from the vehicle (exactness check: bars beyond it are not tested); idx [N, k] and dv [N, k] =
    the nearest bars and their surface distances from the vehicle (inf for inactive bars)."""
    idx = S._nearest_bars(scene, p_true, k_near)
    bxy = torch.gather(scene.bar_xy, 1, idx[..., None].expand(-1, -1, 2))
    br = torch.gather(scene.bar_r, 1, idx)
    bh = torch.gather(scene.bar_h, 1, idx)
    d_axis = (pts[:, :, None, :2] - bxy[:, None, :, :]).norm(dim=-1)            # [N, M, k] exact norms
    active = (br > 0)[:, None, :]
    inz = (pts[..., 2:3] >= 0) & (pts[..., 2:3] <= bh[:, None, :])
    occ = ((d_axis <= br[:, None, :]) & inz & active).any(-1)
    surf = torch.where(active & inz, d_axis - br[:, None, :], torch.full_like(d_axis, float("inf"))).min(-1).values
    dv = (bxy - p_true[:, None, :2]).norm(dim=-1) - br
    dv = torch.where(br > 0, dv, torch.full_like(dv, float("inf")))
    kth = dv.max(-1).values if dv.shape[1] >= k_near else torch.full((p_true.shape[0],), float("inf"))
    return occ, surf, kth, idx, dv


def fov_age_bins(pts: torch.Tensor, occ: torch.Tensor, hist_origin: torch.Tensor, hist_R: torch.Tensor, k: int,
                 cam: G.PinholeCamera, cfg: X1Config) -> torch.Tensor:
    """Bin [N, M] (-1 for non-occupied points) of the time since each GT-occupied point was last inside the TRUE camera
    frustum (projects into the image with MinZ <= z <= free_max; occlusion ignored), steps 0..k."""
    N, M = occ.shape
    edges = [int(round(e / cfg.dt)) for e in cfg.fov_bin_edges_s]
    out = torch.full((N, M), -1, dtype=torch.long)
    s_idx = torch.arange(k + 1)
    for i in range(N):
        idx = occ[i].nonzero().flatten()
        if idx.numel() == 0:
            continue
        x = pts[i, idx]                                                            # [n, 3]
        rel = x[None, :, :] - hist_origin[:k + 1, i][:, None, :]                 # [S, n, 3]
        pc = torch.einsum("sji,snj->sni", hist_R[:k + 1, i], rel)                 # R^T rel
        z = pc[..., 2]
        zc = z.clamp(min=1e-6)
        u = cam.fx * pc[..., 0] / zc + cam.cx
        v = cam.fy * pc[..., 1] / zc + cam.cy
        inside = (z >= cfg.min_range_m) & (z <= cfg.free_max_m) & (u >= -0.5) & (u <= cam.width - 0.5) \
            & (v >= -0.5) & (v <= cam.height - 0.5)
        last = torch.where(inside, s_idx[:, None], torch.full_like(inside, -1, dtype=torch.long)).max(0).values
        age = k - last
        b = torch.full_like(age, len(edges) + 1)                                   # never
        seen = last >= 0
        bb = torch.bucketize(age, torch.tensor(edges), right=True)
        b = torch.where(seen, bb, b)
        out[i, idx] = b
    return out


BAND_EDGES_M = (0.25, 0.60, 1.00, 1.50)      # horizontal distance bands (amendment 1, review r1 P1-4)
BAND_NAMES = ("0.25-0.60", "0.60-1.00", "1.00-1.50")
PRIMARY_BANDS = (0, 1)                       # primary = r <= 1.0 m, the stopping envelope of prereg section 4


def band_of(offsets: torch.Tensor) -> torch.Tensor:
    """Band index [M] (0, 1, 2) of each reachable lattice point by its horizontal distance from the vehicle."""
    r = offsets[:, :2].norm(dim=-1)
    return torch.bucketize(r, torch.tensor([BAND_EDGES_M[1] + 1e-6, BAND_EDGES_M[2] + 1e-6]))


@dataclass
class EvalContext:
    """Everything one evaluation step shares across cells (GT is cell-independent)."""
    x_est: torch.Tensor          # [N, M, 3] reachable points at their estimated coordinates
    p_est: torch.Tensor          # [N, 3]
    occ: torch.Tensor            # [N, M] inside a bar (workspace GT)
    free_ok: torch.Tensor        # [N, M] GT-free with clearance >= free_clear_m
    cs_occ: torch.Tensor         # [N, M] configuration-space GT: clearance < cs_clear_m (inside a bar included)
    band_1h: torch.Tensor        # [M, 3] float64 one-hot band membership
    offset_norm: torch.Tensor    # [M] 3-D distance from the vehicle
    fov_bin: torch.Tensor        # [N, M] long (-1 for non-occupied points)
    post_jump: torch.Tensor      # [N] bool: this evaluation lies in a post-jump window


def eval_context(scene: S.BarScene, p_true: torch.Tensor, p0: torch.Tensor, psi: torch.Tensor, delta: torch.Tensor,
                 offsets: torch.Tensor, cfg: X1Config, fov_bin: torch.Tensor | None = None,
                 post_jump: torch.Tensor | None = None):
    """GT and estimated coordinates of the reachable lattice around the true positions p_true [N, 3]. Returns the
    context, the k-th-bar exactness distance [N], the nearest-bar indices [N, k] and their surface distances [N, k]."""
    pts = p_true[:, None, :] + offsets[None, :, :]
    occ, surf, kth, idx, dv = gt_occupancy(scene, p_true, pts, cfg.gt_k_near)
    N, M = occ.shape
    band = band_of(offsets)
    ctx = EvalContext(
        x_est=to_est(pts, p0, psi, delta), p_est=to_est(p_true, p0, psi, delta), occ=occ,
        free_ok=~occ & (surf >= cfg.free_clear_m), cs_occ=surf < cfg.cs_clear_m,
        band_1h=torch.nn.functional.one_hot(band, 3).double(), offset_norm=offsets.norm(dim=-1),
        fov_bin=torch.zeros(N, M, dtype=torch.long) if fov_bin is None else fov_bin,
        post_jump=torch.zeros(N, dtype=torch.bool) if post_jump is None else post_jump)
    return ctx, pts, kth, idx, dv


BAND_FIELDS = ("occ", "ff", "free", "free_blocked", "cs", "cs_ff", "atrisk")
PJ_FIELDS = ("occ", "ff", "free", "free_blocked")


class CellAccumulator:
    """Per-episode counts of one cell, per distance band; post-jump counts separately (amendment 1)."""

    def __init__(self, N: int):
        z = lambda: torch.zeros(N, dtype=torch.long)                               # noqa: E731
        self.b = {f: torch.zeros(N, 3, dtype=torch.long) for f in BAND_FIELDS}
        self.pj = {f: torch.zeros(N, 3, dtype=torch.long) for f in PJ_FIELDS}
        self.n_eval, self.n_eval_pj = z(), z()
        self.n_ff_own_zone, self.n_occ_out060, self.n_ff_out060 = z(), z(), z()
        self.occ_hist = torch.zeros(N, 5, dtype=torch.long)                        # primary disc (1.0 m)
        self.ff_hist = torch.zeros(N, 5, dtype=torch.long)
        self.fov_n = torch.zeros(N, len(FOV_BIN_NAMES), dtype=torch.long)          # whole 1.5 m disc
        self.fov_rec = torch.zeros(N, len(FOV_BIN_NAMES), dtype=torch.long)

    def per_episode(self) -> dict:
        def ratio(a, b):
            return [None if int(d) == 0 else float(n) / float(d) for n, d in zip(a.tolist(), b.tolist())]

        def disc(t, primary):
            return t[:, list(PRIMARY_BANDS)].sum(1) if primary else t.sum(1)
        b, pj = self.b, self.pj
        out = {"n_eval_steps": self.n_eval.tolist(), "n_eval_post_jump": self.n_eval_pj.tolist()}
        for tag, primary in (("1m", True), ("1p5m", False)):
            occ, ff = disc(b["occ"], primary), disc(b["ff"], primary)
            fr, fb = disc(b["free"], primary), disc(b["free_blocked"], primary)
            cs, csff = disc(b["cs"], primary), disc(b["cs_ff"], primary)
            out.update({
                "n_occ_%s" % tag: occ.tolist(), "n_ff_%s" % tag: ff.tolist(), "ffr_%s" % tag: ratio(ff, occ),
                "n_free_%s" % tag: fr.tolist(), "n_free_blocked_%s" % tag: fb.tolist(),
                "conservatism_%s" % tag: ratio(fb, fr),
                "n_cs_%s" % tag: cs.tolist(), "n_cs_ff_%s" % tag: csff.tolist(), "ffr_cs_%s" % tag: ratio(csff, cs),
                "n_atrisk_%s" % tag: disc(b["atrisk"], primary).tolist()})
        occ, ff = disc(pj["occ"], True), disc(pj["ff"], True)
        fr, fb = disc(pj["free"], True), disc(pj["free_blocked"], True)
        out.update({"n_occ_pj_1m": occ.tolist(), "n_ff_pj_1m": ff.tolist(), "ffr_pj_1m": ratio(ff, occ),
                    "n_free_pj_1m": fr.tolist(), "n_free_blocked_pj_1m": fb.tolist(),
                    "conservatism_pj_1m": ratio(fb, fr)})
        out.update({"band_%s" % f: b[f].tolist() for f in ("occ", "ff", "free", "free_blocked", "cs", "cs_ff")})
        out.update({"n_ff_in_own_sphere_zone": self.n_ff_own_zone.tolist(),
                    "n_occ_outside_060_zone_1p5m": self.n_occ_out060.tolist(),
                    "n_ff_outside_060_zone_1p5m": self.n_ff_out060.tolist(),
                    "ffr_outside_060_zone_1p5m": ratio(self.n_ff_out060, self.n_occ_out060),
                    "occ_class_hist_1m": self.occ_hist.tolist(), "ff_class_hist_1m": self.ff_hist.tolist(),
                    "fov_bin_n": self.fov_n.tolist(), "fov_bin_recalled": self.fov_rec.tolist()})
        return out


def evaluate_cell(acc: CellAccumulator, m: LM.LocalMap, t: float, tau_s: float, unknown_blocks: bool,
                  ctx: EvalContext, cfg: X1Config, free_sphere_r_m: float | None = None):
    """One evaluation of one cell. blocked = blocked_window(...) looked up at the point's ESTIMATED coordinate; the raw
    class = query_points at the same coordinate; at-risk = GT-occupied points that no OCCUPIED / STALE_OCCUPIED voxel's
    inflation covers (protected only by the unknown rule, or false-free; review r1 P2-3). tau_trust only changes the
    class query, so cells that differ only in tau share one integrated map."""
    r_fs = cfg.free_sphere_r_m if free_sphere_r_m is None else float(free_sphere_r_m)
    base = m.cfg
    try:
        m.cfg = replace(base, tau_trust_s=float(tau_s))
        grid = m.blocked_window(t, cfg.inflate_m, unknown_blocks,
                                free_sphere_centre_O=ctx.p_est if unknown_blocks else None,
                                free_sphere_r_m=r_fs if unknown_blocks else 0.0, inflate_z_m=cfg.inflate_z_m)
        blocked = m.window_lookup(grid, ctx.x_est)
        cls = m.query_points(t, ctx.x_est).long()
        occ_grid = m.blocked_window(t, cfg.inflate_m, False, inflate_z_m=cfg.inflate_z_m)
        covered = m.window_lookup(occ_grid, ctx.x_est)          # every reachable point lies inside the window
    finally:
        m.cfg = base
    occ, free_ok = ctx.occ, ctx.free_ok
    ff = occ & ~blocked

    def per_band(mask):
        return torch.round(mask.double() @ ctx.band_1h).long()                    # [N, 3] exact counts
    counts = {"occ": per_band(occ), "ff": per_band(ff), "free": per_band(free_ok),
              "free_blocked": per_band(free_ok & blocked), "cs": per_band(ctx.cs_occ),
              "cs_ff": per_band(ctx.cs_occ & ~blocked), "atrisk": per_band(occ & ~covered)}
    for f in BAND_FIELDS:
        acc.b[f] += counts[f]
    pj = ctx.post_jump.long()[:, None]
    for f in PJ_FIELDS:
        acc.pj[f] += counts[f] * pj
    acc.n_eval += 1
    acc.n_eval_pj += ctx.post_jump.long()
    half_diag = 0.5 * math.sqrt(3.0) * base.voxel_m
    acc.n_ff_own_zone += (ff & (ctx.offset_norm <= r_fs + half_diag)[None, :]).sum(1)          # review r1 P3-2
    out = (ctx.offset_norm > cfg.sphere_zone_r_m + half_diag)[None, :]
    acc.n_occ_out060 += (occ & out).sum(1)
    acc.n_ff_out060 += (ff & out).sum(1)
    prim = (ctx.band_1h[:, list(PRIMARY_BANDS)].sum(1) > 0.5)[None, :]
    for c in range(5):
        acc.occ_hist[:, c] += (occ & prim & (cls == c)).sum(1)
        acc.ff_hist[:, c] += (ff & prim & (cls == c)).sum(1)
    rec = (cls == LM.OCCUPIED) | (cls == LM.STALE_OCCUPIED)
    for b in range(len(FOV_BIN_NAMES)):
        inb = occ & (ctx.fov_bin == b)
        acc.fov_n[:, b] += inb.sum(1)
        acc.fov_rec[:, b] += (inb & rec).sum(1)


# ---------------------------------------------------------------------------------------------------------------------
# one group of cells sharing the rendering (same ego arm and depth resolution)
# ---------------------------------------------------------------------------------------------------------------------
def post_jump_flags(t_last_jump: torch.Tensor, t: float, window_s: float) -> torch.Tensor:
    """[N] bool: t lies within [t_jump, t_jump + window_s] of the most recent true jump (union of windows)."""
    return torch.isfinite(t_last_jump) & (t - t_last_jump >= -1e-9) & (t - t_last_jump <= window_s + 1e-9)


def run_batch(eps: list, ego: str, downsample: int, cells: list, cfg: X1Config, log=None) -> dict:
    """Play the episodes `eps` once; every cell in `cells` (all with this ego arm and downsample) is evaluated on the
    same frames. Cells with the same (map_key, handling) share one MapArm."""
    for c in cells:
        if c.ego != ego or c.downsample != downsample:
            raise ValueError("cell %s does not belong to group (%s, %d)" % (c.cell_id, ego, downsample))
    N, T = len(eps), n_steps(cfg)
    scene = batch_scene(eps)
    P = torch.stack([e.p for e in eps], 1)                       # [T+1, N, 3]
    Q = torch.stack([e.q for e in eps], 1)
    PSI = torch.stack([e.psi_of(ego) for e in eps], 1)           # [T+1, N]
    DEL = torch.stack([e.delta(ego) for e in eps], 1)            # [T+1, N, 3]
    JV = torch.stack([e.jumps_of(ego) for e in eps], 1)
    JF = JV.norm(dim=-1) > 0
    IMU = torch.stack([e.imu_noise for e in eps], 1)
    p0 = P[0]
    sensor = Sensor(downsample, cfg)
    blob_g = [torch.Generator().manual_seed(e.seed + SEED_STREAMS["blob"]) for e in eps]
    stereo_g = [torch.Generator().manual_seed(e.seed + SEED_STREAMS["stereo"]) for e in eps]
    arm_keys = []
    for c in cells:
        if (c.map_key, c.handling) not in arm_keys:
            arm_keys.append((c.map_key, c.handling))
    arms = {key: MapArm(N, map_config(key[0]), key[1], sensor.dirs_C, cfg) for key in arm_keys}
    p_est0 = to_est(P[0], p0, PSI[0], DEL[0])
    for a in arms.values():
        a.reset(p_est0)
    accs = {c.cell_id: CellAccumulator(N) for c in cells}
    offsets = reach_offsets(cfg)
    hist_o = torch.zeros(T, N, 3)
    hist_R = torch.zeros(T, N, 3, 3)
    k_eval0 = int(round(cfg.eval_start_s / cfg.dt))
    det_tp = torch.zeros(N, dtype=torch.long)
    det_fp = torch.zeros(N, dtype=torch.long)
    det_miss = torch.zeros(N, dtype=torch.long)
    jhat_max_nojump = torch.zeros(N)
    jhat_min_jump = torch.full((N,), float("inf"))
    ray_kth = torch.full((N,), float("inf"))
    gt_kth = torch.full((N,), float("inf"))
    clear_min = torch.full((N,), float("inf"))
    K = scene.bar_xy.shape[1]
    bars_met = torch.zeros(N, K, dtype=torch.bool)
    t_last_jump = torch.full((N,), float("-inf"))
    pj_evals = torch.zeros(N, dtype=torch.long)
    eval_steps = []
    t_render = t_eval = 0.0
    p_est_prev = p_est0
    for k in range(T):
        t = k * cfg.dt
        w0 = time.perf_counter()
        origin, R, rng, valid, kth = sensor.render(scene, P[k], Q[k], blob_g, stereo_g)
        t_render += time.perf_counter() - w0
        ray_kth = torch.minimum(ray_kth, kth)
        # measured clearance of the true vehicle centre to every active bar (review r1 P3-1)
        dcl = (scene.bar_xy - P[k][:, None, :2]).norm(dim=-1) - scene.bar_r
        clear_min = torch.minimum(clear_min, torch.where(scene.bar_r > 0, dcl, torch.full_like(dcl, float("inf")))
                                  .min(-1).values)
        hist_o[k], hist_R[k] = origin, R
        psi, dl = PSI[k], DEL[k]
        p_est = to_est(P[k], p0, psi, dl)
        o_est = to_est(origin, p0, psi, dl)
        R_est = rotz_mat(psi) @ R
        if k > 0:
            j_hat = jump_estimate(p_est, p_est_prev, P[k], P[k - 1], psi, IMU[k], cfg.dt)
        else:
            j_hat = torch.zeros(N, 3)
        jn = j_hat.norm(dim=-1)
        detected = jn > cfg.jump_detect_m
        det_tp += (detected & JF[k]).long()
        det_fp += (detected & ~JF[k]).long()
        det_miss += (~detected & JF[k]).long()
        if k > 0:
            jhat_max_nojump = torch.where(JF[k], jhat_max_nojump, torch.maximum(jhat_max_nojump, jn))
            jhat_min_jump = torch.where(JF[k], torch.minimum(jhat_min_jump, jn), jhat_min_jump)
        t_last_jump = torch.where(JF[k], torch.full_like(t_last_jump, t), t_last_jump)
        for (mk, hd), arm in arms.items():
            trig, corr = arm_trigger(hd, detected, j_hat, JF[k], JV[k])
            arm.step(t, o_est, R_est, rng, valid, p_est, trig, corr)
        if k >= k_eval0 and k % cfg.eval_every == 0:
            w1 = time.perf_counter()
            eval_steps.append(k)
            pjf = post_jump_flags(t_last_jump, t, cfg.post_jump_s)
            pj_evals += pjf.long()
            ctx, pts, gk, idx, dv = eval_context(scene, P[k], p0, psi, dl, offsets, cfg, post_jump=pjf)
            gt_kth = torch.minimum(gt_kth, gk)
            near = dv <= cfg.r_primary_m                                       # bars entering the 1.0 m disc
            rows = torch.arange(N)[:, None].expand_as(idx)
            bars_met[rows[near], idx[near]] = True
            ctx.fov_bin = fov_age_bins(pts, ctx.occ, hist_o, hist_R, k, sensor.cam, cfg)
            for c in cells:
                evaluate_cell(accs[c.cell_id], arms[(c.map_key, c.handling)].map, t, c.tau_s, c.unknown_blocks, ctx,
                              cfg, free_sphere_r_m=c.free_sphere_r_m)
            t_eval += time.perf_counter() - w1
        p_est_prev = p_est
        if log is not None and (k % 50 == 0 or k == T - 1):
            log("  step %d/%d render %.1fs eval %.1fs" % (k + 1, T, t_render, t_eval))
    # perturbation coverage (review r1 P2-3): change of the ego error at the vehicle between evidence age a and now
    shift = {}
    for a_s in (5.0, 10.0):
        a = int(round(a_s / cfg.dt))
        best = torch.zeros(N)
        for k in eval_steps:
            if k - a < 0:
                continue
            now = to_est(P[k], p0, PSI[k], DEL[k])
            then = to_est(P[k], p0, PSI[k - a], DEL[k - a])
            best = torch.maximum(best, (now - then).norm(dim=-1))
        shift["shift_%ds_max_m" % int(a_s)] = best.tolist()
    episodes = {
        "seed": [e.seed for e in eps], "index": [e.index for e in eps], "kind": [e.kind for e in eps],
        "bars_removed": [e.bars_removed for e in eps], "min_clear_m": [e.min_clear_m for e in eps],
        "min_clear_traj_m": clear_min.tolist(), "bar_encounters_1m": bars_met.sum(1).tolist(),
        "path_m": [float(e.path_m[-1]) for e in eps], "rho": [e.rho for e in eps],
        "final_delta_m": DEL[T - 1].norm(dim=-1).tolist(), "final_psi_deg": torch.rad2deg(PSI[T - 1]).tolist(),
        "n_jumps": JF[:T].sum(0).tolist(), "post_jump_evals": pj_evals.tolist(),
        "det_true_pos": det_tp.tolist(), "det_false_pos": det_fp.tolist(),
        "det_missed": det_miss.tolist(), "jhat_max_no_jump_m": jhat_max_nojump.tolist(),
        "jhat_min_at_jump_m": [None if math.isinf(x) else x for x in jhat_min_jump.tolist()],
        "raycast_kth_bar_min_m": ray_kth.tolist(), "gt_kth_bar_min_m": gt_kth.tolist(), **shift,
    }
    timing = {"render_s": t_render, "eval_s": t_eval, "steps": T, "num_envs": N,
              "arms": {"%s/%s" % k: {"update_ms_per_step": 1e3 * a.update_s / max(1, a.n_steps),
                                    "handling_s": a.handle_s, "n_handled": a.n_handled.tolist()}
                       for k, a in arms.items()}}
    return {"cells": {cid: a.per_episode() for cid, a in accs.items()}, "episodes": episodes, "timing": timing}


def run_group(seeds: list, indices: list, ego: str, downsample: int, cells: list, cfg: X1Config, batch: int = 32,
              log=None) -> dict:
    """Run the episodes in batches (results do not depend on the batch size) and merge the per-episode lists."""
    out = None
    for b0 in range(0, len(seeds), batch):
        eps = [build_episode(s, i, cfg) for s, i in zip(seeds[b0:b0 + batch], indices[b0:b0 + batch])]
        res = run_batch(eps, ego, downsample, cells, cfg, log=log)
        if out is None:
            out = res
            out["timing"] = {"batches": [res["timing"]]}
            continue
        for cid, d in res["cells"].items():
            for key, v in d.items():
                out["cells"][cid][key] = out["cells"][cid][key] + v
        for key, v in res["episodes"].items():
            out["episodes"][key] = out["episodes"][key] + v
        out["timing"]["batches"].append(res["timing"])
    return out


# ---------------------------------------------------------------------------------------------------------------------
# statistics, summary and the decision rules (prereg v1 section 6 as amended by amendment 1)
# ---------------------------------------------------------------------------------------------------------------------
def bootstrap_mean_ci(values: list, n_boot: int = BOOT_N, seed: int = BOOT_SEED, alpha: float = 0.05):
    """Mean over episodes and its percentile cluster-bootstrap CI (episode = cluster; fixed torch generator)."""
    v = torch.tensor([x for x in values if x is not None], dtype=torch.float64)
    if v.numel() == 0:
        return None, None, None
    g = torch.Generator().manual_seed(int(seed))
    idx = torch.randint(0, v.numel(), (n_boot, v.numel()), generator=g)
    means = v[idx].mean(1)
    lo, hi = torch.quantile(means, torch.tensor([alpha / 2, 1 - alpha / 2], dtype=torch.float64)).tolist()
    return float(v.mean()), float(lo), float(hi)


def binom_cdf(k: int, n: int, p: float) -> float:
    return sum(math.comb(n, i) * p ** i * (1.0 - p) ** (n - i) for i in range(0, k + 1))


def cp_upper(k: int, n: int, alpha: float = 0.05) -> float:
    """Exact one-sided (1 - alpha) Clopper-Pearson upper bound on a binomial proportion with k events in n trials.
    k = 0 gives 1 - alpha^(1/n) (8.9 % at n = 32)."""
    if n <= 0:
        return 1.0
    if k >= n:
        return 1.0
    if k == 0:
        return 1.0 - alpha ** (1.0 / n)
    lo, hi = k / n, 1.0
    for _ in range(100):                                   # binom_cdf(k; n, p) decreases in p
        mid = 0.5 * (lo + hi)
        if binom_cdf(k, n, mid) > alpha:
            lo = mid
        else:
            hi = mid
    return hi


def episode_stats(ffr: list, n_ff: list) -> dict:
    """Verdict statistics of one per-episode FFR vector (amendment 1, review r1 P1-1 and P2-7).

    n = episodes with a non-zero denominator; k = event episodes (any false-free point).
    - k = 0: no bootstrap CI is reported (it would be 0-0); verdict PASS_NO_EVENT with the exact one-sided 95 % upper
      bound on the share of event episodes, 1 - 0.05^(1/n).
    - k >= 1: upper bound on the mean FFR = max(percentile bootstrap 97.5 %, CP_upper(k, n) x max episode FFR); the
      second term keeps the bound from being anti-conservative when the events sit in one or two episodes.
    - PASS requires k <= MAX_EVENT_EPISODES and the bound <= FFR_THRESHOLD; otherwise FAIL. n = 0: NO_DATA."""
    pairs = [(f, int(c)) for f, c in zip(ffr, n_ff) if f is not None]
    n = len(pairs)
    if n == 0:
        return {"verdict": "NO_DATA", "n_episodes": 0, "event_episodes": 0, "mean": None, "max_episode_ffr": None,
                "boot_ci95": None, "upper_bound": None, "episode_share_upper95": None,
                "episode_share_cp95": None}
    k = sum(1 for _, c in pairs if c > 0)
    vals = [f for f, _ in pairs]
    mean, mx = sum(vals) / n, max(vals)
    share_hi = cp_upper(k, n)
    if k == 0:
        return {"verdict": "PASS_NO_EVENT", "n_episodes": n, "event_episodes": 0, "mean": 0.0,
                "max_episode_ffr": 0.0, "boot_ci95": None, "upper_bound": None,
                "episode_share_upper95": share_hi, "episode_share_cp95": [0.0, share_hi]}
    _, blo, bhi = bootstrap_mean_ci(vals)
    bound = max(bhi, share_hi * mx)
    ok = k <= MAX_EVENT_EPISODES and bound <= FFR_THRESHOLD
    return {"verdict": "PASS" if ok else "FAIL", "n_episodes": n, "event_episodes": k, "mean": mean,
            "max_episode_ffr": mx, "boot_ci95": [blo, bhi], "upper_bound": bound,
            "episode_share_upper95": share_hi, "episode_share_cp95": [0.0, share_hi]}


def is_pass(stats: dict | None) -> bool:
    return bool(stats) and stats["verdict"] in ("PASS", "PASS_NO_EVENT")


def summarise_cell(cell: dict) -> dict:
    """cell = the per-cell document written by the runner ("metrics" = CellAccumulator.per_episode())."""
    m = cell["metrics"]
    kinds = cell.get("episodes", {}).get("kind") or [None] * len(m["n_occ_1m"])
    out = {
        "primary_1m": episode_stats(m["ffr_1m"], m["n_ff_1m"]),
        "secondary_1p5m": episode_stats(m["ffr_1p5m"], m["n_ff_1p5m"]),
        "cspace_1m": episode_stats(m["ffr_cs_1m"], m["n_cs_ff_1m"]),
        "cspace_1p5m": episode_stats(m["ffr_cs_1p5m"], m["n_cs_ff_1p5m"]),
        "den_1m": sum(m["n_occ_1m"]), "num_1m": sum(m["n_ff_1m"]),
        "den_1p5m": sum(m["n_occ_1p5m"]), "num_1p5m": sum(m["n_ff_1p5m"]),
        "den_cs_1m": sum(m["n_cs_1m"]), "num_cs_1m": sum(m["n_cs_ff_1m"]),
        "atrisk_1m": sum(m["n_atrisk_1m"]),
    }
    for tag in ("1m", "1p5m", "pj_1m"):
        cm, clo, chi = bootstrap_mean_ci(m["conservatism_%s" % tag])
        out["conservatism_%s_mean" % tag], out["conservatism_%s_ci95" % tag] = cm, [clo, chi]
    out["conservatism_pj_1m_per_episode"] = m["conservatism_pj_1m"]
    if any(x > 0 for x in m["n_eval_post_jump"]):
        out["post_jump_1m"] = episode_stats(m["ffr_pj_1m"], m["n_ff_pj_1m"])
        out["post_jump_1m"]["den"] = sum(m["n_occ_pj_1m"])
        out["post_jump_1m"]["num"] = sum(m["n_ff_pj_1m"])
    else:
        out["post_jump_1m"] = None
    band_occ = [sum(col) for col in zip(*m["band_occ"])]
    band_ff = [sum(col) for col in zip(*m["band_ff"])]
    out["bands_pooled"] = {nm: {"den": d, "num": f, "ffr": (f / d) if d else None}
                           for nm, d, f in zip(BAND_NAMES, band_occ, band_ff)}
    per_type = {}
    for ty in TRAJ_TYPES:
        ids = [i for i, kd in enumerate(kinds) if kd == ty]
        if not ids:
            continue
        st = episode_stats([m["ffr_1m"][i] for i in ids], [m["n_ff_1m"][i] for i in ids])
        per_type[ty] = {"episodes": len(ids), "event_episodes": st["event_episodes"], "mean_ffr_1m": st["mean"],
                        "den_1m": sum(m["n_occ_1m"][i] for i in ids), "num_1m": sum(m["n_ff_1m"][i] for i in ids),
                        "atrisk_1m": sum(m["n_atrisk_1m"][i] for i in ids)}
    out["per_type"] = per_type
    occ_hist = [sum(col) for col in zip(*m["occ_class_hist_1m"])]
    ff_hist = [sum(col) for col in zip(*m["ff_class_hist_1m"])]
    den1 = out["den_1m"]
    out["raw_class_occ_hist_1m"] = dict(zip(CLASS_NAMES, occ_hist))
    out["ff_class_hist_1m"] = dict(zip(CLASS_NAMES, ff_hist))
    out["raw_free_rate_1m"] = (occ_hist[LM.FREE] / den1) if den1 else None
    om, olo, ohi = bootstrap_mean_ci(m["ffr_outside_060_zone_1p5m"])
    out["ffr_outside_060_zone_1p5m_mean"], out["ffr_outside_060_zone_1p5m_ci95"] = om, [olo, ohi]
    out["ff_in_own_sphere_zone"] = sum(m["n_ff_in_own_sphere_zone"])
    fov_n = [sum(col) for col in zip(*m["fov_bin_n"])]
    fov_r = [sum(col) for col in zip(*m["fov_bin_recalled"])]
    out["fov_recall_1p5m"] = {b: {"n": n, "recall": (r / n) if n else None}
                              for b, n, r in zip(FOV_BIN_NAMES, fov_n, fov_r)}
    return out


def _coverage(episode_checks: dict, specs: dict) -> dict:
    """Bar encounters per trajectory type (any gated E1/E0 cell: identical episodes) and Stage B jump episodes."""
    out = {"bar_encounters_1m_per_type": None, "jump_episodes": None}
    for cid in sorted(episode_checks):
        sp = specs.get(cid)
        if sp is not None and sp.stage != "info" and sp.ego in ("E0", "E1"):
            ep = episode_checks[cid]
            out["bar_encounters_1m_per_type"] = {
                ty: sum(b for b, kd in zip(ep["bar_encounters_1m"], ep["kind"]) if kd == ty) for ty in TRAJ_TYPES}
            break
    for cid in sorted(episode_checks):
        sp = specs.get(cid)
        if sp is not None and sp.stage == "B":
            out["jump_episodes"] = sum(1 for x in episode_checks[cid]["post_jump_evals"] if x > 0)
            break
    return out


def verdicts(summaries: dict, specs: dict, episode_checks: dict, cfg: X1Config = X1Config()) -> dict:
    """Decision rules of prereg v1 section 6-7 as amended by amendment 1. summaries: cell_id -> summarise_cell();
    specs: cell_id -> CellSpec; episode_checks: cell_id -> episode dict. Labels are NOT_INTERPRETED unless VALID."""
    pre = {c.cell_id: c for c in preregistered_cells()}
    missing = sorted(set(pre) - set(summaries))
    gated = sorted(cid for cid in summaries if cid in specs and specs[cid].stage != "info")
    out = {"missing_cells": missing}
    reasons = []
    prim = {cid: summaries[cid]["primary_1m"] for cid in gated}
    raw = {cid: prim[cid]["verdict"] for cid in gated if specs[cid].stage != "B"}
    for cid in gated:
        if specs[cid].stage == "B":
            pj = summaries[cid].get("post_jump_1m")
            raw[cid] = pj["verdict"] if pj else "NO_DATA"
    out["raw_cell_verdicts"] = raw
    # known-bad controls at claim scale: must FAIL, with >= 3 event episodes (review r1 P1-4, checklist item 4)
    for cid, extra in ((CONTROL_UNKNOWN_FREE, True), (CONTROL_FS60, False)):
        st = prim.get(cid)
        if st is None:
            continue
        ok = st["verdict"] == "FAIL" and st["event_episodes"] >= CONTROL_MIN_EVENT_EPISODES
        if extra:
            ok = ok and st["mean"] is not None and st["mean"] >= 0.05
        out["%s_fails_as_required" % cid] = ok
        if not ok:
            reasons.append("KNOWN_BAD_NOT_DETECTED:%s" % cid)
    e0 = prim.get("E0_reference")
    if e0 is not None:
        out["e0_passes"] = is_pass(e0)
        if not is_pass(e0):
            reasons.append("E0_REFERENCE_FAILS")
    cov = _coverage(episode_checks, specs)
    out["coverage"] = cov
    if cov["bar_encounters_1m_per_type"] is not None:
        low = [ty for ty, v in cov["bar_encounters_1m_per_type"].items() if v < COVERAGE_MIN_BARS_PER_TYPE]
        if low:
            reasons.append("LOW_COVERAGE_BARS:" + ",".join(low))
    if cov["jump_episodes"] is not None and cov["jump_episodes"] < COVERAGE_MIN_JUMP_EPISODES:
        reasons.append("LOW_COVERAGE_JUMP_EPISODES:%d" % cov["jump_episodes"])
    exact_bad = []
    for cid, ep in episode_checks.items():
        if cid not in gated:
            continue
        clr = ep.get("min_clear_traj_m", ep["min_clear_m"])
        if min(ep["raycast_kth_bar_min_m"]) < cfg.raycast_exact_m or \
                min(ep["gt_kth_bar_min_m"]) < cfg.r_env_m + cfg.free_clear_m or min(clr) < cfg.clear_m - 1e-4:
            exact_bad.append(cid)
    if exact_bad:
        reasons.append("GT_OR_RAYCAST_EXACTNESS:" + ",".join(sorted(exact_bad)))
    if missing:
        out["x1_validity"] = "INCOMPLETE" if not reasons else "INVALID"
    else:
        out["x1_validity"] = "VALID" if not reasons else "INVALID"
    out["invalid_reasons"] = reasons
    # stage A (review r1 P1-2): distinct (map, resolution) pairs at tau 10 s; tau reported, not ranked
    pairs = {}
    for cid in gated:
        sp = specs[cid]
        if sp.stage == "A":
            pairs.setdefault((sp.map_key, sp.downsample), {})[sp.tau_s] = cid
    tau_report, eligible = {}, []
    for (mk, ds), by_tau in sorted(pairs.items()):
        name = "M%s_d%d" % (mk, ds)
        vt = {"tau%d" % int(t): raw.get(c) for t, c in sorted(by_tau.items())}
        tau_report[name] = {"verdicts": vt, "tau_sensitive": any(v == "FAIL" for v in vt.values()) and
                            any(v in ("PASS", "PASS_NO_EVENT") for v in vt.values())}
        c10 = by_tau.get(10.0)
        if c10 is not None and raw.get(c10) in ("PASS", "PASS_NO_EVENT"):
            eligible.append((name, mk, ds, c10))

    def rank_key(item):
        name, mk, ds, cid = item
        cons = summaries[cid].get("conservatism_1m_mean")
        return (round(cons, 3) if cons is not None else 9.0, -MAP_CANDIDATES[mk]["voxel_m"],
                (624 // ds) * (468 // ds))
    ranked = sorted(eligible, key=rank_key)
    a_complete = all(cid in summaries for cid, c in pre.items() if c.stage == "A")
    raw_a_label = "INCOMPLETE" if not a_complete else ("CANDIDATES" if ranked else "NO_CANDIDATE")
    out["stage_a_tau"] = tau_report
    out["stage_a_raw"] = {"label": raw_a_label, "recommended_pairs": [r[0] for r in ranked[:2]],
                          "recommended_cells": [r[3] for r in ranked[:2]],
                          "note": "Stage A FFR is expected to be 0 under the DECLARED drift; the ranking is on "
                                  "conservatism and cost, not risk; tau_trust is NOT_DISCRIMINATED for risk"}
    # stage B (review r1 P1-3): safety-only labels on the post-jump windows; conservatism difference reported
    bs = {h: summaries.get("B_%s" % h) for h in HANDLING}
    if any(bs[h] is None or bs[h].get("post_jump_1m") is None for h in ("NONE", "STALE", "REPOSE_EST")):
        raw_b_label = "INCOMPLETE"
    else:
        none_p, stale_p, rep_p = (is_pass(bs[h]["post_jump_1m"]) for h in ("NONE", "STALE", "REPOSE_EST"))
        if none_p:
            raw_b_label = "HANDLING_NOT_NEEDED"
        elif stale_p and rep_p:
            raw_b_label = "BOTH_ARMS_PASS"
        elif stale_p:
            raw_b_label = "STALE_ONLY_PASSES"
        elif rep_p:
            raw_b_label = "REPOSE_ONLY_PASSES"
        else:
            raw_b_label = "NO_ARM_PASSES"
    diff = None
    if bs["STALE"] is not None and bs["REPOSE_EST"] is not None:
        a_ = bs["STALE"]["conservatism_pj_1m_per_episode"]
        b_ = bs["REPOSE_EST"]["conservatism_pj_1m_per_episode"]
        d = [x - y for x, y in zip(a_, b_) if x is not None and y is not None]
        dm, dlo, dhi = bootstrap_mean_ci(d)
        diff = {"mean": dm, "ci95": [dlo, dhi], "episodes": len(d),
                "note": "post-jump conservatism STALE - REPOSE_EST, 1.0 m disc; no margin-based label"}
    out["stage_b_raw"] = {"label": raw_b_label, "conservatism_diff_stale_minus_repose_est": diff,
                          "note": "REPOSE_EST equals REPOSE_ORACLE by construction (idealised detector)"}
    # ungated information
    info = summaries.get(INFO_DRIFT)
    out["info_ungated"] = None if info is None else {"cell": INFO_DRIFT, "primary_1m": info["primary_1m"],
                                                    "cspace_1m": info["cspace_1m"],
                                                    "note": "drift x 10; reported only, enters no verdict"}
    # never print a positive label next to a non-VALID run (review r1 P2-10)
    if out["x1_validity"] == "VALID":
        out["stage_a_label"], out["stage_a_recommended"] = raw_a_label, out["stage_a_raw"]["recommended_cells"]
        out["stage_b_label"] = raw_b_label
    else:
        out["stage_a_label"] = out["stage_b_label"] = "NOT_INTERPRETED"
        out["stage_a_recommended"] = []
        out["interpretation"] = "NOT_INTERPRETED (X1 %s: %s)" % (out["x1_validity"], "; ".join(reasons) or
                                                                "missing cells")
    return out
