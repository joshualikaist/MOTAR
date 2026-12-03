"""vNext C-plan training environment for Isaac Gym (Isaac port stage 3, docs/evidence/vnext_2026-11-30/07_isaac_port_plan.md;
spec docs/plans/vnext_design_spec_2026-11-30.md section 21; decisions D-2026-11-30-2..7, D-2026-12-01-2, D-2026-12-01-3).

A runtime wrapper, like navrl_cams2.py / navrl_camsafe.py: NavRLTask (navrl_task.py) stays byte-unchanged and six of its
methods are wrapped or replaced on the class by `install_task` (tools/vnext_entry.py, before runner.py builds the task):

  transform_action_to_command (wrapped)  decision time, as on the vehicle (policy -> F -> gateway -> PX4 delay):
      policy action -> heading-frame velocity (x, y) * MAX_VELOCITY with the norm capped at MAX_VELOCITY, yaw rate *
      YAW_RATE_MAX -> VNextPipeline.command() with this step's PipelineStep (the non-learned D/F layer: STOP-HOLD latch,
      D's start-up SCAN, caps, safety filter F with its latency rollout) -> the filtered heading-frame command enters the
      delay buffer U{DELAY_MIN, DELAY_MAX} -> the delayed command, re-expressed as an action, goes into the original
      controller (Lee + altitude PI), which applies it in the vehicle frame of the CURRENT yaw (convention C-H: the
      gateway re-rotates the heading-frame command with the latest yaw at every send). Same order as bench.run_batch.
  compute_state_reward_and_terminations (wrapped)  the original runs first (its swept target test, with
      success_radius = 0.40 m, is part of the CONTACT test); then OutcomeTracker (spec 21.1, GT target visibility) and
      RewardComputer (spec 21.9) overwrite rewards and terminations. TIMEOUT stays the task's truncation (rl_games
      bootstraps it through infos["time_outs"]). The reward's filter term is F's own change, |u_f_in - u_f_out| from
      VNextPipeline.command() (2026-12-01, B0 preregistration section 14 item 1); D's overrides (start-up scan,
      STOP-HOLD latch, RECOVER / HOLD) are not penalised. The smoothness term uses the final decided command.
  reset_idx (wrapped)  the original (TF32 off around it: its spawn test uses torch.cdist), then the pipeline reset (fresh
      map, belief without the start cell, empty track, D in SCAN when VNEXT_SCAN=1 and not VNEXT_TEST_NOSCAN), outcome
      / reward state, delay buffer and per-episode draws (delay, detector range scale, renderer mount pitch, target yaw,
      mask pointer, drift; E1: drift rate and direction, the VIO origin).
  _sample_general_target (wrapped)  placement: with probability VNEXT_START_OBSERVE_FRAC the target starts in view in the
      OBSERVE band (2.0-3.5 m, bearing within HFOV/2 - 10 deg, clear line of sight; the track is then confirmed by the
      normal detector-emulator path, nothing is injected); otherwise hidden placement (bench._place_target rule):
      among 32 candidates at 5-15 m, the first whose line of sight from the start camera is blocked by a bar (exact
      segment-vs-box test), else one outside the start FOV, else any clear one. The original sampler's goal is the
      fallback when no candidate is clear.
  process_obs_for_task (replaced)  body-fixed depth render of the active bars, the floor and the oriented target box
      (torch reference: vnext_warp_render.render_reference in float32 after an exact far-plane cull; VNEXT_WARP=1: the
      Warp kernel) -> depth model (+ optional measured invalid masks) -> detector_emulator.emulate() ->
      VNextPipeline.step() -> actor observation (obs_builder schema, map crop by `map_crop_isaac`) and the critic state.
  add_static_safety_reward (replaced)  no-op (the LiDAR term is not part of the vNext reward).

Environment decisions (parent, 2026-12-01; the preregistrations cite them): F acts before the delay buffer at decision
time with its latency rollout; F = R6 with the target keep-out ON (R5 radii: 2.0 m outside FINAL, 0.52 m about the
estimate in FINAL), R6 free sphere 0.20 m, start-up scan on; planner A's reach-grid free sphere 0.20 m (D-2026-12-01-2);
yaw-rate cap 1.5708 rad/s; optional OBSERVE-band start fraction; target = oriented box 0.30 x 0.30 x 0.10 m (random yaw
per episode; the detector's range reference width stays 0.191 m); measured-mask pooling rule exposed, default 'centre'
(the 78 x 58 invalid share closest to the library's native share: 14.52 % vs 14.48 %; 'all' 7.74 %, 'any' 23.22 %).
2026-12-01 (B0 results review): the track's measurement covariance is ray-aligned by default (VNEXT_TRACK_MEAS=ray,
pipeline track_meas_model; B0 ran the isotropic model, under which the actor's track_corr_xy is exactly 0 by
construction); 'iso' reproduces B0. OUT_OF_BOUNDS records which bound it violated (task._vnext_oob_bound bit mask 1 x/y
arena edge, 2 z low, 4 z high; per-bound counts in the [vnext] line).
2026-12-04 (D-2026-12-04-2): contact (the task's swept test or centre distance <= 0.40 m) is reported, not an outcome:
it neither terminates the episode nor marks it crashed, and it pays no terminal reward. outcome_reward.ContactRecorder
keeps the per-episode record (task._vnext_contact_steps / _vnext_contact_onsets / _vnext_contact_first_by per env,
attribution from the closing-speed components on the line of sight of the previous judged step) and the [vnext] line
counts ended episodes with contact and their first-onset attribution ("contact_flag ..."). The SUCCESS hold uses the
relative-speed limit 0.30 m/s (OutcomeConfig default). D-2026-12-04-3: centre distance <= 0.30 m (point test, plus the
swept relative segment since the previous judged step; OutcomeConfig.target_collision_r_m, provisional) is the
TARGET_COLLISION failure: terminal, crashed_now, judged right after CRASH.

GT isolation (AGENTS.md observation contract, spec 21.2): ground truth enters the deployable path only through the
rendered depth image (the target box is a surface like any other) and `emulate()`'s DetectorOutput. The renderer's
target-hit kind is private (evaluation and the T-GT3 'sensed' record only). Everything after the `post_emulator_hook`
point in `VNextRuntime.observe` reads only the depth frame, the detector output and the ego estimate
(tests/test_vnext_isaac_wrapper.py T-GT2).

Frames: the pipeline's O frame is the env's arena-centred frame, p_O = p_world - centre(env bounds) in x, y (z unchanged,
floor at z = 0): PresenceBelief / OccluderMap2D assume an arena centred on O's origin. Rendering, the detector emulator
and every GT test run in Isaac's world coordinates; only translations separate the two.
Ego estimate: VNEXT_DRIFT=off (default) gives the pipeline the true pose (plus the optional VNEXT_DRIFT_MPS random walk);
VNEXT_DRIFT=e1 (2026-12-01, for C1) gives it X1's E1 estimate (EgoDriftE1: drift 0.2-0.7 % of the distance travelled
along a per-episode horizontal direction, yaw walk 1 deg / sqrt(min), no jumps), i.e. the true pose transformed about
the episode start. The map, belief, track, D and F then live in the estimated frame; the reward's GT gates that compare
with the track (first detection) and the map query ahead of the vehicle use the GT target / velocity transformed into the
same estimated frame. Commands are heading-frame (C-H), so the yaw error does not rotate the executed command.

Map M-c (D-2026-12-01-3, 0.20 m voxels 64 x 64 x 12) and the actor map crop: obs_builder.map_crop is tuned for 0.10 m
voxels (3 height samples spaced by the voxel size). `map_crop_isaac` keeps the schema (2 x 32 x 32 at 0.20 m, +-3.2 m,
2 x 2 sub-samples per cell so every 0.20 m voxel column inside the crop is sampled at any heading) and samples the height
band z_est +- MAP_Z_HALF_M (0.15 m) at ceil(0.30 / voxel) + 1 evenly spaced heights, i.e. exactly the voxel layers that
intersect the designed band (with 0.20 m voxels: 2 or 3 layers). The crop covers half of the +-6.4 m window; the sub-goal
(planner A on the whole map) carries the longer range. Remaining voxel-rounded path: pipeline.blocked_grid (E_A's reach
grid, the sub-goal) dilates by ceil(0.30 / 0.20) = 2 voxels = 0.40 m at M-c; F at R6 uses exact distances.

Time: one global clock t (step count x dt) for all envs; the pipeline only uses differences and -1e9 sentinels, so a
per-env episode start needs no clock reset. Float32 time stamps lose resolution as t grows (about 1 ms at 1e4 s, i.e.
~3,100 epochs at horizon 32): mode timeouts compared with TIME_EPS = 1e-4 s may then flip by one 0.1 s step (open item).

Moving target (2026-12-02, D-2026-12-01-5): the target is a cooperative quadrotor at a speed U[1.0, 1.5] m/s per episode
flying collision-free routes of the NavRL GT route planner (motar_vnext.moving_target.GTRouteTarget on the bars' exact
AABBs, the same code the CPU bench runs). The wrapper owns the target motion: NavRLTask's own target motion stays off
(NAVRL_TARGET_SPEED_FINAL=0, NAVRL_TARGET_ROUTE_MODE off; its route mode needs the physical 6-DoF target and a ref5in
pursuer), and `command()` advances the target one control step and writes task.target_position / target_vel_w BEFORE the
physics step, as the task's own _advance_target does (both agents move in the same interval; the task's swept capture
test, i.e. the CONTACT test, is in the target's frame). Placements also require a route-safe start (_clear). The outcome
stop test uses the relative speed |v - v_target| and the critic the true target velocity. GT obstacles and the target
state are simulation side only (they move the target); nothing reaches the actor. Our horizontal maximum is 2.0 m/s
(NAVRL_MAX_VELOCITY: action scale and command cap). VNEXT_TEST_STATIC_TARGET=1 (test only) keeps the pre-2026-12-02
hovering target for replays.

Test-only switches (VNEXT_TEST=1 required; tools/vnext_entry.py refuses them in a training run, kind c1): T-GT3
perturbations (VNEXT_TEST_TGT3: 'gt' moves the GT copies and the private hit bit after the emulator, 'det' perturbs the
DetectorOutput (positive control), 'move' moves the hidden target to another occluded candidate and shifts the bars
farther than VNEXT_TEST_FAR_M from the start in the simulator at reset), the FINAL-start placement (VNEXT_TEST_START=final),
forced FINAL mode (VNEXT_TEST_FORCE_FINAL), a GT stop before a crash (VNEXT_TEST_GT_STOP_S, the 'reckless stopped'
behaviour), the planner stop-target override (VNEXT_TEST_D_STAR_M, FINAL ordering), VNEXT_TEST_NOSCAN (D's start-up scan
forced off whatever VNEXT_SCAN says, so a T-GT3 window of the first 33 observations covers SEARCH / CONFIRM / OBSERVE /
FINAL instead of SCAN only; B0 review r1 P2-1) and `scripted_actions()` for drivers.

Top-level imports are stdlib only: tools/vnext_entry.py loads this file privately to validate settings before Isaac Gym
(which must be imported before torch). torch, motar_vnext and the render module are imported lazily (`_modules`).
"""
import hashlib
import importlib.util
import json
import math
import os
import pathlib
import sys
import time

ENV_PREFIX = "VNEXT_"
_HERE = pathlib.Path(__file__).resolve()
RENDER_PATH = _HERE.with_name("vnext_warp_render.py")
ROOT = _HERE.parents[3]

