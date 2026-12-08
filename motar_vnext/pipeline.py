"""VNextPipeline: the one per-step perception -> memory -> belief -> track -> D -> sub-goal -> observation path shared by
the CPU bench and (Isaac port stage 3) the Isaac Gym wrapper. Pure torch, batched, no host synchronisation in step().

Input contract (`SensorFrame`, FRAME_FIELDS): estimated ego state (position, attitude, velocity, yaw rate), the depth
image (z along the optical axis, 0 where invalid, plus the validity mask) and the detector output. Nothing else; in
particular no ground truth. The detector output is the only target information and comes from
detector_emulator.emulate() in simulation (spec 21.2 GT isolation; T-GT1 and the boundary test in
tests/test_vnext_pipeline.py). `command()` applies the non-learned D/F layer to the motion command: STOP-HOLD latch,
the safety filter F, the command caps and ALT_HOLD. `critic_state()` is the only function that takes ground truth, as an
explicit argument.

Per step (same order as the previous bench): track predict / correct (confidence-thresholded detection; a clipped box
gives no size-based range, the track's predicted depth is used along the measured bearing, spec 22.3) / expire ->
dynamic mask from the track sphere (0.5 m + 2 sigma; never from renderer labels) -> recentre, integrate (FAR rule: free
space up to free_max_m = 5 m, spec 21.2 A1), mark_self_free -> occluder map -> belief seen / update (negative information,
detection-range window) -> map classes once and the inflated blocked grid once (shared by the sub-goal, the filter and the
observation) -> D (ModeMachine) -> sub-goal (LocalMotionA) -> actor observation.

Interpretations (spec 21.5 RE_SEARCH; documented in the stage-1 report): the belief is re-seeded about the last track
estimate on entering RE_SEARCH and again on RE_SEARCH -> SEARCH, both with sigma = 1 m + 0.5 m/s x time since the last
detection. RECOVER / HOLD (2026-11-30, planner_cfg.recover_enable, default off): D enters RECOVER after F's NO_FEASIBLE
for 0.5 s (planner_a.ModeMachine); F's NO_FEASIBLE and 'feasible non-brake candidate' of the previous command are fed
back to D each step. Filter v2 (level R6) reads the map classes of this step directly (safety_filter.band_slabs /
slab_distance); the OBSERVE speed limit (planner_cfg.observe_clear_limit) uses the same distance code at the vehicle.

2026-12-01 (X2-F prerequisites; D-2026-12-01-2): D's start-up scan (planner_cfg.scan_enable; mode SCAN) is applied by
`command()` to every requester (zero horizontal velocity, the scan yaw rate), and `reset_map()` starts a new scan after a
map reset. Commands follow convention C-H (spec 5.2, 21.8): `command()` returns the O-frame command decided with the
estimated yaw and, in its info, the same command in the heading frame (`v_cmd_H`), which the executing side re-rotates
with the latest yaw at every send (bench.dynamics_step, the ROS1 gateway); F's rollouts receive the commanded yaw rate
(arc rollouts). `filter_hook` (default None; tests) sees F's inputs and outputs of every command.
Also 2026-12-01 (Isaac stage 3): `actor_map_crop` selects the actor map crop ("bench" = obs_builder.map_crop, the default;
"band" = obs_builder.map_crop_band, exact layers of z +- 0.15 m for any voxel size); `reset(env_ids, p_est, t)` starts the
mode clock at t; times are rebased internally every `time_rebase_s` (600 s): every stored absolute time (D, E_A commitment,
track, map observation times, occupied hold) is shifted together, so float32 keeps its resolution in long runs and step()
/ command() see t - t_epoch (PipelineStep.t; t_abs kept). Batches shorter than time_rebase_s are bitwise unchanged.
`command()` reports which part changed the requester's command: F (`f_intervened`, `intervention_mps`, F's own input and
output `u_f_in` / `u_f_out`) versus D (`d_scan`, `d_latch`, `d_recover_hold`); a filter penalty must use the F part
only. With `enforce_recover_hold` D's RECOVER retrace / HOLD command replaces any requester's command (planner A
already produces it itself; default off).

local_map.py is left byte-unchanged here (X1 preregistration draft binds it): the cached-class queries and the separable
(shift-OR) dilation live in this module (`blocked_grid`, `query_classes`), with exact-equivalence tests against
LocalMap.blocked_window / query_points.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field, replace
import math

import torch

from motar_vnext import belief as B
from motar_vnext import detector_emulator as DE
from motar_vnext import geometry as G
from motar_vnext import local_map as LM
from motar_vnext import obs_builder as OB
from motar_vnext import planner_a as PA
from motar_vnext import safety_filter as SF

FRAME_FIELDS = ("t", "p_est", "q_est", "v_est", "yaw_rate_est", "depth_z", "depth_valid", "det")


@dataclass
class SensorFrame:
    """Deployable inputs of one step (estimates, sensor data, detector output)."""

    t: float
    p_est: torch.Tensor           # [N, 3] O
    q_est: torch.Tensor           # [N, 4] xyzw, O <- B
    v_est: torch.Tensor           # [N, 3] O
    yaw_rate_est: torch.Tensor    # [N]
    depth_z: torch.Tensor         # [N, H, W] z along the optical axis (m), 0 where invalid (OAK-D convention)
    depth_valid: torch.Tensor     # [N, H, W] bool, VALID or FAR class (spec 21.2 A1)
    det: DE.DetectorOutput


@contextmanager
def tf32_disabled():
    """TF32 off for the enclosed code (rl_games turns it on globally; the KF and camera-pose matmuls must stay FP32).
    No effect on the CPU."""
    m = torch.backends.cuda.matmul.allow_tf32
    c = torch.backends.cudnn.allow_tf32
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    try:
        yield
    finally:
        torch.backends.cuda.matmul.allow_tf32 = m
        torch.backends.cudnn.allow_tf32 = c


# ---- map helpers on a class tensor computed once per step (LocalMap stays unchanged) ------------------------------------
def _dilate_bool(m: torch.Tensor, k: int, kz: int) -> torch.Tensor:
    """Box dilation of a window-order bool grid [N, X, Y, Z] by (k, k, kz) cells with shift-OR passes per axis. Equal to
    LocalMap.blocked_window's max_pool3d (max over a box is separable; cells beyond the border contribute nothing)."""
    x = m
    for ax, kk in ((1, k), (2, k), (3, kz)):
        if kk <= 0:
            continue
        out = x.clone()
        n = x.shape[ax]
        for s in range(1, min(kk, n - 1) + 1):
            out.narrow(ax, s, n - s).logical_or_(x.narrow(ax, 0, n - s))
            out.narrow(ax, 0, n - s).logical_or_(x.narrow(ax, s, n - s))
        x = out
    return x


