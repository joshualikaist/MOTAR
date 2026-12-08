"""Batched module bench for MOTAR vNext: analytic scene + simple vehicle dynamics + sensor model + modules + metrics.

Purpose (spec 15, module and early system evaluations; X1 memory, X2 / X2-F filter ladder): exact ground truth, many
parallel episodes, CPU or CUDA. It is NOT the training simulator (Isaac Gym) and NOT the validation reference
(Gazebo + PX4 SITL v1.17.0, D-2026-11-30-1). Every dynamics and sensor value that the vehicle team has not measured is
a randomised prior and is labelled so.

One call of run_batch() plays N independent episodes (one per environment) to completion or timeout.

Isaac port stage 1 (2026-11-30): the bench is split into the simulation side (scene, renderer, detector emulator,
dynamics, delay, outcome and reward; ground truth allowed) and `pipeline.VNextPipeline` (everything deployable, shared
with the Isaac wrapper). GT reaches the pipeline only through detector_emulator.emulate()'s DetectorOutput and the
rendered depth image. Noise streams have separate generators (layout and episode parameters: seed, unchanged order;
depth invalid blobs: seed + 1,000,003; detector: seed + 2,000,003; ego drift / jumps: seed + 3,000,003).
The outcome judgement also receives the GT target visibility (centre in the image and line of sight clear,
gt_target_visible; user decision 2026-11-30): the stop-and-hold only counts while the target is really in view. It is a
judgement input only, never an actor or latch input.

X2-F prerequisites (2026-12-01):
- Command frame (`command_frame`, default "H" = convention C-H, review r2 N-P2-6; spec 5.2 / 21.8): the delay buffer
  stores the heading-frame command decided with the estimated yaw, and every dynamics substep re-rotates it with the
  true yaw (dynamics_step), as the ROS1 gateway does at every send. With a yaw rate the executed path is an arc. "O" is
  the pre-2026-12-01 convention (O-frame command applied unchanged), kept to reproduce the development records.
- `end_at_final`: the episode ends on FINAL_APPROACH entry with outcome FINAL_REACHED (planner-like requesters);
  priority CRASH > CONTACT > OUT_OF_BOUNDS > FINAL_REACHED > TIMEOUT on the same step (CONTACT: pre-D-2026-12-04-2
  replays with outcome_cfg.contact_terminal only).
- Deadlock record: a deadlock step is an alive, non-SCAN step whose executed horizontal command is zero because of the
  non-learned layer: F's NO_FEASIBLE, D's HOLD, or any other F intervention (in practice BRAKE) while the requester
  asked to move. The longest such run, the number of runs >= deadlock_run_s (5 s) and the mode at the episode end are
  recorded. The narrower record of the 2026-11-30 draft (NO_FEASIBLE or HOLD only) is kept as nfhold_*: with R6 and the
  0.20 m free sphere a vehicle facing unknown space stops by BRAKE (the zero command itself is safe), not NO_FEASIBLE.
- D's start-up scan (planner_cfg.scan_enable) applies to every requester (pipeline.command); scan steps are recorded
  and excluded from the intervention share. For scripted requesters D's RECOVER / HOLD is not in control (as before), so
  recover_enable is switched off for them (no RECOVER-timeout scans either).
- ORACLE-L (level R6_ORACLE_L) receives only the true per-env delay.

Moving target (2026-12-02, D-2026-12-01-5): `target_motion` 'route' (default) moves the target with
moving_target.GTRouteTarget: speed U[1.0, 1.5] m/s per episode (own generator stream, seed + 9,000,003), collision-free
routes of the NavRL GT route planner on the bars' AABBs (simulation side; GT allowed). The hidden placement then also
requires a route-safe start. The outcome's stop test uses the RELATIVE speed |v - v_target|; CONTACT is a swept test
in the target's frame (relative segment over the step against 0.40 m, as the Isaac task's capture test); the critic
gets the true target velocity.
D-2026-12-04-2 (2026-12-04): contact is reported, not an outcome (outcome_cfg.contact_terminal False by default): the
episode continues, and the result carries outcome_reward.ContactRecorder's per-episode record (contact, contact_steps,
contact_onsets, contact_own_onsets / contact_target_onsets, contact_first_by and the first onset's closing speeds; the
attribution uses the line of sight at the start of the onset step and the true velocities of both vehicles). The hold
relative-speed limit is 0.30 m/s (OutcomeConfig.stop_speed_mps). D-2026-12-04-3: centre distance <= 0.30 m (point or
swept test, OutcomeConfig.target_collision_r_m, provisional) is the TARGET_COLLISION failure, right after CRASH; the
result also carries its attribution (target_collision_by and closing speeds).
Records: target_min_clear (GT clearance of the target centre to the nearest bar surface minus its xy support; < 0 = a
target-bar collision), target_bar_collision_steps, target route records, and
final_rel_dist (true centre distance when an episode ends in FINAL). 'static' reproduces the pre-2026-12-02 bench
(hovering target; replays only).
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
import math
import time

import torch

from motar_vnext import geometry as G
from motar_vnext import scene as S
from motar_vnext import local_map as LM
from motar_vnext import belief as B
from motar_vnext import planner_a as PA
from motar_vnext import safety_filter as SF
from motar_vnext import outcome_reward as OR
from motar_vnext import detector_emulator as DE
from motar_vnext import obs_builder as OB
from motar_vnext import pipeline as PL
from motar_vnext import moving_target as MT
from motar_vnext import realism as REAL

# outcome codes and priority: spec 21.1 (outcome_reward.py); NONE while an episode is still running
OUTCOME_NAMES = OR.OUTCOME_NAMES
BEHAVIOURS = ("teacher", "planner", "hover", "reckless", "blind_search", "strafe_blind", "strafe_aligned")
PLANNER_BEHAVIOURS = ("teacher", "planner", "blind_search")
# all but "planner" are scripted controls for the reward ordering check (spec 21.9). strafe_*: the same open-loop path
# (sideways to the start heading at search speed); _blind keeps the camera on the start heading, _aligned turns it to
# the motion direction. Run them with the filter OFF so the paths stay identical. For the scripted behaviours D still
# runs inside the pipeline (observation), but its mode never enters the reward, the filter or the STOP-HOLD latch, as
# before (the previous bench did not step the planner for them).

STREAM_DEPTH, STREAM_DET, STREAM_EGO, STREAM_TARGET = 1_000_003, 2_000_003, 3_000_003, 9_000_003
TARGET_MOTIONS = ("route", "static")
# crash_class codes; the arena has no wall surfaces (leaving it is OUT_OF_BOUNDS)
CRASH_CLASS_NAMES = ("pillar", "floor", "ceiling", "moving_obstacle")
CRASH_CLASS_NONE = -1
SPEED_FLOOR_ZERO_MPS = 1e-3


def surface_class(scene, p, n_moving: int, dyn_clear=None) -> torch.Tensor:
    """Index into CRASH_CLASS_NAMES of the surface class nearest to p [N, 3] (the last n_moving bars and dyn_clear
    are moving obstacles), with nearest_surface_distance's per-bar arithmetic over every bar."""
    dxy = (p[:, None, :2] - scene.bar_xy).norm(dim=-1) - scene.bar_r
    above = (p[:, 2:3] - scene.bar_h).clamp(min=0)
    d = torch.sqrt(dxy.clamp(min=0) ** 2 + above ** 2)
    d = torch.where((dxy < 0) & (above == 0), dxy, d)
    d = torch.where(scene.bar_r > 0, d, torch.full_like(d, float("inf")))
    inf = torch.full_like(p[:, 0], float("inf"))
    k = d.shape[1] - int(n_moving)
    pillar = d[:, :k].amin(-1) if k > 0 else inf
    moving = d[:, k:].amin(-1) if n_moving else inf
    if dyn_clear is not None:
        moving = torch.minimum(moving, dyn_clear)
    floor = p[:, 2] if scene.floor else inf
    ceiling = scene.ceiling_z - p[:, 2] if scene.ceiling_z is not None else inf
    return torch.stack([pillar, floor, ceiling, moving], -1).argmin(-1)


def crash_class_counts(res: dict, valid=None) -> dict:
    cc = res["crash_class"] if valid is None else res["crash_class"][valid]
    return {name: int((cc == i).sum()) for i, name in enumerate(CRASH_CLASS_NAMES)}


def dynobs_count(cfg) -> int:
    """Moving obstacles placed at reset: the simulated ones, or moving_obstacle_draws draw-only ones."""
    if cfg.moving_obstacles < 0 or cfg.moving_obstacle_draws < 0:
        raise ValueError("moving obstacle counts must be nonnegative")
    if cfg.moving_obstacle_draws and cfg.moving_obstacles:
        raise ValueError("moving_obstacle_draws needs moving_obstacles == 0")
    return cfg.moving_obstacles or cfg.moving_obstacle_draws


def join_dynobs(cfg, scene, centre):
    """(bar xy, bar r) the target route avoids: the bars plus the moving obstacles' swept boxes. The obstacles join the
    scene only when simulated (cfg.moving_obstacles)."""
    xy = torch.cat([scene.bar_xy, centre], 1)
    r = torch.cat([scene.bar_r, torch.full(centre.shape[:2], .95, device=centre.device)], 1)
    if cfg.moving_obstacles:
        scene.bar_xy, scene.bar_r = xy, r
        scene.bar_h = torch.cat([scene.bar_h, torch.full(centre.shape[:2], 3., device=centre.device)], 1)
    return xy, r


