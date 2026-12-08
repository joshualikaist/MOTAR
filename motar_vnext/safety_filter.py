"""Safety-filter ladder for MOTAR vNext (spec section 4A; module F's safety layer).

The ladder adds one change at a time to the filter that S3-W was evaluated with, so each change's contribution can be
measured (user request 2026-11-30: "can the six limits be fixed in the existing filter?").

  S0   existing: riskcap law (aerial_gym/task/navrl_task/speed_governor.py apply_speed_governor, loaded by path, S0T
       receipt values) + the camsafe blind cap (1 m/s outside +-hfov/2). NOTE (IMPLEMENTED, speed_governor.py:465-475):
       riskcap never caps below fixed_cap_mps (2.0 m/s); it is a speed ceiling, not a stopping rule.
  S0b  speed-only done with stopping distance: the same module's `stopcap` law (largest v with
       usable >= v*reaction + v^2/(2*brake)) + blind cap. Direction unchanged.
  R1   + direction change: candidate headings and speeds; the candidate nearest the request whose straight stopping
       corridor is clear (frame-only obstacles, invalid = free) is executed.
  R2   + prediction: the check is a rollout from the state predicted after the latency (current velocity), a
       first-order velocity response to the candidate for one control period, then braking at a_max.
  R3   + invalid depth treated as a near obstacle (at MinZ along the invalid pixel's ray) instead of free.
  R4   + persistent local memory (LocalMap) with UNKNOWN blocking outside a small free sphere; blind cap removed.
  R5   + keep-out sphere around the tracked drone (predicted position + 2 sigma + d_min; shrinks to the final-approach
       radius in FINAL_APPROACH). The drone is predicted at constant velocity from the track (its moving frame).
       Moving targets: candidate brake and held-command continuations use identical response, yaw and in-flight
       commands. 'either' accepts only if ONE continuation clears BOTH obstacles and the CV target prediction.
       R6 escapes are checked against the target on the held escape rollout. A moving track already inside the
       non-FINAL soft radius may escape with increasing separation after response latency, while retaining the
       FINAL floor on every point. These are nominal model checks, not a safety guarantee.
  ORACLE  R2-style rollout checked against ground-truth geometry with the true state and the true delay.
  R6   filter v2 (2026-11-30; the bench's NO_FEASIBLE deadlock, WORKLOG "Isaac port stage 1"): the R4 map with two
       envelopes instead of one inflated grid, and an escape rule.
       HARD = occupied (+ stale occupied) within hard_r_m (vehicle radius 0.20 + 0.02 m) of a rollout point: never
       entered. SOFT = occupied within soft_r_m (0.30 m), or unknown / stale free within soft_r_m outside a free sphere of
       free_sphere_r_m about the vehicle. Distances are exact horizontal distances from the rollout point to the voxel
       boxes inside the vertical band inflate_z_m (rollouts keep the altitude), not a box dilation, so 0.22 and 0.30 m
       stay distinct at 0.10 m voxels.
       A candidate is feasible if its rollout enters neither envelope, or, when the vehicle is already inside SOFT, if
       it never enters HARD and its clearance to the nearest SOFT-blocking voxel is non-decreasing once the command takes
       effect (an escape). Interpretations (each found necessary in the first closed-loop test,
       tests/test_vnext_filter_v2.py ClosedLoopTest): (a) the direction test runs on the commanded straight path from
       the latency-predicted position p + v t_lat over escape_hold_s (0.5 s), strictly non-decreasing (1e-4 m). On the
       standard rollout (candidate for one control period, then brake) a candidate that merely cancels the current
       motion looks non-decreasing, and with a dip tolerance a path past a voxel corner (approach, then recede) is
       accepted while re-planning every step executes only the approaching part: both crept back toward the bar.
       (b) HARD is checked on the dynamic rollout of the candidate held for escape_hold_s and on the path. (c) The
       latency segment is the same for every candidate; it is only checked against HARD.
       Inside SOFT a brake (zero) selection is replaced by the escape with the largest clearance gain; escape-only
       candidates are limited to escape_vmax_mps (0.3 m/s, design choice = RECOVER's speed cap). Candidates:
       R4's rotations / scalings of the request plus a fixed ring of slow escape velocities (escape_dirs x
       escape_speeds), so an escape exists even for a zero request.
       Occupied hold (pipeline side, occ_hold_s = 10 s): R6 reads map classes in which a voxel that was OCCUPIED within
       the last occ_hold_s counts as OCCUPIED even after free carving. Found in the first closed-loop test: once the
       vehicle is inside the camera's minimum range of a bar, the bar's own pixels are invalid (no hits) while rays
       passing beside it carve its voxels to UNKNOWN and FREE within about 1 s; with the 0.60 m free sphere R6 then saw
       no obstacle and drove into the bar (local_map.py is bound by the X1 preregistration and stays unchanged).
       Extension beyond the parent's text (escape_in_hard, default on): inside HARD the escape rule also applies, with
       the HARD clearance non-decreasing in place of "never enters HARD" (the voxel box can sit up to one voxel in front
       of the true surface, so "inside HARD" is reachable without contact and would deadlock otherwise).
  R6_ORACLE  the same R6 rule on exact ground-truth surface distances (no unknown space), true position and true
       per-env delay: margin-matched information oracle (review r2 N-P2-9).
  R6_ORACLE_L  latency oracle (2026-12-01, X2-F prerequisite P5): the R6 rule on the ESTIMATED map and position, with
       the true per-env command delay in place of latency_s in every rollout. No ground-truth geometry; the plant is
       unchanged, so R6 - R6_ORACLE_L is the cost of not knowing the delay (paired on the same layouts).
Option A (2026-12-01, after the X2-F validation): (1) the latency segment of every rollout (R2-R6, ORACLE, R6_ORACLE,
R6_ORACLE_L) rolls out the commands already sent but not yet applied (FilterInputs.sent_cmds_H, kept by the pipeline):
deployable levels assume round(latency_s / cmd_period_s) = 2 commands in flight (the latency budget), the oracles the
true per-env delay; inflight_rollout=False or no history = the previous held-velocity model. (2) free_sphere_mode 'voxel'
(default): only unknown / stale-free voxels whose centre is within free_sphere_r_m of the CURRENT position are exempt;
every rollout point is checked against the rest, with the relaxation that a point need not be farther from unknown space
than the vehicle is now (so standing beside unseen space is not NO_FEASIBLE, but moving closer to it is blocked).
'point' = the r2 rule (rollout points within the radius ignore unknown). R4's grid keeps the point rule.
Free sphere (D-2026-12-01-2): R6's SOFT free sphere free_sphere_r_m is 0.20 m (the vehicle's own radius). With a cold
map no motion whose stopping rollout leaves the sphere is feasible (tests/test_vnext_x2f.py ColdStartTest), so the mode
layer runs a start-up scan (planner_a SCAN). NOTE (finding 2026-12-01): the sphere exempts rollout POINTS within the
radius from the unknown check, not unknown voxels, so slow motion whose whole stopping rollout stays inside the sphere
(about 0.5 m/s at 0.20 m, 1.0 m/s at 0.60 m; escapes at <= 0.3 m/s) is never checked against unseen space. R4's grid
behaves the same way. The R4 / R5 grid and planner A's reach grid take their free sphere from
pipeline.PipelineConfig.reach_free_sphere_r_m (default 0.60 m, unchanged).
Command frame and arcs (2026-12-01, convention C-H, review r2 N-P2-6 / P1-3; spec 5.2, 21.8): a command is a heading-
frame velocity re-rotated with the latest yaw at every send, so with a nonzero yaw rate r the executed O-frame velocity
turns with the vehicle. Every rollout of R2-R6 and the oracles (arc_rollouts, default on, when FilterInputs.yaw_rate_cmd
is given) therefore rotates the candidate (an O-frame velocity at decision time) by r t: during the latency the current
velocity turns at r, during the control period the first-order response tracks R(r t) c, braking is along the current
velocity (a zero command is zero in any frame). R6's escape path is the arc from the latency-predicted position. R1's
stopping corridor stays straight (no prediction at R1).
Opt-in fixes (2026-12-05, user-approved DEV unit; SAFETY_DIAG_2026-12-04; both default OFF, OFF = the previous
arithmetic, tests/test_vnext_safety_fixes.py):
  (a) brake_model 'first_order': the bench plant is first order (tau 0.15-0.35 s, a_max 6 m/s^2) and stops in about
       v tau, while the 'const' model stops in v^2 / (2 brake_mps2) after a tau_v_s = 0.25 s response, which is shorter
       below 1.4 m/s at tau = 0.35 (O1 / O2 overshoot 0.10 m vs the 0.04 m HARD margin). With 'first_order' every
       plant response in a rollout (in-flight commands, the candidate, the brake as a zero command) is first order with
       tau_v_max_s (0.35 s, the slowest of the prior), exact per check step unless saturated, acceleration limit
       plant_a_max_mps2 (6 m/s^2, the plant's). For a first-order plant the rest position is p + sum(u dt) + tau v0,
       which along the current velocity is largest at the largest tau; the slowest plant at the plant's limit is the
       model itself. So the model bounds how far the plant travels along its current velocity (the braking overshoot
       of O1 / O2) and along a non-reversing candidate over the whole prior with a 2-step delay, checked against
       bench.dynamics_step in the test. Limits (review r1 P2-1 / P2-2, shared by the 'const' model, not changed by
       (a)): the bound is per direction, not for the whole 2-D path (on a turning candidate a plant path can lie up to
       ~9 cm off the model's; 'const' ~15 cm); along a candidate that reverses the motion a faster plant gets up to
       ~7 cm further; with a 1-step plant delay the model replays an in-flight command the plant has already applied,
       so when that command opposed the motion the model can fall short by 3-9 cm (about 0.2 m for a 2 m/s reversal). Above about 1.85 m/s
       the 'const' model brakes longer than this one. The command delay is unchanged: the latency budget
       (latency_s = 0.2 s = the prior's largest delay, 2 commands in flight) already rolls out the commands in flight.
  (b) target_escape_priority (R6 with r6_target_keepout): when the target keep-out is active and the target is
       closing (target_escape_admission), candidates up to target_escape_vmax_mps (1.0 m/s, the S0 blind cap) whose
       rollouts stay clear of SOFT around OCCUPIED space and increase the minimum predicted separation from the target
       beyond braking's are admitted although they enter SOFT unknown space. They are used only when F would otherwise
       select the brake (a feasible normal / escape candidate is never displaced), choosing the largest separation;
       when the request-cost rule chose the brake although a normal candidate existed (a request near zero), the
       escape replaces the brake even if it enters unknown space (review r2 P3-A, kept: it is the larger separation).
       Applies in FINAL as well (the keep-out's own escape exception above does not). Limit: nothing is checked inside
       the unknown space it enters (up to about 0.55 m of travel at 1.0 m/s with tau 0.35); with the 'const' brake
       model that travel is under-predicted as for (a).
       An extra ring (escape_dirs x target_escape_speeds) is added and is admissible only through this rule. The target
       state is FilterInputs' (the measured track in deployment; the privileged teacher's own F receives its GT-derived
       target from pipeline.command, as before): the rule reads no ground-truth field.
Opt-in refinements (2026-12-08, DEV rule A/B ~/motar_tmp/vnext_watch_k24_rule_ab_20261208; default OFF, OFF = the
previous arithmetic, tests/test_vnext_final_rules.py):
  (c) FilterInputs.target_keepout_frac [N] in [0, 1] (planner_a final_exit_keepout_ramp_s, set by pipeline.command):
       the non-FINAL target keep-out radius is final_keepout_m + frac (d_min_target_m - final_keepout_m) instead of
       d_min_target_m, so after a FINAL exit it grows from 0.52 m to 2.0 m instead of jumping. None = d_min_target_m.
  (d) target_escape_known_first (with target_escape_priority): among admitted target escapes, those whose escape-hold
       rollout (the continuation (b) checks against OCCUPIED) stays out of SOFT unknown / stale-free space, with the
       same free-sphere shift as the standard check, rank first; the largest separation decides within each group. It
       changes only which admitted escape is chosen, never whether one is admitted: when every admitted escape enters
       unknown space the choice is (b)'s. R6_ORACLE has no unknown space, so the choice is (b)'s.
(R6 of the spec ladder, intervention feedback to learning, changes nothing for a non-learned planner and is an output
here; the level name "R6" above is the filter v2 of 2026-11-30, not that ladder step.)
Every level returns the intervention magnitude |v_out - v_des| and the reason code (spec 6 ExecutionFeedback).
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
import importlib.util
import math
import pathlib

import torch

from motar_vnext import diag as DG

LEVELS = ("OFF", "S0", "S0b", "R1", "R2", "R3", "R4", "R5", "ORACLE", "R6", "R6_ORACLE", "R6_ORACLE_L")
R6_LEVELS = ("R6", "R6_ORACLE", "R6_ORACLE_L")
TRUE_DELAY_LEVELS = ("ORACLE", "R6_ORACLE", "R6_ORACLE_L")      # rollouts use FilterInputs.oracle_latency_s
GT_LEVELS = ("ORACLE", "R6_ORACLE")                             # read the scene and the true position
REASON_NONE, REASON_SCALED, REASON_REDIRECTED, REASON_BRAKE, REASON_NO_FEASIBLE = 0, 1, 2, 3, 4
REASON_ESCAPE = 5        # R6: the selected candidate is feasible only by the escape rule (vehicle inside SOFT)
REASON_RECOVER = 6       # set by the pipeline, not the filter: D's RECOVER / HOLD replaced the requester's command
REASON_NAMES = ("NONE", "SCALED", "REDIRECTED", "BRAKE", "NO_FEASIBLE", "ESCAPE", "RECOVER")

_SG = None


def _speed_governor_module():
    """speed_governor.py loaded by path (pure torch + dataclasses; no aerial_gym package import, no isaacgym)."""
    global _SG
    if _SG is None:
        path = pathlib.Path(__file__).resolve().parents[1] / "aerial_gym/task/navrl_task/speed_governor.py"
        spec = importlib.util.spec_from_file_location("_vnext_speed_governor", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _SG = mod
    return _SG


@dataclass(frozen=True)
class FilterConfig:
    level: str = "R4"
    # S0 / S0b laws: S0T evaluation receipt values (margin 0.45, reaction 0.1, slow 3.0, release 5.0, free 2.5);
    # brake 2.0 = module default (no override in the S3-W receipt, [V/I] in the hierarchy report).
    hard_margin_m: float = 0.45
    reaction_s: float = 0.1
    slow_distance_m: float = 3.0
    release_distance_m: float = 5.0
    free_speed_cap_mps: float = 2.5
    fixed_cap_mps: float = 2.0
    path_half_width_m: float = 0.45
    brake_mps2: float = 2.0
    blind_mps: float = 1.0
    # R1+ candidate set and checks
    angles_deg: tuple = (0, 15, -15, 30, -30, 45, -45, 60, -60, 90, -90, 135, -135, 180)
    scales: tuple = (1.0, 0.75, 0.5, 0.25)
    vehicle_r_m: float = 0.20          # body + props radius (prop tip-to-tip ~0.36-0.37 m, INFERRED photo)
    margin_m: float = 0.10
    inflate_z_m: float = 0.10          # vertical inflation (vehicle half height ~0.05 m + margin)
    latency_s: float = 0.20            # prediction latency (p95 capture->result 185 ms DECLARED + transport UNKNOWN)
    tau_v_s: float = 0.25              # first-order velocity response prior (vehicle response UNKNOWN)
    control_period_s: float = 0.1
    check_dt_s: float = 0.05
    horizon_s: float = 2.5
    free_sphere_r_m: float = 0.20      # R6's SOFT free sphere (D-2026-12-01-2; was 0.60, kept available as a setting).
                                       # Needs the start-up scan (planner_a SCAN); point-based exemption (docstring).
                                       # R4 / R5 use pipeline.PipelineConfig.reach_free_sphere_r_m (0.60) instead
    d_min_target_m: float = 2.0
    final_keepout_m: float = 0.52      # (0.40 contact + 0.05) / 0.862: the target estimate can be 16 % too far (spec 21.2)
    min_range_m: float = 0.315         # OAK-D MinZ (R3)
    invalid_check_range_m: float = 3.0
    # R6 (filter v2, 2026-11-30). free_sphere_r_m above is R6's SOFT free sphere as well (evaluate 0.20 and 0.60)
    hard_r_m: float = 0.22             # HARD: vehicle radius 0.20 + 0.02 m (= the ORACLE's blocking radius)
    soft_r_m: float = 0.30             # SOFT: vehicle_r + margin (the R4 inflation)
    escape_speeds: tuple = (0.15, 0.30)
    escape_dirs: int = 16              # fixed O-frame directions, every 22.5 deg
    escape_hold_s: float = 0.5         # escape rule: the candidate is held this long after the latency, then brake
    escape_slack_m: float = 0.01       # inside HARD: the held rollout may not go deeper than now minus this
    escape_gain_min_m: float = 0.01    # a brake selection inside SOFT is replaced only by an escape gaining more than this
    escape_vmax_mps: float = 0.30      # escape-only candidates (inside SOFT) are limited to this speed (= RECOVER's cap)
    escape_in_hard: bool = True        # escape rule also inside HARD (HARD clearance non-decreasing); see module docstring
    r6_target_keepout: bool = False    # R5's target keep-out inside R6 (off: R6 has R4's component set)
    target_keepout_rollout: str = "either"   # 'either' (moving target, 2026-12-02) | 'hold' | 'brake' (pre-2026-12-02)
    occ_hold_s: float = 10.0           # R6 (pipeline): a voxel OCCUPIED within this time stays an obstacle for F even if
                                       # later free-carved (0 = off); see pipeline.VNextPipeline.filter_classes
    arc_rollouts: bool = True          # C-H: rollouts turn with the commanded yaw rate (FilterInputs.yaw_rate_cmd)
    inflight_rollout: bool = True      # latency segment = the commands already sent (FilterInputs.sent_cmds_H), not a
                                       # held velocity (2026-12-01 option A; the X2-F validation crash mechanism)
    cmd_period_s: float = 0.1          # send period of commands (length of each in-flight segment)
    free_sphere_mode: str = "voxel"    # "voxel": unknown / stale-free VOXELS within free_sphere_r_m of the current
                                       # position are exempt; "point": rollout POINTS within it ignore unknown (r2)
    # Opt-in fixes of 2026-12-05 (SAFETY_DIAG_2026-12-04; module docstring "Opt-in fixes"). Defaults = the previous
    # arithmetic exactly.
    brake_model: str = "const"         # "const": response tau_v_s, then brake at brake_mps2 (previous model);
                                       # "first_order": every plant response in a rollout (in-flight commands, the
                                       # candidate, the brake = zero command) is first order with tau_v_max_s,
                                       # exact per check step unless saturated, acceleration limit plant_a_max_mps2
    tau_v_max_s: float = 0.35          # first_order: the slowest response of the bench prior (BenchConfig.tau_v_range)
    plant_a_max_mps2: float = 6.0      # first_order: the plant's acceleration limit (BenchConfig.a_max_mps2)
    target_escape_priority: bool = False   # R6 + r6_target_keepout: a target escape outranks SOFT unknown (docstring)
    target_escape_closing_mps: float = 0.20   # threat: the tracked target's own speed toward the vehicle exceeds this
    target_escape_vmax_mps: float = 1.0       # admitted target escapes are limited to this speed (= blind_mps)
    target_escape_speeds: tuple = (0.5, 1.0)  # extra O-frame ring (escape_dirs directions), target escapes only
    target_escape_gain_m: float = 0.05        # admitted only if its minimum predicted separation beats braking by this
    target_escape_known_first: bool = False   # (d): prefer admitted escapes that stay out of SOFT unknown (docstring)
    # D-2026-12-05-2 (confirmatory A/B CONFIRMED, SAFETY_CONFIRM_2026-12-05): the privileged teacher's own expert F
    # (pipeline / gpu_port: replace(fcfg, level='R6', r6_target_keepout=True)) also sets brake_model='first_order' and
    # target_escape_priority=True. Teacher only: the deployed (student) F keeps the fields above. False replays the
    # teacher of every record before 2026-12-05 (and the A/B's OFF arm).
    teacher_safety_fixes: bool = True


def candidate_set(v_des_xy: torch.Tensor, cfg: FilterConfig) -> torch.Tensor:
    """[N, C, 2] candidates: rotations and scalings of the request, plus zero (brake). Index 0 = the request."""
    ang = torch.tensor([math.radians(a) for a in cfg.angles_deg], device=v_des_xy.device)
    sc = torch.tensor(cfg.scales, device=v_des_xy.device)
    c, s = torch.cos(ang), torch.sin(ang)
    vx, vy = v_des_xy[:, 0:1], v_des_xy[:, 1:2]
    rot = torch.stack([vx * c - vy * s, vx * s + vy * c], -1)                     # [N, A, 2]
    cand = (rot[:, None, :, :] * sc[None, :, None, None]).reshape(v_des_xy.shape[0], -1, 2)
    zero = torch.zeros_like(v_des_xy)[:, None, :]
    return torch.cat([cand, zero], 1)


def straight_corridor_points(p: torch.Tensor, cand_xy: torch.Tensor, cfg: FilterConfig) -> torch.Tensor:
    """R1: points along each candidate direction from p out to the stopping distance v*t_r + v^2/(2a). [N, C, M, 3]."""
    speed = cand_xy.norm(dim=-1)                                                  # [N, C]
    d_stop = speed * cfg.reaction_s + speed ** 2 / (2 * cfg.brake_mps2)
    M = max(2, int(math.ceil(cfg.horizon_s / cfg.check_dt_s)))
    frac = torch.linspace(0.0, 1.0, M, device=p.device)
    dirn = cand_xy / speed.clamp(min=1e-6)[..., None]
    dist = d_stop[..., None] * frac                                                # [N, C, M]
    xy = p[:, None, None, :2] + dirn[:, :, None, :] * dist[..., None]
    z = p[:, None, None, 2:3].expand(-1, cand_xy.shape[1], M, 1)
    return torch.cat([xy, z], -1)


def _as_env(x, N: int, like: torch.Tensor) -> torch.Tensor:
    """Scalar or [N] -> [N] tensor of like's dtype / device."""
    x = torch.as_tensor(x, dtype=like.dtype, device=like.device).reshape(-1)
    return x.expand(N) if x.numel() == 1 else x