def blocked_grid(lmap: LM.LocalMap, cls_ring: torch.Tensor, inflate_m: float, unknown_blocks: bool,
                 free_sphere_centre_O=None, free_sphere_r_m: float = 0.0, inflate_z_m: float | None = None):
    """LocalMap.blocked_window from a precomputed class tensor (ring layout), with the separable dilation."""
    c = lmap.window_order(cls_ring)
    k = int(math.ceil(inflate_m / lmap.cfg.voxel_m - 1e-6))
    kz = k if inflate_z_m is None else int(math.ceil(inflate_z_m / lmap.cfg.voxel_m - 1e-6))
    blocked = _dilate_bool((c == LM.OCCUPIED) | (c == LM.STALE_OCCUPIED), k, kz)
    if unknown_blocks:
        unk = _dilate_bool((c == LM.UNKNOWN) | (c == LM.STALE_FREE), k, kz)
        if free_sphere_centre_O is not None and free_sphere_r_m > 0:
            unk = unk & ~lmap._sphere_window(free_sphere_centre_O, free_sphere_r_m)
        blocked = blocked | unk
    return blocked


def query_classes(lmap: LM.LocalMap, cls_ring: torch.Tensor, p_O: torch.Tensor) -> torch.Tensor:
    """LocalMap.query_points from a precomputed class tensor."""
    N, M, _ = p_O.shape
    ix, iy, iz = lmap.world_index(p_O)
    inwin = lmap._in_window(ix, iy, iz, lmap.origin[:, None, :])
    env = torch.arange(N, device=p_O.device)[:, None].expand(N, M)
    cls = cls_ring.reshape(-1)
    fl = lmap._flat(env, ix, iy, iz.clamp(0, lmap.cfg.dims[2] - 1))
    out = cls[fl.clamp(0, cls.numel() - 1)]
    return torch.where(inwin, out, torch.full_like(out, LM.UNKNOWN))


def rotate_dirs(R_O_C: torch.Tensor, dirs_C: torch.Tensor) -> torch.Tensor:
    """R_O_C [N, 3, 3] applied to fixed camera rays dirs_C [P, 3] -> [N, P, 3], element-wise (TF32-safe)."""
    return torch.stack([R_O_C[:, None, i, 0] * dirs_C[None, :, 0] + R_O_C[:, None, i, 1] * dirs_C[None, :, 1]
                        + R_O_C[:, None, i, 2] * dirs_C[None, :, 2] for i in range(3)], -1)