# name: (kind, default, check). kind int / float / bool / str choice tuple / "half3" / "path" / "sha".
PARAMETERS = {
    "VNEXT_VEHICLE_PRIOR": (("off", "measured_v1"), "off", None),
    "VNEXT_WARP": ("bool", "0", None),                         # 0 = torch reference render + integrate; 1 = Warp kernels
    "VNEXT_SEED": ("int", "7001", (0, 2 ** 31 - 1)),           # vNext noise streams (the layout seed is NAVRL_SEED)
    "VNEXT_DELAY_MIN": ("int", "1", (0, 3)),                   # command delay U{min, max} control steps
    "VNEXT_DELAY_MAX": ("int", "2", (0, 3)),
    "VNEXT_FILTER_LEVEL": (("R6", "OFF"), "R6", None),         # R6 + target keep-out, or the F-OFF arm
    "VNEXT_STOP_HOLD_LATCH": ("bool", "1", None),              # D-2026-11-30-7 (switch, default ON)
    "VNEXT_SCAN": ("bool", "1", None),                         # start-up scan (D-2026-12-01-2)
    "VNEXT_RECOVER": ("bool", "0", None),                      # D's RECOVER / HOLD modes (planner_a.recover_enable)
    "VNEXT_TARGET_DIST_MIN_M": ("float", "5.0", (1.0, 30.0)),  # hidden static target 5-15 m (port plan pilot items)
    "VNEXT_TARGET_DIST_MAX_M": ("float", "15.0", (1.0, 30.0)),
    "VNEXT_HIDDEN": (("occluded", "any"), "occluded", None),   # hidden placement rule (bench)
    "VNEXT_START_OBSERVE_FRAC": ("float", "0.0", (0.0, 1.0)),  # share of episodes starting in view in the OBSERVE band
    "VNEXT_TARGET_HALF_M": ("half3", "0.15,0.15,0.05", None),  # target box 0.30 x 0.30 x 0.10 m (prop-inclusive)
    "VNEXT_TARGET_QUAD": ("bool", "1", None),
    "VNEXT_TARGET_WOBBLE_DEG": ("float", "5.0", (0.0, 10.0)),
    "VNEXT_SKY_FALSE_P": ("float", "0.027", (0.0, 0.2)),
    "VNEXT_MOVING_OBSTACLES": ("int", "2", (0, 16)),
    "VNEXT_TARGET_YAW_RAND": ("bool", "1", None),              # oriented target: random yaw per episode
    "VNEXT_CRASH_RADIUS_M": ("float", "0.18", (0.10, 0.40)),   # GT clearance below this = CRASH (bench vehicle_r_m)
    "VNEXT_Z_MIN_M": ("float", "0.2", (0.0, 1.0)),             # altitude band, outside = OUT_OF_BOUNDS (bench)
    "VNEXT_Z_MAX_M": ("float", "2.9", (1.5, 8.0)),
    "VNEXT_DRIFT_MPS": ("float", "0.0", (0.0, 0.5)),           # ego-estimate random-walk drift scale (bench drift_mps)
    "VNEXT_DRIFT": (("off", "e1"), "off", None),               # ego-estimate error model: X1's E1 (EgoDriftE1) or none
    "VNEXT_TRACK_MEAS": (("ray", "iso"), "ray", None),         # track measurement covariance (pipeline track_meas_model;
                                                               # 'iso' reproduces B0, which ran before 2026-12-01's fix)
    "VNEXT_MOUNT_PITCH_RAND_DEG": ("float", "1.5", (0.0, 5.0)),  # renderer-only mount pitch U(-x, x) about -1.7 deg
    "VNEXT_MASK_LIBRARY": ("path", "", None),                  # measured invalid-mask library (.npz); "" = none
    "VNEXT_MASK_SHA256": ("sha", "", None),
    "VNEXT_MASK_POOL": (("centre", "all", "any"), "centre", None),
    "VNEXT_MASK_ADVANCE_P": ("float", "0.5", (0.0, 1.0)),
    "VNEXT_MASK_JUMP_P": ("float", "0.01", (0.0, 1.0)),
    "VNEXT_PROFILE": ("bool", "0", None),                      # per-stage timing with CUDA syncs (B0)
    "VNEXT_REPORT_EVERY": ("int", "3200", (1, 10 ** 9)),       # control steps between [vnext] report lines
    "VNEXT_OBS_DIGEST": ("path", "", None),                    # B0 / T-GT3: per-step per-env actor-observation hashes
    # ---- test-only (VNEXT_TEST=1 required; refused in training runs) -------------------------------------------------
    "VNEXT_TEST": ("bool", "0", None),
    "VNEXT_TEST_TGT3": (("off", "gt", "det", "move"), "off", None),
    "VNEXT_TEST_FAR_M": ("float", "20.0", (5.0, 60.0)),
    "VNEXT_TEST_START": (("off", "final"), "off", None),       # 'final': every episode starts in view at 1.5-2.5 m
    "VNEXT_TEST_FORCE_FINAL": ("bool", "0", None),             # D's mode forced to FINAL after every pipeline step
    "VNEXT_TEST_GT_STOP_S": ("float", "0.0", (0.0, 3.0)),      # > 0: zero the command if GT clearance ahead is too small
    "VNEXT_TEST_D_STAR_M": ("float", "0.0", (0.0, 1.5)),       # > 0: planner stop target (and latch) override
    "VNEXT_TEST_NOSCAN": ("bool", "0", None),                  # T-GT3 over non-scan modes: D's start-up scan forced off
    "VNEXT_TEST_STATIC_TARGET": ("bool", "0", None),           # pre-2026-12-02 hovering target (replays / tests only)
}
EVAL_ONLY = ("VNEXT_PROFILE", "VNEXT_OBS_DIGEST")
# Launcher / entry names (tools/train_vnext_c.sh, tools/vnext_entry.py): not module settings, recorded in the receipt.
LAUNCHER_NAMES = ("VNEXT_RECEIPT", "VNEXT_OUT_ROOT", "VNEXT_PYTHON", "VNEXT_NUM_BARS", "VNEXT_ALT_HOLD_VMAX",
                  "VNEXT_RSS_CAP_GB", "VNEXT_VRAM_LIMIT_MIB")
TEST_SWITCHES = tuple(k for k in PARAMETERS if k.startswith("VNEXT_TEST_"))

# The NavRLTask environment contract of the vNext C plan. Values are compared as stripped strings.
TASK_ENV_EXACT = {
    "NAVRL_VISION": ("1",),
    "NAVRL_PERCEPTION": ("", "0"),
    "NAVRL_SPEED_GOVERNOR": ("", "off"),
    "NAVRL_TARGET_DYNAMICS": ("", "legacy"),
    "NAVRL_TARGET_SPEED_FINAL": ("", "0", "0.0"),   # task-side target motion off: the wrapper moves the target
    "NAVRL_TARGET_SPEED": ("",),
    "NAVRL_TARGET_SPEED_MIN": ("", "0", "0.0"),
    "NAVRL_TARGET_ROUTE_MODE": ("", "off"),
    "NAVRL_DENSITY_CURRICULUM": ("", "0"),
    "NAVRL_EPISODE_LEN_STEPS": ("600",),
    "NAVRL_MAX_VELOCITY": ("2.0",),                 # D-2026-12-01-5 (was 1.5): action scale and horizontal cap
    "NAVRL_YAW_RATE_MAX": ("1.5708",),
    "NAVRL_GENERAL_TRAIN": ("1",),
    "NAVRL_FOV_CURRICULUM_EPOCHS": ("0",),
    "NAVRL_ARENA_XY": ("40",),
    "NAVRL_ARENA_Z": ("3",),
    "NAVRL_BAR_POOL": ("bars_h3", "bars_h3_thin"),
    "NAVRL_LEGACY_VISION": ("", "0"),
}
# Other opt-in wrappers and evaluation modes of the NavRL lineage: must be unset (or off) with vNext.
TASK_ENV_FORBIDDEN_PREFIXES = ("NAVRL_CAMSAFE", "NAVRL_CAMS2", "NAVRL_CAMS3", "NAVRL_YAWCLIP", "NAVRL_INVIEW_",
                               "NAVRL_KROC2027", "NAVRL_DEPTH_MEAS", "NAVRL_DEPTH_VALIDITY", "NAVRL_P9_", "NAVRL_GENERAL_EVAL", "NAVRL_INTERACTIVE",
                               "NAVRL_BULK_EVAL", "NAVRL_EVAL_FULL_DISTRIBUTION")
TASK_ENV_FORBIDDEN_EXACT = ("NAVRL_SENSOR_ABLATION", "NAVRL_DEPTH_MODEL", "NAVRL_DYNAMIC_MESH_TREATMENT")
_OFF = ("", "0", "off", "false", "no")
# Wrapper markers of the other runtime wrappers: vNext must be the only one on the class.
OTHER_WRAPPER_ATTRS = ("_camsafe_settings", "_cams2_settings", "_sensor_ablation_condition", "_yawclip_settings",
                       "_cams2diag_settings", "_contactcode_settings", "_inview_start_settings", "_cams3_settings")
CONTACT_RADIUS_M = 0.40        # D-2026-11-30-3 (the task's swept test runs with success_radius = this)
FLIGHT_ALTITUDE_M = 1.5        # spec 21.8 ALT_HOLD reference = bench alt_m
MAP_PRESET = "M-c"             # D-2026-12-01-3
R6_FREE_SPHERE_M = 0.20        # D-2026-12-01-2 (F's SOFT free sphere)
REACH_FREE_SPHERE_M = 0.20     # planner A's reach grid (parent decision 2026-12-01, consistent with D-2026-12-01-2)
R6_TARGET_KEEPOUT = True       # parent decision 2026-12-01 (R5 radii: d_min_target_m 2.0, final_keepout_m 0.52)
OBSERVE_BAND_M = (2.0, 3.5)    # spec 21.5 OBSERVE band
FINAL_START_M = (1.5, 2.5)     # test-only FINAL start (FINAL entry at 2.6 m, spec 21.5)
IN_VIEW_MARGIN_DEG = 10.0      # in-view starts: bearing within HFOV/2 - this
# v4 (2026-12-01, Isaac ordering run3: 8/123 test FINAL starts crashed on the straight start-to-target path, whose
# clearance was 0.021-0.204 m): the test-only FINAL start (VNEXT_TEST_START=final) also requires the straight
# vehicle-centre path from the start to the target centre to clear every bar footprint by >= this (crash radius 0.18 m
# + 0.12 m margin; exact xy segment-to-box distance), drawn from FINAL_START_CANDIDATES candidates (resampling, not
# exclusion). Other starts (training, OBSERVE band) are unchanged.
FINAL_START_SEG_CLEAR_M = 0.30
FINAL_START_CANDIDATES = 1024
STREAMS = {"delay": 11, "stereo": 1_000_003, "det": 2_000_003, "ego": 3_000_003, "mask": 4_000_003,
           "place": 5_000_003, "scale": 6_000_003, "mount": 7_000_003, "tgt3": 8_000_003, "tmotion": 9_000_003}
MAX_VELOCITY_MPS = 2.0         # D-2026-12-01-5: our horizontal maximum (NAVRL_MAX_VELOCITY, task_config.max_velocity)
WRAPPED = ("transform_action_to_command", "compute_state_reward_and_terminations", "reset_idx",
           "_sample_general_target")
REPLACED = ("process_obs_for_task", "add_static_safety_reward")
BEHAVIOURS = ("hover", "reckless", "planner", "strafe_blind", "strafe_aligned")
_INSTALLED = {}


# ==== settings (stdlib only) =========================================================================================
def _parse(name, raw):
    kind, _, check = PARAMETERS[name]
    raw = raw.strip()
    if isinstance(kind, tuple):
        if raw not in kind:
            raise ValueError("%s must be one of %s, got %r" % (name, "/".join(kind), raw))
        return raw
    if kind == "bool":
        if raw not in ("0", "1"):
            raise ValueError("%s must be 0 or 1, got %r" % (name, raw))
        return raw == "1"
    if kind == "int":
        if not (raw.isascii() and raw.isdigit()):
            raise ValueError("%s must be a non-negative integer, got %r" % (name, raw))
        value = int(raw)
    elif kind == "float":
        try:
            value = float(raw)
        except ValueError:
            raise ValueError("%s is not a number: %r" % (name, raw)) from None
        if not math.isfinite(value):
            raise ValueError("%s must be finite, got %r" % (name, raw))
    elif kind == "half3":
        try:
            vals = tuple(float(x) for x in raw.split(","))
        except ValueError:
            raise ValueError("%s must be three comma-separated numbers, got %r" % (name, raw)) from None
        if len(vals) != 3 or not all(math.isfinite(v) and 0.01 <= v <= 0.5 for v in vals):
            raise ValueError("%s must be three numbers in [0.01, 0.5] m, got %r" % (name, raw))
        return vals
    elif kind == "sha":
        if raw and (len(raw) != 64 or any(c not in "0123456789abcdef" for c in raw)):
            raise ValueError("%s must be a lower-case SHA-256 hex digest, got %r" % (name, raw))
        return raw
    elif kind == "path":
        return raw
    else:  # pragma: no cover
        raise AssertionError(kind)
    lo, hi = check
    if not lo <= value <= hi:
        raise ValueError("%s=%r outside [%g, %g]" % (name, raw, lo, hi))
    return value


def settings_from_env(environ=None):
    """Every VNEXT_* setting, validated without torch. Unset names take the default in PARAMETERS; the resolved dict is
    the receipt record. Refused: an unknown VNEXT_* name (typo protection), a malformed or out-of-range value,
    DELAY_MIN > DELAY_MAX, TARGET_DIST_MIN >= TARGET_DIST_MAX, Z_MIN >= Z_MAX, a mask library without its SHA-256 (or
    the reverse), a missing library file, a test switch without VNEXT_TEST=1, a D* override outside [0.2, 1.5] m, both
    ego-error models at once (VNEXT_DRIFT=e1 with VNEXT_DRIFT_MPS > 0)."""
    env = os.environ if environ is None else environ
    unknown = sorted(k for k in env if k.startswith(ENV_PREFIX) and k not in PARAMETERS and k not in LAUNCHER_NAMES)
    if unknown:
        raise ValueError("unknown vNext setting(s): %s" % ", ".join(unknown))
    out = {}
    for name, (_, default, _) in PARAMETERS.items():
        raw = env.get(name)
        out[name] = _parse(name, default if raw is None or not raw.strip() else raw)
    if out["VNEXT_DELAY_MIN"] > out["VNEXT_DELAY_MAX"]:
        raise ValueError("VNEXT_DELAY_MIN exceeds VNEXT_DELAY_MAX")
    if out["VNEXT_TARGET_DIST_MIN_M"] >= out["VNEXT_TARGET_DIST_MAX_M"]:
        raise ValueError("VNEXT_TARGET_DIST_MIN_M must be below VNEXT_TARGET_DIST_MAX_M")
    if out["VNEXT_Z_MIN_M"] >= out["VNEXT_Z_MAX_M"]:
        raise ValueError("VNEXT_Z_MIN_M must be below VNEXT_Z_MAX_M")
    if bool(out["VNEXT_MASK_LIBRARY"]) != bool(out["VNEXT_MASK_SHA256"]):
        raise ValueError("VNEXT_MASK_LIBRARY and VNEXT_MASK_SHA256 must be set together")
    if out["VNEXT_MASK_LIBRARY"] and not os.path.isfile(out["VNEXT_MASK_LIBRARY"]):
        raise ValueError("VNEXT_MASK_LIBRARY %s not found" % out["VNEXT_MASK_LIBRARY"])
    if 0.0 < out["VNEXT_TEST_D_STAR_M"] < 0.2:
        raise ValueError("VNEXT_TEST_D_STAR_M must be 0 (off) or in [0.2, 1.5] m")
    if out["VNEXT_DRIFT"] != "off" and out["VNEXT_DRIFT_MPS"] > 0:
        raise ValueError("VNEXT_DRIFT=%s and VNEXT_DRIFT_MPS > 0 are two ego-error models; set one"
                         % out["VNEXT_DRIFT"])
    if out["VNEXT_TEST_STATIC_TARGET"]:
        # Historical ordering is pinned to its original scene model.
        out["VNEXT_TARGET_QUAD"] = False
        out["VNEXT_SKY_FALSE_P"] = 0.0
        out["VNEXT_MOVING_OBSTACLES"] = 0
    on = test_switches_on(out)
    if on and not out["VNEXT_TEST"]:
        raise ValueError("test-only switch(es) %s need VNEXT_TEST=1" % ", ".join(on))
    return out


def test_switches_on(s):
    """Names of the test-only switches that differ from their defaults."""
    return [k for k in TEST_SWITCHES if s.get(k) != _parse(k, PARAMETERS[k][1])]