def _rot(xy: torch.Tensor, ang: torch.Tensor) -> torch.Tensor:
    """Rotate [..., 2] by ang (broadcast to [...]); element-wise."""
    c, s = torch.cos(ang), torch.sin(ang)
    return torch.stack([xy[..., 0] * c - xy[..., 1] * s, xy[..., 0] * s + xy[..., 1] * c], -1)


def rot_integral(xy: torch.Tensor, r: torch.Tensor, T: torch.Tensor) -> torch.Tensor:
    """Integral over s in [0, T] of R(r s) xy (closed form; xy [..., 2], r and T broadcast to [...]). = xy T at r = 0."""
    rT = r * T
    small = r.abs() < 1e-6
    rs = torch.where(small, torch.ones_like(r), r)
    a = torch.where(small, T, torch.sin(rT) / rs)                   # int cos
    b = torch.where(small, 0.5 * r * T * T, (1.0 - torch.cos(rT)) / rs)   # int sin
    return torch.stack([a * xy[..., 0] - b * xy[..., 1], b * xy[..., 0] + a * xy[..., 1]], -1)


def _fo_step(vel: torch.Tensor, tgt: torch.Tensor, tau: float, a_lim: float, dt: float):
    """brake_model 'first_order': one check step of the first-order response vel -> tgt (time constant tau, target held
    over the step). Unsaturated (|tgt - vel| / tau <= a_lim at the step start): exact solution, displacement
    tgt dt + (vel - tgt) tau (1 - e^{-dt/tau}). Saturated: constant acceleration a_lim towards tgt, not passing it.
    Returns (displacement, new velocity), both [..., 2]."""
    E = math.exp(-dt / tau)
    dv = tgt - vel
    dn = dv.norm(dim=-1, keepdim=True)
    sat = dn / tau > a_lim
    v_lin = tgt - dv * E
    d_lin = tgt * dt + (vel - tgt) * (tau * (1.0 - E))
    step = torch.clamp(dn, max=a_lim * dt)
    v_sat = vel + dv / dn.clamp(min=1e-12) * step
    d_sat = 0.5 * (vel + v_sat) * dt
    return torch.where(sat, d_sat, d_lin), torch.where(sat, v_sat, v_lin)