@dataclass(frozen=True)
class PipelineConfig:
    map_cfg: LM.MapConfig = LM.MapConfig()
    belief_cfg: B.BeliefConfig = B.BeliefConfig()
    planner_cfg: PA.PlannerConfig = PA.PlannerConfig()
    filter_cfg: SF.FilterConfig = SF.FilterConfig()
    w_ref_m: float = 0.191               # spec 21.2 A3 (detector box width reference)
    dt: float = 0.1
    free_max_m: float = 5.0              # FAR rule (spec 21.2 A1)
    self_free_r_m: float = 0.18          # vehicle radius written as FREE around the estimate
    depth_target_range: bool = False    # measured depth in detected box, gated against the size estimate
    track_memory_s: float = 5.0
    track_q_acc: float = 2.0             # CV-track process noise (m/s^2) [PRIOR]: 2.0 since 2026-12-02 for the moving target
                                         # (1.0-1.5 m/s, turns; NavRL target max_accel 4.0); 0.5 before (hovering target)
    meas_sigma_a: float = 0.05           # track measurement std a + b * range estimate [PRIOR]
    meas_sigma_b: float = 0.03
    # track measurement covariance model (2026-12-01, B0 results review): "iso" = meas_sigma_a + b * r in every direction
    # (default: bench / X2-F records unchanged); "ray" = belief.CVTrack ray-aligned R: along the camera ray
    # meas_sigma_a + meas_range_rel * r (the detector emulator's range model: per-episode log-uniform scale over
    # 1/1.160..1/0.862, std 0.086 in log, and 5 % per-frame width noise -> ~0.10), across it meas_sigma_a +
    # r * meas_bearing_px / fx (box-centre noise ~1 px at the full-resolution fx) [PRIOR]
    track_meas_model: str = "iso"
    meas_range_rel: float = 0.10
    meas_bearing_px: float = 1.0
    dyn_r0_m: float = 0.5                # dynamic-mask sphere 0.5 m + 2 sigma about the track
    dyn_hold_s: float = 1.0
    arena_half_m: float = 20.0
    alt_ref_m: float = 1.5               # ALT_HOLD reference (spec 21.8)
    alt_gain: float = 1.5
    v_xy_cap_mps: float = 2.0            # our horizontal command cap (spec 21.8): 2.0 m/s since D-2026-12-01-5 (follow a
                                         # 1.5 m/s target with margin; = NAVRL_MAX_VELOCITY); 1.5 before 2026-12-02
    start_exclude_r_m: float = 1.0       # belief prior excludes the start cell(s)
    reach_free_sphere_r_m: float | None = 0.60   # E_A reach grid and R4/R5 grid free sphere; None = filter_cfg's.
                                                 # 0.60 explicit since 2026-12-01 (R6's free_sphere_r_m became 0.20)
    clear_cap_m: float = 1.5             # OBSERVE clearance search radius (k (1.5 - 0.3) >= observe_vmax for k = 1)
    actor_map_crop: str = "bench"        # "bench" (obs_builder.map_crop) | "band" (obs_builder.map_crop_band)
    time_rebase_s: float = 600.0         # internal time rebase period (0 = never)
    enforce_recover_hold: bool = False   # D's RECOVER / HOLD command replaces any requester's (learned policies)


@dataclass
class PipelineStep:
    """Outputs of one step. `actor` is the policy input; the rest is for E_A, F, reward and logging."""

    t: float                       # internal (rebased) time; t_abs = t + the pipeline's t_epoch
    actor: dict | None
    det_valid: torch.Tensor
    mass_ruled_out: torch.Tensor
    mode: torch.Tensor
    subgoal: PA.SubGoal
    cls: torch.Tensor
    blocked: torch.Tensor
    p_est: torch.Tensor
    v_est: torch.Tensor
    yaw: torch.Tensor
    yaw_rate_est: torch.Tensor
    origin_est: torch.Tensor
    R_est: torch.Tensor
    dirs: torch.Tensor
    rng: torch.Tensor
    valid: torch.Tensor
    dyn: torch.Tensor
    clipped_now: torch.Tensor | None = None    # this frame's valid detection has a clipped box
    r_box_now: torch.Tensor | None = None      # centre distance |p_box - p_est| from this frame's box (inf if none)
    extras: dict = field(default_factory=dict)