def check_speed_floor(floor_mps):
    if floor_mps is not None and not (math.isfinite(float(floor_mps)) and float(floor_mps) > 0):
        raise ValueError("search_speed_floor_mps must be None or a positive finite speed")


def search_speed_floor(v_des: torch.Tensor, mode: torch.Tensor, yaw: torch.Tensor, floor_mps) -> torch.Tensor:
    """Evaluation-only: in SEARCH / RE_SEARCH a horizontal request [N, 3] (O-frame) slower than floor_mps is scaled up
    to it along its own direction (heading-forward if about zero). None returns v_des itself."""
    if floor_mps is None:
        return v_des
    floor = float(floor_mps)
    sp = v_des[:, :2].norm(dim=-1)
    fwd = torch.stack([torch.cos(yaw), torch.sin(yaw)], -1).to(v_des.dtype)
    direction = torch.where((sp > SPEED_FLOOR_ZERO_MPS)[:, None], v_des[:, :2] / sp.clamp(min=1e-12)[:, None], fwd)
    apply = PA.mode_in(mode, PA.SEARCHING_MODES) & (sp < floor)
    out = v_des.clone()
    out[:, :2] = torch.where(apply[:, None], direction * floor, v_des[:, :2])
    return out


@dataclass(frozen=True)
class BenchConfig:
    num_envs: int = 64
    num_bars: int = 205                       # S3-W evaluation density (P_S 205 bars, 40 x 40 m)
    arena_half_m: float = 20.0
    bar_r_range: tuple = (0.10, 0.15)         # bars_h3_thin 0.20-0.30 m footprints
    dt: float = 0.1                           # control period (10 Hz policy, as S3-W)
    substeps: int = 5
    episode_s: float = 60.0
    alt_m: float = 1.5
    # dynamics priors (vehicle response UNKNOWN -> randomised)
    tau_v_range: tuple = (0.15, 0.35)
    a_max_mps2: float = 6.0
    tau_yaw_s: float = 0.1
    delay_steps_range: tuple = (1, 2)         # S3-W training action delay (IMPLEMENTED navrl_cams2)
    vehicle_r_m: float = 0.18
    # sensor
    cam_downsample: int = 8                   # 78 x 58 from 624 x 468
    level_camera: bool = False                # True = S3-W-style yaw-only rendering (H3 arm)
    top_invalid_frac: float = 19.0 / 468.0    # rows 0-18 invalid in all 4,685 field frames (MEASURED)
    blob_invalid_p: float = 0.10              # extra random invalid blocks (field: median 6.2-36.9 % per scene)
    background_m: float = 30.0               # distant scenery for horizontal rays with no hit (FAR class)
    sky_elev_sin: float = 0.17                # rays steeper than ~10 deg up with no hit = sky (invalid)
    free_max_m: float = 5.0                   # VALID / FAR split: free space integrated up to 5 m (spec 21.2 A1)
    # detector emulator (spec 21.2 A2/A3; range from box size with the per-episode factor, 0.30 m clip width)
    detector_cfg: DE.DetectorConfig = DE.DetectorConfig()
    # ego estimate (VIO) error model
    drift_mps: float = 0.0                    # random-walk drift speed scale (hand-held 0.4-0.7 % of distance, DECLARED)
    jump_rate_hz: float = 0.0                 # VIO jumps (hand-held: two of 0.73 / 1.19 m, DECLARED)
    jump_m: float = 0.8
    # mission
    target_dist_range: tuple = (5.0, 15.0)
    hidden: str = "occluded"                  # "occluded" (LOS blocked by a bar at start) | "any"
    d_min_m: float = 2.0
    behaviour: str = "planner"
    outcome_cfg: OR.OutcomeConfig = OR.OutcomeConfig()
    reward_cfg: OR.RewardConfig = OR.RewardConfig()
    # modules
    map_cfg: LM.MapConfig = LM.MapConfig()
    filter_cfg: SF.FilterConfig = SF.FilterConfig()
    planner_cfg: PA.PlannerConfig = PA.PlannerConfig()
    belief_cfg: B.BeliefConfig = B.BeliefConfig()
    compute_critic: bool = False              # GT critic state each step (only needed for tests / training)
    reach_free_sphere_r_m: float | None = 0.60  # planner A reach grid and R4/R5 grid; None = filter_cfg.free_sphere_r_m
    command_frame: str = "H"                  # "H" = C-H (re-rotated with the true yaw per substep); "O" = legacy
    end_at_final: bool = False                # end the episode at FINAL_APPROACH entry (outcome FINAL_REACHED)
    deadlock_run_s: float = 5.0               # a run of zero command by F's NO_FEASIBLE or D's HOLD this long = deadlock
    reward_filter_f_only: bool = True         # reward filter term on F's own change (u_f_in -> u_f_out), not D's
    target_motion: str = "route"              # 'route' = moving GT-routed target (D-2026-12-01-5); 'static' = replays
    moving_target_cfg: MT.MovingTargetConfig = MT.MovingTargetConfig()
    depth_target_range: bool = True
    target_quad: bool = True
    target_wobble_deg: float = 5.0
    sky_false_p: float = .027
    moving_obstacles: int = 2
    # with moving_obstacles 0 only: place this many as if on (same draws), keep them out of the target route only
    moving_obstacle_draws: int = 0
    seed: int = 0


@dataclass
class BenchRequest:
    """Optional teacher execution context; student observations stay in the deployable pipeline."""
    v_des: torch.Tensor
    yaw_rate: torch.Tensor
    teacher_mask: torch.Tensor | None = None
    teacher_latched: torch.Tensor | None = None
    teacher_known: torch.Tensor | None = None


def true_camera(cam, p, acc, yaw, level_camera: bool = False):
    """True attitude from the first-order dynamics (tilt from the horizontal acceleration) and the true camera pose."""
    a_H = G.world_to_heading(acc, yaw)
    pitch = torch.atan2(a_H[:, 0], torch.full_like(a_H[:, 0], 9.81))
    roll = -torch.atan2(a_H[:, 1], torch.full_like(a_H[:, 1], 9.81))
    q_true = G.quat_from_euler(roll, pitch, yaw)
    origin, R = G.camera_pose_O(cam, p, q_true, level_camera=level_camera)
    return q_true, origin, R


def gt_target_visible(cam_full, cam_origin, R_O_C, target_p, los_fn):
    """GT, judgement only (user decision 2026-11-30; OutcomeTracker target_visible): the target centre projects inside the
    camera image and the line of sight camera -> target centre is not blocked by any obstacle. Never an actor input and
    never an input of the STOP-HOLD latch."""
    pc = DE.cam_coords(R_O_C, target_p - cam_origin)
    z = pc[:, 2]
    u = cam_full.fx * pc[:, 0] / z.clamp(min=1e-6) + cam_full.cx
    v = cam_full.fy * pc[:, 1] / z.clamp(min=1e-6) + cam_full.cy
    infov = (z > 0.05) & (u >= 0) & (u < cam_full.width) & (v >= 0) & (v < cam_full.height)
    return infov & ~los_fn(cam_origin, target_p[:, None, :])[:, 0]


def gt_target_watch_geometry(cam_full, cam_origin, R_O_C, target_p, target_half, target_q, los_fn,
                             margin_px: float = 8.0, min_depth_m: float = 0.05) -> dict:
    """GT, judgement and reward only (watch_v1, user decision 2026-12-07): never an actor input and never an input of
    the STOP-HOLD latch. The target body box is target_half [N, 3] about target_p [N, 3], rotated by target_q [N, 4]
    (xyzw, realism.rotate; None = axis-aligned), the same box as the detector emulator's corners. Pixels follow
    gt_target_visible and the emulator: u = fx x / z + cx on the full-resolution image, which spans u in [0, W),
    v in [0, H). A point is IN FRAME when z > min_depth_m and margin <= u <= W - margin, margin <= v <= H - margin.
    Returns [N] bool tensors:
      centre_in_frame  the centre is in frame
      box_in_frame     all 8 box corners are in frame (the 'fully in frame' test; a box in frame contains its centre)
      centre_los       the segment camera -> centre is not blocked (los_fn: bars, moving obstacles, floor, ceiling;
                       the target removed)
      corners_los      none of the 8 segments camera -> box corner is blocked"""
    corners = DE._CORNERS.to(target_p.device, target_p.dtype)[None] * target_half[:, None, :]        # [N, 8, 3]
    if target_q is not None:
        corners = REAL.rotate(target_q[:, None], corners)
    pts = torch.cat([target_p[:, None, :], target_p[:, None, :] + corners], 1)                       # [N, 9, 3]
    pc = DE.cam_coords(R_O_C, pts - cam_origin[:, None, :])
    z = pc[..., 2]
    zc = z.clamp(min=1e-6)
    u = cam_full.fx * pc[..., 0] / zc + cam_full.cx
    v = cam_full.fy * pc[..., 1] / zc + cam_full.cy
    m = float(margin_px)
    inside = (z > min_depth_m) & (u >= m) & (u <= cam_full.width - m) & (v >= m) & (v <= cam_full.height - m)
    blocked = los_fn(cam_origin, pts)                                                                 # [N, 9]
    return {"centre_in_frame": inside[:, 0], "box_in_frame": inside[:, 1:].all(-1),
            "centre_los": ~blocked[:, 0], "corners_los": ~blocked[:, 1:].any(-1)}