def rollout_points(p: torch.Tensor, v: torch.Tensor, cand_xy: torch.Tensor, cfg: FilterConfig, latency_s=None,
                   yaw_rate=None, inflight=None):
    """R2+: positions [N, C, M, 3] of: hold the current velocity for the latency, first-order response to the candidate
    for one control period, then brake at brake_mps2 to rest (horizontal; altitude held).
    yaw_rate [N] or scalar (C-H arcs, module docstring): the commanded yaw rate r. The candidate is an O-frame velocity
    at decision time; at rollout time t the command is R(r t) c, and during the latency the current velocity turns at r
    (exact rotation, no other acceleration). None = straight rollouts (the pre-C-H arithmetic, unchanged).
    inflight {'cmds': [N, J, 3] sent commands, most recent first (vx_H, vy_H, yaw rate), 'n': [N] long, 'yaw0': [N]}
    (2026-12-01): the latency is n x cmd_period_s and during it the vehicle responds (first order, as to a candidate) to
    the n commands already sent, oldest first, re-rotated with the predicted yaw (C-H), instead of holding its velocity.
    latency_s is then ignored."""
    if cfg.brake_model not in ("const", "first_order"):
        raise ValueError("unknown brake_model %r" % cfg.brake_model)
    if inflight is not None:
        return _rollout_inflight(p, v, cand_xy, cfg, yaw_rate, inflight)
    fo = cfg.brake_model == "first_order"
    N, C, _ = cand_xy.shape
    lat = cfg.latency_s if latency_s is None else latency_s
    lat = _as_env(lat, N, p)[:, None, None]                                        # [N, 1, 1]
    dt = cfg.check_dt_s
    M = max(2, int(math.ceil(cfg.horizon_s / dt)))
    pos = p[:, None, :2].expand(N, C, 2).clone()
    vel = v[:, None, :2].expand(N, C, 2).clone()
    arcs = yaw_rate is not None
    if arcs:
        r = _as_env(yaw_rate, N, p)[:, None]                                        # [N, 1]
        rot_dt = r * dt
    out = []
    t = 0.0
    for _ in range(M):
        sp = vel.norm(dim=-1, keepdim=True)
        tgt = _rot(cand_xy, r * t) if arcs else cand_xy
        if fo:                                   # brake_model 'first_order': latency segment unchanged (held velocity)
            v_l = _rot(vel, rot_dt.expand(N, C)) if arcs else vel
            d_fo, v_fo = _fo_step(vel, torch.where(t < lat + cfg.control_period_s, tgt, torch.zeros_like(tgt)),
                                  cfg.tau_v_max_s, cfg.plant_a_max_mps2, dt)
            in_lat = t < lat
            pos = pos + torch.where(in_lat, v_l * dt, d_fo)
            vel = torch.where(in_lat, v_l, v_fo)
            out.append(pos.clone())
            t += dt
            continue
        a_resp = (tgt - vel) / cfg.tau_v_s
        a_brake = -vel / sp.clamp(min=1e-6) * torch.minimum(sp / dt, torch.full_like(sp, cfg.brake_mps2))
        acc = torch.where(t < lat, torch.zeros_like(vel),
                          torch.where(t < lat + cfg.control_period_s, a_resp, a_brake))
        amag = acc.norm(dim=-1, keepdim=True)
        acc = acc * torch.clamp(cfg.brake_mps2 * 2.0 / amag.clamp(min=1e-9), max=1.0)   # accel limit 2*brake (prior)
        if arcs:
            vel = torch.where(t < lat, _rot(vel, rot_dt.expand(N, C)), vel + acc * dt)
        else:
            vel = vel + acc * dt
        pos = pos + vel * dt
        out.append(pos.clone())
        t += dt
    xy = torch.stack(out, 2)                                                      # [N, C, M, 2]
    z = p[:, None, None, 2:3].expand(N, C, M, 1)
    return torch.cat([xy, z], -1)