class VNextPipeline:
    def __init__(self, num_envs: int, cfg: PipelineConfig = PipelineConfig(), cam: G.PinholeCamera | None = None,
                 cam_full: G.PinholeCamera | None = None, device=None):
        if cfg.planner_cfg.scan_enable is None:      # auto (2026-12-01 option A): the start-up scan is on with R6
            cfg = replace(cfg, planner_cfg=replace(cfg.planner_cfg,
                                                   scan_enable=cfg.filter_cfg.level in SF.R6_LEVELS))
        self.cfg, self.N = cfg, int(num_envs)
        if cfg.track_meas_model not in ("iso", "ray"):
            raise ValueError("PipelineConfig.track_meas_model must be 'iso' or 'ray', got %r" % (cfg.track_meas_model,))
        self.device = torch.device(device) if device is not None else torch.device("cpu")
        dev = self.device
        self.cam = cam if cam is not None else G.PinholeCamera().scaled(8)
        self.cam_full = cam_full if cam_full is not None else G.PinholeCamera()
        rays = self.cam.pixel_rays_C(dev)
        self.dirs_C = (rays / rays.norm(dim=-1, keepdim=True)).reshape(-1, 3)
        self.lmap = LM.LocalMap(self.N, cfg.map_cfg, device=dev)
        self.fmap = None
        self.belief = B.PresenceBelief(self.N, cfg.belief_cfg, device=dev)
        self.occl = B.OccluderMap2D(self.N, half_extent_m=cfg.arena_half_m, device=dev)
        self.track_acc = torch.zeros(self.N,3,device=dev)
        self.track_v_previous = torch.zeros(self.N,3,device=dev)
        self.track = B.CVTrack(self.N, cfg.dt, q_acc=cfg.track_q_acc, device=dev)
        self.modes = PA.ModeMachine(self.N, cfg.planner_cfg, device=dev)
        self.motion = PA.LocalMotionA(self.N, cfg.planner_cfg, device=dev)
        fc = cfg.filter_cfg
        self.reach_fs = fc.free_sphere_r_m if cfg.reach_free_sphere_r_m is None else float(cfg.reach_free_sphere_r_m)
        self.motion.reach_inflate_m = fc.vehicle_r_m + fc.margin_m
        self.motion.reach_free_sphere_m = self.reach_fs
        self.motion.reach_inflate_z_m = fc.inflate_z_m
        self.prev_cmd_H = torch.zeros(self.N, 4, device=dev)
        self.sent_H = torch.zeros(self.N, 4, 3, device=dev)   # sent commands, most recent first (vx_H, vy_H, yaw rate)
        self.r_hat = torch.zeros(self.N, device=dev)
        self.clipped = torch.zeros(self.N, dtype=torch.bool, device=dev)
        self.no_feasible = torch.zeros(self.N, dtype=torch.bool, device=dev)
        self.filter_clear = torch.ones(self.N, dtype=torch.bool, device=dev)
        # R6 occupied hold: time each buffer cell was last classified OCCUPIED (ring layout, follows the map's buffer)
        self.occ_last_t = torch.full(self.lmap.n_obs.shape, -1e9, device=dev)
        self.filter_hook = None       # callable(FilterInputs, FilterConfig, v_out [N, 3], info) or None (tests, T-GT2)
        if cfg.actor_map_crop not in OB.MAP_CROPS:
            raise ValueError("unknown actor_map_crop %r" % cfg.actor_map_crop)
        self.t_epoch = 0.0            # absolute time of internal t = 0 (time rebase)
        self.t_now = 0.0              # internal time of the last step

    # ---- time ----------------------------------------------------------------------------------------------------------
    def internal_time(self, t_abs: float, advance: bool = True) -> float:
        """Internal time t_abs - t_epoch; when it reaches time_rebase_s every stored absolute time is shifted by a whole
        number of periods first (advance=True)."""
        t = float(t_abs) - self.t_epoch
        per = float(self.cfg.time_rebase_s or 0.0)
        if advance and per > 0.0 and t >= per:
            shift = per * math.floor(t / per)
            self.shift_time(shift)
            self.t_epoch += shift
            t = float(t_abs) - self.t_epoch
        return t

    def shift_time(self, dt_s: float):
        """Subtract dt_s from every stored absolute time (sentinels < -1e8 kept). LocalMap.last_obs_t is state of the
        X1-bound LocalMap: its file is unchanged, only the stored times move with the clock."""
        dt_s = float(dt_s)

        def sh(x):
            return torch.where(x > -1e8, x - dt_s, x)
        self.modes.shift_time(dt_s)
        self.motion.shift_time(dt_s)
        self.track.t_last = sh(self.track.t_last)
        self.lmap.last_obs_t = sh(self.lmap.last_obs_t)
        self.occ_last_t = sh(self.occ_last_t)
        self.t_now -= dt_s

    def reset(self, env_ids, p_est: torch.Tensor, t: float | None = None):
        """Fresh map (epoch + 1), uniform belief without the start cells, empty track and occluders, SEARCH (SCAN with
        scan_enable) with the mode clock at t (absolute; None = the last step's time)."""
        t_int = self.t_now if t is None else self.internal_time(t, advance=False)
        self.lmap.reset(env_ids, p_est)
        self.belief.reset(env_ids, exclude_xy=p_est[:, :2], exclude_r_m=self.cfg.start_exclude_r_m)
        self.occl.reset(env_ids)
        self.track.reset(env_ids)
        self.track_acc[env_ids] = 0
        self.track_v_previous[env_ids] = 0
        self.modes.reset(env_ids, t_int)
        self.motion.reset(env_ids)
        self.prev_cmd_H[env_ids] = 0.0
        self.sent_H[env_ids] = 0.0
        self.r_hat[env_ids] = 0.0
        self.clipped[env_ids] = False
        self.no_feasible[env_ids] = False
        self.filter_clear[env_ids] = True
        self.occ_last_t[env_ids] = -1e9

    def reset_map(self, env_ids, p_est: torch.Tensor, t: float = 0.0):
        """Map reset during an episode (VIO jump handling, spec 21.5; the trigger itself is NOT IMPLEMENTED): fresh map
        (epoch + 1) and occupied-hold record for env_ids; with scan_enable, D starts a new scan (D-2026-12-01-2).
        Belief, track and the mode history are kept."""
        self.lmap.reset(env_ids, p_est)
        self.occ_last_t[env_ids] = -1e9
        self.modes.request_scan(env_ids, t)

    def filter_classes(self, t: float, cls: torch.Tensor) -> torch.Tensor:
        """Map classes as R6 reads them (ring layout): OCCUPIED also for a cell that was OCCUPIED within occ_hold_s and
        has since been carved to FREE / UNKNOWN / STALE_FREE (close-range erosion below the camera's MinZ; see
        safety_filter docstring). Cells cleared by the ring buffer (n_obs == 0) forget their hold. Deployable."""
        hold = self.cfg.filter_cfg.occ_hold_s
        self.occ_last_t = torch.where(self.lmap.n_obs == 0, torch.full_like(self.occ_last_t, -1e9), self.occ_last_t)
        self.occ_last_t = torch.where(cls == LM.OCCUPIED, torch.full_like(self.occ_last_t, float(t)), self.occ_last_t)
        if hold <= 0:
            return cls
        held = (float(t) - self.occ_last_t <= hold) & (cls != LM.OCCUPIED) & (cls != LM.STALE_OCCUPIED)
        return torch.where(held, torch.full_like(cls, LM.OCCUPIED), cls)

    def map_clearance(self, cls: torch.Tensor, p_est: torch.Tensor) -> torch.Tensor:
        """[N] horizontal distance from the estimated position to the nearest occupied / stale-occupied voxel box in the
        vertical band inflate_z_m (deployable; capped at clear_cap_m)."""
        fc = self.cfg.filter_cfg
        occ, _ = SF.band_slabs(self.lmap, cls, p_est[:, 2], fc.inflate_z_m)
        (d,) = SF.slab_distance([occ], self.lmap.origin, self.lmap.cfg.voxel_m, p_est[:, None, :2], self.cfg.clear_cap_m)
        return d[:, 0]

    # ------------------------------------------------------------------------------------------------------------------
    def step(self, frame, build_obs: bool = True) -> PipelineStep:
        with tf32_disabled():
            return self._step(frame, build_obs)

    def _step(self, frame, build_obs: bool) -> PipelineStep:
        cfg, N = self.cfg, self.N
        t = self.internal_time(frame.t)
        self.t_now = t
        p_est, q_est, v_est = frame.p_est, frame.q_est, frame.v_est
        yaw_rate_est = frame.yaw_rate_est
        det = frame.det
        depth_z, depth_valid = frame.depth_z, frame.depth_valid
        H, W = depth_z.shape[1], depth_z.shape[2]
        yaw = G.yaw_of(q_est)
        origin_est, R_est = G.camera_pose_O(self.cam, p_est, q_est)
        dirs = rotate_dirs(R_est, self.dirs_C)                                         # [N, P, 3]
        valid = depth_valid.reshape(N, -1)
        rng = torch.where(valid, depth_z.reshape(N, -1) / self.dirs_C[None, :, 2], torch.zeros_like(valid, dtype=dirs.dtype))
        # ---- detection -> track (DetectorOutput only) ------------------------------------------------------------
        det_valid = det.detected & (det.conf >= cfg.planner_cfg.conf_min)
        clipped = det_valid & det.clipped
        self.track.predict()
        pc_pred = DE.cam_coords(R_est, self.track.x[:, :3] - origin_est)            # predicted target, camera frame
        use_pred = clipped & self.track.active & (pc_pred[:, 2] > 0.1)
        z_over = torch.where(use_pred, pc_pred[:, 2], torch.full_like(pc_pred[:, 2], float("inf")))
        z_meas, r_meas, _ = DE.box_measurement(det, self.cam_full, origin_est, R_est, cfg.w_ref_m, z_override=z_over)
        depth_used = torch.zeros_like(det_valid)
        if cfg.depth_target_range:
            # Deployable RGB-D association: central 3x3 depth samples, inside
            # this detection's box and within 30% of its size-based range.
            # No target-hit bit, semantic mask or GT position is read.
            uu = det.u / float(self.cam_full.width) * W
            vv = det.v / float(self.cam_full.height) * H
            offsets = torch.tensor([-1,0,1],device=p_est.device)
            ox,oy = torch.meshgrid(offsets,offsets,indexing="ij")
            ix = uu[:,None].long()+ox.flatten()[None]
            iy = vv[:,None].long()+oy.flatten()[None]
            in_box = ((ix.float()+.5-uu[:,None]).abs() <= det.w[:,None]*W/self.cam_full.width*.35)
            in_box &= ((iy.float()+.5-vv[:,None]).abs() <= det.h[:,None]*H/self.cam_full.height*.35)
            index = iy.clamp(0,H-1)*W+ix.clamp(0,W-1)
            zz = depth_z.reshape(N,-1).gather(1,index)
            good = depth_valid.reshape(N,-1).gather(1,index) & in_box & (ix>=0)&(ix<W)&(iy>=0)&(iy<H)
            zp = DE.cam_coords(R_est,z_meas-origin_est)[:,2]
            good &= (zz > zp[:,None]*.7) & (zz < zp[:,None]*1.3)
            zm = torch.where(good,zz,torch.full_like(zz,float("inf"))).amin(-1)+.025
            depth_used = det_valid & ~clipped & good.any(-1)
            new_z = origin_est+(z_meas-origin_est)*(zm/zp.clamp(min=.05))[:,None]
            z_meas = torch.where(depth_used[:,None],new_z,z_meas)
            r_meas = (z_meas-origin_est).norm(dim=-1)
        if cfg.track_meas_model == "ray":            # ray-aligned R (CVTrack.correct ray / range_sigma)
            s_b = cfg.meas_sigma_a + r_meas * (cfg.meas_bearing_px / float(self.cam_full.fx))
            s_r = cfg.meas_sigma_a + cfg.meas_range_rel * r_meas
            s_r = torch.where(depth_used,torch.full_like(s_r,.025),s_r)
            self.track.correct(t, z_meas, s_b, det_valid, ray=z_meas - origin_est, range_sigma=s_r)
        else:
            sig = cfg.meas_sigma_a + cfg.meas_sigma_b * r_meas
            sig = torch.where(depth_used,torch.full_like(sig,.025),sig)
            self.track.correct(t, z_meas, sig, det_valid)
        self.track.expire(t, memory_s=cfg.track_memory_s)
        da = (self.track.x[:,3:]-self.track_v_previous)/cfg.dt
        da = da * (1.0/da.norm(dim=-1,keepdim=True).clamp(min=1.0))
        self.track_acc = .5*self.track_acc+.5*da
        self.track_acc = torch.where((self.track.active & (self.track.hits>=4))[:,None],self.track_acc,torch.zeros_like(da))
        self.track_v_previous = self.track.x[:,3:].clone()
        self.r_hat = torch.where(det_valid & ~clipped, r_meas, self.r_hat)
        r_box_now = torch.where(det_valid & ~clipped, (z_meas - p_est).norm(dim=-1), torch.full_like(r_meas, float("inf")))
        self.r_hat = torch.where(self.track.active, self.r_hat, torch.zeros_like(self.r_hat))
        self.clipped = torch.where(det_valid, clipped, self.clipped & self.track.active)
        # ---- dynamic mask from the deployable track ---------------------------------------------------------------
        hit_est = origin_est[:, None, :] + dirs * rng[..., None]
        r_t = cfg.dyn_r0_m + 2.0 * self.track.pos_sigma()
        dyn = (self.track.active & (det_valid | (t - self.track.t_last < cfg.dyn_hold_s)))[:, None] \
            & ((hit_est - self.track.x[:, None, :3]).norm(dim=-1) <= r_t[:, None])
        # ---- map, occluders, belief ----------------------------------------------------------------------------
        self.lmap.recentre(p_est)
        self.lmap.integrate(t, origin_est, dirs, rng, valid, dynamic=dyn, max_range_m=cfg.free_max_m)
        self.lmap.mark_self_free(t, p_est, cfg.self_free_r_m)
        self.occl.update(origin_est, dirs, rng, valid & ~dyn)
        seen = self.belief.seen_cells(self.cam, origin_est, R_est, depth_z, depth_valid, occluder=self.occl)
        mass_out = cfg.belief_cfg.p_detect * (self.belief.prob() * (seen & ~det_valid[:, None]).float()).sum(-1)
        self.belief.update(seen, det_valid, cfg.dt, occluder=self.occl)
        # ---- classes and the inflated grid, once ----------------------------------------------------------------
        cls = self.lmap.classes(t)
        fc = cfg.filter_cfg
        blk = blocked_grid(self.lmap, cls, fc.vehicle_r_m + fc.margin_m, True, free_sphere_centre_O=p_est,
                           free_sphere_r_m=self.reach_fs, inflate_z_m=fc.inflate_z_m)
        cls_f = self.filter_classes(t, cls)
        clear_occ = self.map_clearance(cls_f, p_est) if cfg.planner_cfg.observe_clear_limit else None
        # ---- D and sub-goal ---------------------------------------------------------------------------------------
        self.modes.update(t, det_now=det_valid, clipped=clipped, track_active=self.track.active,
                          track_p=self.track.x[:, :3], track_v=self.track.x[:, 3:], p_est=p_est, belief=self.belief,
                          no_feasible=self.no_feasible, filter_clear=self.filter_clear, yaw=yaw)
        rec_wp = self.modes.recover_wp if cfg.planner_cfg.recover_enable else None
        sg = self.motion.subgoal(t, self.modes.mode, p_est, yaw, self.belief, self.lmap, self.cam.hfov_rad,
                                 occluder=self.occl, track_p=self.track.x[:, :3], blk=blk, entered=self.modes.entered,
                                 recover_wp=rec_wp)
        actor = None
        if build_obs:
            actor = self.build_actor(t, frame, yaw, cls, sg)
        return PipelineStep(t=t, actor=actor, det_valid=det_valid, mass_ruled_out=mass_out,
                            mode=self.modes.mode.clone(), subgoal=sg, cls=cls, blocked=blk, p_est=p_est, v_est=v_est,
                            yaw=yaw, yaw_rate_est=yaw_rate_est, origin_est=origin_est, R_est=R_est, dirs=dirs, rng=rng,
                            valid=valid, dyn=dyn, clipped_now=clipped, r_box_now=r_box_now,
                            extras={"depth_hw": (H, W), "clear_occ_m": clear_occ, "cls_filter": cls_f})

    def build_actor(self, t, frame, yaw, cls, sg) -> dict:
        p_est = frame.p_est
        bc = self.cfg.belief_cfg
        prob, cxy, _ = self.belief.pooled(OB.BELIEF_CROP_RES_M)
        m = int(round(math.sqrt(prob.shape[1])))
        cell = 2.0 * bc.half_extent_m / m
        amap = OB.MAP_CROPS[self.cfg.actor_map_crop](self.lmap, cls, p_est, yaw)
        abel = OB.belief_crop(prob, m, cell, bc.half_extent_m, p_est, yaw)
        vec = OB.actor_vector(t=t, p_est=p_est, q_est=frame.q_est, v_est=frame.v_est, yaw_rate_est=frame.yaw_rate_est,
                              yaw=yaw, track_x=self.track.x, track_P=self.track.P, track_active=self.track.active,
                              track_confirmed=self.modes.confirmed, r_hat=self.r_hat, t_last_det=self.modes.t_last_det,
                              clipped=self.clipped, prev_cmd_H=self.prev_cmd_H, mode=self.modes.mode,
                              subgoal_xy=sg.xy, subgoal_heading=sg.heading, latched=self.modes.latched,
                              num_modes=PA.NUM_MODES, t_lat_s=self.cfg.planner_cfg.latency_s)
        return {"actor_map": amap, "actor_belief": abel, "actor_vec": vec}

    # ------------------------------------------------------------------------------------------------------------------
    def motion_a(self, out: PipelineStep, search_yaw_hold: bool = False):
        """E_A (scripted local motion) for this step: O-frame velocity request [N, 3] and yaw rate [N]."""
        return self.motion.act(self.modes.mode, out.p_est, out.yaw, self.track.x[:, :3], self.track.x[:, 3:],
                               out.subgoal, search_yaw_hold=search_yaw_hold, clearance=out.extras.get("clear_occ_m"),
                               v=out.v_est,track_acc=self.track_acc)

    def command(self, out: PipelineStep, v_des: torch.Tensor, yaw_rate_des: torch.Tensor, allow_latch: bool | torch.Tensor = True,
                filter_level: str | None = None, oracle: dict | None = None):
        """Non-learned D/F layer on a motion command (v_des O-frame [N, 3], yaw rate [N]): STOP-HOLD latch (when
        allow_latch), D's SCAN (every requester), velocity / yaw-rate caps, safety filter F at filter_level, ALT_HOLD.
        Returns (v_cmd [N, 3] O-frame at the estimated yaw, yaw rate [N], filter info; info['v_cmd_H'] is the same
        command in the heading frame, C-H). oracle: {'scene', 'latency_s', 'p_true'} for ORACLE / R6_ORACLE,
        {'latency_s'} for R6_ORACLE_L (bench). Imitation teacher_mask selects a private latch/confirmed
        target in the measured-map R6 filter; these values never update the student's actor/latch state."""
        with tf32_disabled():
            return self._command(out, v_des, yaw_rate_des, allow_latch, filter_level, oracle)

    def _command(self, out, v_des, yaw_rate_des, allow_latch, filter_level, oracle):
        cfg, N = self.cfg, self.N
        pc = cfg.planner_cfg
        fcfg = cfg.filter_cfg if filter_level is None else replace(cfg.filter_cfg, level=filter_level)
        latch_enabled = torch.as_tensor(allow_latch, dtype=torch.bool, device=out.p_est.device).expand(N)
        if (allow_latch if isinstance(allow_latch, bool) else bool(latch_enabled.any())):
            # Only measured detections may engage the student's latch. Expert latches are private.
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
        v_des[:, :2] += torch.where(self.modes.latched[:, None], self.track_acc[:, :2]*pc.follow_acc_ff_s,
                                    torch.zeros_like(v_des[:, :2]))
        latch = self.modes.latched.clone()
        teacher_mask = None if oracle is None else oracle.get("teacher_mask")
        if teacher_mask is not None:
            teacher_mask = teacher_mask.to(device=out.p_est.device, dtype=torch.bool)
            if teacher_mask.shape != (N,):
                raise ValueError("teacher_mask must have shape [N]")
            latch = torch.where(teacher_mask, oracle["teacher_latched"], latch)
            # Oracle configurations are never inherited by an imitation student execution.
            if fcfg.level in SF.GT_LEVELS or fcfg.level == "R6_ORACLE_L":
                fcfg = replace(fcfg, level="R6")
        d_rh = PA.mode_in(self.modes.mode, (PA.RECOVER, PA.HOLD))
        if cfg.enforce_recover_hold:        # D's RECOVER retrace / HOLD replaces any requester's command
            v_rh, yr_rh = self.motion.recover_hold_command(self.modes.mode, out.p_est, out.yaw, out.subgoal)
            v_des = v_des.clone()
            v_des[:, :2] = torch.where(d_rh[:, None], v_rh[:, :2], v_des[:, :2])
            yaw_rate_des = torch.where(d_rh, yr_rh, yaw_rate_des)
        scan = self.modes.mode == PA.SCAN
        if pc.scan_enable:                  # D's scan overrides every requester (D-2026-12-01-2)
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
            gt=oracle["teacher_target"]
            known=PA.mode_in(mode,(PA.OBSERVE,PA.FINAL))&self.modes.confirmed
            fx.target_p=torch.where(known[:,None],gt["p"],fx.target_p)
            fx.target_v=torch.where(known[:,None],gt["v"],fx.target_v)
            fx.target_sigma=torch.where(known,torch.zeros_like(fx.target_sigma),fx.target_sigma)
            fx.target_active=known
            fx.final_approach=(mode==PA.FINAL)&known
        if lvl in SF.GT_LEVELS:
            fx.p = oracle["p_true"]
            fx.oracle_scene = oracle["scene"]
            fx.oracle_latency_s = oracle["latency_s"]
        elif lvl in ("R6", "R6_ORACLE_L"):
            fx.grid_map = self.lmap
            fx.map_classes = out.extras.get("cls_filter", out.cls)
            if lvl == "R6_ORACLE_L":                    # latency oracle: the true delay only, no scene, no true pose
                fx.oracle_latency_s = oracle["latency_s"]
        elif lvl in ("S0", "S0b"):
            pts_O = out.origin_est[:, None, :] + out.dirs * out.rng[..., None]
            vd = v_des[:, :2]
            dn = vd / vd.norm(dim=-1, keepdim=True).clamp(min=1e-6)
            rel_pts = pts_O[..., :2] - out.p_est[:, None, :2]
            fwd = (rel_pts * dn[:, None, :]).sum(-1)
            lat = (rel_pts[..., 0] * dn[:, None, 1] - rel_pts[..., 1] * dn[:, None, 0]).abs()
            dz = (pts_O[..., 2] - out.p_est[:, None, 2]).abs()
            inpath = out.valid & ~out.dyn & (fwd > 0) & (lat <= fcfg.path_half_width_m) & (dz <= 0.6) \
                & (pts_O[..., 2] > 0.15)               # FLOOR class by estimated height (spec 21.2 A1)
            fx.corridor_clearance = torch.where(inpath, fwd, torch.full_like(fwd, 20.0)).amin(-1)
        elif lvl in ("R1", "R2", "R3"):
            if self.fmap is None:
                self.fmap = LM.LocalMap(N, cfg.map_cfg, device=self.device)
            self.fmap.reset(torch.arange(N, device=self.device), out.p_est)
            if lvl == "R3":
                dz_c = self.dirs_C[None, :, 2]
                inval = ~out.valid & (dz_c > 0)
                rng3 = torch.where(out.valid, out.rng, self.cam.min_range_m / dz_c)
                self.fmap.integrate(out.t, out.origin_est, out.dirs, rng3, out.valid | inval, dynamic=out.dyn)
                fx.frame_blocked_invalid = self.fmap.blocked_window(out.t, fcfg.vehicle_r_m + fcfg.margin_m, False,
                                                                    inflate_z_m=fcfg.inflate_z_m)
            else:
                self.fmap.integrate(out.t, out.origin_est, out.dirs, out.rng, out.valid, dynamic=out.dyn)
                fx.frame_blocked = self.fmap.blocked_window(out.t, fcfg.vehicle_r_m + fcfg.margin_m, False,
                                                            inflate_z_m=fcfg.inflate_z_m)
            fx.grid_map = self.fmap
        elif lvl in ("R4", "R5"):
            fx.memory_blocked = out.blocked
            fx.grid_map = self.lmap
        if teacher_mask is None or not bool(teacher_mask.all()):
            v_cmd, finfo = SF.apply(fcfg, fx)
            if self.filter_hook is not None:
                self.filter_hook(fx, fcfg, v_cmd.clone(), finfo)
        if teacher_mask is not None and bool(teacher_mask.any()):
            # Independent per-env expert F; combine results before changing pipeline history once.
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
            if bool(teacher_mask.all()):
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
                            mask = teacher_mask.reshape((N,) + (1,)*(a.dim()-1))
                            merged[key] = torch.where(mask, b, a)
                        else:
                            merged[key] = a if a is not None else b
                    return merged
                finfo = mixed_info(finfo, tinfo)
        v_cmd[:, 2] = cfg.alt_gain * (cfg.alt_ref_m - out.p_est[:, 2])
        self.no_feasible = finfo["reason"] == SF.REASON_NO_FEASIBLE
        self.filter_clear = finfo["nonbrake_feasible"]
        # D override of the requester (RECOVER / HOLD): recorded as reason RECOVER unless F itself changed the command
        d_override = PA.mode_in(mode, (PA.RECOVER, PA.HOLD))
        finfo["d_override"] = d_override
        finfo["reason_with_d"] = torch.where(d_override & (finfo["reason"] == SF.REASON_NONE),
                                             torch.full_like(finfo["reason"], SF.REASON_RECOVER), finfo["reason"])
        vx, vy = OB._rot_O_to_H(v_cmd[:, 0], v_cmd[:, 1], out.yaw)
        self.prev_cmd_H = torch.stack([vx, vy, v_cmd[:, 2], yaw_rate_des], -1)
        self.sent_H = torch.cat([torch.stack([vx, vy, yaw_rate_des], -1)[:, None], self.sent_H[:, :-1]], 1)
        finfo["v_cmd_H"] = torch.stack([vx, vy, v_cmd[:, 2]], -1)      # C-H: re-rotated with the latest yaw at send
        finfo["scan"] = scan & torch.full_like(scan, bool(pc.scan_enable))
        finfo["v_des_filtered_in"] = v_des
        # which part changed the requester's command: F (penalise this part only) versus D
        finfo["f_intervened"] = finfo["reason"] != SF.REASON_NONE
        finfo["u_f_in"] = torch.cat([v_des[:, :2], v_cmd[:, 2:3], yaw_rate_des[:, None]], -1)   # F's input (O, ALT vz)
        finfo["u_f_out"] = torch.cat([v_cmd, yaw_rate_des[:, None]], -1)                       # F's output
        finfo["d_scan"] = finfo["scan"]
        finfo["d_latch"] = latch
        finfo["d_recover_hold"] = d_rh
        finfo["d_enforced"] = d_rh & torch.full_like(d_rh, bool(cfg.enforce_recover_hold))
        return v_cmd, yaw_rate_des, finfo

    # ------------------------------------------------------------------------------------------------------------------
    def critic_state(self, out: PipelineStep, *, target_p, target_v, p_true, yaw_true, min_clear_m, occ_inside_fn):
        """Asymmetric critic state (ground truth passed explicitly; never read by step())."""
        gt_occ = OB.gt_occupancy_crop(occ_inside_fn, p_true, yaw_true)
        return OB.critic_state(out.actor["actor_vec"], gt_target_rel_O=target_p - p_true, gt_target_vel_O=target_v,
                               yaw_true=yaw_true, gt_min_clear_m=min_clear_m, gt_occ=gt_occ)