def randomization_settings(env):
    """Validated opt-in priors; historical OFF runs keep the original plant.

    Translational T/W is matched using the actual simulated mass. This is not
    a claim that navrl_quad has the measured 1.1kg frame's rotational dynamics.
    """
    path = _HERE.with_name("navrl_vehicle_rand.py")
    spec = importlib.util.spec_from_file_location("_vnext_vehicle_rand_settings", path)
    vr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vr)
    enabled = env.get("NAVRL_VEH_RAND", "0").strip() == "1"
    names = set(vr.REQUIRED) | {vr.ENV, vr.LIMIT_MODE_KEY}
    for k in env:
        if k.startswith("NAVRL_VEH_RAND") and (k not in names or (not enabled and k != vr.ENV)):
            raise ValueError("unknown or disabled vehicle randomisation setting " + k)
    if env.get(vr.ENV, "0").strip() not in ("", "0", "1"):
        raise ValueError("NAVRL_VEH_RAND must be 0 or 1")
    vehicle = vr.settings_from_env(env) if enabled else None
    if vehicle and vr.worst_case_thrust_to_weight(vehicle) < 1.5:
        raise ValueError("vehicle prior worst-case T/W below 1.5")
    gain_on = env.get("NAVRL_GAIN_RAND", "0").strip() == "1"
    gain_names = {"NAVRL_GAIN_RAND", "NAVRL_GAIN_RAND_SCALE", "NAVRL_GAIN_RAND_SEED"}
    for k in env:
        if k.startswith("NAVRL_GAIN_RAND") and (k not in gain_names or (not gain_on and k != "NAVRL_GAIN_RAND")):
            raise ValueError("unknown or disabled gain randomisation setting " + k)
    if env.get("NAVRL_GAIN_RAND", "0").strip() not in ("", "0", "1"):
        raise ValueError("NAVRL_GAIN_RAND must be 0 or 1")
    gain = None
    if gain_on:
        scale = float(env["NAVRL_GAIN_RAND_SCALE"])
        seed = int(env["NAVRL_GAIN_RAND_SEED"])
        if not math.isfinite(scale) or not 0 <= scale < 1 or seed < 0:
            raise ValueError("invalid gain randomisation scale/seed")
        gain = {"scale": scale, "seed": seed}
    return {"vehicle": vehicle, "gain": gain}


def task_env_problems(environ=None, settings=None):
    """The NavRLTask environment contract of the vNext C plan (stdlib only). Returns a list of problems (empty = ok)."""
    env = os.environ if environ is None else environ
    problems = []
    try:
        randomization_settings(env)
    except (ValueError, KeyError) as exc:
        problems.append("randomisation: " + str(exc))
    for name, allowed in TASK_ENV_EXACT.items():
        val = env.get(name, "").strip()
        if val not in allowed:
            problems.append("%s=%r (vNext requires %s)" % (name, val, " or ".join(repr(a) for a in allowed)))
    bars = env.get("NAVRL_NUM_BARS", "").strip()
    if not (bars.isascii() and bars.isdigit() and 1 <= int(bars) <= 400):
        problems.append("NAVRL_NUM_BARS=%r (vNext requires a fixed bar count 1..400)" % bars)
    else:
        maxb = env.get("NAVRL_MAX_BARS", "").strip()
        if maxb and maxb.isdigit() and int(maxb) < int(bars):
            problems.append("NAVRL_MAX_BARS=%s below NAVRL_NUM_BARS=%s" % (maxb, bars))
    for k in sorted(env):
        v = env[k].strip().lower()
        if v in _OFF:
            continue
        if k in TASK_ENV_FORBIDDEN_EXACT or any(k.startswith(p) for p in TASK_ENV_FORBIDDEN_PREFIXES):
            problems.append("%s=%r is another NavRL wrapper / evaluation mode; unset it for vNext" % (k, env[k]))
    if settings is not None:
        for name, key in (("NAVRL_GENERAL_GOAL_DIST_MIN", "VNEXT_TARGET_DIST_MIN_M"),
                          ("NAVRL_GENERAL_GOAL_DIST_MAX", "VNEXT_TARGET_DIST_MAX_M")):
            raw = env.get(name, "").strip()
            try:
                ok = raw != "" and abs(float(raw) - float(settings[key])) < 1e-9
            except ValueError:
                ok = False
            if not ok:
                problems.append("%s=%r must equal %s=%g (the original sampler is the placement fallback)"
                                % (name, raw, key, settings[key]))
    return problems


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


# ==== lazy runtime modules ===========================================================================================
class _Mods:
    pass


_MOD = {}


def _load_render():
    """vnext_warp_render.py by path under a private registered name (dataclasses resolve annotations through
    sys.modules; importing aerial_gym.task... would import isaacgym in CPU tests)."""
    name = "navrl_vnext_render"
    mod = sys.modules.get(name)
    if mod is not None and getattr(mod, "__file__", None) == str(RENDER_PATH):
        return mod
    spec = importlib.util.spec_from_file_location(name, str(RENDER_PATH))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    try:
        spec.loader.exec_module(mod)
    except Exception:
        sys.modules.pop(name, None)
        raise
    return mod


def _modules():
    if "m" in _MOD:
        return _MOD["m"]
    import torch
    from motar_vnext import belief, detector_emulator, geometry, local_map, obs_builder, outcome_reward, pipeline
    from motar_vnext import planner_a, safety_filter, warp_integrate, x1_memory, moving_target
    m = _Mods()
    m.MT = moving_target
    m.torch, m.B, m.DE, m.G, m.LM, m.OB, m.OR, m.PL = (torch, belief, detector_emulator, geometry, local_map,
                                                       obs_builder, outcome_reward, pipeline)
    m.PA, m.SF, m.WI, m.X1 = planner_a, safety_filter, warp_integrate, x1_memory
    m.R = _load_render()
    _MOD["m"] = m
    return m


# ==== pure helpers (torch; exact difference arithmetic, no cdist / matmul: AGENTS.md TF32 pitfall) =================
def bar_boxes(task):
    """Active bar AABBs (world) [N, K, 3] lo, hi from the task's obstacle tensors (bars are upright, yaw 0)."""
    off, n = int(task._bar_offset), int(task.n_bars_active)
    pos = task.obs_dict["obstacle_position"][:, off:off + n, 0:3]
    half = task.obs_dict["asset_collision_half_extents"][:, off:off + n, 0:3]
    return pos - half, pos + half


def _box_gap(q, lo, hi):
    """Per-axis gap from points q [..., 1, D] to boxes lo / hi [..., K, D] (0 inside)."""
    return (lo - q).clamp(min=0.0) + (q - hi).clamp(min=0.0)


def segment_blocked(origin, pts, lo, hi, eps_m=0.05):
    """[N, M] bool: an AABB (lo, hi [N, K, 3]) intersects the segment origin [N, 3] -> pts [N, M, 3] before L - eps_m
    (slab test on the unit direction; an origin inside a box counts as blocked)."""
    torch = _modules().torch
    N, M = pts.shape[0], pts.shape[1]
    if M > 64:
        return torch.cat([segment_blocked(origin,pts[:,i:i+64],lo,hi,eps_m) for i in range(0,M,64)],1)
    if lo.shape[1] == 0:
        return torch.zeros(N, M, dtype=torch.bool, device=pts.device)
    rel = pts - origin[:, None, :]
    L = rel.norm(dim=-1)
    d = rel / L.clamp(min=1e-9)[..., None]
    o = origin[:, None, None, :]
    dd = d[:, :, None, :]
    lo_, hi_ = lo[:, None, :, :], hi[:, None, :, :]
    par = dd.abs() < 1e-12
    dd_s = torch.where(par, torch.ones_like(dd), dd)
    a = (lo_ - o) / dd_s
    b = (hi_ - o) / dd_s
    big = 1e30
    tmin = torch.where(par, torch.full_like(a, -big), torch.minimum(a, b)).amax(-1)
    tmax = torch.where(par, torch.full_like(a, big), torch.maximum(a, b)).amin(-1)
    miss = (par & ((o < lo_) | (o > hi_))).any(-1)
    hit = ~miss & (tmax >= tmin) & (tmax > 0) & (tmin < (L - eps_m)[..., None])
    return hit.any(-1)


def segment_box_clearance_xy(a, b, lo, hi, chunk=16):
    """Chunked over M (bounded temporary memory: N x chunk x K x 4 x 2 floats) of _segment_box_clearance_xy."""
    torch = _modules().torch
    return torch.cat([_segment_box_clearance_xy(a, b[:, i:i + chunk], lo, hi) for i in range(0, b.shape[1], chunk)],
                     1)


def _segment_box_clearance_xy(a, b, lo, hi):
    """[N, M] exact xy distance from the segments a [N, 2] -> b [N, M, 2] to the nearest box footprint lo / hi
    [N, K, 2] (0 when a segment meets a box): min of the end-point-to-box gaps and the box-corner-to-segment distances,
    and 0 on a slab-test intersection. +inf without boxes. Exact difference arithmetic (no cdist)."""
    torch = _modules().torch
    N, M = b.shape[0], b.shape[1]
    if lo.shape[1] == 0:
        return torch.full((N, M), float("inf"), device=b.device)
    A = a[:, None, None, :].expand(N, M, 1, 2)
    B = b[:, :, None, :]
    lo_, hi_ = lo[:, None, :, :], hi[:, None, :, :]
    d_end = torch.minimum(_box_gap(A, lo_, hi_).norm(dim=-1), _box_gap(B, lo_, hi_).norm(dim=-1))   # [N, M, K]
    ab = B - A
    L2 = (ab * ab).sum(-1).clamp(min=1e-12)                                                        # [N, M, 1]
    corners = torch.stack([torch.stack([lo_[..., 0], lo_[..., 1]], -1), torch.stack([lo_[..., 0], hi_[..., 1]], -1),
                           torch.stack([hi_[..., 0], lo_[..., 1]], -1), torch.stack([hi_[..., 0], hi_[..., 1]], -1)],
                          -2)                                                                        # [N, 1, K, 4, 2]
    t = (((corners - A[..., None, :]) * ab[..., None, :]).sum(-1) / L2[..., None]).clamp(0.0, 1.0)  # [N, M, K, 4]
    proj = A[..., None, :] + t[..., None] * ab[..., None, :]
    d_cor = (corners - proj).norm(dim=-1).amin(-1)                                                  # [N, M, K]
    # slab test: the segment meets the box
    inv = 1.0 / torch.where(ab.abs() < 1e-12, torch.full_like(ab, 1e-12), ab)
    t1, t2 = (lo_ - A) * inv, (hi_ - A) * inv
    tmin = torch.minimum(t1, t2).amax(-1)
    tmax = torch.maximum(t1, t2).amin(-1)
    hit = (tmin <= tmax) & (tmax >= 0.0) & (tmin <= 1.0)
    dist = torch.where(hit, torch.zeros_like(d_end), torch.minimum(d_end, d_cor))
    return dist.amin(-1)


def clearance(p, lo, hi, floor_z):
    """[N] GT distance from points p [N, 3] to the nearest active bar box (exact point-to-AABB) or the floor plane."""
    d_floor = p[:, 2] - floor_z
    if lo.shape[1] == 0:
        return d_floor
    torch = _modules().torch
    return torch.minimum(_box_gap(p[:, None, :], lo, hi).norm(dim=-1).amin(-1), d_floor)


def boxes_inside_fn(lo, hi, z_ref, k_near=24, z_half=0.15):
    """GT occupancy function for the critic crop (obs_builder.gt_occupancy_crop): fn(points_xy [N, M, 2], centre_xy
    [N, 2]) -> bool [N, M], True inside the xy footprint of a bar box that overlaps the band z_ref +- z_half. Only the
    k_near boxes nearest to the crop centre are tested (the crop reaches 4.53 m)."""
    torch = _modules().torch

    def fn(pts, centre_xy):
        N, M = pts.shape[0], pts.shape[1]
        if lo.shape[1] == 0:
            return torch.zeros(N, M, dtype=torch.bool, device=pts.device)
        dist = _box_gap(centre_xy[:, None, :], lo[..., :2], hi[..., :2]).norm(dim=-1)
        band = (hi[..., 2] >= z_ref[:, None] - z_half) & (lo[..., 2] <= z_ref[:, None] + z_half)
        dist = torch.where(band, dist, torch.full_like(dist, float("inf")))
        k = min(int(k_near), int(lo.shape[1]))
        idx = torch.topk(dist, k, dim=1, largest=False).indices
        blo = torch.gather(lo[..., :2], 1, idx[..., None].expand(-1, -1, 2))
        bhi = torch.gather(hi[..., :2], 1, idx[..., None].expand(-1, -1, 2))
        ok = torch.isfinite(torch.gather(dist, 1, idx))
        p = pts[:, :, None, :]
        ins = ((p >= blo[:, None]) & (p <= bhi[:, None])).all(-1) & ok[:, None, :]
        return ins.any(-1)
    return fn


def map_crop_isaac(lmap, cls_ring, p_est, yaw):
    """[N, 2, 32, 32] actor map crop for any voxel size: moved to obs_builder.map_crop_band (2026-12-01; same geometry,
    channels and exactly the voxel layers that intersect z_est +- MAP_Z_HALF_M). Kept as an alias for the call sites."""
    return _modules().OB.map_crop_band(lmap, cls_ring, p_est, yaw)


def cull_boxes(origin, lo, hi, far_m):
    """Exact far-plane cull for the torch reference render: boxes whose nearest point is >= far_m from the camera
    cannot produce a hit before the far plane (render_reference counts a hit at or beyond it as NONE). Returns
    (lo, hi) [N, K', 3] with K' = the largest per-env count of near boxes (one host sync); padding boxes are parked
    far away with lo < hi (render_reference's rule for inactive boxes)."""
    torch = _modules().torch
    K = lo.shape[1]
    if K == 0:
        return lo, hi
    d = _box_gap(origin[:, None, :], lo, hi).norm(dim=-1)
    near = d < float(far_m)
    k = max(1, int(near.sum(-1).max().item()))
    if k >= K:
        return lo, hi
    idx = torch.topk(d, k, dim=1, largest=False).indices
    keep = torch.gather(near, 1, idx)
    lo_k = torch.gather(lo, 1, idx[..., None].expand(-1, -1, 3))
    hi_k = torch.gather(hi, 1, idx[..., None].expand(-1, -1, 3))
    park = torch.tensor([1.0e4, 1.0e4, 1.0e4], device=lo.device, dtype=lo.dtype)
    return torch.where(keep[..., None], lo_k, park), torch.where(keep[..., None], hi_k, park + 0.01)