def _rollout_inflight(p, v, cand_xy, cfg: FilterConfig, yaw_rate, inflight):
    """rollout_points with the in-flight latency model (see there)."""
    N, C, _ = cand_xy.shape
    dt = cfg.check_dt_s
    M = max(2, int(math.ceil(cfg.horizon_s / dt)))
    cmds, n, yaw0 = inflight["cmds"], inflight["n"].long(), inflight["yaw0"].to(p.dtype)
    J = cmds.shape[1]
    ar = torch.arange(N, device=p.device)
    lat = n.to(p.dtype) * cfg.cmd_period_s                                          # [N]
    arcs = yaw_rate is not None
    r = _as_env(yaw_rate, N, p) if arcs else torch.zeros(N, dtype=p.dtype, device=p.device)
    pos = p[:, None, :2].expand(N, C, 2).clone()
    vel = v[:, None, :2].expand(N, C, 2).clone()
    dpsi = torch.zeros(N, dtype=p.dtype, device=p.device)                          # predicted yaw change since now
    out = []
    t = 0.0
    for _ in range(M):
        seg = int(math.floor(t / cfg.cmd_period_s + 1e-6))
        in_lat = t < lat - 1e-6                                                       # [N]
        idx = (n - 1 - seg).clamp(0, J - 1)
        cH = cmds[ar, idx]                                                            # [N, 3]
        tgt_if = _rot(cH[:, :2], yaw0 + (dpsi if arcs else 0.0))                      # [N, 2] O frame
        tgt_c = _rot(cand_xy, dpsi[:, None]) if arcs else cand_xy                     # [N, C, 2]
        tgt = torch.where(in_lat[:, None, None], tgt_if[:, None, :], tgt_c)
        resp = (t < lat + cfg.control_period_s - 1e-6)[:, None, None]
        if cfg.brake_model == "first_order":      # in-flight commands, candidate and brake: first order, tau_v_max_s
            d_fo, vel = _fo_step(vel, torch.where(resp, tgt, torch.zeros_like(tgt)), cfg.tau_v_max_s,
                                 cfg.plant_a_max_mps2, dt)
            pos = pos + d_fo
        else:
            sp = vel.norm(dim=-1, keepdim=True)
            a_resp = (tgt - vel) / cfg.tau_v_s
            a_brake = -vel / sp.clamp(min=1e-6) * torch.minimum(sp / dt, torch.full_like(sp, cfg.brake_mps2))
            acc = torch.where(resp, a_resp, a_brake)
            amag = acc.norm(dim=-1, keepdim=True)
            acc = acc * torch.clamp(cfg.brake_mps2 * 2.0 / amag.clamp(min=1e-9), max=1.0)
            vel = vel + acc * dt
            pos = pos + vel * dt
        out.append(pos.clone())
        if arcs:
            dpsi = dpsi + torch.where(in_lat, cH[:, 2], r) * dt
        t += dt
    xy = torch.stack(out, 2)
    z = p[:, None, None, 2:3].expand(N, C, M, 1)
    return torch.cat([xy, z], -1)


def inflight_of(cfg: FilterConfig, x, lat):
    """The in-flight dict for rollout_points, or None (no history or inflight_rollout off). lat: seconds, scalar or [N]
    (deployable levels: the latency budget latency_s; oracles: the true per-env delay)."""
    if not cfg.inflight_rollout or getattr(x, "sent_cmds_H", None) is None:
        return None
    N = x.p.shape[0]
    J = x.sent_cmds_H.shape[1]
    n = torch.round(_as_env(lat, N, x.p) / cfg.cmd_period_s).long().clamp(0, J)
    return {"cmds": x.sent_cmds_H.to(x.p.dtype), "n": n, "yaw0": x.yaw}


def target_keepout_blocked(cfg: FilterConfig, x, cand: torch.Tensor, pts_brake: torch.Tensor) -> torch.Tensor:
    """Check ONE caller-supplied continuation against the active CV track.

    The caller combines obstacle and target checks for each identical trajectory;
    this helper never invents an alternative path. Outside FINAL, already-close
    moving tracks may escape the soft radius while preserving the hard floor.
    """
    N, dev = cand.shape[0], cand.device
    M = pts_brake.shape[2]
    mode = cfg.target_keepout_rollout
    if mode not in ("either", "hold", "brake"):
        raise ValueError("unknown target_keepout_rollout %r" % mode)
    tt = (torch.arange(M, device=dev).float() + 1) * cfg.check_dt_s
    r_far = torch.full((N,), cfg.d_min_target_m, device=dev)
    if x.target_keepout_frac is not None:      # (c) opt-in ramp after a FINAL exit
        r_far = cfg.final_keepout_m + (cfg.d_min_target_m - cfg.final_keepout_m) * x.target_keepout_frac.to(dev).float()
    r = torch.where(x.final_approach, torch.full((N,), cfg.final_keepout_m, device=dev), r_far)
    tp = x.target_p[:, None, None, :] + x.target_v[:, None, None, :] * tt[None, None, :, None]
    rr = (r + 2.0 * x.target_sigma)[:, None, None]

    def hit(pts):
        return ((pts - tp).norm(dim=-1) < rr).any(-1)
    # A moving track may already lie inside the OBSERVE keep-out (e.g. when
    # first acquired). Permit a bounded escape from that *soft* radius, while
    # retaining the FINAL/contact floor on the entire identical continuation.
    # Otherwise every candidate starts blocked and braking can cause contact.
    dist = (pts_brake-tp).norm(dim=-1)
    lat = x.oracle_latency_s if cfg.level in TRUE_DELAY_LEVELS else cfg.latency_s
    inf = inflight_of(cfg,x,lat)
    lat_t = _as_env(lat,N,x.p) if inf is None else inf["n"].to(x.p.dtype)*cfg.cmd_period_s
    k = torch.ceil((lat_t+cfg.tau_v_s)/cfg.check_dt_s).long().clamp(0,M-1)
    ref = dist.gather(2,k[:,None,None].expand(N,cand.shape[1],1))
    after = torch.arange(M,device=dev)[None,None,:] >= k[:,None,None]
    seq = torch.where(after,dist,ref)
    mono = (seq[...,1:] >= seq[...,:-1]-1e-4).all(-1)
    current = (x.p-x.target_p).norm(dim=-1)
    floor = (cfg.final_keepout_m+2*x.target_sigma)[:,None,None]
    escape = (current < rr[:,0,0])[:,None] & ~x.final_approach[:,None]
    escape &= (x.target_v[:,:2].norm(dim=-1)>.2)[:,None]
    escape = escape & mono & (dist[:,:,-1] > ref[:,:,0]+.01) & (dist>=floor).all(-1)
    # The caller supplies the actual continuation that was checked against obstacles.
    # Never combine a target-safe hold with an obstacle-safe brake.
    return hit(pts_brake) & ~escape & x.target_active[:, None]


def continuation_points(cfg, x, cand, hold_s=None):
    """Same response, yaw and sent-command chronology for every safety check."""
    lat = x.oracle_latency_s if cfg.level in TRUE_DELAY_LEVELS else cfg.latency_s
    rcfg = cfg if hold_s is None else replace(cfg, control_period_s=hold_s)
    return rollout_points(x.p, x.v, cand, rcfg, latency_s=lat,
                          yaw_rate=x.yaw_rate_cmd if cfg.arc_rollouts else None,
                          inflight=inflight_of(cfg, x, lat))


def blind_cap(v_xy: torch.Tensor, yaw: torch.Tensor, half_fov: float, blind_mps: float) -> torch.Tensor:
    bearing = torch.atan2(v_xy[:, 1], v_xy[:, 0]) - yaw
    bearing = torch.atan2(torch.sin(bearing), torch.cos(bearing)).abs()
    sp = v_xy.norm(dim=-1)
    out = (bearing > half_fov) & (sp > 1e-6)
    scale = torch.where(out, (blind_mps / sp.clamp(min=1e-9)).clamp(max=1.0), torch.ones_like(sp))
    return v_xy * scale[:, None]


@dataclass
class FilterInputs:
    t: float
    p: torch.Tensor                   # [N, 3] estimated position (O)
    v: torch.Tensor                   # [N, 3] estimated velocity (O)
    yaw: torch.Tensor                 # [N]
    v_des: torch.Tensor               # [N, 3] requested velocity (O); vz ignored (ALT_HOLD)
    half_fov: float
    corridor_clearance: torch.Tensor | None = None   # [N] for S0/S0b: nearest valid frame point in the command corridor
    frame_blocked: torch.Tensor | None = None        # window grid [N,X,Y,Z] (R1, R2): frame-only obstacles, inflated
    frame_blocked_invalid: torch.Tensor | None = None  # (R3): frame obstacles + invalid rays at MinZ, inflated
    memory_blocked: torch.Tensor | None = None       # (R4, R5): memory occupied + unknown (free sphere), inflated
    grid_map: object | None = None                   # the LocalMap whose window the grids above use
    target_p: torch.Tensor | None = None             # [N, 3] tracked drone (R5)
    target_v: torch.Tensor | None = None
    target_sigma: torch.Tensor | None = None         # [N]
    target_active: torch.Tensor | None = None        # [N] bool
    final_approach: torch.Tensor | None = None       # [N] bool
    oracle_scene: object | None = None               # BarScene (ORACLE, R6_ORACLE only)
    oracle_latency_s: torch.Tensor | None = None     # [N] true delay (ORACLE, R6_ORACLE only)
    map_classes: torch.Tensor | None = None          # (R6) LocalMap.classes() of grid_map, ring layout [N, X, Y, Z]
    yaw_rate_cmd: torch.Tensor | None = None         # [N] commanded yaw rate (C-H arc rollouts; None = straight)
    sent_cmds_H: torch.Tensor | None = None          # [N, J, 3] commands already sent, most recent first: vx_H, vy_H,
                                                     # yaw rate (in flight during the latency; None = held velocity)
    target_keepout_frac: torch.Tensor | None = None  # [N] in [0, 1] (docstring (c)); None = non-FINAL radius d_min_target_m


# ---- R6 (filter v2) geometry ------------------------------------------------------------------------------------------
def band_slabs(lmap, cls_ring: torch.Tensor, z_O: torch.Tensor, band_m: float):
    """Horizontal slabs [N, X, Y] (window order) of the map classes in the vertical band about z_O [N]: a column counts
    if any voxel whose box lies vertically closer than band_m to z_O has the class. Returns (occupied-or-stale-occupied,
    unknown-or-stale-free)."""
    from motar_vnext import local_map as LM
    c = lmap.window_order(cls_ring)
    v = lmap.cfg.voxel_m
    Z = c.shape[3]
    zc = lmap.cfg.z0_m + (torch.arange(Z, device=c.device, dtype=z_O.dtype) + 0.5) * v
    gap = ((zc[None, :] - z_O[:, None]).abs() - 0.5 * v).clamp(min=0.0)                    # [N, Z]
    band = (gap < band_m - 1e-6)[:, None, None, :]
    occ = (((c == LM.OCCUPIED) | (c == LM.STALE_OCCUPIED)) & band).any(-1)
    unk = (((c == LM.UNKNOWN) | (c == LM.STALE_FREE)) & band).any(-1)
    return occ, unk