def watch_geometry_cfg(cfg: "BenchConfig", cam_full, cam_origin, R_O_C, scene, target_q, los_fn) -> dict:
    """gt_target_watch_geometry with the margin / depth of cfg.outcome_cfg (watch_v1)."""
    oc = cfg.outcome_cfg
    return gt_target_watch_geometry(cam_full, cam_origin, R_O_C, scene.target_p, scene.target_half, target_q, los_fn,
                                    margin_px=oc.watch_margin_px, min_depth_m=oc.watch_min_depth_m)


def check_watch_config(cfg: "BenchConfig") -> bool:
    """Returns True for the watch_v1 rule. simple_v1 needs watch_v1 (its watch / first-sight terms are the outcome's
    own predicate) and cannot be combined with end_at_final (FINAL_REACHED has no simple_v1 terminal value).
    simple_search_v1 (simple_v1 plus a search term, D-2026-12-08-2) has the same two requirements."""
    watch = cfg.outcome_cfg.success_rule == "watch_v1"
    version = cfg.reward_cfg.reward_version
    if version in ("simple_v1", "simple_search_v1") and not watch:
        raise ValueError("reward_version %s requires outcome_cfg.success_rule watch_v1" % version)
    if version in ("simple_v1", "simple_search_v1") and cfg.end_at_final:
        raise ValueError("reward_version %s cannot be combined with end_at_final" % version)
    return watch


def dynamics_step(p, v, yaw, yaw_rate, applied, tau_v, alive, cfg: BenchConfig):
    """One control period of the simulated vehicle (cfg.substeps explicit-Euler substeps): first-order velocity
    response (tau_v [N], acceleration limit a_max), first-order yaw rate (tau_yaw). applied [N, 4] = (vx, vy, vz, yaw
    rate): with command_frame 'H' (vx, vy) are heading-frame components re-rotated with the true yaw at the start of
    every substep (C-H); with 'O' they are O-frame and applied unchanged (legacy arithmetic). Returns (p, v, yaw,
    yaw_rate, acc) after the period; yaw is wrapped."""
    if cfg.command_frame not in ("H", "O"):
        raise ValueError("unknown command_frame %r" % cfg.command_frame)
    h = cfg.dt / cfg.substeps
    acc = torch.zeros_like(v)
    for _ in range(cfg.substeps):
        if cfg.command_frame == "H":
            c, s_ = torch.cos(yaw), torch.sin(yaw)
            tgt = torch.stack([c * applied[:, 0] - s_ * applied[:, 1], s_ * applied[:, 0] + c * applied[:, 1],
                               applied[:, 2]], -1)
        else:
            tgt = applied[:, :3]
        a = (tgt - v) / tau_v[:, None]
        an = a.norm(dim=-1, keepdim=True)
        a = a * torch.clamp(cfg.a_max_mps2 / an.clamp(min=1e-9), max=1.0)
        v = v + a * h
        p = p + v * h * alive[:, None]
        yaw_rate = yaw_rate + (applied[:, 3] - yaw_rate) * (h / cfg.tau_yaw_s)
        yaw = yaw + yaw_rate * h * alive
        acc = a
    yaw = torch.atan2(torch.sin(yaw), torch.cos(yaw))
    return p, v, yaw, yaw_rate, acc


def final_reached_outcome(oc: torch.Tensor, fin_now: torch.Tensor, alive: torch.Tensor) -> torch.Tensor:
    """end_at_final: FINAL_REACHED on FINAL_APPROACH entry unless CRASH, CONTACT or OUT_OF_BOUNDS on the same step
    (priority CRASH > TARGET_COLLISION > CONTACT > OUT_OF_BOUNDS > FINAL_REACHED > TIMEOUT; the CONTACT outcome
    exists only with outcome_cfg.contact_terminal, i.e. replays from before D-2026-12-04-2; TARGET_COLLISION is
    D-2026-12-04-3)."""
    worse = (oc == OR.CRASH) | (oc == OR.CONTACT) | (oc == OR.OUT_OF_BOUNDS) | (oc == OR.TARGET_COLLISION)
    return torch.where(fin_now & alive & ~worse, torch.full_like(oc, OR.FINAL_REACHED), oc)


def deadlock_step(alive, zero_xy, scan, reason, hold, req_move) -> tuple:
    """Per-step deadlock classification [N] (module docstring): (broad, nfhold). broad = executed zero horizontal
    command because of F's NO_FEASIBLE, D's HOLD, or any other F intervention while the requester asked to move;
    nfhold = NO_FEASIBLE or HOLD only. SCAN steps are never deadlock steps."""
    nf = reason == SF.REASON_NO_FEASIBLE
    base = alive & zero_xy & ~scan
    broad = base & (nf | hold | (req_move & (reason != SF.REASON_NONE)))
    return broad, base & (nf | hold)


def f_io_digest(fx: SF.FilterInputs, v_out: torch.Tensor, info: dict) -> list:
    """Per-env SHA-256 of F's inputs (every tensor field of FilterInputs except the oracle scene, plus the map window
    origin) and outputs (v_out, reason, intervention, non-brake feasibility). T-GT2 compares these between runs."""
    import hashlib
    N = fx.p.shape[0]
    parts = []
    for name in ("p", "v", "yaw", "v_des", "yaw_rate_cmd", "corridor_clearance", "frame_blocked",
                 "frame_blocked_invalid", "memory_blocked", "target_p", "target_v", "target_sigma", "target_active",
                 "final_approach", "oracle_latency_s", "map_classes", "target_keepout_frac"):   # last: None = skipped
        val = getattr(fx, name)
        if isinstance(val, torch.Tensor) and val.dim() >= 1 and val.shape[0] == N:
            parts.append(val.detach().cpu().contiguous())
    if fx.grid_map is not None:
        parts.append(fx.grid_map.origin.detach().cpu().contiguous())
    parts += [v_out.detach().cpu().contiguous(), info["reason"].detach().cpu().contiguous(),
              info["intervention_mps"].detach().cpu().contiguous(),
              info["nonbrake_feasible"].detach().cpu().contiguous()]
    out = []
    for e in range(N):
        h = hashlib.sha256()
        h.update(repr((float(fx.t), float(fx.half_fov))).encode())
        for t_ in parts:
            h.update(t_[e].numpy().tobytes())
        out.append(h.hexdigest())
    return out


def pipeline_config(cfg: BenchConfig, fcfg: SF.FilterConfig) -> PL.PipelineConfig:
    return PL.PipelineConfig(depth_target_range=cfg.depth_target_range,map_cfg=cfg.map_cfg, belief_cfg=cfg.belief_cfg, planner_cfg=cfg.planner_cfg,
                             filter_cfg=fcfg, w_ref_m=cfg.detector_cfg.w_ref_m, dt=cfg.dt, free_max_m=cfg.free_max_m,
                             self_free_r_m=cfg.vehicle_r_m, arena_half_m=cfg.arena_half_m, alt_ref_m=cfg.alt_m,
                             reach_free_sphere_r_m=cfg.reach_free_sphere_r_m)



def _place_target(cfg, scene, start_p, yaw0, cam, g, dev):
    """Hidden placement among32 candidates: occluded, then out of FOV, then any.

    Moving starts also require room for a minimum-length route in their reachable
    component. Candidate distances, draw stream and visibility preference stay the same.
    This necessary topology check does not guarantee all future continuations.
    """
    N = start_p.shape[0]
    K = 32
    ang = torch.rand(N, K, generator=g, device=dev) * 2 * math.pi
    dist = cfg.target_dist_range[0] + torch.rand(N, K, generator=g, device=dev) * (
        cfg.target_dist_range[1] - cfg.target_dist_range[0])
    cand = torch.stack([start_p[:, None, 0] + dist * torch.cos(ang), start_p[:, None, 1] + dist * torch.sin(ang),
                        torch.full_like(dist, cfg.alt_m)], -1)
    q0 = G.quat_from_euler(torch.zeros(N, device=dev), torch.zeros(N, device=dev), yaw0)
    origin, _ = G.camera_pose_O(cam, start_p, q0)
    rel = cand - origin[:, None, :]
    rng_true = rel.norm(dim=-1)
    dirs = rel / rng_true[..., None]
    sc_nt = replace(scene, target_p=torch.full_like(scene.target_p, 1e4))          # bars only
    rng, kind, _ = S.raycast(sc_nt, origin, dirs, max_range=30.0)
    occl = (kind == S.HIT_BAR) & (rng < rng_true - 0.2)
    brg = torch.atan2(rel[..., 1], rel[..., 0]) - yaw0[:, None]
    brg = torch.atan2(torch.sin(brg), torch.cos(brg)).abs()
    outfov = brg > cam.hfov_rad * 0.5
    inside = (cand[..., :2].abs() > cfg.arena_half_m - 1.0).any(-1)
    clear_d = (cand[:, :, None, :2] - scene.bar_xy[:, None, :, :]).norm(dim=-1) - scene.bar_r[:, None, :]
    clear = ((clear_d > 0.6) | (scene.bar_r[:, None, :] == 0)).all(-1) & ~inside
    if cfg.target_motion == "route":          # moving target: the start must be safe for the route planner (AABB rule)
        mc = cfg.moving_target_cfg
        sup = MT.xy_support_from_half(scene.target_half.amax(0).tolist())
        ext = scene.bar_r[:, None, :] + sup + mc.tracking_margin_m
        dxy = (cand[:, :, None, :2] - scene.bar_xy[:, None, :, :]).abs()
        in_box = (dxy <= ext[..., None]).all(-1) & (scene.bar_r[:, None, :] > 0)
        lim = cfg.arena_half_m - mc.boundary_margin_m - sup
        clear = clear & ~in_box.any(-1) & (cand[..., :2].abs() < lim).all(-1)
        arena_hi = torch.full((N, 2), cfg.arena_half_m, device=dev)
        clear &= MT.route_start_room_mask(cand[..., :2], scene.bar_xy,
                                          scene.bar_r[..., None].expand(-1, -1, 2),
                                          -arena_hi, arena_hi, sup, cfg=mc)
    pref = occl & clear if cfg.hidden == "occluded" else (occl | outfov) & clear
    score = pref.float() * 2 + ((occl | outfov) & clear).float() + clear.float() * 0.5
    if not bool(clear.any(-1).all()):
        raise RuntimeError("target placement exhausted candidates; obstacle deletion forbidden")
    idx = score.argmax(-1)
    ar = torch.arange(N, device=dev)
    return cand[ar, idx], occl[ar, idx], outfov[ar, idx]