def gt_target_visible(cam_full, origin, R_O_C, target_p, lo, hi, eps_m=0.05):
    """GT, judgement only (D-2026-11-30-7; bench.gt_target_visible): the target centre projects inside the image and the
    camera -> target segment is not blocked by a bar box."""
    DE = _modules().DE
    pc = DE.cam_coords(R_O_C, target_p - origin)
    z = pc[:, 2]
    u = cam_full.fx * pc[:, 0] / z.clamp(min=1e-6) + cam_full.cx
    v = cam_full.fy * pc[:, 1] / z.clamp(min=1e-6) + cam_full.cy
    infov = (z > 0.05) & (u >= 0) & (u < cam_full.width) & (v >= 0) & (v < cam_full.height)
    return infov & ~segment_blocked(origin, target_p[:, None, :], lo, hi, eps_m)[:, 0]


def delayed(history, delay):
    """history [N, K, A], history[:, 0] the newest entry; delay [N] in [0, K-1] -> history[n, delay[n]]."""
    torch = _modules().torch
    idx = delay.long().clamp(0, history.shape[1] - 1)
    return history[torch.arange(history.shape[0], device=history.device), idx]


def actions_to_request(actions, yaw_est, vmax, yaw_rate_max):
    """Policy action [N, 4] in [-1, 1] -> (v_des O-frame [N, 3] (vz 0), yaw rate [N], v_H [N, 2]). (a0, a1) * vmax is a
    heading-frame velocity (convention C-H) with its norm capped at vmax; a3 * yaw_rate_max is the yaw rate; a2 is
    unused (altitude is held by the controller)."""
    torch = _modules().torch
    a = actions.clamp(-1.0, 1.0)
    v_H = a[:, 0:2] * float(vmax)
    n = v_H.norm(dim=-1, keepdim=True)
    v_H = v_H * torch.clamp(float(vmax) / n.clamp(min=1e-9), max=1.0)
    c, s = torch.cos(yaw_est), torch.sin(yaw_est)
    v_des = torch.stack([c * v_H[:, 0] - s * v_H[:, 1], s * v_H[:, 0] + c * v_H[:, 1], torch.zeros_like(c)], -1)
    return v_des, a[:, 3] * float(yaw_rate_max), v_H


def request_to_actions(v_O, yaw_rate, yaw_est, vmax, yaw_rate_max):
    """Inverse of actions_to_request (for scripted drivers): O-frame velocity [N, >=2] and yaw rate [N] -> action [N, 4]."""
    torch = _modules().torch
    c, s = torch.cos(yaw_est), torch.sin(yaw_est)
    a = torch.zeros(v_O.shape[0], 4, device=v_O.device)
    a[:, 0] = (c * v_O[:, 0] + s * v_O[:, 1]) / float(vmax)
    a[:, 1] = (-s * v_O[:, 0] + c * v_O[:, 1]) / float(vmax)
    a[:, 3] = yaw_rate / float(yaw_rate_max)
    return a.clamp(-1.0, 1.0)


def quat_yaw_premul(psi, q):
    """xyzw quaternion of Rz(psi) R(q) (a world-frame yaw error applied to the attitude q [N, 4]; psi [N])."""
    torch = _modules().torch
    s, c = torch.sin(0.5 * psi), torch.cos(0.5 * psi)
    x, y, z, w = q.unbind(-1)
    return torch.stack([c * x - s * y, c * y + s * x, c * z + s * w, c * w - s * z], -1)


class EgoDriftE1:
    """Ego-estimate error E1 of the X1 benchmark (docs/plans/prereg_vnext_x1_v1_2026-11-30.md and amendments; the model
    and its constants are imported from motar_vnext/x1_memory.py, not copied): per episode a drift rate rho ~
    U[X1Config.rho_range] (0.2-0.7 % of the distance travelled, DECLARED hand-held VIO) along a random horizontal unit
    vector, and a yaw random walk of sigma X1Config.yaw_rw_deg_sqrt_min (1 deg / sqrt(min)); no jumps (E2's jumps are
    off). As x1_memory.Episode.delta('E1') / psi_of('E1') and x1_memory.to_est, the estimated frame is the true O frame
    transformed about the episode start p0 (the VIO origin, spec 5.1):
        x_est = p0 + Rz(psi) (x - p0) + rho * path * dir,   q_est = Rz(psi) q,   v_est = Rz(psi) v,
    path = the true distance travelled since the reset (3-D step lengths, x1_memory build_episode), psi = 0 and path = 0
    at the reset observation; each later observation adds one N(0, sigma^2 dt / 60 s) yaw increment (one draw per env
    per observation from the runtime's 'ego' generator, so the draw count does not depend on which envs reset)."""

    def __init__(self, N, dt, device, generator):
        m = _modules()
        torch, X1 = m.torch, m.X1
        xc = X1.X1Config()
        self.X1, self.N, self.dev, self.g = X1, int(N), device, generator
        self.rho_range = (float(xc.rho_range[0]), float(xc.rho_range[1]))
        self.sigma = math.radians(float(xc.yaw_rw_deg_sqrt_min)) * math.sqrt(float(dt) / 60.0)
        self.p0 = torch.zeros(N, 3, device=device)
        self.prev = torch.zeros(N, 3, device=device)
        self.dir = torch.zeros(N, 3, device=device)
        self.rho = torch.zeros(N, device=device)
        self.path = torch.zeros(N, device=device)
        self.psi = torch.zeros(N, device=device)
        self.fresh = torch.ones(N, dtype=torch.bool, device=device)

    def reset(self, ids, p_O):
        """New episode for env ids [n] starting at the true O-frame positions p_O [n, 3]: fresh rho and direction."""
        torch = _modules().torch
        n = int(ids.numel())
        ang = torch.rand(n, generator=self.g, device=self.dev) * (2 * math.pi)
        lo, hi = self.rho_range
        rho = lo + torch.rand(n, generator=self.g, device=self.dev) * (hi - lo)
        self.dir[ids] = torch.stack([torch.cos(ang), torch.sin(ang), torch.zeros_like(ang)], -1)
        self.rho[ids] = rho
        self.p0[ids] = p_O
        self.prev[ids] = p_O
        self.path[ids] = 0.0
        self.psi[ids] = 0.0
        self.fresh[ids] = True

    def step(self, p_O):
        """One observation at the true O-frame positions p_O [N, 3]: accumulate the path and the yaw walk."""
        torch = _modules().torch
        inc = torch.randn(self.N, generator=self.g, device=self.dev) * self.sigma
        live = ~self.fresh
        zero = torch.zeros_like(inc)
        self.psi = self.psi + torch.where(live, inc, zero)
        self.path = self.path + torch.where(live, (p_O - self.prev).norm(dim=-1), zero)
        self.prev = p_O.clone()
        self.fresh = torch.zeros_like(self.fresh)

    def delta(self):
        return self.rho[:, None] * self.path[:, None] * self.dir

    def to_est(self, x_O):
        """True O-frame points [N, ..., 3] -> estimated frame (x1_memory.to_est)."""
        return self.X1.to_est(x_O, self.p0, self.psi, self.delta())

    def vec(self, v):
        """True O-frame vectors [N, 3] (velocity) -> estimated frame (x1_memory.rotate_z)."""
        return self.X1.rotate_z(v, self.psi)

    def quat(self, q):
        return quat_yaw_premul(self.psi, q)


class SimFrame:
    """Simulation side of one observation (GT allowed). The deployable side reads only `depth`, `det` and the ego
    estimate (`p_est`, `q_est`, `v_est`)."""

    def __init__(self, **kw):
        self.__dict__.update(kw)