def slab_distance(slabs, origin: torch.Tensor, voxel_m: float, pts_xy: torch.Tensor, cap_m: float, outside=None,
                  chunk: int = 2048):
    """Exact horizontal distance from points pts_xy [N, P, 2] to the nearest True cell (as an axis-aligned box) of each
    window-order slab [N, X, Y] in `slabs`; window corner at world voxel index origin [N, 2] (LocalMap.origin). Cells
    outside the window count as outside[i] (unknown -> True). Distances are capped at cap_m (no True cell closer).
    Exact difference norms, no cdist (TF32 pitfall). Returns a list of [N, P] tensors."""
    N, X, Y = slabs[0].shape
    dev = pts_xy.device
    outside = [False] * len(slabs) if outside is None else list(outside)
    R = int(math.ceil(cap_m / voxel_m - 1e-9))
    r = torch.arange(-R, R + 1, device=dev)
    ox, oy = torch.meshgrid(r, r, indexing="ij")
    ox, oy = ox.reshape(-1), oy.reshape(-1)
    gmin = torch.sqrt(((ox.abs() - 1).clamp(min=0) ** 2 + (oy.abs() - 1).clamp(min=0) ** 2).float()) * voxel_m
    keep = gmin < cap_m
    ox, oy = ox[keep], oy[keep]                                                               # [K]
    P = pts_xy.shape[1]
    flats = [s.reshape(N, -1) for s in slabs]
    outs = [torch.full((N, P), float(cap_m), device=dev, dtype=pts_xy.dtype) for _ in slabs]
    for c0 in range(0, P, chunk):
        sl = slice(c0, min(P, c0 + chunk))
        px, py = pts_xy[:, sl, 0], pts_xy[:, sl, 1]                                          # [N, p]
        ix = torch.floor(px / voxel_m).long()
        iy = torch.floor(py / voxel_m).long()
        cx = ix[..., None] + ox                                                               # [N, p, K]
        cy = iy[..., None] + oy
        wx = cx - origin[:, 0, None, None]
        wy = cy - origin[:, 1, None, None]
        inwin = (wx >= 0) & (wx < X) & (wy >= 0) & (wy < Y)
        lin = (wx.clamp(0, X - 1) * Y + wy.clamp(0, Y - 1)).reshape(N, -1)
        gx = ((px[..., None] - (cx.to(px.dtype) + 0.5) * voxel_m).abs() - 0.5 * voxel_m).clamp(min=0.0)
        gy = ((py[..., None] - (cy.to(py.dtype) + 0.5) * voxel_m).abs() - 0.5 * voxel_m).clamp(min=0.0)
        d = torch.sqrt(gx * gx + gy * gy)
        for k, fl in enumerate(flats):
            val = fl.gather(1, lin).reshape(d.shape)
            val = torch.where(inwin, val, torch.full_like(val, bool(outside[k])))
            dk = torch.where(val, d, torch.full_like(d, float(cap_m))).amin(-1)
            outs[k][:, sl] = dk.clamp(max=cap_m)
    return outs


def body_cells(lmap, p: torch.Tensor, r_m: float) -> torch.Tensor:
    """[N, X, Y] window-order columns whose centre lies within r_m (horizontal) of p [N, 3]: the vehicle's own body
    volume, where unseen space is exempt under free_sphere_mode 'voxel'."""
    v = lmap.cfg.voxel_m
    X, Y = lmap.cfg.dims[0], lmap.cfg.dims[1]
    ix = (lmap.origin[:, 0, None].to(p.dtype) + torch.arange(X, device=p.device, dtype=p.dtype)[None] + 0.5) * v
    iy = (lmap.origin[:, 1, None].to(p.dtype) + torch.arange(Y, device=p.device, dtype=p.dtype)[None] + 0.5) * v
    dx = ix - p[:, 0, None]
    dy = iy - p[:, 1, None]
    return (dx[:, :, None] ** 2 + dy[:, None, :] ** 2) <= r_m * r_m


def escape_candidates(N: int, cfg: FilterConfig, device=None) -> torch.Tensor:
    """[N, E, 2] fixed O-frame escape velocities: escape_dirs directions x escape_speeds."""
    ang = torch.arange(cfg.escape_dirs, device=device).float() * (2 * math.pi / cfg.escape_dirs)
    sp = torch.tensor(cfg.escape_speeds, device=device).float()
    e = torch.stack([torch.cos(ang), torch.sin(ang)], -1)[None, :, :] * sp[:, None, None]      # [S, D, 2]
    return e.reshape(1, -1, 2).expand(N, -1, -1)


def r6_select(cfg: FilterConfig, cand: torch.Tensor, v_des_xy: torch.Tensor, p0: torch.Tensor, d_occ0: torch.Tensor,
              pts_n: torch.Tensor, d_occ_n: torch.Tensor, d_unk_n: torch.Tensor, d_occ_e: torch.Tensor,
              p_lat: torch.Tensor, d_occ_lat: torch.Tensor, d_unk_lat: torch.Tensor,
              pts_k: torch.Tensor, d_occ_k: torch.Tensor, d_unk_k: torch.Tensor, extra_block: torch.Tensor | None = None,
              alternative_normal_ok=None, escape_target_block=None, target_escape=None):
    """The R6 candidate rule and selection (distances capped at soft_r_m).
    cand [N, C, 2] (index 0 = the request, last = brake); p0 [N, 3]; d_occ0 [N]: vehicle to the nearest occupied voxel.
    Normal rule: the standard rollout pts_n [N, C, M, 3] (latency, candidate for one control period, brake) with
    d_occ_n / d_unk_n [N, C, M] enters neither HARD nor SOFT.
    Escape rule (vehicle inside SOFT): the commanded straight path pts_k [N, C, K, 3] from the latency-predicted position
    p_lat [N, 3] (d_*_lat [N]) has a non-decreasing SOFT clearance (d_*_k [N, C, K]); the dynamic rollout of the
    candidate held for escape_hold_s (d_occ_e [N, C, M]) never enters HARD; speed <= escape_vmax_mps. Inside HARD
    (escape_in_hard) the HARD clearance along the path must be non-decreasing as well and the held rollout may not go
    deeper than now - escape_slack_m. target_escape (opt-in, target_escape_admission's dict; None = unchanged):
    candidates in its 'only' mask [C] are never normal / escape candidates; its 'ok' [N, C] candidates are used only
    when the selection would otherwise be the brake: then the one with the largest predicted separation 'sep' [N, C]
    is selected (reason ESCAPE). A feasible normal or escape candidate is never displaced (review r1 P1-1).
    Returns (idx [N], reason [N], details dict)."""
    N, C, M = d_occ_n.shape
    dev = cand.device
    cap = float(cfg.soft_r_m)

    def soft_clear(pts, d_occ, d_unk):
        if cfg.free_sphere_mode == "voxel":            # d_unk already excludes the body voxels (see _apply_r6)
            return torch.minimum(d_occ, d_unk)
        rel = (pts[..., :2] - p0[:, None, None, :2]).norm(dim=-1)
        return torch.minimum(d_occ, torch.where(rel <= cfg.free_sphere_r_m, torch.full_like(d_unk, cap), d_unk))

    c_soft0 = d_occ0                                     # the vehicle centre lies inside its own free sphere
    inside_hard = d_occ0 < cfg.hard_r_m
    inside_soft = c_soft0 < cfg.soft_r_m
    # normal rule
    c_n = soft_clear(pts_n, d_occ_n, d_unk_n)
    normal_ok = ~((d_occ_n < cfg.hard_r_m) | (c_n < cfg.soft_r_m)).any(-1)
    if alternative_normal_ok is not None:
        normal_ok = alternative_normal_ok
    # escape rule
    K = pts_k.shape[2]
    rel_lat = (p_lat[:, :2] - p0[:, :2]).norm(dim=-1)
    c_lat = torch.minimum(d_occ_lat, d_unk_lat if cfg.free_sphere_mode == "voxel" else
                          torch.where(rel_lat <= cfg.free_sphere_r_m, torch.full_like(d_unk_lat, cap), d_unk_lat))
    c_k = soft_clear(pts_k, d_occ_k, d_unk_k)
    seq_c = torch.cat([c_lat[:, None, None].expand(N, C, 1), c_k], -1).clamp(max=cap)        # [N, C, K + 1]
    seq_o = torch.cat([d_occ_lat[:, None, None].expand(N, C, 1), d_occ_k], -1).clamp(max=cap)
    eps = 1e-4
    mono_c = (seq_c[..., 1:] >= seq_c[..., :-1] - eps).all(-1)
    mono_o = (seq_o[..., 1:] >= seq_o[..., :-1] - eps).all(-1)
    never_hard = ~(d_occ_e < cfg.hard_r_m).any(-1) & ~(d_occ_k < cfg.hard_r_m).any(-1)
    not_deeper = d_occ_e.amin(-1) >= d_occ0[:, None] - cfg.escape_slack_m
    hard_ok = torch.where(inside_hard[:, None],
                          mono_o & not_deeper & torch.full_like(mono_o, bool(cfg.escape_in_hard)), never_hard)
    escape_ok = inside_soft[:, None] & mono_c & hard_ok & (cand.norm(dim=-1) <= cfg.escape_vmax_mps + 1e-6)
    if extra_block is not None:
        normal_ok = normal_ok & ~extra_block
        escape_ok = escape_ok & ~(extra_block if escape_target_block is None else escape_target_block)
    if target_escape is not None:               # the extra ring is admissible only as a target escape
        normal_ok = normal_ok & ~target_escape["only"][None, :]
        escape_ok = escape_ok & ~target_escape["only"][None, :]
    gain = seq_c[..., -1] - c_soft0[:, None].clamp(max=cap)
    is_brake = cand.norm(dim=-1) < 1e-6
    feasible = normal_ok | escape_ok                      # target escapes never compete with these (review r1 P1-1)
    feasible[:, -1] = True                               # brake is always executable; NO_FEASIBLE records its state
    cost = (cand - v_des_xy[:, None, :]).norm(dim=-1)
    cost = torch.where(feasible, cost, torch.full_like(cost, float("inf")))
    idx = cost.argmin(-1)
    ar = torch.arange(N, device=dev)
    # gains are measured on the clearance clamped at soft_r_m, so near the boundary the threshold shrinks with the gap
    gmin = torch.minimum(torch.full_like(c_soft0, cfg.escape_gain_min_m), 0.5 * (cap - c_soft0).clamp(min=0.0))
    eligible = escape_ok & ~is_brake & (gain > gmin[:, None]) & (gain > 1e-6)
    best = torch.where(eligible, gain, torch.full_like(gain, -float("inf"))).argmax(-1)
    override = inside_soft & is_brake[ar, idx] & eligible.any(-1)
    idx = torch.where(override, best, idx)
    if target_escape is not None:               # a target escape replaces a brake selection
        tok = target_escape["ok"]
        key = target_escape.get("key", target_escape["sep"])     # (d) known-first key when set
        best_t = torch.where(tok, key, torch.full_like(key, -float("inf"))).argmax(-1)
        override_t = is_brake[ar, idx] & tok.any(-1)
        idx = torch.where(override_t, best_t, idx)
    sel_normal = normal_ok[ar, idx]
    sel_brake = is_brake[ar, idx]
    reason = torch.full((N,), REASON_REDIRECTED, dtype=torch.long, device=dev)
    reason = torch.where((idx == 0) & sel_normal, torch.full_like(reason, REASON_NONE), reason)
    reason = torch.where(~sel_normal & ~sel_brake, torch.full_like(reason, REASON_ESCAPE), reason)
    reason = torch.where(sel_brake & ~((idx == 0) & sel_normal), torch.full_like(reason, REASON_BRAKE), reason)
    reason = torch.where(sel_brake & ~sel_normal, torch.full_like(reason, REASON_NO_FEASIBLE), reason)
    details = {"normal_ok": normal_ok, "escape_ok": escape_ok, "is_brake": is_brake, "gain": gain,
               "inside_soft": inside_soft, "inside_hard": inside_hard, "clear_soft0": c_soft0,
               "nonbrake_feasible": (normal_ok & ~is_brake).any(-1), "candidates": cand,
               "rollout_min_occ": d_occ_n.amin(-1)}
    if target_escape is not None:
        sel_t = target_escape["ok"][ar, idx] & ~sel_normal & ~escape_ok[ar, idx] & ~sel_brake
        details.update(target_threat=target_escape["threat"], target_escape_ok=target_escape["ok"],
                       target_escape_sel=sel_t)
    return idx, reason, details