def run_batch(cfg: BenchConfig, device="cpu", filter_level: str | None = None, max_steps: int | None = None,
              log_every: int = 0, scene_hook=None, det_hook=None, trace: dict | None = None, requester_hook=None,
              simulation_hook=None, teacher_belief=None, teacher_cfg=None, search_speed_floor_mps=None):
    """Play cfg.num_envs episodes. requester_hook(step, out, pipe, sim) may return a
    (velocity, yaw-rate) tuple or BenchRequest before the D/F layer. Simulation-side sim is private
    teacher context; students receive only out.actor. Optional
    after_command(step, out, pipe, sim, finfo, request) records actual D overrides.
    Test hooks (default off): scene_hook(scene) may change the scene after the hidden
    placement (e.g. move the target or far bars); det_hook(step, DetectorOutput) -> DetectorOutput may perturb the
    emulator output; simulation_hook(scene, target, moving_obstacles) runs after route initialization with the
    complete obstacle geometry (simulation-only CPU validation); trace (a dict) receives per-step lists 'actor' (packed actor observation, CPU), 'det' (emulator
    detected), 'target_in_depth' (a valid depth pixel's first hit is the target), 'p' (true position).
    teacher_belief (default None = unchanged teacher): factory (N, pipe) -> SEARCH belief provider for behaviour
    'teacher' (imitation/nmf_belief.NMFSearchBelief; deployable inputs only). teacher_cfg (default None = TeacherConfig())
    configures behaviour 'teacher' (e.g. the opt-in search_yaw_scan, DEV 2026-12-04). search_speed_floor_mps
    (evaluation only, default None = off): search_speed_floor on every request before the D/F layer."""
    check_speed_floor(search_speed_floor_mps)
    dev = torch.device(device)
    g = torch.Generator(device=dev)
    g.manual_seed(int(cfg.seed))
    g_depth = torch.Generator(device=dev)
    g_depth.manual_seed(int(cfg.seed) + STREAM_DEPTH)
    g_det = torch.Generator(device=dev)
    g_det.manual_seed(int(cfg.seed) + STREAM_DET)
    g_ego = torch.Generator(device=dev)
    g_ego.manual_seed(int(cfg.seed) + STREAM_EGO)
    N = cfg.num_envs
    fcfg = replace(cfg.filter_cfg, level=filter_level or cfg.filter_cfg.level)
    cam = G.PinholeCamera().scaled(cfg.cam_downsample)
    cam_full = G.PinholeCamera()
    start = torch.zeros(N, 3, device=dev)
    start[:, 2] = cfg.alt_m
    scene = S.random_bar_scene(N, cfg.num_bars, cfg.arena_half_m, cfg.bar_r_range, clear_xy=start[:, None, :2],
                               clear_radius=1.2, generator=g, device=dev)
    g_real = torch.Generator(device=dev).manual_seed(int(cfg.seed)+10_000_003)
    phase = torch.rand(N,2,generator=g_real,device=dev)*2*math.pi
    scene.target_quad = cfg.target_quad
    if cfg.target_quad:
        width = .165 + torch.rand(N,generator=g_real,device=dev)*(.222-.165)
        scene.target_half = torch.stack([width/2,width/2,width*.08],-1)
    yaw0 = (torch.rand(N, generator=g, device=dev) * 2 - 1) * math.pi
    tgt, start_occluded, start_outfov = _place_target(cfg, scene, start, yaw0, cam, g, dev)
    scene.target_p = tgt
    if scene_hook is not None:
        scene_hook(scene)
    if cfg.target_motion not in TARGET_MOTIONS:
        raise ValueError("unknown target_motion %r" % cfg.target_motion)
    moving = cfg.target_motion == "route"
    dynobs = None
    t_sup = MT.xy_support_from_half(scene.target_half.amax(0).tolist())
    n_dyn = dynobs_count(cfg)
    route_xy, route_r = scene.bar_xy, scene.bar_r
    if n_dyn:
        ah = torch.full((N,2),cfg.arena_half_m,device=dev)
        dynobs = REAL.MovingObstacles(N,n_dyn,-ah,ah,g_real,dev)
        # Route initialization checks inflated AABBs, including their corners. A radial
        # 2m rejection alone admits centres at (1.5,1.5) that violate that certificate.
        target_extent = .95 + t_sup + (cfg.moving_target_cfg.tracking_margin_m if moving else 0.)
        for attempt in range(129):
            bad = (dynobs.centre-start[:,None,:2]).norm(dim=-1)<2
            delta = (dynobs.centre-scene.target_p[:,None,:2]).abs()
            bad |= (delta <= target_extent).all(-1)
            if moving and not bool(bad.any()):
                # A point-clear moving obstacle can still seal the target's
                # connected component. Test the same full envelopes used by reset.
                xy = torch.cat([scene.bar_xy, dynobs.centre], 1)
                half = torch.cat([scene.bar_r[..., None].expand(-1, -1, 2),
                                  torch.full_like(dynobs.centre, .95)], 1)
                room = MT.route_start_room_mask(scene.target_p[:, None, :2], xy, half,
                                                -ah, ah, t_sup, cfg=cfg.moving_target_cfg)[:, 0]
                bad |= ~room[:, None]
            if not bool(bad.any()):
                break
            if attempt == 128:
                raise RuntimeError("moving obstacle placement exhausted candidates; deletion forbidden")
            proposal = -ah[:,None,:] + 2 + torch.rand(N,n_dyn,2,generator=g_real,device=dev)*(2*ah-4)[:,None,:]
            dynobs.centre = torch.where(bad[...,None],proposal,dynobs.centre)
        route_xy, route_r = join_dynobs(cfg, scene, dynobs.centre)
        if not cfg.moving_obstacles:
            dynobs = None
    t_vel = torch.zeros(N, 3, device=dev)
    mtgt = None
    if moving:                               # simulation side: GT bars drive only the target's own route
        g_tgt = torch.Generator(device=dev)
        g_tgt.manual_seed(int(cfg.seed) + STREAM_TARGET)
        mtgt = MT.GTRouteTarget(N, cfg.moving_target_cfg, device=dev, seed=int(cfg.seed) + STREAM_TARGET)
        cfg.moving_target_cfg.validate(cfg.dt)
        ah = torch.full((N, 2), cfg.arena_half_m, device=dev)
        mtgt.reset(torch.arange(N, device=dev), scene.target_p, route_xy, route_r[..., None].expand(-1, -1, 2),
                   -ah, ah, t_sup, generator=g_tgt)
    if simulation_hook is not None:
        simulation_hook(scene, mtgt, dynobs)
    t_min_clear = torch.full((N,), float("inf"), device=dev)
    t_coll_steps = torch.zeros(N, dtype=torch.long, device=dev)
    tdist_end = torch.full((N,), float("nan"), device=dev)
    rel_speed_end = torch.full((N,), float("nan"), device=dev)
    los_fn = DE.bar_scene_los(scene, max_range_m=cfg.detector_cfg.det_range_m + 2.0)
    los_gt = DE.bar_scene_los(scene, max_range_m=4.0 * cfg.arena_half_m)          # judgement only
    # state
    p = start.clone()
    v = torch.zeros(N, 3, device=dev)
    yaw = yaw0.clone()
    yaw_rate = torch.zeros(N, device=dev)
    acc = torch.zeros(N, 3, device=dev)
    tau_v = cfg.tau_v_range[0] + torch.rand(N, generator=g, device=dev) * (cfg.tau_v_range[1] - cfg.tau_v_range[0])
    k_delay = torch.randint(cfg.delay_steps_range[0], cfg.delay_steps_range[1] + 1, (N,), generator=g, device=dev)
    K = int(cfg.delay_steps_range[1]) + 1
    cmd_hist = torch.zeros(N, K, 4, device=dev)
    drift = torch.zeros(N, 3, device=dev)
    if cfg.behaviour not in BEHAVIOURS:
        raise ValueError("unknown behaviour %r" % cfg.behaviour)
    planner_like = cfg.behaviour in PLANNER_BEHAVIOURS
    teacher = None
    if requester_hook is not None and cfg.behaviour != "planner":
        raise ValueError("requester_hook needs behaviour planner")
    if cfg.behaviour == "teacher" and (fcfg.level in SF.GT_LEVELS or fcfg.level == "R6_ORACLE_L"):
        raise ValueError("canonical teacher qualification requires observed-map R6, not a hidden-geometry oracle")
    if not planner_like and cfg.planner_cfg.recover_enable:     # D's RECOVER / HOLD is not in control of a script
        cfg = replace(cfg, planner_cfg=replace(cfg.planner_cfg, recover_enable=False))
    rscale = DE.sample_range_scale(N, cfg.detector_cfg, generator=g, device=dev)
    watch_rule = check_watch_config(cfg)                             # watch_v1 / simple_v1 (2026-12-07, opt-in)
    outc = OR.OutcomeTracker(N, replace(cfg.outcome_cfg, dt=cfg.dt), device=dev)
    contact_rec = OR.ContactRecorder(N, device=dev)                  # D-2026-12-04-2: reported, not an outcome
    # D-2026-12-04-4 close-approach penalty is not part of the pre-decision rule (contact_terminal replays)
    rew = OR.RewardComputer(N, replace(cfg.reward_cfg, k_close=0.0) if cfg.outcome_cfg.contact_terminal
                            else cfg.reward_cfg, device=dev)
    ep_return = torch.zeros(N, device=dev)
    term_sums = {}
    tdist_prev = (start - scene.target_p).norm(dim=-1)
    cmd_prev = torch.zeros(N, 4, device=dev)
    pipe = PL.VNextPipeline(N, pipeline_config(cfg, fcfg), cam=cam, cam_full=cam_full, device=dev)
    pipe.reset(torch.arange(N, device=dev), start)
    if cfg.behaviour == "teacher":
        from motar_vnext.imitation.teacher import PrivilegedTeacher
        from motar_vnext.imitation.teacher import TeacherConfig
        teacher = PrivilegedTeacher(N, pipe, TeacherConfig() if teacher_cfg is None else teacher_cfg,
                                    belief_provider=None if teacher_belief is None
                                    else teacher_belief(N, pipe))
    if trace is not None and trace.get("f_io") is not None:      # T-GT2: per-step per-env digests of F's I/O
        pipe.filter_hook = lambda fx, fc, vo, fi: trace["f_io"].append(f_io_digest(fx, vo, fi))
    dirs_C = pipe.dirs_C                                                               # [P, 3] unit rays
    H, W = cam.height, cam.width
    top_rows = int(round(cfg.top_invalid_frac * H))
    # metrics
    alive = torch.ones(N, dtype=torch.bool, device=dev)
    outcome = torch.full((N,), OR.NONE, dtype=torch.long, device=dev)
    t_end = torch.full((N,), float(cfg.episode_s), dtype=p.dtype, device=dev)
    t_first_det = torch.full((N,), float("nan"), device=dev)
    min_clear = torch.full((N,), float("inf"), device=dev)
    min_tdist = torch.full((N,), float("inf"), device=dev)
    standoff_viol = torch.zeros(N, dtype=torch.long, device=dev)
    interv_sum = torch.zeros(N, device=dev)
    interv_n = torch.zeros(N, device=dev)
    no_feasible = torch.zeros(N, dtype=torch.long, device=dev)
    false_free = torch.zeros(N, dtype=torch.long, device=dev)
    latched_steps = torch.zeros(N, dtype=torch.long, device=dev)
    # filter v2 / RECOVER records (2026-11-30): F reason histogram, D override steps, intervention share (all steps and
    # before the first FINAL entry), alive steps
    n_reasons = len(SF.REASON_NAMES)
    reason_counts = torch.zeros(N, n_reasons, dtype=torch.long, device=dev)
    recover_steps = torch.zeros(N, dtype=torch.long, device=dev)
    hold_steps = torch.zeros(N, dtype=torch.long, device=dev)
    interv_steps = torch.zeros(N, dtype=torch.long, device=dev)
    alive_steps = torch.zeros(N, dtype=torch.long, device=dev)
    pre_final_steps = torch.zeros(N, dtype=torch.long, device=dev)
    pre_final_interv = torch.zeros(N, dtype=torch.long, device=dev)
    ever_final = torch.zeros(N, dtype=torch.bool, device=dev)
    t_first_final = torch.full((N,), float("nan"), device=dev)
    inside_hard_steps = torch.zeros(N, dtype=torch.long, device=dev)
    inside_soft_steps = torch.zeros(N, dtype=torch.long, device=dev)
    # X2-F records (2026-12-01): deadlock / stall runs, scan steps, mode at the end, per-phase pre-FINAL intervention
    dl_steps = max(1, int(round(cfg.deadlock_run_s / cfg.dt)))
    dl_run = torch.zeros(N, dtype=torch.long, device=dev)
    dl_run_max = torch.zeros(N, dtype=torch.long, device=dev)
    dl_runs_ge = torch.zeros(N, dtype=torch.long, device=dev)
    nh_run = torch.zeros(N, dtype=torch.long, device=dev)
    nh_run_max = torch.zeros(N, dtype=torch.long, device=dev)
    nh_runs_ge = torch.zeros(N, dtype=torch.long, device=dev)
    scan_steps = torch.zeros(N, dtype=torch.long, device=dev)
    share_steps = torch.zeros(N, dtype=torch.long, device=dev)
    end_mode = torch.full((N,), -1, dtype=torch.long, device=dev)
    pre_search_steps = torch.zeros(N, dtype=torch.long, device=dev)
    pre_search_interv = torch.zeros(N, dtype=torch.long, device=dev)
    pre_track_steps = torch.zeros(N, dtype=torch.long, device=dev)
    pre_track_interv = torch.zeros(N, dtype=torch.long, device=dev)
    t_first_move = torch.full((N,), float("nan"), device=dev)
    crash_class = torch.full((N,), CRASH_CLASS_NONE, dtype=torch.long, device=dev)
    path_m = torch.zeros(N, device=dev)
    # D counters at the episode end (the mode machine keeps running for ended envs, which no longer move or turn)
    D_COUNTERS = ("recover_entries", "recover_exits", "recover_timeouts", "scan_entries", "scan_done", "scan_timeouts", "scan_handoffs")
    d_snap = {k: getattr(pipe.modes, k).clone() for k in D_COUNTERS}
    critic = None
    steps_total = int(round(cfg.episode_s / cfg.dt)) if max_steps is None else int(max_steps)
    wall0 = time.time()
    for step in range(steps_total):
        t = step * cfg.dt
        # ---- sensing (true pose -> camera; simulation side) -----------------------------------------------------
        if dynobs is not None:
            scene.bar_xy[:,-cfg.moving_obstacles:] = dynobs.xy(t)
            scene.bar_r[:,-cfg.moving_obstacles:] = .3
        if cfg.target_quad:
            ta = torch.zeros_like(t_vel) if step == 0 else (t_vel-last_t_vel)/cfg.dt
            scene.target_q = REAL.target_attitude(t_vel,ta,t,phase,cfg.target_wobble_deg)
        q_true, origin, R = true_camera(cam, p, acc, yaw, cfg.level_camera)
        dirs = PL.rotate_dirs(R, dirs_C)                                               # renderer rays [N, P, 3]
        rng, kind, _ = S.raycast(scene, origin, dirs, max_range=20.0)
        # background: a ray with no hit within 20 m sees distant scenery (forest, walls) unless it points up into the
        # sky (elevation > ~10 deg) -> FAR return at 30 m (free up to 5 m only, spec 21.2 A1); sky stays invalid.
        no_ret = ~torch.isfinite(rng)
        rng = torch.where(no_ret & (dirs[..., 2] < cfg.sky_elev_sin), torch.full_like(rng, cfg.background_m), rng)
        if cfg.sky_false_p > 0:
            rng = REAL.sky_false_ranges(rng,no_ret & (dirs[...,2]>=cfg.sky_elev_sin),g_real,cfg.sky_false_p)
        z_depth = rng * dirs_C[:, 2].reshape(1, -1)
        valid = torch.isfinite(rng) & (z_depth >= cam.min_range_m)
        valid = valid.view(N, H, W)
        if top_rows > 0:
            valid[:, :top_rows, :] = False
        if cfg.blob_invalid_p > 0:
            blk = torch.rand(N, (H + 7) // 8, (W + 7) // 8, generator=g_depth, device=dev) < cfg.blob_invalid_p
            blk = blk.repeat_interleave(8, 1).repeat_interleave(8, 2)[:, :H, :W]
            valid = valid & ~blk
        depth_z = torch.where(valid, torch.nan_to_num(z_depth, posinf=0.0).view(N, H, W), torch.zeros(N, H, W, device=dev))
        # ---- detector emulator: the only place GT target data enters (spec 21.2) --------------------------------
        det = DE.emulate(cfg.detector_cfg, cam_full, scene.target_p, scene.target_half, origin, R, los_fn, rscale,
                         generator=g_det, active=alive, target_q=scene.target_q if cfg.target_quad else None)
        if det_hook is not None:
            det = det_hook(step, det)
        # ---- ego estimate (drift / jumps) ------------------------------------------------------------------------
        if cfg.drift_mps > 0:
            drift = drift + torch.randn(N, 3, generator=g_ego, device=dev) * cfg.drift_mps * math.sqrt(cfg.dt) \
                * torch.tensor([1.0, 1.0, 0.3], device=dev)
        if cfg.jump_rate_hz > 0:
            jump = torch.rand(N, generator=g_ego, device=dev) < cfg.jump_rate_hz * cfg.dt
            jd = torch.randn(N, 3, generator=g_ego, device=dev) * torch.tensor([1.0, 1.0, 0.2], device=dev)
            jd = jd / jd.norm(dim=-1, keepdim=True).clamp(min=1e-6) * cfg.jump_m
            drift = drift + jump[:, None].float() * jd
        p_est = p + drift
        # ---- deployable pipeline ---------------------------------------------------------------------------------
        frame = PL.SensorFrame(t=t, p_est=p_est, q_est=q_true, v_est=v, yaw_rate_est=yaw_rate, depth_z=depth_z,
                               depth_valid=valid, det=det)
        out = pipe.step(frame, build_obs=True)
        mode = out.mode
        det_valid = out.det_valid & alive
        t_first_det = torch.where(det_valid & torch.isnan(t_first_det), torch.full_like(t_first_det, t), t_first_det)
        if trace is not None:
            trace.setdefault("actor", []).append(OB.pack_actor(out.actor).cpu().clone())
            trace.setdefault("det", []).append(det.detected.cpu().clone())
            seen_t = (kind == S.HIT_TARGET) & valid.view(N, -1)
            trace.setdefault("target_in_depth", []).append(seen_t.any(-1).cpu())
            trace.setdefault("p", []).append(p.cpu().clone())
            trace.setdefault("mode", []).append(mode.cpu().clone())
            trace.setdefault("det_valid", []).append(det_valid.cpu().clone())
            trace.setdefault("target_p", []).append(scene.target_p.cpu().clone())
        # ---- motion (E): planner A or a scripted control ---------------------------------------------------------
        t_acc = torch.zeros_like(t_vel) if step == 0 else (t_vel-last_t_vel)/cfg.dt
        sim = {"t": t, "dt": cfg.dt, "alive": alive, "p_est": p_est, "p_true": p,
               "v_true": v, "yaw_true": yaw, "scene": scene, "target_p": scene.target_p,
               "target_v": t_vel, "target_acc": t_acc, "k_delay": k_delay}
        request = None
        if requester_hook is not None:
            request = requester_hook(step, out, pipe, sim)
            if isinstance(request, BenchRequest):
                v_des, yaw_rate_des = request.v_des, request.yaw_rate
            else:                                # backward-compatible, deployable requester
                v_des, yaw_rate_des = request
                request = None
        elif teacher is not None:
            from motar_vnext.imitation.privilege import GTView
            tout = teacher.act(out, pipe, GTView(sim, N, device=dev,
                                                gt_target_modes=teacher.cfg.gt_target_modes), alive=alive)
            request = BenchRequest(tout.v_des, tout.yaw_rate, torch.ones_like(alive), tout.latched, tout.known)
            v_des, yaw_rate_des = request.v_des, request.yaw_rate
        elif planner_like:
            v_des, yaw_rate_des = pipe.motion_a(out, search_yaw_hold=cfg.behaviour == "blind_search")
        elif cfg.behaviour == "hover":
            v_des, yaw_rate_des = torch.zeros(N, 3, device=dev), torch.zeros(N, device=dev)
        elif cfg.behaviour == "reckless":       # straight along the start heading at search speed
            v_des = torch.zeros(N, 3, device=dev)
            v_des[:, 0] = cfg.planner_cfg.v_search_mps * torch.cos(yaw0)
            v_des[:, 1] = cfg.planner_cfg.v_search_mps * torch.sin(yaw0)
            yaw_rate_des = torch.zeros(N, device=dev)
        else:                                   # strafe_blind / strafe_aligned
            mdir = yaw0 + 0.5 * math.pi
            v_des = torch.zeros(N, 3, device=dev)
            v_des[:, 0] = cfg.planner_cfg.v_search_mps * torch.cos(mdir)
            v_des[:, 1] = cfg.planner_cfg.v_search_mps * torch.sin(mdir)
            tgt_yaw = yaw0 if cfg.behaviour == "strafe_blind" else mdir
            dy = torch.atan2(torch.sin(tgt_yaw - yaw), torch.cos(tgt_yaw - yaw))
            yaw_rate_des = (2.0 * dy).clamp(-cfg.planner_cfg.yaw_rate_max, cfg.planner_cfg.yaw_rate_max)
        v_des = search_speed_floor(v_des, mode, out.yaw, search_speed_floor_mps)
        # ---- non-learned D/F layer: STOP-HOLD latch, caps, filter, ALT_HOLD ----------------------------------------
        if fcfg.level in SF.GT_LEVELS:
            oracle = {"scene": scene, "latency_s": k_delay.float() * cfg.dt, "p_true": p}
        elif fcfg.level == "R6_ORACLE_L":                      # latency oracle: the true delay only
            oracle = {"latency_s": k_delay.float() * cfg.dt}
        else:
            oracle = None
        teacher_mask = None if request is None else request.teacher_mask
        if teacher_mask is not None:
            teacher_mask = teacher_mask.to(device=dev, dtype=torch.bool)
            # Only selected expert executions may use the confirmed target in F; geometry stays measured.
            oracle = {"teacher_mask": teacher_mask, "p_true": p,
                      "teacher_known": request.teacher_known,
                      "teacher_latched": request.teacher_latched,
                      "teacher_target": {"p": scene.target_p, "v": t_vel}}
        u_pol = torch.cat([v_des, yaw_rate_des[:, None]], -1)
        allow_latch = planner_like if teacher_mask is None else ~teacher_mask
        v_cmd, yaw_cmd, finfo = pipe.command(out, v_des, yaw_rate_des, allow_latch=allow_latch, oracle=oracle)
        executed_latch = finfo["d_latch"]
        if requester_hook is not None and hasattr(requester_hook, "after_command"):
            requester_hook.after_command(step, out, pipe, sim, finfo, request)
        latched_steps += (executed_latch & alive).long()
        interv_sum += finfo["intervention_mps"] * alive
        interv_n += alive.float()
        no_feasible += ((finfo["reason"] == SF.REASON_NO_FEASIBLE) & alive).long()
        reason_counts += torch.nn.functional.one_hot(finfo["reason"], n_reasons) * alive[:, None].long()
        pl_mask_b = torch.full_like(alive, planner_like)
        d_ovr = finfo["d_override"] & pl_mask_b
        recover_steps += ((mode == PA.RECOVER) & alive & pl_mask_b).long()
        hold_steps += ((mode == PA.HOLD) & alive & pl_mask_b).long()
        interv_now = (finfo["reason"] != SF.REASON_NONE) | d_ovr
        scan_now = finfo["scan"] & alive
        scan_steps += scan_now.long()
        interv_steps += (interv_now & alive & ~scan_now).long()
        alive_steps += alive.long()
        share_steps += (alive & ~scan_now).long()        # denominator of the intervention share (SCAN excluded)
        ever_final = ever_final | ((mode == PA.FINAL) & pl_mask_b & alive)
        t_first_final = torch.where(ever_final & torch.isnan(t_first_final), torch.full_like(t_first_final, t), t_first_final)
        pre = alive & ~ever_final & ~scan_now            # SCAN steps excluded from the intervention share (D's own)
        pre_final_steps += pre.long()
        pre_final_interv += (pre & interv_now).long()
        trk_phase = PA.mode_in(mode, (PA.CONFIRM, PA.OBSERVE)) & pl_mask_b
        pre_track_steps += (pre & trk_phase).long()
        pre_track_interv += (pre & trk_phase & interv_now).long()
        pre_search_steps += (pre & ~trk_phase).long()
        pre_search_interv += (pre & ~trk_phase & interv_now).long()
        # deadlock (module docstring): executed zero horizontal command by the non-learned layer, SCAN excluded
        zero_xy = v_cmd[:, :2].norm(dim=-1) < 1e-6
        hold_now = (mode == PA.HOLD) & pl_mask_b
        req_move = v_des[:, :2].norm(dim=-1) > 1e-6
        dl_now, nh_now = deadlock_step(alive, zero_xy, scan_now, finfo["reason"], hold_now, req_move)
        dl_run = torch.where(dl_now, dl_run + 1, torch.zeros_like(dl_run))
        dl_run_max = torch.maximum(dl_run_max, dl_run)
        dl_runs_ge += (dl_run == dl_steps).long()
        nh_run = torch.where(nh_now, nh_run + 1, torch.zeros_like(nh_run))
        nh_run_max = torch.maximum(nh_run_max, nh_run)
        nh_runs_ge += (nh_run == dl_steps).long()
        t_first_move = torch.where(alive & torch.isnan(t_first_move) & ~zero_xy, torch.full_like(t_first_move, t),
                                   t_first_move)
        if "r6" in finfo:
            inside_hard_steps += (finfo["r6"]["inside_hard"] & alive).long()
            inside_soft_steps += (finfo["r6"]["inside_soft"] & alive).long()
        if cfg.compute_critic:
            inside = OB.discs_inside_fn(scene.bar_xy, scene.bar_r, scene.bar_h, p[:, 2])
            clr0 = S.nearest_surface_distance(scene, p[:, None, :])[:, 0]
            critic = pipe.critic_state(out, target_p=scene.target_p, target_v=t_vel,
                                       p_true=p, yaw_true=yaw, min_clear_m=clr0 - cfg.vehicle_r_m,
                                       occ_inside_fn=inside)
            if trace is not None:
                trace.setdefault("critic", []).append(critic.cpu().clone())
        # ---- command delay buffer (C-H: the heading-frame command; O: legacy O-frame) ------------------------------
        cmd_hist = torch.roll(cmd_hist, 1, dims=1)
        cmd_hist[:, 0, :3] = finfo["v_cmd_H"] if cfg.command_frame == "H" else v_cmd
        cmd_hist[:, 0, 3] = yaw_cmd
        applied = cmd_hist[torch.arange(N, device=dev), k_delay]
        applied = torch.where(alive[:, None], applied, torch.zeros_like(applied))
        # ---- dynamics (vehicle and target move during the same interval) -----------------------------------------
        last_t_vel = t_vel.clone()
        p_prev = p.clone()
        rel_prev = p - scene.target_p
        p, v, yaw, yaw_rate, acc = dynamics_step(p, v, yaw, yaw_rate, applied, tau_v, alive, cfg)
        dyn_clear = None
        if dynobs is not None:
            c0,c1 = dynobs.xy(t),dynobs.xy(t+cfg.dt)
            dyn_clear = REAL.swept_cylinder_clearance(p_prev,p,c0,c1,.3,cfg.dt).amin(-1)
            scene.bar_xy[:,-cfg.moving_obstacles:] = c1
        if moving:
            tp, t_vel = mtgt.step(cfg.dt, alive)
            scene.target_p = tp.clone()
            t_vel = t_vel.clone()
            t_clr = S.nearest_surface_distance(scene, scene.target_p[:, None, :])[:, 0] - t_sup
            t_min_clear = torch.where(alive, torch.minimum(t_min_clear, t_clr), t_min_clear)
            t_coll_steps += (alive & (t_clr < 0.0)).long()
        # ---- termination and metrics (ground truth) --------------------------------------------------------------
        clr = S.nearest_surface_distance(scene, p[:, None, :])[:, 0]
        if dyn_clear is not None:
            clr = torch.minimum(clr,dyn_clear)
        tdist = (p - scene.target_p).norm(dim=-1)
        min_clear = torch.where(alive, torch.minimum(min_clear, clr), min_clear)
        min_tdist = torch.where(alive, torch.minimum(min_tdist, tdist), min_tdist)
        path_m += alive * v[:, :2].norm(dim=-1) * cfg.dt
        surf_cls = surface_class(scene, p, cfg.moving_obstacles if dynobs is not None else 0, dyn_clear)
        standoff_viol += (alive & (mode == PA.OBSERVE) & (tdist < cfg.d_min_m)
                          & torch.full_like(alive, planner_like)).long()
        # false-free: memory says FREE at the vehicle's own true position while GT says inside an obstacle envelope
        cls_here = PL.query_classes(pipe.lmap, out.cls, p[:, None, :])[:, 0]
        false_free += (alive & (cls_here == LM.FREE) & (clr < 0.0)).long()
        # outcome (spec 21.1; GT used for judgement only). Relative speed to the (moving) target; CONTACT swept in the
        # target's frame over the step (the Isaac task's capture test), so a fast pass cannot tunnel between samples
        crash = alive & (clr < cfg.vehicle_r_m)
        rel_now = p - scene.target_p
        seg = rel_now - rel_prev
        tc = (-(rel_prev * seg).sum(-1) / (seg * seg).sum(-1).clamp(min=1e-9)).clamp(0.0, 1.0)
        seg_d = (rel_prev + tc[:, None] * seg).norm(dim=-1)
        swept = (seg_d <= cfg.outcome_cfg.contact_r_m) & torch.full_like(alive, moving)   # static: the point test as before
        contact = alive & ((tdist <= cfg.outcome_cfg.contact_r_m) | swept)
        # D-2026-12-04-3: TARGET_COLLISION at <= target_collision_r_m, with the same point / swept test
        r_col = None if cfg.outcome_cfg.contact_terminal else cfg.outcome_cfg.target_collision_r_m   # replay: off
        tcol = None if r_col is None else alive & ((tdist <= r_col) | ((seg_d <= r_col) & torch.full_like(alive, moving)))
        rel_speed = (v - t_vel).norm(dim=-1)
        contact_rec.step(contact, -rel_prev, v, t_vel, alive=alive, t=t + cfg.dt, collision=tcol)   # tcol within contact
        oob = alive & ((p[:, :2].abs() > cfg.arena_half_m).any(-1) | (p[:, 2] < 0.2) | (p[:, 2] > 2.9))
        last = step == steps_total - 1
        timeout = alive & torch.full_like(alive, bool(last))
        pl_mask = torch.full_like(alive, planner_like)
        fin_now = (mode == PA.FINAL) & pl_mask
        # GT visibility at the post-step true camera pose (the same instant as tdist and the speed it is judged with)
        _, origin_j, R_j = true_camera(cam, p, acc, yaw, cfg.level_camera)
        tvis = gt_target_visible(cam_full, origin_j, R_j, scene.target_p, los_gt)
        if trace is not None:
            trace.setdefault("target_visible", []).append(tvis.cpu())
        wgeom = None
        if watch_rule:       # watch_v1: the oriented box at the judged instant (the next frame's attitude, same formula)
            tq_j = REAL.target_attitude(t_vel, (t_vel - last_t_vel) / cfg.dt, (step + 1) * cfg.dt, phase,
                                        cfg.target_wobble_deg) if cfg.target_quad else None
            wgeom = watch_geometry_cfg(cfg, cam_full, origin_j, R_j, scene, tq_j, los_gt)
        oc = outc.step(crash, contact, oob, fin_now & alive, tdist, rel_speed, det_valid, timeout,
                       target_visible=tvis, stop_latched=executed_latch, box_clipped=out.clipped_now,
                       target_collision=tcol, watch_geometry=wgeom, alive=alive)
        if cfg.end_at_final:                  # CRASH > CONTACT > OUT_OF_BOUNDS > FINAL_REACHED > TIMEOUT
            oc = final_reached_outcome(oc, fin_now, alive)
        oc = torch.where(alive, oc, torch.full_like(oc, OR.NONE))
        # reward (spec 21.9), summed while alive (the terminal step included)
        cmd_now = torch.cat([v_cmd, yaw_cmd[:, None]], -1)
        ahead = p_est[:, None, :] + v[:, None, :] * (cfg.dt * torch.linspace(0.2, 1.0, 5, device=dev))[None, :, None]
        cls_ahead = PL.query_classes(pipe.lmap, out.cls, ahead)
        unk_frac = ((cls_ahead == LM.UNKNOWN) | (cls_ahead == LM.STALE_FREE) | (cls_ahead == LM.STALE_OCCUPIED)).float().mean(-1)
        mv_ang = torch.atan2(v[:, 1], v[:, 0]) - yaw
        mv_ang = torch.atan2(torch.sin(mv_ang), torch.cos(mv_ang))
        confirmed = PA.mode_in(mode, (PA.OBSERVE, PA.FINAL)) & pl_mask
        r, terms = rew.step(outcome=oc, mass_ruled_out=out.mass_ruled_out, confirmed_track=confirmed & pipe.track.active,
                            track_gt_err_m=(pipe.track.x[:, :3] - scene.target_p).norm(dim=-1),
                            observe_mode=(mode == PA.OBSERVE) & pl_mask, detected=det_valid, target_dist=tdist,
                            final_mode=fin_now, target_dist_prev=tdist_prev, obstacle_clear_m=clr - cfg.vehicle_r_m,
                            speed_xy=v[:, :2].norm(dim=-1), move_angle_from_cam_rad=mv_ang, unknown_frac=unk_frac,
                            u_policy=finfo["u_f_in"] if cfg.reward_filter_f_only else u_pol,
                            u_filtered=finfo["u_f_out"] if cfg.reward_filter_f_only else cmd_now,
                            du=cmd_now - cmd_prev,
                            rel_speed=rel_speed, target_visible=tvis,
                            hold_fraction=outc.hold.float() / outc.hold_steps_needed,
                            shaping_safe=alive & ~crash & ~contact & ~oob,
                            watching=outc.watching_now if watch_rule else None,
                            sighted=outc.sighted_now if watch_rule else None,
                            scan_override=finfo["d_scan"])
        ep_return += r * alive
        for k_, v_ in terms.items():
            term_sums[k_] = term_sums.get(k_, torch.zeros(N, device=dev)) + v_ * alive
        tdist_prev = tdist
        cmd_prev = cmd_now
        newly = alive & (oc != OR.NONE)
        for k_ in D_COUNTERS:
            d_snap[k_] = torch.where(alive, getattr(pipe.modes, k_), d_snap[k_])
        end_mode = torch.where(newly, mode, end_mode)
        tdist_end = torch.where(newly, tdist, tdist_end)
        rel_speed_end = torch.where(newly, rel_speed, rel_speed_end)
        crash_class = torch.where(newly & (oc == OR.CRASH), surf_cls, crash_class)
        outcome = torch.where(newly, oc, outcome)
        t_end = torch.where(newly, torch.full_like(t_end, t + cfg.dt), t_end)
        alive = alive & ~newly
        if log_every and step % log_every == 0:
            print("step %d t=%.1f alive=%d modes=%s" % (step, t, int(alive.sum()),
                                                        torch.bincount(mode[alive], minlength=PA.NUM_MODES).tolist()))
        if not bool(alive.any()):
            break
    wall = time.time() - wall0
    return {
        "outcome": outcome.cpu(), "t_end": t_end.cpu(), "t_first_det": t_first_det.cpu(),
        "min_clear": min_clear.cpu(), "min_tdist": min_tdist.cpu(), "standoff_viol_steps": standoff_viol.cpu(),
        "intervention_mean": (interv_sum / interv_n.clamp(min=1)).cpu(), "no_feasible_steps": no_feasible.cpu(),
        "false_free_steps": false_free.cpu(), "start_occluded": start_occluded.cpu(), "start_outfov": start_outfov.cpu(),
        "delay_steps": k_delay.cpu(), "tau_v": tau_v.cpu(), "steps": step + 1, "wall_s": wall,
        "filter_level": "R6" if teacher is not None else fcfg.level,
        "student_filter_level": fcfg.level,
        "teacher_filter_level": "R6" if teacher_mask is not None else None, "num_envs": N, "seed": cfg.seed, "behaviour": cfg.behaviour,
        "return": ep_return.cpu(), "terms": {k: v.cpu() for k, v in term_sums.items()}, "range_scale": rscale.cpu(),
        "latched_steps": latched_steps.cpu(), "critic_last": None if critic is None else critic.cpu(),
        "reason_counts": reason_counts.cpu(), "recover_steps": recover_steps.cpu(), "hold_steps": hold_steps.cpu(),
        "interv_steps": interv_steps.cpu(), "alive_steps": alive_steps.cpu(), "pre_final_steps": pre_final_steps.cpu(),
        "pre_final_interv_steps": pre_final_interv.cpu(), "t_first_final": t_first_final.cpu(),
        "recover_entries": d_snap["recover_entries"].cpu(), "recover_exits": d_snap["recover_exits"].cpu(),
        "recover_timeouts": d_snap["recover_timeouts"].cpu(), "inside_hard_steps": inside_hard_steps.cpu(),
        "inside_soft_steps": inside_soft_steps.cpu(), "dt": cfg.dt,
        "deadlock_run_max_steps": dl_run_max.cpu(), "deadlock_runs_ge": dl_runs_ge.cpu(), "deadlock_run_steps": dl_steps,
        "nfhold_run_max_steps": nh_run_max.cpu(), "nfhold_runs_ge": nh_runs_ge.cpu(),
        "scan_steps": scan_steps.cpu(), "end_mode": end_mode.cpu(),
        "share_steps": share_steps.cpu(),
        "scan_entries": d_snap["scan_entries"].cpu(), "scan_done": d_snap["scan_done"].cpu(),
        "scan_handoffs": d_snap["scan_handoffs"].cpu(),
        "scan_timeouts": d_snap["scan_timeouts"].cpu(), "t_first_move": t_first_move.cpu(),
        "pre_search_steps": pre_search_steps.cpu(), "pre_search_interv_steps": pre_search_interv.cpu(),
        "pre_track_steps": pre_track_steps.cpu(), "pre_track_interv_steps": pre_track_interv.cpu(),
        "command_frame": cfg.command_frame, "end_at_final": cfg.end_at_final, "planner_like": planner_like,
        "realism": {"target_quad":cfg.target_quad,"sky_false_p":cfg.sky_false_p,"moving_obstacles":cfg.moving_obstacles},
        "target_motion": cfg.target_motion, "target_min_clear": t_min_clear.cpu(),
        "target_bar_collision_steps": t_coll_steps.cpu(), "tdist_end": tdist_end.cpu(),
        "rel_speed_end": rel_speed_end.cpu(),
        "target_records": None if mtgt is None else mtgt.records(),
        "contact_terminal": bool(cfg.outcome_cfg.contact_terminal),
        "safe_miss_closing_gate": bool(cfg.outcome_cfg.safe_miss_closing_gate),   # D-2026-12-04-7
        **contact_rec.records(),
        **({"success_rule": cfg.outcome_cfg.success_rule, **outc.watch_records()} if watch_rule else {}),
        "crash_class": crash_class.cpu(), "path_m": path_m.cpu(),
    }


def summarise(res: dict) -> dict:
    o = res["outcome"]
    n = o.numel()
    counts = {name: int((o == i).sum()) for i, name in enumerate(OUTCOME_NAMES)}
    counts["running"] = int((o == OR.NONE).sum())
    det = ~torch.isnan(res["t_first_det"])
    return {
        "n": n, "filter": res["filter_level"], "seed": res["seed"], "counts": counts,
        "rates": {k: c / n for k, c in counts.items()},
        "detected_share": float(det.float().mean()),
        "t_first_det_median_s": float(res["t_first_det"][det].median()) if bool(det.any()) else None,
        "intervention_mean_mps": float(res["intervention_mean"].mean()),
        "no_feasible_steps_mean": float(res["no_feasible_steps"].float().mean()),
        "standoff_violation_episode_share": float((res["standoff_viol_steps"] > 0).float().mean()),
        "start_occluded_share": float(res["start_occluded"].float().mean()),
        "steps": res["steps"], "wall_s": res["wall_s"], "behaviour": res.get("behaviour"),
        "return_mean": float(res["return"].mean()) if "return" in res else None,
        "terms_mean": {k: float(v.mean()) for k, v in res.get("terms", {}).items()},
        "contacts": OR.summarise_contacts(res) if "contact_first_by" in res else None,   # D-2026-12-04-2
        **_summarise_v2(res),
    }


def _summarise_v2(res: dict) -> dict:
    """Filter v2 / RECOVER summary (2026-11-30). Intervention share = steps with an F reason other than NONE or a D
    override (RECOVER / HOLD) / alive steps (review r2 N-P2-13), per episode, then averaged over episodes."""
    if "reason_counts" not in res:
        return {}
    dt = res.get("dt", 0.1)
    alive = res.get("share_steps", res["alive_steps"]).float().clamp(min=1)     # SCAN steps excluded (2026-12-01)
    pre = res["pre_final_steps"].float()
    share = res["interv_steps"].float() / alive
    pre_share = torch.where(pre > 0, res["pre_final_interv_steps"].float() / pre.clamp(min=1), torch.zeros_like(pre))
    mc = res["min_clear"]
    q = torch.tensor([0.0, 0.1, 0.25, 0.5, 0.75, 1.0])
    return {
        "reason_steps_total": {SF.REASON_NAMES[i]: int(res["reason_counts"][:, i].sum())
                               for i in range(res["reason_counts"].shape[1])},
        "no_feasible_episode_share": float((res["no_feasible_steps"] > 0).float().mean()),
        "escape_steps_mean": float(res["reason_counts"][:, SF.REASON_ESCAPE].float().mean()),
        "recover_time_s_mean": float(res["recover_steps"].float().mean() * dt),
        "hold_time_s_mean": float(res["hold_steps"].float().mean() * dt),
        "recover_entries_total": int(res["recover_entries"].sum()),
        "scan_handoffs_total": int(res.get("scan_handoffs", torch.zeros(1)).sum()),
        "recover_exits_total": int(res["recover_exits"].sum()),
        "recover_timeouts_total": int(res["recover_timeouts"].sum()),
        "intervention_share_mean": float(share.mean()),
        "intervention_share_pre_final_mean": float(pre_share[pre > 0].mean()) if bool((pre > 0).any()) else None,
        "inside_hard_steps_total": int(res["inside_hard_steps"].sum()),
        "inside_soft_steps_total": int(res["inside_soft_steps"].sum()),
        "min_clear_quantiles": {"q%d" % int(round(float(x) * 100)): float(torch.quantile(mc, float(x))) for x in q},
        "min_clear_per_env": [round(float(x), 4) for x in mc],
        "final_entered_share": float((~torch.isnan(res["t_first_final"])).float().mean()),
        **({} if "deadlock_run_max_steps" not in res else {
            "deadlock_episode_share": float(deadlock_flags(res).float().mean()),
            "deadlock_run_max_s_mean": float(res["deadlock_run_max_steps"].float().mean() * dt),
            "scan_time_s_mean": float(res["scan_steps"].float().mean() * dt)}),
    }


def deadlock_flags(res: dict, key: str = "deadlock") -> torch.Tensor:
    """Per-episode deadlock (X2-F primary liveness metric, module docstring): a run of >= deadlock_run_s of deadlock
    steps, or the episode ends in HOLD (planner-like requesters). key 'nfhold' = the narrower 2026-11-30 record."""
    ends_hold = (res["end_mode"] == PA.HOLD) & bool(res.get("planner_like", True))
    return (res["%s_run_max_steps" % key] >= res["deadlock_run_steps"]) | ends_hold