# ==== runtime ========================================================================================================
class VNextRuntime:
    def __init__(self, task, s):
        m = _modules()
        torch, R, PL, PA, SF, B, DE, OR, WI = m.torch, m.R, m.PL, m.PA, m.SF, m.B, m.DE, m.OR, m.WI
        from dataclasses import replace
        self.s = dict(s)
        self.N = int(task.num_envs)
        self.dev = torch.device(task.device)
        dev, N = self.dev, self.N
        self.dt = float(task.step_dt)
        if abs(self.dt - 0.1) > 1e-6:
            raise RuntimeError("vnext: control period %.4f s, the vNext modules assume 0.1 s" % self.dt)
        b_min = task.obs_dict["env_bounds_min"].to(dev, torch.float32).clone()
        b_max = task.obs_dict["env_bounds_max"].to(dev, torch.float32).clone()
        self.b_min, self.b_max = b_min, b_max
        span = b_max[:, :2] - b_min[:, :2]
        half = float(span[0, 0]) * 0.5
        if float((span - 2.0 * half).abs().max()) > 1e-4:
            raise RuntimeError("vnext: the arena must be square and identical in every env")
        floor = b_min[:, 2]
        if float((floor - floor[0]).abs().max()) > 1e-6:
            raise RuntimeError("vnext: every env must have the same floor height")
        self.floor_z = float(floor[0])
        self.centre = torch.zeros(N, 3, device=dev)
        self.centre[:, :2] = 0.5 * (b_min[:, :2] + b_max[:, :2])
        tc = task.task_config
        self.vmax, self.yaw_rate_max = float(tc.max_velocity), float(tc.yaw_rate_max)
        self.episode_len = int(tc.episode_len_steps)
        # cameras: the renderer's (true, randomised mount) and the pipeline's nominal EEPROM camera (stage-2 note 1)
        self.rcfg = replace(R.RenderConfig(), mount_pitch_rand_deg=float(s["VNEXT_MOUNT_PITCH_RAND_DEG"]))
        self.dcfg = replace(R.DepthModelConfig(), sky_false_p=float(s["VNEXT_SKY_FALSE_P"]))
        self.cam, self.cam_full = self.rcfg.camera(), self.rcfg.camera_full()
        self.rays_C = R.unit_rays_C(self.cam, dev).contiguous()
        self.H, self.W = self.cam.height, self.cam.width
        self.det_cfg = replace(DE.DetectorConfig(),clip_width_m=.222 if s["VNEXT_TARGET_QUAD"] else .30)
        self.crash_r = float(s["VNEXT_CRASH_RADIUS_M"])
        self.scan_on = bool(s["VNEXT_SCAN"]) and not bool(s["VNEXT_TEST_NOSCAN"])     # test only: T-GT3 non-scan
        pc = replace(PA.PlannerConfig(), scan_enable=self.scan_on, recover_enable=bool(s["VNEXT_RECOVER"]),
                     stop_hold_latch=bool(s["VNEXT_STOP_HOLD_LATCH"]), yaw_rate_max=self.yaw_rate_max)
        if float(s["VNEXT_TEST_D_STAR_M"]) > 0:
            pc = replace(pc, final_r_end_m=float(s["VNEXT_TEST_D_STAR_M"]))
        fc = replace(SF.FilterConfig(), level=str(s["VNEXT_FILTER_LEVEL"]), free_sphere_r_m=R6_FREE_SPHERE_M,
                     r6_target_keepout=R6_TARGET_KEEPOUT)
        self.pcfg = PL.PipelineConfig(
            map_cfg=WI.map_config(MAP_PRESET), belief_cfg=replace(B.BeliefConfig(), half_extent_m=half),
            planner_cfg=pc, filter_cfg=fc, w_ref_m=self.det_cfg.w_ref_m, dt=self.dt, free_max_m=self.dcfg.free_max_m,
            depth_target_range=bool(s["VNEXT_TARGET_QUAD"]), self_free_r_m=self.crash_r, arena_half_m=half, alt_ref_m=float(tc.flight_altitude), v_xy_cap_mps=self.vmax,
            reach_free_sphere_r_m=REACH_FREE_SPHERE_M, track_meas_model=str(s["VNEXT_TRACK_MEAS"]))
        if abs(self.dcfg.free_max_m - self.pcfg.free_max_m) > 1e-12:     # stage-2 note 4: one FAR threshold
            raise RuntimeError("vnext: DepthModelConfig.free_max_m != PipelineConfig.free_max_m")
        self.pipe = PL.VNextPipeline(N, self.pcfg, cam=self.cam, cam_full=self.cam_full, device=dev)
        self.use_warp = bool(s["VNEXT_WARP"])
        gens = {}
        for name, off in STREAMS.items():
            g = torch.Generator(device=dev)
            g.manual_seed(int(s["VNEXT_SEED"]) + off)
            gens[name] = g
        self.g = gens
        self.mount_pitch = R.sample_mount_pitch(N, self.rcfg, gens["mount"], dev)
        self.renderer = None
        if self.use_warp:
            if not WI.warp_available():
                raise RuntimeError("vnext: VNEXT_WARP=1 but warp is not importable")
            self.pipe.lmap = WI.WarpLocalMap(N, self.pcfg.map_cfg, device=dev, use_warp=True)
            self.renderer = R.WarpDepthRenderer(N, self.rcfg, device=dev)
            self.renderer.mount_pitch = self.mount_pitch                 # one per-env pitch for both paths
        self.target_half = torch.tensor(tuple(s["VNEXT_TARGET_HALF_M"]), device=dev, dtype=torch.float32).expand(
            N, 3).clone()
        self.target_q = torch.zeros(N, 4, device=dev)
        self.target_q[:, 3] = 1.0
        from motar_vnext import realism as REAL
        self.real_g = torch.Generator(device=dev).manual_seed(int(s["VNEXT_SEED"])+10_000_003)
        self.target_phase = torch.rand(N,2,generator=self.real_g,device=dev)*2*math.pi
        self.target_acc = torch.zeros(N,3,device=dev)
        if s["VNEXT_TARGET_QUAD"]:
            width = .165 + torch.rand(N,generator=self.real_g,device=dev)*(.222-.165)
            self.target_half = torch.stack([width/2,width/2,width*.08],-1)
        self.dynobs = REAL.MovingObstacles(N,int(s["VNEXT_MOVING_OBSTACLES"]),b_min[:,:2],b_max[:,:2],self.real_g,dev)
        self.range_scale = DE.sample_range_scale(N, self.det_cfg, generator=gens["scale"], device=dev)
        self.dmin, self.dmax = int(s["VNEXT_DELAY_MIN"]), int(s["VNEXT_DELAY_MAX"])
        self.delay = torch.randint(self.dmin, self.dmax + 1, (N,), generator=gens["delay"], device=dev)
        self.hist = torch.zeros(N, self.dmax + 1, 4, device=dev)
        self.drift = torch.zeros(N, 3, device=dev)
        self.ego = None                                                     # VNEXT_DRIFT=e1: X1's E1 ego error
        if s["VNEXT_DRIFT"] == "e1":
            self.ego = EgoDriftE1(N, self.dt, dev, gens["ego"])
            self.ego.reset(torch.arange(N, device=dev), task.obs_dict["robot_position"].to(dev, torch.float32)
                           - self.centre)
        self.masks = None
        if s["VNEXT_MASK_LIBRARY"]:
            self.masks = self._load_masks(s)
        self.moving = not bool(s["VNEXT_TEST_STATIC_TARGET"])
        self.tgt_v = torch.zeros(N, 3, device=dev)                         # true target velocity (simulation side)
        self.mt = None
        if self.moving:                                                    # GT-routed moving target (module docstring)
            MT = _modules().MT
            self.mt_cfg = MT.MovingTargetConfig()
            self.mt_cfg.validate(self.dt)
            self.mt_support = MT.xy_support_from_half((.111,.111,.111*.16) if s["VNEXT_TARGET_QUAD"] else tuple(s["VNEXT_TARGET_HALF_M"]))
            self.mt = MT.GTRouteTarget(N, self.mt_cfg, device=dev, seed=int(s["VNEXT_SEED"]) + STREAMS["tmotion"])
        self.mt_init = torch.zeros(N, dtype=torch.bool, device=dev)       # route initialised for the current episode
        self.outc = OR.OutcomeTracker(N, replace(OR.OutcomeConfig(), dt=self.dt, contact_r_m=CONTACT_RADIUS_M,
                                      hold_s=1.0, hold_entry_r_m=.60),
                                      device=dev)
        self.contact_rec = OR.ContactRecorder(N, device=dev)              # D-2026-12-04-2: reported, not an outcome
        self.los_prev = torch.zeros(N, 3, device=dev)                      # target - vehicle at the previous judged step
        self.los_ok = torch.zeros(N, dtype=torch.bool, device=dev)          # los_prev set for the current episode
        self.rew = OR.RewardComputer(N, replace(OR.RewardConfig(),first_detect_aligned=not bool(s["VNEXT_TEST_STATIC_TARGET"])), device=dev)
        self.u_policy = torch.zeros(N, 4, device=dev)       # the request (after the action scaling and norm cap)
        self.u_filt = torch.zeros(N, 4, device=dev)         # the final decided command (D, caps, F, test GT stop)
        self.uf_in = torch.zeros(N, 4, device=dev)          # F's own input / output (pipeline.command u_f_in / u_f_out):
        self.uf_out = torch.zeros(N, 4, device=dev)         # the reward's filter term penalises F's change only
        self.cmd_prev = torch.zeros(N, 4, device=dev)
        self.tdist_prev = torch.zeros(N, device=dev)
        self.start_kind = torch.zeros(N, dtype=torch.long, device=dev)    # 0 hidden, 1 OBSERVE band, 2 test FINAL
        self.far_bars = None                                                # [N, K] bars beyond VNEXT_TEST_FAR_M at reset
        self.force_final = torch.zeros(N, dtype=torch.bool, device=dev)
        self.finfo = None
        self.t = 0.0
        self.out = None
        self.sim = None
        self.post_emulator_hook = None        # tests (T-GT2) and B0 (T-GT3): fn(task, SimFrame), called after emulate()
        if s["VNEXT_TEST_TGT3"] in ("gt", "det"):
            self.post_emulator_hook = self._tgt3_hook
        self.digest_path = s["VNEXT_OBS_DIGEST"] or None
        self.profile = bool(s["VNEXT_PROFILE"])
        self.report_every = int(s["VNEXT_REPORT_EVERY"])
        self.stream = sys.stderr
        n_out = len(OR.OUTCOME_NAMES)
        self.stats = {"steps": 0, "obs_calls": 0, "outcomes": torch.zeros(n_out, dtype=torch.long, device=dev),
                      "interv": torch.zeros((), dtype=torch.long, device=dev),
                      "scan": torch.zeros((), dtype=torch.long, device=dev),
                      "latched": torch.zeros((), dtype=torch.long, device=dev),
                      # placement: hidden-occluded, hidden-outfov, hidden-other-clear, observe-band, test-final, fallback
                      "place": torch.zeros(6, dtype=torch.long, device=dev),
                      # OUT_OF_BOUNDS episodes per violated bound: arena x/y edge, z below Z_MIN, z above Z_MAX
                      "oob_bound": torch.zeros(3, dtype=torch.long, device=dev),
                      # moving target: episodes whose start was not route-safe (target held still), failed goal draws
                      "target_static_fallback": 0, "target_plan_fail": 0,
                      # D-2026-12-04-2: ended episodes with >= 1 contact step, by the first onset's attribution
                      "contact_ep": torch.zeros(3, dtype=torch.long, device=dev),     # all, own, target
                      "terms": {}, "timing": {}}

    # ---- helpers ----------------------------------------------------------------------------------------------------
    def _load_masks(self, s):
        import numpy as np
        torch, R = _modules().torch, _modules().R
        path, sha = s["VNEXT_MASK_LIBRARY"], s["VNEXT_MASK_SHA256"]
        got = sha256_file(path)
        if got != sha:
            raise RuntimeError("vnext: mask library %s SHA-256 %s, expected %s" % (path, got, sha))
        with np.load(path) as z:
            masks = torch.from_numpy(np.asarray(z["masks"], dtype=bool))
            starts = np.asarray(z["scene_start"], dtype=np.int64)
        lib_w = int(masks.shape[2])
        if lib_w % self.W != 0:
            raise RuntimeError("vnext: mask library width %d is not a multiple of the camera width %d" % (lib_w, self.W))
        return R.MeasuredInvalidMasks(masks, starts, self.N, self.H, self.W, lib_w // self.W,
                                      advance_p=float(s["VNEXT_MASK_ADVANCE_P"]), jump_p=float(s["VNEXT_MASK_JUMP_P"]),
                                      pool=str(s["VNEXT_MASK_POOL"]), generator=self.g["mask"], device=self.dev)

    def _tick(self, name, t0):
        if not self.profile:
            return t0
        torch = _modules().torch
        if self.dev.type == "cuda":
            torch.cuda.synchronize(self.dev)
        t1 = time.perf_counter()
        if t0 is not None:
            self.stats["timing"][name] = self.stats["timing"].get(name, 0.0) + (t1 - t0)
        return t1

    def true_state(self, task):
        torch = _modules().torch
        od = task.obs_dict
        return (od["robot_position"].to(self.dev, torch.float32), od["robot_orientation"].to(self.dev, torch.float32),
                od["robot_linvel"].to(self.dev, torch.float32), od["robot_angvel"][:, 2].to(self.dev, torch.float32))

    def boxes(self, task, time_s=None):
        torch = _modules().torch
        lo, hi = bar_boxes(task)
        lo, hi = lo.to(self.dev, torch.float32), hi.to(self.dev, torch.float32)
        if getattr(self,"dynobs",None) is not None and self.dynobs.count:
            dl, dh = self.dynobs.boxes(getattr(self,"t",0.0) if time_s is None else time_s)
            lo, hi = torch.cat([lo,dl],1), torch.cat([hi,dh],1)
        return lo, hi

    def route_boxes(self, task):
        """Full swept XY geometry shared by placement and target initialization.

        Rendering and measured LOS use instantaneous boxes. This method never
        changes the underlying obstacle centres or removes an obstacle.
        """
        lo, hi = self.boxes(task)
        lo, hi = lo.clone(), hi.clone()
        if getattr(self, "dynobs", None) is not None and self.dynobs.count:
            centre, half = self.dynobs.route_geometry()
            count = self.dynobs.count
            lo[:, -count:, :2], hi[:, -count:, :2] = centre-half, centre+half
        return lo, hi

    def render(self, p, q, lo, hi, tgt):
        if not self.s.get("VNEXT_TARGET_QUAD",False):
            return self._render_base(p,q,lo,hi,tgt)
        from motar_vnext.realism import quad_range
        ro = self._render_base(p,q,lo,hi,None)
        tr = quad_range(ro.origin,ro.dirs_O,tgt,self.target_q,self.target_half)
        take = (tr < ro.range_m) & (tr < self.rcfg.far_plane_m)
        ro.range_m = _modules().torch.where(take,tr,ro.range_m)
        ro.kind = _modules().torch.where(take,_modules().torch.full_like(ro.kind,_modules().R.KIND_TARGET),ro.kind)
        return ro

    def _render_base(self, p, q, lo, hi, tgt):
        m = _modules()
        R = m.R
        if self.use_warp:
            self.renderer.set_boxes(lo if lo.shape[1] > 0 else None, hi if lo.shape[1] > 0 else None)
            return self.renderer.render(p, q, target_p=tgt, target_q=self.target_q, target_half=self.target_half)
        origin, Rm = R.camera_pose(p, q, self.rcfg.mount_B, self.mount_pitch)
        far = float(self.rcfg.far_plane_m)
        lo_c, hi_c = cull_boxes(origin, lo, hi, far)
        K = max(1, int(lo_c.shape[1]))
        chunk = int(max(16, min(self.rays_C.shape[0], (256 << 20) // max(1, self.N * K * 3 * 4 * 12))))
        has = lo_c.shape[1] > 0
        rng, kind, dirs, _ = R.render_reference(
            origin, Rm, self.rays_C, boxes_lo=lo_c if has else None, boxes_hi=hi_c if has else None, far_plane_m=far,
            floor_z_m=self.floor_z, ceiling_z_m=None, target_p=tgt, target_q=self.target_q,
            target_half=self.target_half, target_active=None, eps=self.rcfg.hit_eps_m, chunk=chunk,
            dtype=m.torch.float32)
        return R.RenderOutput(origin=origin, R_O_C=Rm, dirs_O=dirs.float(), range_m=rng.float(), kind=kind)

    # ---- process_obs_for_task ----------------------------------------------------------------------------------------
    def observe(self, task):
        m = _modules()
        torch, PL, OB, DE, R, G, PA = m.torch, m.PL, m.OB, m.DE, m.R, m.G, m.PA
        with PL.tf32_disabled():
            if self.out is not None:
                self.t += self.dt
            t = self.t
            t0 = self._tick("", None)
            # ---- simulation side (GT allowed) ---------------------------------------------------------------------
            p, q, v, wz = self.true_state(task)
            lo, hi = self.boxes(task,self.t+self.dt)
            tgt = task.target_position.to(self.dev, torch.float32)
            ro = self.render(p, q, lo, hi, tgt)
            t0 = self._tick("render", t0)
            inval = self.masks.step() if self.masks is not None else None
            depth = R.depth_model(ro, self.rays_C, self.H, self.W, self.dcfg, stereo_generator=self.g["stereo"],
                                  invalid_mask=inval)
            t0 = self._tick("depth_model", t0)
            eps = self.det_cfg.los_eps_m

            def los_fn(origin, pts):
                return segment_blocked(origin, pts, lo, hi, eps)
            det = DE.emulate(self.det_cfg, self.cam_full, tgt, self.target_half, ro.origin, ro.R_O_C, los_fn,
                             self.range_scale, generator=self.g["det"],
                             target_q=self.target_q if self.s.get("VNEXT_TARGET_QUAD",False) else None)
            t0 = self._tick("emulator", t0)
            if self.s["VNEXT_DRIFT_MPS"] > 0:
                step = torch.randn(self.N, 3, generator=self.g["ego"], device=self.dev)
                self.drift = self.drift + step * float(self.s["VNEXT_DRIFT_MPS"]) * math.sqrt(self.dt) \
                    * torch.tensor([1.0, 1.0, 0.3], device=self.dev)
            sensed = det.detected | ((ro.kind == R.KIND_TARGET) & depth.valid.reshape(self.N, -1)).any(-1)
            if self.ego is not None:                              # E1: the estimate is the true pose transformed
                p_O = p - self.centre
                self.ego.step(p_O)
                p_est, q_est, v_est = self.ego.to_est(p_O), self.ego.quat(q), self.ego.vec(v)
            else:
                p_est, q_est, v_est = p - self.centre + self.drift, q, v
            sim = SimFrame(t=t, p=p.clone(), q=q, v=v, wz=wz, lo=lo, hi=hi, tgt=tgt, render=ro, depth=depth, det=det,
                           p_est=p_est, q_est=q_est, v_est=v_est, sensed=sensed)
            if self.post_emulator_hook is not None:
                self.post_emulator_hook(task, sim)
            # ---- deployable side: sim.depth, sim.det and the ego estimate only ----------------------------------------
            frame = PL.SensorFrame(t=t, p_est=sim.p_est, q_est=sim.q_est, v_est=sim.v_est, yaw_rate_est=wz,
                                   depth_z=sim.depth.depth_z, depth_valid=sim.depth.valid, det=sim.det)
            out = self.pipe.step(frame, build_obs=False)
            if bool(self.s["VNEXT_TEST_FORCE_FINAL"]):            # test only: D's mode forced to FINAL
                self.pipe.modes.mode = torch.full_like(self.pipe.modes.mode, PA.FINAL)
                out.mode = self.pipe.modes.mode.clone()
            out.actor = self.pipe.build_actor(t, frame, out.yaw, out.cls, out.subgoal)
            out.actor["actor_map"] = map_crop_isaac(self.pipe.lmap, out.cls, sim.p_est, out.yaw)
            actor = OB.pack_actor(out.actor)
            t0 = self._tick("pipeline", t0)
            # ---- critic (GT allowed) --------------------------------------------------------------------------------
            clr = clearance(p, sim.lo, sim.hi, self.floor_z)
            inside = boxes_inside_fn(sim.lo, sim.hi, p[:, 2])
            states = self.pipe.critic_state(out, target_p=sim.tgt, target_v=self.tgt_v, p_true=p,
                                            yaw_true=G.yaw_of(q), min_clear_m=clr - self.crash_r,
                                            occ_inside_fn=inside)
            t0 = self._tick("critic", t0)
        if not bool(torch.isfinite(actor).all()) or not bool(torch.isfinite(states).all()):
            bad = (~torch.isfinite(actor)).any(0).nonzero().flatten()[:8].tolist()
            raise RuntimeError("vnext: non-finite observation (actor dims %s); fail fast" % bad)
        task.task_obs["observations"][:] = actor.to(task.task_obs["observations"].dtype)
        if "states" in task.task_obs:
            task.task_obs["states"][:] = states.to(task.task_obs["states"].dtype)
        task._visible_now[:] = out.det_valid.to(task._visible_now.device)
        self.out, self.sim, self.actor, self.states = out, sim, actor, states
        self.stats["obs_calls"] += 1
        if self.digest_path:
            self._write_digest(task, actor, sim)
            self._accumulate_obs_stats(actor, states)
        return actor, states

    def _accumulate_obs_stats(self, actor, states):
        """B0: per-dimension min / max / mean / std of the actor and critic inputs (constant or degenerate dims)."""
        torch = _modules().torch
        acc = self.stats.setdefault("obs_stats", {})
        for name, x in (("actor", actor), ("critic", states)):
            x = x.detach().double()
            a = acc.get(name)
            if a is None:
                a = acc[name] = {"n": 0, "min": torch.full((x.shape[1],), float("inf"), dtype=torch.float64,
                                                           device=x.device),
                                 "max": torch.full((x.shape[1],), -float("inf"), dtype=torch.float64, device=x.device),
                                 "sum": torch.zeros(x.shape[1], dtype=torch.float64, device=x.device),
                                 "sq": torch.zeros(x.shape[1], dtype=torch.float64, device=x.device)}
            a["n"] += x.shape[0]
            a["min"] = torch.minimum(a["min"], x.amin(0))
            a["max"] = torch.maximum(a["max"], x.amax(0))
            a["sum"] += x.sum(0)
            a["sq"] += (x * x).sum(0)

    def write_obs_stats(self):
        """<digest>.stats.json: per-dimension statistics and the list of constant dimensions (actor vector named by
        obs_builder.ACTOR_VEC_FIELDS)."""
        OB = _modules().OB
        acc = self.stats.get("obs_stats")
        if not acc or not self.digest_path:
            return
        names = []
        for field, n in OB.ACTOR_VEC_FIELDS:
            names += ["%s[%d]" % (field, i) for i in range(n)] if n > 1 else [field]
        off = OB.ACTOR_FLAT_DIM - OB.ACTOR_VEC_DIM
        rec = {}
        for key, a in acc.items():
            n = max(1, a["n"])
            mean = a["sum"] / n
            std = (a["sq"] / n - mean * mean).clamp(min=0.0).sqrt()
            const = (a["max"] - a["min"]).abs() <= 0.0
            vec0 = off if key == "actor" else 0
            rec[key] = {"samples": a["n"], "constant_dims": int(const.sum()),
                        "constant_vector_fields": [names[i - vec0] for i in const.nonzero().flatten().tolist()
                                                   if 0 <= i - vec0 < len(names)],
                        "map_constant_cells": int(const[:off].sum()) if key == "actor" else None,
                        "vector_min": a["min"][vec0:vec0 + len(names)].tolist(),
                        "vector_max": a["max"][vec0:vec0 + len(names)].tolist(),
                        "vector_mean": mean[vec0:vec0 + len(names)].tolist(),
                        "vector_std": std[vec0:vec0 + len(names)].tolist(), "vector_names": names}
        with open(self.digest_path + ".stats.json", "w") as fh:
            json.dump(rec, fh, indent=1)

    def _write_digest(self, task, actor, sim):
        """B0 / T-GT3 record, one JSON line per observation: batch hash, per-env 16-hex hashes, per-env 'sensed' (the
        target detected or a valid depth pixel on it, renderer-private bit, evaluation only) and 'farbar' (a bar that
        was beyond VNEXT_TEST_FAR_M at reset is now within the render far plane)."""
        torch = _modules().torch
        a = actor.detach().cpu().contiguous().numpy()
        far = torch.zeros(self.N, dtype=torch.bool, device=self.dev)
        if self.far_bars is not None and sim.lo.shape[1] == self.far_bars.shape[1]:
            d = _box_gap(sim.render.origin[:, None, :], sim.lo, sim.hi).norm(dim=-1)
            far = (self.far_bars & (d < float(self.rcfg.far_plane_m))).any(-1)
        rec = {"k": self.stats["obs_calls"], "t": round(self.t, 3), "h": hashlib.sha256(a.tobytes()).hexdigest(),
               "env": [hashlib.sha256(a[i].tobytes()).hexdigest()[:16] for i in range(self.N)],
               "sensed": sim.sensed.int().tolist(), "farbar": far.int().tolist(),
               "mode": self.out.mode.tolist(), "start": self.start_kind.tolist()}
        with open(self.digest_path, "a") as fh:
            fh.write(json.dumps(rec) + "\n")

    def _tgt3_hook(self, task, sim):
        """T-GT3 (test only): 'gt' moves the GT copies the critic reads (target, bar boxes) and the private hit bit after
        the emulator; 'det' perturbs the DetectorOutput (positive control)."""
        torch = _modules().torch
        if self.s["VNEXT_TEST_TGT3"] == "gt":
            sim.tgt = sim.tgt + 3.0 * torch.randn(sim.tgt.shape, generator=self.g["tgt3"], device=self.dev)
            sim.lo = sim.lo + 1.0
            sim.hi = sim.hi + 1.0
            sim.render.kind = torch.full_like(sim.render.kind, 4)
        elif self.s["VNEXT_TEST_TGT3"] == "det":
            on = sim.det.detected
            sim.det.u = sim.det.u + torch.where(on, torch.full_like(sim.det.u, 7.0), torch.zeros_like(sim.det.u))
            sim.det.w = sim.det.w * torch.where(on, torch.full_like(sim.det.w, 1.3), torch.ones_like(sim.det.w))

    # ---- transform_action_to_command ---------------------------------------------------------------------------------
    def command(self, task, actions):
        """Decision time: request -> D/F (pipeline.command) -> delay buffer -> delayed command as a controller action."""
        m = _modules()
        torch, SF = m.torch, m.SF
        out = self.out
        if out is None:
            raise RuntimeError("vnext: a command before the first observation")
        if self.mt is not None:                  # simulation side: the target moves during this control interval
            self.advance_target(task)
        a = actions.to(self.dev, torch.float32)
        v_des, yr, _ = actions_to_request(a, out.yaw, self.vmax, self.yaw_rate_max)
        v_cmd, yaw_cmd, finfo = self.pipe.command(out, v_des, yr, allow_latch=bool(self.s["VNEXT_STOP_HOLD_LATCH"]),
                                                  filter_level=str(self.s["VNEXT_FILTER_LEVEL"]))
        vH = finfo["v_cmd_H"]
        if float(self.s["VNEXT_TEST_GT_STOP_S"]) > 0:          # test only: GT stop before a crash ('reckless stopped')
            p, _, _, _ = self.true_state(task)
            lo, hi = self.boxes(task)
            ahead = p.clone()
            ahead[:, :2] = ahead[:, :2] + v_cmd[:, :2] * float(self.s["VNEXT_TEST_GT_STOP_S"])
            stop = clearance(ahead, lo, hi, self.floor_z) < self.crash_r + 0.10
            vH = torch.where(stop[:, None], torch.zeros_like(vH), vH)
            v_cmd = torch.where(stop[:, None], torch.zeros_like(v_cmd), v_cmd)
        cmd = torch.zeros(self.N, 4, device=self.dev)
        cmd[:, 0] = vH[:, 0] / self.vmax
        cmd[:, 1] = vH[:, 1] / self.vmax
        cmd[:, 3] = yaw_cmd / self.yaw_rate_max
        self.hist = torch.roll(self.hist, 1, dims=1)
        self.hist[:, 0] = cmd
        applied = delayed(self.hist, self.delay)
        z = torch.zeros_like(yr)
        self.u_policy = torch.stack([v_des[:, 0], v_des[:, 1], z, yr], -1)
        self.u_filt = torch.stack([v_cmd[:, 0], v_cmd[:, 1], z, yaw_cmd], -1)
        # F's own change (B0 preregistration section 14 item 1; bench reward_filter_f_only): F's input is the request
        # after D's overrides (STOP-HOLD latch, start-up scan, RECOVER / HOLD) and the caps; its output is F's command.
        # vz is ALT_HOLD's in both (identical) and zeroed here as in u_policy / u_filt (the wrapper commands no vz).
        f_in, f_out = finfo["u_f_in"], finfo["u_f_out"]
        self.uf_in = torch.stack([f_in[:, 0], f_in[:, 1], z, f_in[:, 3]], -1)
        self.uf_out = torch.stack([f_out[:, 0], f_out[:, 1], z, f_out[:, 3]], -1)
        self.finfo = finfo
        self.stats["interv"] += ((finfo["reason"] != SF.REASON_NONE) & ~finfo["scan"]).sum()
        self.stats["scan"] += finfo["scan"].sum()
        self.stats["latched"] += self.pipe.modes.latched.sum()
        return applied.to(actions.dtype)

    def advance_target(self, task):
        """Move the GT-routed target one control step and write it into the task (world frame), before the physics
        step (the task's own _advance_target is a no-op with NAVRL_TARGET_SPEED_FINAL=0)."""
        torch = _modules().torch
        if not bool(self.mt_init.all()):          # episodes started before the runtime existed: route from here
            self._init_routes(task, (~self.mt_init).nonzero().flatten())
        before = int(self.mt.plan_fail.sum())
        tp, tv = self.mt.step(self.dt)
        self.stats["target_plan_fail"] += int(self.mt.plan_fail.sum()) - before
        task.target_position[:] = tp.to(task.target_position.device, task.target_position.dtype)
        tvw = getattr(task, "target_vel_w", None)
        if tvw is not None:
            tvw[:] = tv.to(tvw.device, tvw.dtype)
        acc = (tv.to(self.dev,torch.float32)-self.tgt_v)/self.dt
        self.tgt_v = tv.to(self.dev, torch.float32).clone()
        if self.s.get("VNEXT_TARGET_QUAD",False):
            from motar_vnext.realism import target_attitude
            self.target_q = target_attitude(self.tgt_v,acc,self.t,self.target_phase,self.s["VNEXT_TARGET_WOBBLE_DEG"])

    # ---- compute_state_reward_and_terminations -----------------------------------------------------------------------
    def judge(self, task, crash_phys):
        m = _modules()
        torch, OR, PA, PL, LM, R, G = m.torch, m.OR, m.PA, m.PL, m.LM, m.R, m.G
        out = self.out
        with PL.tf32_disabled():
            p, q, v, _ = self.true_state(task)
            lo, hi = self.boxes(task)
            tgt = task.target_position.to(self.dev, torch.float32)
            tdist = (p - tgt).norm(dim=-1)
            clr = clearance(p, lo, hi, self.floor_z)
            if getattr(self,"dynobs",None) is not None and self.dynobs.count:
                c0,c1 = self.dynobs.xy(self.t),self.dynobs.xy(self.t+self.dt)
                # Moving boxes in a relative frame. Exact segment-to-box
                # clearance; subtract the bound on sine-vs-chord deviation.
                p0 = self.sim.p[:,:2]
                n,k = c0.shape[:2]
                rel0 = p0[:,None,:]-c0
                rel1 = p[:,None,:2]-c1
                half = self.dynobs.half.reshape(n*k,1,2)
                swept = segment_box_clearance_xy(rel0.reshape(n*k,2),rel1.reshape(n*k,1,2),-half,half)
                swept = swept.reshape(n,k).amin(-1)-.6*.25**2*self.dt**2/8
                clr = torch.minimum(clr,swept)
            crash = crash_phys.to(self.dev) | (clr < self.crash_r)
            contact = task.captured_now.to(self.dev).bool() | (tdist <= CONTACT_RADIUS_M)
            r_col = self.outc.cfg.target_collision_r_m                 # D-2026-12-04-3 (provisional 0.30 m)
            tcol = None
            if r_col is not None and not self.outc.cfg.contact_terminal:    # contact_terminal: pre-decision replay
                swept_d = OR.swept_min_distance(-self.los_prev, p - tgt)
                tcol = (tdist <= r_col) | (self.los_ok & (swept_d <= r_col))
            oob_xy = ((p[:, :2] < self.b_min[:, :2]) | (p[:, :2] > self.b_max[:, :2])).any(-1)
            oob_zlo = p[:, 2] < float(self.s["VNEXT_Z_MIN_M"])
            oob_zhi = p[:, 2] > float(self.s["VNEXT_Z_MAX_M"])
            oob = oob_xy | oob_zlo | oob_zhi
            timeout = task.sim_env.sim_steps.to(self.dev) >= self.episode_len
            mode = out.mode
            fin = mode == PA.FINAL
            origin_j, R_j = R.camera_pose(p, q, self.rcfg.mount_B, self.mount_pitch)
            tvis = gt_target_visible(self.cam_full, origin_j, R_j, tgt, lo, hi, self.det_cfg.los_eps_m)
            oc = self.outc.step(crash, contact, oob, fin, tdist, (v - self.tgt_v).norm(dim=-1), out.det_valid, timeout,
                            target_visible=tvis, stop_latched=self.pipe.modes.latched, box_clipped=out.clipped_now,
                            target_collision=tcol)
            self.contact_rec.step(contact if tcol is None else contact | tcol, self.los_prev, v, self.tgt_v, t=self.t,
                                  collision=tcol)
            self.los_prev = tgt - p
            self.los_ok[:] = True
            v_map = v if self.ego is None else self.ego.vec(v)     # the map is in the estimated frame
            ahead = out.p_est[:, None, :] + v_map[:, None, :] * (self.dt * torch.linspace(0.2, 1.0, 5,
                                                                                           device=self.dev))[
                None, :, None]
            cls_ahead = PL.query_classes(self.pipe.lmap, out.cls, ahead)
            unk_frac = ((cls_ahead == LM.UNKNOWN) | (cls_ahead == LM.STALE_FREE)
                        | (cls_ahead == LM.STALE_OCCUPIED)).float().mean(-1)
            mv = torch.atan2(v[:, 1], v[:, 0]) - G.yaw_of(q)
            mv = torch.atan2(torch.sin(mv), torch.cos(mv))
            confirmed = PA.mode_in(mode, (PA.OBSERVE, PA.FINAL)) & self.pipe.track.active
            if self.ego is None:
                trk_err = (self.pipe.track.x[:, :3] + self.centre - tgt).norm(dim=-1)
            else:                                                  # the track lives in the estimated frame
                trk_err = (self.pipe.track.x[:, :3] - self.ego.to_est(tgt - self.centre)).norm(dim=-1)
            r, terms = self.rew.step(outcome=oc, mass_ruled_out=out.mass_ruled_out, confirmed_track=confirmed,
                                     track_gt_err_m=trk_err, observe_mode=mode == PA.OBSERVE, detected=out.det_valid,
                                     target_dist=tdist, final_mode=fin, target_dist_prev=self.tdist_prev,
                                     obstacle_clear_m=clr - self.crash_r, speed_xy=v[:, :2].norm(dim=-1),
                                     move_angle_from_cam_rad=mv, unknown_frac=unk_frac, u_policy=self.uf_in,
                                     u_filtered=self.uf_out, du=self.u_filt - self.cmd_prev)
            self.tdist_prev = tdist
            self.cmd_prev = self.u_filt
        if not bool(torch.isfinite(r).all()):
            raise RuntimeError("vnext: non-finite reward; fail fast")
        term = (oc == OR.CRASH) | (oc == OR.CONTACT) | (oc == OR.OUT_OF_BOUNDS) | (oc == OR.SUCCESS) \
            | (oc == OR.SAFE_MISS) | (oc == OR.TARGET_COLLISION)
        task.rewards[:] = r.to(task.rewards.dtype)
        task.terminations[:] = term.to(task.terminations.dtype)
        task.captured_now = ((oc == OR.SUCCESS) | (oc == OR.SAFE_MISS)).to(task.terminations.device)
        task.crashed_now = ((oc == OR.CRASH) | (oc == OR.CONTACT) | (oc == OR.OUT_OF_BOUNDS)
                            | (oc == OR.TARGET_COLLISION)).to(
            task.terminations.device)
        task._vnext_outcome = oc
        task._vnext_terms = terms
        cr = self.contact_rec                                     # D-2026-12-04-2 per-env episode contact record
        task._vnext_contact_steps = cr.steps.clone()
        task._vnext_contact_onsets = cr.onsets.clone()
        task._vnext_contact_first_by = cr.first_by.clone()
        task._vnext_target_collision_by = cr.collision_by.clone()
        # which bound an OUT_OF_BOUNDS outcome violated (bit mask: 1 arena x/y edge, 2 z < Z_MIN, 4 z > Z_MAX; 0 for
        # every other outcome), per env for the episode records, counted per bound in the [vnext] line (C1 reporting)
        is_oob = oc == OR.OUT_OF_BOUNDS
        task._vnext_oob_bound = torch.where(is_oob, oob_xy.long() + 2 * oob_zlo.long() + 4 * oob_zhi.long(),
                                            torch.zeros_like(oc))
        st = self.stats
        st["steps"] += 1
        st["outcomes"] += torch.bincount(oc[oc >= 0], minlength=len(OR.OUTCOME_NAMES))[:len(OR.OUTCOME_NAMES)]
        st["oob_bound"] += torch.stack([(is_oob & oob_xy).sum(), (is_oob & oob_zlo).sum(), (is_oob & oob_zhi).sum()])
        ended = (term | timeout) & (self.contact_rec.steps > 0)
        st["contact_ep"] += torch.stack([ended.sum(), (ended & (self.contact_rec.first_by == OR.CONTACT_BY_OWN)).sum(),
                                         (ended & (self.contact_rec.first_by == OR.CONTACT_BY_TARGET)).sum()])
        for k, val in terms.items():
            st["terms"][k] = st["terms"].get(k, torch.zeros((), device=self.dev)) + val.sum()
        if st["steps"] % self.report_every == 0:
            self.report()
        return oc

    def report(self):
        m = _modules()
        torch, OR = m.torch, m.OR
        st = self.stats
        steps = max(1, st["steps"]) * self.N
        oc = st["outcomes"].tolist()
        eps = max(1, sum(oc[i] for i in range(len(oc)) if OR.OUTCOME_NAMES[i] != "final_reached"))
        parts = ["%s=%d(%.3f)" % (OR.OUTCOME_NAMES[i], oc[i], oc[i] / eps) for i in range(len(oc))]
        terms = " ".join("%s=%.4f" % (k, float(v) / steps) for k, v in sorted(st["terms"].items()))
        pl = st["place"].tolist()
        line = ("[vnext] steps=%d t=%.1f outcomes %s | per-env-step interv=%.4f scan=%.4f latched=%.4f | placement "
                "occluded=%d outfov=%d other=%d observe_band=%d test_final=%d fallback=%d | terms/env-step %s"
                % (st["steps"], self.t, " ".join(parts), float(st["interv"]) / steps, float(st["scan"]) / steps,
                   float(st["latched"]) / steps, pl[0], pl[1], pl[2], pl[3], pl[4], pl[5], terms))
        ob = st["oob_bound"].tolist()                             # OUT_OF_BOUNDS episodes per violated bound
        line += " | oob_bound xy=%d z_low=%d z_high=%d" % (ob[0], ob[1], ob[2])
        ce = st["contact_ep"].tolist()                            # D-2026-12-04-2: reported, not an outcome
        line += " | contact_flag episodes=%d first_own=%d first_target=%d" % (ce[0], ce[1], ce[2])
        if self.mt is not None:
            line += " | target static_fallback=%d plan_fail=%d plan_wall_s=%.1f" % (
                st["target_static_fallback"], st["target_plan_fail"], self.mt.plan_wall_s)
        if self.ego is not None:                                  # current E1 error over the envs (not a GT input)
            line += " | ego_e1 mean_err_m=%.4f max_err_m=%.4f mean_abs_psi_deg=%.4f" % (
                float(self.ego.delta().norm(dim=-1).mean()), float(self.ego.delta().norm(dim=-1).max()),
                math.degrees(float(self.ego.psi.abs().mean())))
        if self.dev.type == "cuda":
            line += " | vram_max_alloc_mb=%.0f vram_max_reserved_mb=%.0f" % (
                torch.cuda.max_memory_allocated(self.dev) / 2 ** 20, torch.cuda.max_memory_reserved(self.dev) / 2 ** 20)
        if self.profile and st["timing"]:
            n = max(1, st["obs_calls"])
            line += " | ms/obs " + " ".join("%s=%.2f" % (k, 1e3 * v / n) for k, v in sorted(st["timing"].items()))
        self.stream.write(line + "\n")
        self.stream.flush()
        self.write_obs_stats()

    # ---- reset_idx -----------------------------------------------------------------------------------------------
    def reset(self, task, env_ids):
        m = _modules()
        torch, DE, R, G = m.torch, m.DE, m.R, m.G
        ids = torch.as_tensor(env_ids, device=self.dev).long().flatten()
        if ids.numel() == 0:
            return
        n = int(ids.numel())
        if self.s["VNEXT_TEST_TGT3"] == "move":
            self._move_far_bars(task, ids)
        p = task.obs_dict["robot_position"][ids].to(self.dev, torch.float32)
        self.drift[ids] = 0.0
        if self.ego is not None:
            self.ego.reset(ids, p - self.centre[ids])
        self.pipe.reset(ids, p - self.centre[ids])
        self.outc.reset(ids)
        self.contact_rec.reset(ids)
        self.los_prev[ids] = task.target_position[ids].to(self.dev, torch.float32) - p
        self.los_ok[ids] = True
        self.rew.reset(ids)
        self.hist[ids] = 0.0
        self.delay[ids] = torch.randint(self.dmin, self.dmax + 1, (n,), generator=self.g["delay"], device=self.dev)
        self.range_scale[ids] = DE.sample_range_scale(n, self.det_cfg, generator=self.g["scale"], device=self.dev)
        self.mount_pitch[ids] = R.sample_mount_pitch(n, self.rcfg, self.g["mount"], self.dev)
        yaw_t = torch.rand(n, generator=self.g["place"], device=self.dev) * 2 * math.pi - math.pi
        if not bool(self.s["VNEXT_TARGET_YAW_RAND"]):
            yaw_t = torch.zeros_like(yaw_t)
        zero = torch.zeros_like(yaw_t)
        self.target_q[ids] = G.quat_from_euler(zero, zero, yaw_t)
        if self.s.get("VNEXT_TARGET_QUAD",False):
            width = .165 + torch.rand(n,generator=self.real_g,device=self.dev)*(.222-.165)
            self.target_half[ids] = torch.stack([width/2,width/2,width*.08],-1)
            self.target_phase[ids] = torch.rand(n,2,generator=self.real_g,device=self.dev)*2*math.pi
        if self.masks is not None:
            self.masks.reset(ids)
        self.cmd_prev[ids] = 0.0
        self.u_filt[ids] = 0.0
        self.u_policy[ids] = 0.0
        self.uf_in[ids] = 0.0
        self.uf_out[ids] = 0.0
        self.tdist_prev[ids] = (p - task.target_position[ids].to(self.dev, torch.float32)).norm(dim=-1)
        self.tgt_v[ids] = 0.0
        if self.mt is not None:                  # a new route from the placed target (GT bar AABBs, simulation side)
            self._init_routes(task, ids)
        if self.digest_path:
            lo, hi = self.boxes(task)
            if self.far_bars is None or self.far_bars.shape[1] != lo.shape[1]:
                self.far_bars = torch.zeros(self.N, lo.shape[1], dtype=torch.bool, device=self.dev)
            d = _box_gap(p[:, None, :2], lo[ids, :, :2], hi[ids, :, :2]).norm(dim=-1)
            self.far_bars[ids] = d > float(self.s["VNEXT_TEST_FAR_M"])

    def _init_routes(self, task, ids):
        torch = _modules().torch
        lo, hi = self.route_boxes(task)
        ctr, half = 0.5 * (lo[ids, :, :2] + hi[ids, :, :2]), 0.5 * (hi[ids, :, :2] - lo[ids, :, :2])
        self.mt.reset(ids, task.target_position[ids].to(self.dev, torch.float32), ctr, half, self.b_min[ids, :2],
                      self.b_max[ids, :2], self.mt_support, generator=self.g["tmotion"])
        self.mt_init[ids] = True
        self.stats["target_static_fallback"] += int(self.mt.start_fallback[ids].sum())

    def _move_far_bars(self, task, ids):
        """T-GT3 'move' (test only): shift every bar farther than VNEXT_TEST_FAR_M (xy) from the new start by +1 m in x
        when it stays inside the arena, in the simulator state (write_to_sim)."""
        torch = _modules().torch
        off, nb = int(task._bar_offset), int(task.n_bars_active)
        pos = task.obs_dict["obstacle_position"]
        start = task.obs_dict["robot_position"][ids, :2].to(pos.device)
        bxy = pos[ids, off:off + nb, :2]
        far = (bxy - start[:, None, :]).norm(dim=-1) > float(self.s["VNEXT_TEST_FAR_M"]) + 1.0
        inside = (bxy[..., 0] + 1.0) < (self.b_max[ids, None, 0].to(pos.device) - 0.5)
        shift = (far & inside).to(pos.dtype)
        new = pos[ids, off:off + nb, 0] + shift
        pos[ids.to(pos.device)[:, None], torch.arange(off, off + nb, device=pos.device)[None, :], 0] = new
        ige = getattr(getattr(task, "sim_env", None), "IGE_env", None)
        if ige is not None and hasattr(ige, "write_to_sim"):
            ige.write_to_sim()

    # ---- _sample_general_target --------------------------------------------------------------------------------------
    def _start_camera(self, task, ids, sp):
        m = _modules()
        torch, R, G = m.torch, m.R, m.G
        q0 = task.obs_dict["robot_orientation"][ids].to(self.dev, torch.float32)
        yaw0 = G.yaw_of(q0)
        zero = torch.zeros_like(yaw0)
        pitch0 = torch.full((int(ids.numel()),), math.radians(self.rcfg.mount_pitch_deg), device=self.dev)
        origin, _ = R.camera_pose(sp, G.quat_from_euler(zero, zero, yaw0), self.rcfg.mount_B, pitch0)
        return origin, yaw0

    def _clear(self, cand, lo, hi, b_min, b_max):
        torch = _modules().torch
        if cand.shape[1] > 64:
            return torch.cat([self._clear(cand[:,i:i+64],lo,hi,b_min,b_max) for i in range(0,cand.shape[1],64)],1)
        bmin = b_min.to(self.dev, torch.float32)[:, None, :2]
        bmax = b_max.to(self.dev, torch.float32)[:, None, :2]
        ok = ((cand[..., :2] >= bmin + 1.0) & (cand[..., :2] <= bmax - 1.0)).all(-1)
        if lo.shape[1] > 0:
            gap3 = _box_gap(cand[:, :, None, :2], lo[:, None, :, :2], hi[:, None, :, :2])
            ok = ok & (gap3.norm(dim=-1) > 0.6).all(-1)
            if self.mt is not None:              # route-safe start: outside every AABB inflated by support + margin
                e = self.mt_support + self.mt_cfg.tracking_margin_m
                ok = ok & (gap3.max(-1).values > e).all(-1)
        if self.mt is not None:
            m_ = self.mt_cfg.boundary_margin_m + self.mt_support
            ok = ok & ((cand[..., :2] > bmin + m_) & (cand[..., :2] < bmax - m_)).all(-1)
            # Placement must reject small disconnected pockets before selecting
            # an occluded/in-view candidate. No target relocation inside reset.
            ctr = 0.5 * (lo[..., :2] + hi[..., :2])
            half = 0.5 * (hi[..., :2] - lo[..., :2])
            ok &= _modules().MT.route_start_room_mask(cand[..., :2], ctr, half,
                                                       b_min[:, :2], b_max[:, :2],
                                                       self.mt_support, cfg=self.mt_cfg)
        return ok

    def place(self, task, env_ids, start_pos, b_min, b_max, k_cand=32):
        """Returns (goal [n, 3], ok [n] bool): OBSERVE-band in-view start with probability VNEXT_START_OBSERVE_FRAC (all
        episodes at 1.5-2.5 m with VNEXT_TEST_START=final), else hidden placement (bench._place_target rule)."""
        torch = _modules().torch
        ids = torch.as_tensor(env_ids, device=self.dev).long().flatten()
        n = int(ids.numel())
        g = self.g["place"]
        sp = start_pos.to(self.dev, torch.float32)
        alt = float(task.task_config.flight_altitude)
        lo_all, hi_all = self.boxes(task)
        lo, hi = lo_all[ids], hi_all[ids]
        if self.mt is not None:
            route_lo_all, route_hi_all = self.route_boxes(task)
            route_lo, route_hi = route_lo_all[ids], route_hi_all[ids]
        else:
            route_lo, route_hi = lo, hi
        origin, yaw0 = self._start_camera(task, ids, sp)
        # hidden candidates (bench rule)
        dmin, dmax = float(self.s["VNEXT_TARGET_DIST_MIN_M"]), float(self.s["VNEXT_TARGET_DIST_MAX_M"])
        ang = torch.rand(n, k_cand, generator=g, device=self.dev) * 2 * math.pi
        dist = dmin + torch.rand(n, k_cand, generator=g, device=self.dev) * (dmax - dmin)
        cand = torch.stack([sp[:, None, 0] + dist * torch.cos(ang), sp[:, None, 1] + dist * torch.sin(ang),
                            torch.full_like(dist, alt)], -1)
        occl = segment_blocked(origin, cand, lo, hi, eps_m=0.2)
        rel = cand - origin[:, None, :]
        brg = torch.atan2(rel[..., 1], rel[..., 0]) - yaw0[:, None]
        outfov = torch.atan2(torch.sin(brg), torch.cos(brg)).abs() > self.cam.hfov_rad * 0.5
        clear = self._clear(cand, route_lo, route_hi, b_min, b_max)  # b_min / b_max: rows of env_ids already
        pref = (occl & clear) if self.s["VNEXT_HIDDEN"] == "occluded" else ((occl | outfov) & clear)
        score = pref.float() * 2 + ((occl | outfov) & clear).float() + clear.float() * 0.5
        ar = torch.arange(n, device=self.dev)
        if self.s["VNEXT_TEST_TGT3"] == "move":        # test only: the second-best occluded candidate
            first = score.argmax(-1)
            score2 = score.clone()
            score2[ar, first] = -1.0
            second = score2.argmax(-1)
            use2 = (occl & clear)[ar, second] & (occl & clear)[ar, first]
            idx = torch.where(use2, second, first)
        else:
            idx = score.argmax(-1)
        goal, ok = cand[ar, idx], clear[ar, idx]
        o_ = occl[ar, idx] & ok
        f_ = outfov[ar, idx] & ok & ~o_
        kind = torch.zeros(n, dtype=torch.long, device=self.dev)
        # in-view starts (OBSERVE band, or the test-only FINAL start)
        if self.s["VNEXT_TEST_START"] == "final":
            want = torch.ones(n, dtype=torch.bool, device=self.dev)
            band, code = FINAL_START_M, 2
        else:
            frac = float(self.s["VNEXT_START_OBSERVE_FRAC"])
            want = torch.rand(n, generator=g, device=self.dev) < frac
            band, code = OBSERVE_BAND_M, 1
        if bool(want.any()):
            final = self.s["VNEXT_TEST_START"] == "final"
            kv = FINAL_START_CANDIDATES if final else k_cand
            half = self.cam.hfov_rad * 0.5 - math.radians(IN_VIEW_MARGIN_DEG)
            b = (torch.rand(n, kv, generator=g, device=self.dev) * 2 - 1) * half + yaw0[:, None]
            dv = band[0] + torch.rand(n, kv, generator=g, device=self.dev) * (band[1] - band[0])
            cv = torch.stack([sp[:, None, 0] + dv * torch.cos(b), sp[:, None, 1] + dv * torch.sin(b),
                              torch.full_like(dv, alt)], -1)
            okv = self._clear(cv, route_lo, route_hi, b_min, b_max) & ~segment_blocked(origin, cv, lo, hi, eps_m=0.2)
            if final:                       # v4: straight vehicle path clear of every bar footprint (test-only start)
                okv = okv & (segment_box_clearance_xy(sp[:, :2], cv[..., :2], lo[..., :2], hi[..., :2])
                             >= FINAL_START_SEG_CLEAR_M)
            jv = okv.float().argmax(-1)
            got = want & okv[ar, jv]
            goal = torch.where(got[:, None], cv[ar, jv], goal)
            ok = ok | got
            kind = torch.where(got, torch.full_like(kind, code), kind)
            o_, f_ = o_ & ~got, f_ & ~got
        self.start_kind[ids] = kind
        hid_other = ok & (kind == 0) & ~o_ & ~f_
        self.stats["place"] += torch.stack([o_.sum(), f_.sum(), hid_other.sum(), (kind == 1).sum(), (kind == 2).sum(),
                                            (~ok).sum()])
        return goal, ok


# ==== scripted actions for test drivers (bench behaviours; deployable inputs only) =====================================
def scripted_actions(task, behaviour, start_yaw=None):
    """Policy-shaped actions [N, 4] for the bench behaviours (bench.BEHAVIOURS subset) from the runtime's current
    PipelineStep: 'hover', 'reckless' (straight along start_yaw at planner A's search speed), 'planner' (E_A's request),
    'strafe_blind' / 'strafe_aligned' (sideways to start_yaw; camera kept on start_yaw or turned to the motion). The
    command then passes the normal D/F layer and delay. Test drivers only (the Isaac reward-ordering check)."""
    m = _modules()
    torch = m.torch
    rt = _rt(task)
    out = rt.out
    N, dev = rt.N, rt.dev
    pc = rt.pcfg.planner_cfg
    if behaviour not in BEHAVIOURS:
        raise ValueError("unknown behaviour %r" % behaviour)
    if behaviour == "hover":
        return torch.zeros(N, 4, device=dev)
    if behaviour == "planner":
        v, yr = rt.pipe.motion_a(out)
        return request_to_actions(v, yr, out.yaw, rt.vmax, rt.yaw_rate_max)
    if start_yaw is None:
        raise ValueError("%s needs start_yaw [N]" % behaviour)
    mdir = start_yaw if behaviour == "reckless" else start_yaw + 0.5 * math.pi
    v = torch.stack([pc.v_search_mps * torch.cos(mdir), pc.v_search_mps * torch.sin(mdir)], -1)
    if behaviour == "reckless":
        yr = torch.zeros(N, device=dev)
    else:
        tgt_yaw = start_yaw if behaviour == "strafe_blind" else mdir
        dy = torch.atan2(torch.sin(tgt_yaw - out.yaw), torch.cos(tgt_yaw - out.yaw))
        yr = (2.0 * dy).clamp(-pc.yaw_rate_max, pc.yaw_rate_max)
    return request_to_actions(v, yr, out.yaw, rt.vmax, rt.yaw_rate_max)


# ==== install ========================================================================================================
def _rt(task):
    rt = getattr(task, "_vnext_rt", None)
    if rt is None:
        s = getattr(type(task), "_vnext_settings", None)
        if s is None:
            raise RuntimeError("vnext runtime requested on a class without install_task")
        rt = VNextRuntime(task, s)
        task._vnext_rt = rt
    return rt


def contract_problems(task_config):
    """The installed task_config must carry the vNext contract (defense in depth behind task_env_problems)."""
    problems = []
    vis = getattr(task_config, "vision", None)
    per = getattr(task_config, "perception", None)
    tm = getattr(task_config, "target_motion", None)
    den = getattr(task_config, "density", None)
    if vis is None or not bool(getattr(vis, "enable", False)):
        problems.append("vision.enable must be True")
    if per is not None and bool(getattr(per, "enable", False)):
        problems.append("perception.enable must be False")
    if int(getattr(task_config, "episode_len_steps", -1)) != 600:
        problems.append("episode_len_steps must be 600")
    if abs(float(getattr(task_config, "max_velocity", -1)) - MAX_VELOCITY_MPS) > 1e-9:
        problems.append("max_velocity must be %.1f (D-2026-12-01-5)" % MAX_VELOCITY_MPS)
    if abs(float(getattr(task_config, "yaw_rate_max", -1)) - 1.5708) > 1e-9:
        problems.append("yaw_rate_max must be 1.5708 (90 deg/s, D-2026-11-30-6)")
    if int(getattr(task_config, "action_space_dim", -1)) != 4:
        problems.append("action_space_dim must be 4")
    if tm is not None:
        if str(getattr(tm, "dynamics", "legacy")) != "legacy":
            problems.append("target_motion.dynamics must be legacy")
        if float(getattr(tm, "speed_final", 0.0)) != 0.0 or float(getattr(tm, "speed_fixed", -1.0)) >= 0.0:
            problems.append("task-side target motion must be off (speed_final 0, no fixed speed): the vNext wrapper "
                            "moves the target (moving_target.GTRouteTarget)")
        if str(getattr(tm, "route_mode", "off")).strip().lower() not in ("", "off"):
            problems.append("target_motion.route_mode must be off (the wrapper runs the GT route planner itself)")
    if den is not None and bool(getattr(den, "use_density_curriculum", False)):
        problems.append("density curriculum must be off (fixed bar count)")
    if vis is not None and float(getattr(vis, "fov_curriculum_epochs", 0.0)) > 0.0:
        problems.append("vision.fov_curriculum_epochs must be 0 (no spawn-yaw alignment to the target)")
    return problems


def apply_config(task_config, s):
    """Set the schema dimensions, the contact radius of the task's swept test and the flight altitude on task_config
    before the task is built. Returns before / after records."""
    OB = _modules().OB
    fields = ("observation_space_dim", "state_space_dim", "success_radius", "flight_altitude")
    before = {k: getattr(task_config, k, None) for k in fields}
    task_config.observation_space_dim = int(OB.ACTOR_FLAT_DIM)
    task_config.state_space_dim = int(OB.CRITIC_DIM)
    task_config.success_radius = float(CONTACT_RADIUS_M)
    task_config.flight_altitude = float(FLIGHT_ALTITUDE_M)
    after = {k: getattr(task_config, k, None) for k in fields}
    return {"config_before": before, "config_after": after}


def _ego_record(s):
    """Receipt record of the ego-estimate error model."""
    if s["VNEXT_DRIFT"] == "e1":
        X1 = _modules().X1
        xc = X1.X1Config()
        return {"model": "e1", "source": "motar_vnext/x1_memory.py (X1Config, to_est, rotate_z)",
                "rho_range": list(xc.rho_range), "yaw_rw_deg_sqrt_min": float(xc.yaw_rw_deg_sqrt_min), "jumps": False}
    if float(s["VNEXT_DRIFT_MPS"]) > 0:
        return {"model": "random_walk", "drift_mps": float(s["VNEXT_DRIFT_MPS"])}
    return {"model": "off"}


def install_task(task_cls, s, task_config=None):
    """Wrap / replace the methods listed in WRAPPED / REPLACED on task_cls. Refuses a second install, any other runtime
    wrapper on the class, and (with task_config) a config outside the vNext contract."""
    m = _modules()
    torch, PL = m.torch, m.PL
    if getattr(task_cls, "_vnext_settings", None) is not None:
        raise RuntimeError("vnext already installed on %r" % task_cls)
    others = [a for a in OTHER_WRAPPER_ATTRS if getattr(task_cls, a, None) is not None]
    if others:
        raise RuntimeError("vnext must be the only runtime wrapper; found %s" % ", ".join(others))
    if task_config is not None:
        problems = contract_problems(task_config)
        if problems:
            raise RuntimeError("vnext task_config contract: " + "; ".join(problems))
    orig = {name: getattr(task_cls, name) for name in WRAPPED + REPLACED}

    def transform_action_to_command(self, actions):
        return orig["transform_action_to_command"](self, _rt(self).command(self, actions))

    def compute_state_reward_and_terminations(self, *args, **kwargs):
        crash_phys = (self.obs_dict["crashes"] > 0).clone()     # read first: the original overwrites this tensor
        out = orig["compute_state_reward_and_terminations"](self, *args, **kwargs)
        _rt(self).judge(self, crash_phys)
        return out

    def reset_idx(self, env_ids):
        with PL.tf32_disabled():
            out = orig["reset_idx"](self, env_ids)
        if env_ids is not None and len(env_ids) > 0:
            _rt(self).reset(self, env_ids)
        return out

    def _sample_general_target(self, env_ids, start_pos, b_min, b_max, bars_xy, bar_half):
        goal = orig["_sample_general_target"](self, env_ids, start_pos, b_min, b_max, bars_xy, bar_half)
        cand, ok = _rt(self).place(self, env_ids, start_pos, b_min, b_max)
        goal = goal.clone()
        okd = ok.to(goal.device)
        goal[okd] = cand[ok].to(goal.device, goal.dtype)
        return goal

    def process_obs_for_task(self):
        _rt(self).observe(self)

    def add_static_safety_reward(self):
        return None

    task_cls.transform_action_to_command = transform_action_to_command
    task_cls.compute_state_reward_and_terminations = compute_state_reward_and_terminations
    task_cls.reset_idx = reset_idx
    task_cls._sample_general_target = _sample_general_target
    task_cls.process_obs_for_task = process_obs_for_task
    task_cls.add_static_safety_reward = add_static_safety_reward
    task_cls._vnext_settings = dict(s)
    _INSTALLED["task"] = (task_cls, orig)
    OB = m.OB
    return {"wrapped": list(WRAPPED), "replaced": list(REPLACED), "map_preset": MAP_PRESET,
            "r6_free_sphere_m": R6_FREE_SPHERE_M, "reach_free_sphere_m": REACH_FREE_SPHERE_M,
            "r6_target_keepout": R6_TARGET_KEEPOUT, "command_order": "decision-time D/F, then delay (C-H)",
            "target_motion": ("static (test only)" if s.get("VNEXT_TEST_STATIC_TARGET") else
                              "GT-routed moving target U[1.0, 1.5] m/s (motar_vnext.moving_target, D-2026-12-01-5)"),
            "max_velocity_mps": MAX_VELOCITY_MPS,
            "reward_filter_term": "F only: |u_f_in - u_f_out| (pipeline.command), not D's overrides",
            "ego_error_model": _ego_record(s), "track_meas_model": str(s["VNEXT_TRACK_MEAS"]),
            "scan_effective": bool(s["VNEXT_SCAN"]) and not bool(s["VNEXT_TEST_NOSCAN"]),
            "actor_flat_dim": int(OB.ACTOR_FLAT_DIM), "actor_vec_dim": int(OB.ACTOR_VEC_DIM),
            "critic_dim": int(OB.CRITIC_DIM), "schema_version": OB.SCHEMA_VERSION, "torch": torch.__version__,
            "test_switches_on": test_switches_on(s)}


def install(s, task_config):
    """Production install (tools/vnext_entry.py), before runner.py builds the task."""
    from aerial_gym.task.navrl_task import navrl_task

    problems = task_env_problems(settings=s)
    if problems:
        raise RuntimeError("vnext environment contract: " + "; ".join(problems))
    info = install_task(navrl_task.NavRLTask, s, task_config)
    info.update(apply_config(task_config, s))
    info["settings"] = {k: (list(v) if isinstance(v, tuple) else v) for k, v in s.items()}
    info["render_module"] = str(RENDER_PATH)
    return info


def uninstall():
    """Tests only: restore the original methods."""
    entry = _INSTALLED.pop("task", None)
    if entry is not None:
        cls, orig = entry
        for name, fn in orig.items():
            setattr(cls, name, fn)
        if "_vnext_settings" in cls.__dict__:
            delattr(cls, "_vnext_settings")