def target_escape_admission(cfg: FilterConfig, x, cand: torch.Tensor, only: torch.Tensor, pts_n: torch.Tensor,
                            pts_e: torch.Tensor, d_occ_n: torch.Tensor, d_occ_e: torch.Tensor) -> dict:
    """Opt-in target escape (target_escape_priority; module docstring "Opt-in fixes", (b)). Reads only FilterInputs
    (vehicle estimate, map distances, and the target state the caller supplied: the track in deployment).
    threat [N]: the keep-out is active for the env (target_active), the target's own velocity component toward the
    vehicle exceeds target_escape_closing_mps, and the brake continuation comes within the FINAL floor
    (final_keepout_m + 2 sigma) of the constant-velocity target prediction inside the horizon.
    ok [N, C]: threat, not the brake, speed <= target_escape_vmax_mps, the standard and escape-hold rollouts both stay
    clear of SOFT around OCCUPIED (so HARD vetoes; unknown space is not checked: it is the space the escape must
    enter), and the minimum predicted separation on the escape-hold rollout (the candidate held escape_hold_s, then
    brake; the same continuation that is checked against OCCUPIED) beats braking's (standard rollout of the zero
    command) by target_escape_gain_m.
    sep [N, C]: that minimum separation (the selection key). No ground-truth field of FilterInputs is read."""
    N, C, M = d_occ_n.shape
    dev = cand.device
    tt = (torch.arange(M, device=dev, dtype=x.p.dtype) + 1) * cfg.check_dt_s
    tp = x.target_p[:, None, None, :] + x.target_v[:, None, None, :] * tt[None, None, :, None]
    sep_n = (pts_n - tp).norm(dim=-1)                                                         # [N, C, M]
    sep_e = (pts_e - tp).norm(dim=-1)
    floor = cfg.final_keepout_m + 2.0 * x.target_sigma
    rel = x.p[:, :2] - x.target_p[:, :2]
    approach = (x.target_v[:, :2] * rel).sum(-1) / rel.norm(dim=-1).clamp(min=1e-6)
    brake_min = sep_n[:, -1].amin(-1)                                                          # brake = last candidate
    threat = x.target_active & (approach > cfg.target_escape_closing_mps) & (brake_min < floor)
    sep = sep_e.amin(-1)                    # the escape continuation (held escape_hold_s, then brake), as checked
    speed = cand.norm(dim=-1)
    occ_clear = (d_occ_n >= cfg.soft_r_m - 1e-6).all(-1) & (d_occ_e >= cfg.soft_r_m - 1e-6).all(-1)
    ok = threat[:, None] & occ_clear & (speed > 1e-6) & (speed <= cfg.target_escape_vmax_mps + 1e-6) \
        & (sep > brake_min[:, None] + cfg.target_escape_gain_m)
    return {"ok": ok, "sep": sep, "threat": threat, "only": only}


def apply(cfg: FilterConfig, x: FilterInputs):
    """Returns v_out [N, 3] (vz = 0, ALT_HOLD), info dict (intervention_mps, reason, feasible_share)."""
    if cfg.level not in LEVELS:
        raise ValueError("unknown filter level %r" % cfg.level)
    N = x.p.shape[0]
    dev = x.p.device
    v_des_xy = x.v_des[:, :2]
    lvl = cfg.level
    yr = x.yaw_rate_cmd if cfg.arc_rollouts else None
    info = {}
    nonbrake_feasible = torch.ones(N, dtype=torch.bool, device=dev)
    if lvl == "OFF":                     # filter-OFF arm (user rule 2026-11-25): command passes unchanged
        out_xy = v_des_xy.clone()
        reason = torch.full((N,), REASON_NONE, dtype=torch.long, device=dev)
        feas_share = torch.ones(N, device=dev)
    elif lvl in R6_LEVELS:
        out_xy, reason, feas_share, det = _apply_r6(cfg, x, v_des_xy)
        nonbrake_feasible = det["nonbrake_feasible"]
        info["r6"] = det
    elif lvl in ("S0", "S0b"):
        SG = _speed_governor_module()
        gcfg = SG.SpeedGovernorConfig(mode="riskcap" if lvl == "S0" else "stopcap",
                                      fixed_cap_mps=cfg.fixed_cap_mps, free_speed_cap_mps=cfg.free_speed_cap_mps,
                                      path_half_width_m=cfg.path_half_width_m, hard_margin_m=cfg.hard_margin_m,
                                      slow_distance_m=cfg.slow_distance_m, release_distance_m=cfg.release_distance_m,
                                      brake_mps2=cfg.brake_mps2, reaction_s=cfg.reaction_s)
        clr = x.corridor_clearance if x.corridor_clearance is not None else torch.full((N,), 20.0, device=dev)
        out_xy, _ = SG.apply_speed_governor(v_des_xy, clr, gcfg)
        out_xy = blind_cap(out_xy, x.yaw, x.half_fov, cfg.blind_mps)
        reason = torch.where((out_xy - v_des_xy).norm(dim=-1) > 1e-6, REASON_SCALED, REASON_NONE)
        feas_share = torch.ones(N, device=dev)
    else:
        cand = candidate_set(v_des_xy, cfg)                                       # [N, C, 2]
        if lvl in ("R1",):
            pts = straight_corridor_points(x.p, cand, cfg)
        elif lvl == "ORACLE":
            pts = None
        else:
            pts = rollout_points(x.p, x.v, cand, cfg, yaw_rate=yr, inflight=inflight_of(cfg, x, cfg.latency_s))
        if lvl == "ORACLE":
            from motar_vnext.scene import exact_surface_distance as nearest_surface_distance
            pts = rollout_points(x.p, x.v, cand, cfg, latency_s=x.oracle_latency_s, yaw_rate=yr,
                                 inflight=inflight_of(cfg, x, x.oracle_latency_s))             # true per-env delay
            C, M = pts.shape[1], pts.shape[2]
            d = nearest_surface_distance(x.oracle_scene, pts.reshape(N, C * M, 3),cap_m=cfg.vehicle_r_m+.02).reshape(N, C, M)
            blocked = (d < cfg.vehicle_r_m + 0.02).any(-1)
        else:
            grid = {"R1": x.frame_blocked, "R2": x.frame_blocked, "R3": x.frame_blocked_invalid,
                    "R4": x.memory_blocked, "R5": x.memory_blocked}[lvl]
            C, M = pts.shape[1], pts.shape[2]
            hit = x.grid_map.window_lookup(grid, pts.reshape(N, C * M, 3)).reshape(N, C, M)
            blocked = hit.any(-1)
        if lvl == "R5" and x.target_p is not None:
            brake_bad = blocked | target_keepout_blocked(cfg, x, cand, pts)
            if cfg.target_keepout_rollout in ("hold", "either"):
                ph = continuation_points(cfg, x, cand, cfg.horizon_s)
                hh = x.grid_map.window_lookup(grid, ph.reshape(N, -1, 3)).reshape(N, C, M).any(-1)
                hold_bad = hh | target_keepout_blocked(cfg, x, cand, ph)
                blocked = hold_bad if cfg.target_keepout_rollout == "hold" else brake_bad & hold_bad
            else:
                blocked = brake_bad
        feasible = ~blocked
        feasible[:, -1] = True   # brake is always executable; whether it is safe is recorded as NO_FEASIBLE
        cost = (cand - v_des_xy[:, None, :]).norm(dim=-1)
        cost = torch.where(feasible, cost, torch.full_like(cost, float("inf")))
        idx = cost.argmin(-1)
        out_xy = cand[torch.arange(N, device=dev), idx]
        if lvl in ("R1", "R2", "R3"):
            out_xy = blind_cap(out_xy, x.yaw, x.half_fov, cfg.blind_mps)
        brake_unsafe = blocked[:, -1]
        reason = torch.where(idx == 0, REASON_NONE, REASON_REDIRECTED)
        reason = torch.where(idx == cand.shape[1] - 1, REASON_BRAKE, reason)
        reason = torch.where((idx == cand.shape[1] - 1) & brake_unsafe, REASON_NO_FEASIBLE, reason)
        feas_share = feasible[:, :-1].float().mean(-1)
        nonbrake_feasible = (feasible & (cand.norm(dim=-1) > 1e-6))[:, :-1].any(-1)
    v_out = torch.zeros_like(x.v_des)
    v_out[:, :2] = out_xy
    info["intervention_mps"] = (out_xy - v_des_xy).norm(dim=-1)
    info["reason"] = reason
    info["feasible_share"] = feas_share
    info["nonbrake_feasible"] = nonbrake_feasible     # F reports a feasible non-brake candidate (D's RECOVER exit)
    return v_out, info


def _apply_r6(cfg: FilterConfig, x: FilterInputs, v_des_xy: torch.Tensor):
    """R6 / R6_ORACLE (see the module docstring). Returns (out_xy, reason, feasible_share, details)."""
    N = x.p.shape[0]
    dev = x.p.device
    te_ring = bool(cfg.target_escape_priority)  # the ring whenever the flag is set (equal shapes in mixed batches)
    te_on = te_ring and cfg.r6_target_keepout and x.target_p is not None
    parts = [candidate_set(v_des_xy, cfg)[:, :-1], escape_candidates(N, cfg, dev)]
    if te_ring:                                # (opt-in) target-escape ring, admissible only as a target escape
        parts.append(escape_candidates(N, replace(cfg, escape_speeds=cfg.target_escape_speeds), dev))
    cand = torch.cat(parts + [torch.zeros(N, 1, 2, device=dev)], 1)                           # brake stays last
    C = cand.shape[1]
    lat = x.oracle_latency_s if cfg.level in TRUE_DELAY_LEVELS else cfg.latency_s
    lat_t = _as_env(lat, N, x.p)
    yr = x.yaw_rate_cmd if cfg.arc_rollouts else None
    infl = inflight_of(cfg, x, lat)            # deployable: the latency budget latency_s; oracles: the true delay
    pts_n = rollout_points(x.p, x.v, cand, cfg, latency_s=lat, yaw_rate=yr, inflight=infl)    # [N, C, M, 3]
    pts_e = rollout_points(x.p, x.v, cand, replace(cfg, control_period_s=cfg.escape_hold_s), latency_s=lat, yaw_rate=yr,
                           inflight=infl)
    M = pts_n.shape[2]
    use_hold = cfg.r6_target_keepout and x.target_p is not None and cfg.target_keepout_rollout in ("hold", "either")
    pts_h = continuation_points(cfg, x, cand, cfg.horizon_s) if use_hold else pts_n
    # commanded path from the latency-predicted position (escape direction test); an arc under C-H
    K = max(1, int(round(cfg.escape_hold_s / cfg.check_dt_s)))
    tk = (torch.arange(K, device=dev, dtype=x.p.dtype) + 1) * cfg.check_dt_s
    p_lat = x.p.clone()
    if infl is not None:                       # the in-flight segment is the same for every candidate
        lat_t = infl["n"].to(x.p.dtype) * cfg.cmd_period_s
        kl = (torch.round(lat_t / cfg.check_dt_s).long() - 1).clamp(min=0, max=M - 1)
        ar_ = torch.arange(N, device=dev)
        p_lat[:, :2] = torch.where((lat_t > 0)[:, None], pts_n[ar_, 0, kl, :2], x.p[:, :2])
        if yr is None:
            pk_xy = p_lat[:, None, None, :2] + cand[:, :, None, :] * tk[None, None, :, None]
        else:
            r = _as_env(yr, N, x.p)
            J = infl["cmds"].shape[1]
            jm = (torch.arange(J, device=dev)[None, :] < infl["n"][:, None]).to(x.p.dtype)
            dpsi_lat = (infl["cmds"][:, :, 2] * jm).sum(-1) * cfg.cmd_period_s
            c_lat = _rot(cand, dpsi_lat[:, None])
            pk_xy = p_lat[:, None, None, :2] + rot_integral(c_lat[:, :, None, :], r[:, None, None], tk[None, None, :])
    elif yr is None:
        p_lat[:, :2] = x.p[:, :2] + x.v[:, :2] * lat_t[:, None]
        pk_xy = p_lat[:, None, None, :2] + cand[:, :, None, :] * tk[None, None, :, None]      # [N, C, K, 2]
    else:
        r = _as_env(yr, N, x.p)
        p_lat[:, :2] = x.p[:, :2] + rot_integral(x.v[:, :2], r, lat_t)
        c_lat = _rot(cand, (r * lat_t)[:, None])                                               # command at t_lat
        pk_xy = p_lat[:, None, None, :2] + rot_integral(c_lat[:, :, None, :], r[:, None, None], tk[None, None, :])
    pts_k = torch.cat([pk_xy, x.p[:, None, None, 2:3].expand(N, C, K, 1)], -1)
    cap = float(cfg.soft_r_m)
    allp = torch.cat([x.p[:, None, :], p_lat[:, None, :], pts_n.reshape(N, C * M, 3), pts_e.reshape(N, C * M, 3),
                      pts_k.reshape(N, C * K, 3), pts_h.reshape(N, C * M, 3)], 1)
    if cfg.level == "R6_ORACLE":
        from motar_vnext.scene import exact_surface_distance as nearest_surface_distance
        d_o = nearest_surface_distance(x.oracle_scene, allp,cap_m=cap)
        d_u = torch.full_like(d_o, cap)                                                       # no unknown space
    else:
        lm = x.grid_map
        occ, unk = band_slabs(lm, x.map_classes, x.p[:, 2], cfg.inflate_z_m)
        if cfg.free_sphere_mode == "voxel":            # exempt only the body voxels (centre within r of p now)
            unk = unk & ~body_cells(lm, x.p, cfg.free_sphere_r_m)
        d_o, d_u = slab_distance([occ, unk], lm.origin, lm.cfg.voxel_m, allp[..., :2], cap, outside=(False, True))
        if cfg.free_sphere_mode == "voxel":
            # a point need not be farther from unknown space than the vehicle already is (else the zero command at rest
            # beside unseen / stale space would be NO_FEASIBLE): effective distance shifted so that now = soft_r_m
            shift = (cap - d_u[:, 0]).clamp(min=0.0)
            d_u = (d_u + shift[:, None]).clamp(max=cap)
    i0, i1, i2, i3 = 2, 2 + C * M, 2 + 2 * C * M, 2 + 2 * C * M + C * K
    d_occ0, d_occ_lat, d_unk_lat = d_o[:, 0], d_o[:, 1], d_u[:, 1]
    d_occ_n, d_unk_n = d_o[:, i0:i1].reshape(N, C, M), d_u[:, i0:i1].reshape(N, C, M)
    d_occ_e = d_o[:, i1:i2].reshape(N, C, M)
    d_occ_k, d_unk_k = d_o[:, i2:i3].reshape(N, C, K), d_u[:, i2:i3].reshape(N, C, K)
    extra = escape_extra = alternative = None
    if cfg.r6_target_keepout and x.target_p is not None:
        extra = target_keepout_blocked(cfg, x, cand, pts_n)
        escape_extra = target_keepout_blocked(cfg, x, cand, pts_e)
        if use_hold:
            oh, uh = d_o[:, i3:].reshape(N, C, M), d_u[:, i3:].reshape(N, C, M)
            if cfg.free_sphere_mode == "point":
                uh = torch.where((pts_h[..., :2] - x.p[:, None, None, :2]).norm(dim=-1) <= cfg.free_sphere_r_m,
                                 torch.full_like(uh, cap), uh)
            alternative = ~((oh < cfg.hard_r_m) | (torch.minimum(oh, uh) < cfg.soft_r_m)).any(-1)
            alternative &= ~target_keepout_blocked(cfg, x, cand, pts_h)
            if cfg.target_keepout_rollout == "hold":
                extra = torch.ones_like(extra)
            # alternative already combines obstacle and target checks; keep it out of brake mask.
            brake_ok = ~((d_occ_n < cfg.hard_r_m) | (torch.minimum(d_occ_n, d_unk_n) < cap)).any(-1) & ~extra
            if cfg.free_sphere_mode == "point":
                un = torch.where((pts_n[..., :2] - x.p[:, None, None, :2]).norm(dim=-1) <= cfg.free_sphere_r_m,
                                 torch.full_like(d_unk_n, cap), d_unk_n)
                brake_ok = ~((d_occ_n < cfg.hard_r_m) | (torch.minimum(d_occ_n, un) < cap)).any(-1) & ~extra
            alternative = alternative | brake_ok
            extra = torch.zeros_like(extra)
    te = None
    if te_ring:
        only = torch.zeros(C, dtype=torch.bool, device=dev)
        only[C - 1 - cfg.escape_dirs * len(cfg.target_escape_speeds):C - 1] = True
        if te_on:
            te = target_escape_admission(cfg, x, cand, only, pts_n, pts_e, d_occ_n, d_occ_e)
            if cfg.target_escape_known_first and cfg.level != "R6_ORACLE":
                # (d): escape-hold points outside SOFT unknown (shifted d_u, as the standard check) rank first;
                # separations are far below 100 m, so the key orders by (known, separation)
                known = (d_u[:, i1:i2].reshape(N, C, M) >= cap - 1e-6).all(-1)
                te["key"] = te["sep"] + 100.0 * known.to(te["sep"].dtype)
        else:                                  # no keep-out / no target: nothing is admitted
            z = torch.zeros(N, C, dtype=torch.bool, device=dev)
            te = {"ok": z, "sep": torch.zeros(N, C, device=dev, dtype=x.p.dtype), "only": only,
                  "threat": torch.zeros(N, dtype=torch.bool, device=dev)}
    idx, reason, det = r6_select(cfg, cand, v_des_xy, x.p, d_occ0, pts_n, d_occ_n, d_unk_n, d_occ_e, p_lat, d_occ_lat,
                                 d_unk_lat, pts_k, d_occ_k, d_unk_k, extra_block=extra,
                                 alternative_normal_ok=alternative, escape_target_block=escape_extra, target_escape=te)
    out_xy = cand[torch.arange(N, device=dev), idx]
    feas = det["normal_ok"] | det["escape_ok"]
    if te is not None:                         # share over the standard set (the ring is never normal / escape)
        feas = torch.cat([feas[:, :-1][:, ~te["only"][:-1]], feas[:, -1:]], 1)
    if DG.SINK is not None:                    # opt-in diagnosis (diag.py); read-only, default OFF
        _r6_diag(cfg, x, cand, idx, reason, det, pts_n, pts_h, d_o, d_u, d_occ_n, d_unk_n, i3, use_hold,
                 occ_slab=None if cfg.level == "R6_ORACLE" else (occ, x.grid_map.origin, x.grid_map.cfg.voxel_m),
                 unk_slab=None if cfg.level == "R6_ORACLE" else unk)
    return out_xy, reason, feas[:, :-1].float().mean(-1), det


def nearest_occupied_cell(slab, origin, voxel_m, pts_xy, cap_m):
    """Diagnosis helper (diag.SINK only): for points pts_xy [N, P, 2], the exact horizontal distance to the nearest True
    cell box of the window-order slab [N, X, Y] within cap_m (same arithmetic as slab_distance) and that cell's centre
    [N, P, 2] (NaN when no cell is within cap_m). Cells outside the window count as empty."""
    N, X, Y = slab.shape
    dev = pts_xy.device
    R = int(math.ceil(cap_m / voxel_m - 1e-9))
    r = torch.arange(-R, R + 1, device=dev)
    ox, oy = torch.meshgrid(r, r, indexing="ij")
    ox, oy = ox.reshape(-1), oy.reshape(-1)
    px, py = pts_xy[..., 0], pts_xy[..., 1]
    cx = torch.floor(px / voxel_m).long()[..., None] + ox
    cy = torch.floor(py / voxel_m).long()[..., None] + oy
    wx, wy = cx - origin[:, 0, None, None], cy - origin[:, 1, None, None]
    inwin = (wx >= 0) & (wx < X) & (wy >= 0) & (wy < Y)
    lin = (wx.clamp(0, X - 1) * Y + wy.clamp(0, Y - 1)).reshape(N, -1)
    val = slab.reshape(N, -1).gather(1, lin).reshape(cx.shape) & inwin
    gx = ((px[..., None] - (cx.to(px.dtype) + 0.5) * voxel_m).abs() - 0.5 * voxel_m).clamp(min=0.0)
    gy = ((py[..., None] - (cy.to(py.dtype) + 0.5) * voxel_m).abs() - 0.5 * voxel_m).clamp(min=0.0)
    d = torch.where(val, torch.sqrt(gx * gx + gy * gy), torch.full_like(gx, float("inf")))
    dmin, k = d.min(-1)
    cell = torch.stack([(cx.gather(-1, k[..., None])[..., 0].to(px.dtype) + 0.5) * voxel_m,
                        (cy.gather(-1, k[..., None])[..., 0].to(py.dtype) + 0.5) * voxel_m], -1)
    ok = dmin <= cap_m
    cell = torch.where(ok[..., None], cell, torch.full_like(cell, float("nan")))
    return dmin.clamp(max=cap_m), cell


def _unknown_kind_slabs(lmap, cls_ring, z_O, band_m, unk):
    """Diagnosis helper: the unknown slab split into never-observed (UNKNOWN, n_obs == 0), uncertain (UNKNOWN, n_obs >
    0) and stale-free (STALE_FREE) columns, each restricted to the given unknown slab (window order)."""
    from motar_vnext import local_map as LM
    c = lmap.window_order(cls_ring)
    n = lmap.window_order(lmap.n_obs)
    v = lmap.cfg.voxel_m
    Z = c.shape[3]
    zc = lmap.cfg.z0_m + (torch.arange(Z, device=c.device, dtype=z_O.dtype) + 0.5) * v
    band = ((((zc[None, :] - z_O[:, None]).abs() - 0.5 * v).clamp(min=0.0)) < band_m - 1e-6)[:, None, None, :]
    never = (((c == LM.UNKNOWN) & (n == 0)) & band).any(-1) & unk
    uncertain = (((c == LM.UNKNOWN) & (n > 0)) & band).any(-1) & unk
    stale = ((c == LM.STALE_FREE) & band).any(-1) & unk
    return never, uncertain, stale


def _r6_diag(cfg, x, cand, idx, reason, det, pts_n, pts_h, d_o, d_u, d_occ_n, d_unk_n, i3, use_hold, occ_slab=None,
             unk_slab=None):
    """Emit the R6 rule's components per candidate [N, C] (diag.SINK only; changes nothing). Standard rollout:
    hard (occupied < hard_r_m), soft_occ (occupied < soft_r_m), soft_unk (unknown < soft_r_m, after the free-sphere
    exemption), tgt (target keep-out). Hold continuation (use_hold): hold_occ, hold_unk, hold_tgt. A candidate is
    normal_ok iff (hold continuation clear of all three) or (standard rollout clear of all four), as in _apply_r6."""
    N, C, M = d_occ_n.shape
    cap = float(cfg.soft_r_m)
    soft = cfg.soft_r_m
    un = d_unk_n
    if cfg.free_sphere_mode == "point":
        un = torch.where((pts_n[..., :2] - x.p[:, None, None, :2]).norm(dim=-1) <= cfg.free_sphere_r_m,
                         torch.full_like(d_unk_n, cap), d_unk_n)
    zeros = torch.zeros(N, C, dtype=torch.bool, device=cand.device)
    keep = cfg.r6_target_keepout and x.target_p is not None
    tgt = target_keepout_blocked(cfg, x, cand, pts_n) if keep else zeros
    hold_occ = hold_unk = hold_tgt = zeros
    if use_hold:
        oh, uh = d_o[:, i3:].reshape(N, C, M), d_u[:, i3:].reshape(N, C, M)
        if cfg.free_sphere_mode == "point":
            uh = torch.where((pts_h[..., :2] - x.p[:, None, None, :2]).norm(dim=-1) <= cfg.free_sphere_r_m,
                             torch.full_like(uh, cap), uh)
        hold_occ = ((oh < cfg.hard_r_m) | (oh < soft)).any(-1)
        hold_unk = (uh < soft).any(-1)
        hold_tgt = target_keepout_blocked(cfg, x, cand, pts_h)
    tp = x.target_p if x.target_p is not None else torch.zeros_like(x.p)
    blk = {}
    if occ_slab is not None:                   # nearest occupied cell to the request candidate's rollouts (index 0)
        slab, origin, voxel_m = occ_slab
        q = torch.cat([pts_n[:, 0, :, :2], pts_h[:, 0, :, :2]], 1)                            # [N, 2M, 2]
        dq, cq = nearest_occupied_cell(slab, origin, voxel_m, q, cap)
        j = dq.argmin(-1)
        ar = torch.arange(q.shape[0], device=q.device)
        blk = dict(blk_dist=dq[ar, j], blk_cell_xy=cq[ar, j], blk_point_xy=q[ar, j], blk_on_hold=j >= pts_n.shape[2])
        if unk_slab is not None:               # nearest unknown cell (the slab F used, body cells exempt) and its kind
            du, cu = nearest_occupied_cell(unk_slab, origin, voxel_m, q, cap)
            ju = du.argmin(-1)
            blk.update(ublk_dist=du[ar, ju], ublk_cell_xy=cu[ar, ju], ublk_on_hold=ju >= pts_n.shape[2])
            for name, sl in zip(("never", "uncertain", "stale"),
                                _unknown_kind_slabs(x.grid_map, x.map_classes, x.p[:, 2], cfg.inflate_z_m, unk_slab)):
                dk, _ = nearest_occupied_cell(sl, origin, voxel_m, q, cap)
                blk["ublk_%s_dist" % name] = dk.amin(-1)
    DG.emit("r6", **blk, idx=idx, reason=reason, cand=cand, normal_ok=det["normal_ok"], escape_ok=det["escape_ok"],
            inside_soft=det["inside_soft"], inside_hard=det["inside_hard"], d_occ0=d_o[:, 0], d_unk0=d_u[:, 0],
            hard=(d_occ_n < cfg.hard_r_m).any(-1), soft_occ=(d_occ_n < soft).any(-1), soft_unk=(un < soft).any(-1),
            tgt=tgt, hold_occ=hold_occ, hold_unk=hold_unk, hold_tgt=hold_tgt, use_hold=bool(use_hold),
            min_occ_n=d_occ_n.amin(-1), min_unk_n=un.amin(-1), target_active=x.target_active,
            final_approach=x.final_approach, target_p=tp, target_sigma=x.target_sigma)


def teacher_filter_config(fcfg: FilterConfig) -> FilterConfig:
    """The privileged teacher's expert F derived from the pipeline's F (R6 with the target keep-out). With
    fcfg.teacher_safety_fixes (default, D-2026-12-05-2) the expert also uses the first-order brake model and the target
    escape priority; otherwise it is exactly the pre-2026-12-05 expert."""
    extra = {"brake_model": "first_order", "target_escape_priority": True} if fcfg.teacher_safety_fixes else {}
    return replace(fcfg, level="R6", r6_target_keepout=True, **extra)
