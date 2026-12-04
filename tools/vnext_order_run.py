"""Runner of the vNext Isaac scripted reward-ordering check (preregistration draft
`prereg_vnext_isaac_order_v1`; spec docs/plans/vnext_design_spec_2026-11-30.md section 21.9 "reward ordering check").

No learning. Scripted behaviours (and planner A) drive the vNext environment through the same action path as a policy
(policy-shaped action -> D/F layer -> delay buffer -> controller), one process per (behaviour, seed), and every per-step
input of OutcomeTracker.step / RewardComputer.step is logged so that tools/vnext_order_analyse.py can recompute outcomes
and returns offline (wiring identity, known-bad reward settings) and evaluate items I1a-I6.

usage (PY = /home/fair/miniconda3/envs/aerialgym/bin/python, PYTHONNOUSERSITE=1):
  $PY -B tools/vnext_order_run.py plan --stage v3                         the batch list (no side effects)
  $PY -B tools/vnext_order_run.py project --qualification-run <stage0> [--stage v3]   compute rule (no side effects)
  $PY -B tools/vnext_order_run.py launch --backend isaac --stage stage0|v3 --prereg docs/plans/<committed>.md \\
        --ec1-receipt <B0 receipt.json> --out ~/motar_tmp/vnext_<date>/isaac_order [--envs 96] [--drop-63003] [--resume]
  $PY -B tools/vnext_order_run.py launch --backend bench --stage bench_dev --dev-no-prereg --out <new folder> \\
        [--envs 4 --max-steps 120 --bench-episode-steps 120 --bench-bars 205]
  $PY -B tools/vnext_order_run.py worker ...                               one batch (launch starts these)

Backends
  isaac  Isaac Gym NavRLTask + the committed runtime wrapper (aerial_gym/task/navrl_task/navrl_vnext.py, installed as
         tools/vnext_entry.py installs it), built with task_registry.make_task; needs the GPU, the user's approval and the
         committed ordering preregistration.
  bench  CPU only: a NavRLTask-shaped task (the surface navrl_vnext reads, as in tests/test_vnext_isaac_wrapper.py) on a
         motar_vnext/bench.py layout (scene.random_bar_scene, bars as 3 m boxes) with bench.dynamics_step (first-order
         velocity response, convention C-H). The REAL VNextRuntime (command / judge / reset / placement / observe), the
         same requesters, forced modes, GT stop, capture hooks, log format and analysis run on it. Not Isaac dynamics;
         its numbers are development values, never results.

Behaviours (draft section 5; BEHAVIOURS below): HOVER, RECKLESS, RECKLESS_GTSTOP, A_R6, STRAFE_BLIND, STRAFE_ALIGNED,
A_OFF (start S_H = the hidden start of the training contract) and FINAL_030, FINAL_060, FINAL_075, FINAL_CYCLE, A_FINAL
(start S_F = VNEXT_TEST_START=final). Scripted commands are converted to policy actions with
navrl_vnext.request_to_actions and enter task.step like a policy's (D's latch / scan / caps, F, delay).
  - GT-scripted FINAL controls (v3; FINAL_030 / 060 / 075 are historical ids): D forced into FINAL by the committed
    switch VNEXT_TEST_FORCE_FINAL=1; a closed-loop distance hold on the MEASURED (GT) state, every step to the end of
    the episode (no open-loop stop latch): with d the 3D GT centre distance, v_c the measured GT closing speed
    (vehicle velocity projected on the line to the target) and e = d - d_hold - v_c * T_la (T_la = 0.5 s, the dead
    time plus lag fitted from the v2 Isaac logs), the signed closing-speed command is
    min(0.5, k_p e, sqrt(2 a_b e)) for e > 0 and max(-0.3, k_p e) otherwise (k_p = 1.2 /s, a_b = 0.4 m/s^2), along
    the horizontal GT bearing; yaw toward the GT bearing, gain 2.0, clamp 90 deg/s. Hold targets FINAL_HOLD_M:
    FINAL_030 0.10 m (drives into the 0.40 m contact radius: CONTACT control), FINAL_060 0.60 m (= d*, the reward's
    designed stop: SUCCESS control), FINAL_075 0.77 m (inside the (0.70, 0.85] band: SAFE_MISS control). stop_step /
    PHASE_STOPPED record the first decision with e <= 0 (bookkeeping only; the hold stays closed-loop).
    v2 law (withdrawn, run2 V4 failure): v = min(0.5, sqrt(0.1^2 + 2 * 0.5 * max(0, d - v_prev * 0.2 - d_stop))) with
    v_prev the previous COMMANDED speed and a latched zero command; it overshot d_stop by about 0.18 m in Isaac.
  - FINAL_CYCLE: per-env phases APPROACH (the hold law toward 0.60 m until d <= 1.6 m; D forced FINAL), RETREAT (0.5 m/s away
    along the bearing until d >= 2.6 m; D forced OBSERVE), five cycles, then HOLD at 2.5 m (OBSERVE law, gain 0.8, |v|
    <= 0.5; D forced OBSERVE). The per-env forced mode is applied by this runner right before each step
    (pipe.modes.mode and the step's PipelineStep.mode), because the committed switch forces FINAL for all envs only.
  - RECKLESS_GTSTOP: RECKLESS until the GT clearance (vehicle centre to the nearest obstacle surface, the quantity the
    CRASH test compares with 0.18 m; navrl_vnext.clearance) is <= 0.60 m, then a zero command for the rest of the
    episode (latched per env).
First episode of every env only; later episodes after an auto-reset get a zero command and are not logged.

Moving target (2026-12-02, D-2026-12-01-5): the environment pins follow the vNext contract (NAVRL_MAX_VELOCITY 2.0; the
wrapper moves the target). The GT-scripted FINAL / CYCLE controls work in the target's frame: v_c is the RELATIVE closing
speed ((v - v_target) projected on the line) and every command adds the GT target velocity (velocity matching), e.g.
FINAL: v_target + u x the signed law above. HOVER / RECKLESS / STRAFE stay open-loop. The committed ordering
preregistrations (v1-v3) and their runs covered a static target only; a moving-target ordering needs a new
preregistration (and the static-target runs are not comparable).

Per-step log (steps_<B>_<seed>.npz, arrays [T, N] with T = the last first-episode step + 1): 12 float32 fields
(F32_FIELDS), RewardComputer.step's u_policy, u_filtered and du exactly as passed (float32 x 4 each; the wrapper's
choice of these inputs may change, B0 preregistration open item 1, and the log follows it), a 13-bit flag word (uint16,
BITS) and four int8 fields (Isaac outcome, D mode, F reason, scripted phase): 102 bytes per env-step uncompressed
(np.savez_compressed on disk); plus per-env layout arrays. episodes_<B>_<seed>.json: per-env first-episode records (outcome, return, Isaac
per-term sums, layout hash, placement kind, path length, cycles, stop steps) and the batch record (settings, env
difference to the EC-1 receipt, source SHA-256 pins, timing, VRAM, host crash counts, log size and bytes per episode).

Guards: the ordering preregistration must be tracked, committed and unmodified (isaac always; bench unless
--dev-no-prereg, which allows only the development seeds 69xxx and marks every record DEV); a clean worktree (isaac);
PYTHONPATH = this repository and aerial_gym resolving inside it (isaac); exactly one CUDA device (isaac) / none
(bench); the VNEXT_* settings and the NavRLTask environment contract (navrl_vnext.settings_from_env /
task_env_problems); the child environment may differ from the EC-1 receipt only in ALLOWED_DIFF (draft section 3) and
the dropped instrumentation names; no output file is ever overwritten (exclusive create); launch resumes only with
--resume and never repeats a completed batch or a failed attempt (unless --retry-failed); per process: timeout -k 30,
cores, RSS cap, host crash count before / after (a rise stops the stage: VOID_HOST_FAULT), nvidia-smi VRAM poll, GPU
guard (no other CUDA compute process except RustDesk, no NavRL training), display baseline and load recorded.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from dataclasses import asdict

ROOT = pathlib.Path(__file__).resolve().parents[1]
RL_DIR = ROOT / "aerial_gym" / "rl_training" / "rl_games"
VNEXT_MODULE = ROOT / "aerial_gym" / "task" / "navrl_task" / "navrl_vnext.py"
ENTRY_MODULE = ROOT / "tools" / "vnext_entry.py"
THIS = pathlib.Path(__file__).resolve()
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
PYTHON = os.environ.get("VNEXT_ORDER_PYTHON", "/home/fair/miniconda3/envs/aerialgym/bin/python")
FORMAT = "vnext-order-log-v2"
EPISODE_STEPS = 600
ISAAC_RUN_CORES = "0-3,8-11,14-23"
BENCH_RUN_CORES = "8-11"
RSS_CAP_GB_DEFAULT = 24
BENCH_AS_CAP_GB = 16
VRAM_LIMIT_MIB = 7444
LOAD_MAX = 3.0
# v3 in-runner cool-down (run2 review F6): before every Isaac batch wait until the 1-min load is <= LOAD_WAIT_MAX
# (polled every LOAD_WAIT_POLL_S, logged as a ledger "cooldown" event) inside the stage deadline; the GPU guard's
# LOAD_MAX refusal stays as the hard limit. Replaces run2's operator wait-and---resume loop.
LOAD_WAIT_MAX = 1.5
LOAD_WAIT_POLL_S = 10.0
# v3 review r1 P3-4: an interpreted stage starts only on an idle host (1-min load <= this), checked before any batch
IDLE_LOAD_START_MAX = 1.0
# v3 compute rule (review r1 P2-1), fixed before measurement: the projected interpreted stage adds, per batch, the cool-down
# allowance W = max(COOLDOWN_FLOOR_S, median of Stage 0's counted cool-down waits); counted = every Stage 0 ledger
# 'cooldown' event with status OK except the first one (the wait before the first batch reflects the host before the
# unit, not the unit's own load). The median is robust to one long wait. Total = Stage 0 elapsed + projected stage.
COOLDOWN_FLOOR_S = 30.0
PROJECTION_LIMIT_S = 90 * 60
STEP_FLOOR_S, PLANNER_RATIO_FLOOR, BUILD_FLOOR_S = 0.124106, 2.5, 30.0
# v3 review r1 P3-3: Stage 0 V4 floor stricter than the interpreted 90 % (each FINAL control's share >= 95 %)
STAGE0_V4_MIN_SHARE = 0.95
POLL_S = 0.5
CAP_S = {"scripted": 360, "planner": 720}         # per process (draft section 12)
# v3: stage0 40 min (four full-length FINAL batches and the in-runner cool-down; was 30), interpreted stages 90 min
STAGE_CAP_S = {"stage0": 40 * 60, "stage1": 90 * 60, "void_rerun": 90 * 60, "v3": 90 * 60,
               "dev_stage0": 40 * 60, "dev_full": 90 * 60}
CRASH_RE = r"Machine check|segfault|general protection"

# ---- behaviours (draft section 5) ------------------------------------------------------------------------------------
# start: S_H hidden start (training contract) / S_F test FINAL start; requester; F level; latch; scan; forced mode;
# seed group: SH (first two S_H seeds), SH3 (+ the third), SH1 (first S_H seed only), SF.
BEHAVIOURS = {
    "HOVER":           dict(start="S_H", req="hover",          filt="R6",  latch=1, scan=1, force="", seeds="SH3"),
    "RECKLESS":        dict(start="S_H", req="reckless",       filt="OFF", latch=1, scan=1, force="", seeds="SH"),
    "RECKLESS_GTSTOP": dict(start="S_H", req="reckless_gtstop", filt="OFF", latch=1, scan=1, force="", seeds="SH"),
    "A_R6":            dict(start="S_H", req="planner",        filt="R6",  latch=1, scan=1, force="", seeds="SH3"),
    "STRAFE_BLIND":    dict(start="S_H", req="strafe_blind",   filt="OFF", latch=1, scan=1, force="", seeds="SH"),
    "STRAFE_ALIGNED":  dict(start="S_H", req="strafe_aligned", filt="OFF", latch=1, scan=1, force="", seeds="SH"),
    "A_OFF":           dict(start="S_H", req="planner",        filt="OFF", latch=1, scan=1, force="", seeds="SH1"),
    "FINAL_030":       dict(start="S_F", req="final_0.10",     filt="OFF", latch=0, scan=0, force="FINAL", seeds="SF"),
    "FINAL_060":       dict(start="S_F", req="final_0.60",     filt="OFF", latch=0, scan=0, force="FINAL", seeds="SF"),
    "FINAL_075":       dict(start="S_F", req="final_0.77",     filt="OFF", latch=0, scan=0, force="FINAL", seeds="SF"),
    "FINAL_CYCLE":     dict(start="S_F", req="final_cycle",    filt="OFF", latch=0, scan=0, force="CYCLE", seeds="SF"),
    "A_FINAL":         dict(start="S_F", req="planner",        filt="R6",  latch=1, scan=1, force="", seeds="SF"),
}
PLANNER_REQ = ("planner",)
# D's RECOVER stays off as in B0; name it explicitly for the planner-A behaviours.
PLANNER_RECOVER = "0"
ORDER_KIND = "isaac_order"
# seed sets: SH = S_H seeds of every S_H behaviour, SH3 = the extra seed of HOVER / A_R6 (I1b power), SF = S_F seed
SEED_SETS = {
    "stage1":     {"SH": (63001, 63002), "SH3": (63003,), "SF": (63011,)},
    "void_rerun": {"SH": (63201, 63202), "SH3": (63203,), "SF": (63211,)},
    "v3":         {"SH": (63101, 63102), "SH3": (63103,), "SF": (63111,)},       # v3 fix-and-rerun (v2 section 9)
    "stage0":     {"SH": (69721,), "SH3": (), "SF": (69731,)},                  # v3: fresh development seeds
    # v4 Isaac DEV run (D-2026-12-01-4: development runs need GPU approval and a run plan, no preregistration; results
    # labelled DEV): fresh development seeds, never the judgement seeds 63101-63103/63111
    "dev_stage0": {"SH": (69741,), "SH3": (), "SF": (69751,)},
    "dev_full":   {"SH": (69761, 69762), "SH3": (69763,), "SF": (69771,)},
    "bench_dev":  {"SH": (69801, 69802), "SH3": (69803,), "SF": (69811,)},
}
STAGES = {  # stage -> (seed set, default envs, default max steps, interpreted?)
    "stage1": ("stage1", 128, EPISODE_STEPS, True), "void_rerun": ("void_rerun", 128, EPISODE_STEPS, True),
    "v3": ("v3", 128, EPISODE_STEPS, True), "stage0": ("stage0", 128, 120, False),
    "dev_stage0": ("dev_stage0", 128, 120, False), "dev_full": ("dev_full", 128, EPISODE_STEPS, False),
    "bench_dev": ("bench_dev", 4, 120, False)}
DEV_SEED_RANGE = (69000, 69999)
# interpreted seed sets already consumed by a measured gate run (v2 run2, ORDER_INVALID): never launched again
SPENT_STAGES = ("stage1",)
# Isaac DEV stages (D-2026-12-01-4; launched with --dev, no preregistration, labels DEV_NOT_INTERPRETED): dev_stage0 has the
# Stage 0 shape, dev_full the interpreted-stage shape (20 batches x 600 steps) and qualifies on dev_stage0 (memory)
DEV_ISAAC_STAGES = ("dev_stage0", "dev_full")
STAGE0_LIKE = ("stage0", "dev_stage0")
QUAL_STAGE = {"stage1": "stage0", "void_rerun": "stage0", "v3": "stage0", "dev_full": "dev_stage0"}
# v3 Stage 0 stop rule: these S_F scripted controls play whole episodes in Stage 0 so that V4 (control realisation)
# is evaluated before any interpreted seed; every other Stage 0 batch stays at the 120-step prefix.
STAGE0_FULL_LENGTH = ("FINAL_030", "FINAL_060", "FINAL_075", "FINAL_CYCLE")
# draft section 3: the only keys in which the child environment may differ from the EC-1 (B0) receipt
ALLOWED_DIFF = ("VNEXT_FILTER_LEVEL", "VNEXT_STOP_HOLD_LATCH", "VNEXT_SCAN", "VNEXT_TEST", "VNEXT_TEST_START",
                "VNEXT_TEST_FORCE_FINAL", "VNEXT_TEST_GT_STOP_S", "NAVRL_SEED", "VNEXT_SEED",
                "VNEXT_DRIFT", "VNEXT_TRACK_MEAS")
# Ordering preserves B0's zero ego drift; ray-aligned track covariance is a preregistered pre-C1 source correction.
# B0's chosen Warp receipt already has the 0.5 m/s altitude cap (it is not an allowed environment difference).
ORDER_ENV = {"NAVRL_ALT_HOLD_VMAX": "0.5", "VNEXT_DRIFT": "off", "VNEXT_TRACK_MEAS": "ray"}
# instrumentation of the B0 launcher (timing, digests, receipt path, run tag): dropped, never environment
DROPPED = ("VNEXT_PROFILE", "VNEXT_OBS_DIGEST", "VNEXT_RECEIPT", "VNEXT_OUT_ROOT", "AERIAL_RUN_TAG")
ENV_PREFIXES = ("NAVRL_", "VNEXT_", "AERIAL_")
# source files whose SHA-256 must equal the EC-1 receipt's (keys of vnext_entry.HASHED + motar_vnext/*.py)
PIN_KEYS_ENV = ("navrl_vnext", "vnext_warp_render", "navrl_task", "navrl_task_config", "navrl_bars_env",
                "env_object_config", "lee_controller_config_navrl", "robot_config")
# Named corrections since the chosen Warp B0 receipt. These are NOT hash-check exemptions: every source must match
# the committed ordering preregistration's exact launch pin. Unlisted sources still have to match B0 too.
PIN_EXCEPTIONS = ("navrl_vnext", "motar_vnext/belief.py", "motar_vnext/bench.py", "motar_vnext/pipeline.py",
                  "motar_vnext/planner_a.py", "motar_vnext/safety_filter.py", "motar_vnext/x2f.py")
PIN_ROW = re.compile(r"^\|\s*`([^`]+)`\s*\|\s*`([0-9a-f]{64})`\s*\|", re.M)
# B0 (2026-12-01, label B0_PASS_O_REVIEW) chose the Warp path: the EC-1 receipt of an interpreted isaac stage must carry
# VNEXT_WARP=1 (the runner inherits VNEXT_WARP from the receipt; a torch-path receipt is refused).
REQUIRED_WARP = "1"
# development EC-1 for the bench backend when no B0 receipt exists (tools/train_vnext_c.sh kind b0 task environment)
DEV_EC1_ENV = {
    "AERIAL_GYM_SIM_NAME": "base_sim", "NAVRL_VISION": "1", "NAVRL_PERCEPTION": "0", "NAVRL_GENERAL_TRAIN": "1",
    "NAVRL_FOV_CURRICULUM_EPOCHS": "0", "NAVRL_TARGET_DYNAMICS": "legacy", "NAVRL_TARGET_SPEED_FINAL": "0",
    "NAVRL_ARENA_XY": "40", "NAVRL_ARENA_Z": "3", "NAVRL_BAR_POOL": "bars_h3_thin",
    "NAVRL_PLACEMENT_MODE": "footprint_clearance", "NAVRL_PLACEMENT_SURFACE_CLEARANCE_M": "0.45",
    "NAVRL_BAR_X_MIN": "0.0", "NAVRL_BAR_X_MAX": "1.0", "NAVRL_DENSITY_CURRICULUM": "0", "NAVRL_NUM_BARS": "205",
    "NAVRL_MAX_BARS": "205", "NAVRL_EPISODE_LEN_STEPS": "600", "NAVRL_MAX_VELOCITY": "2.0",
    "NAVRL_YAW_RATE_MAX": "1.5708", "NAVRL_ALT_HOLD_VMAX": "0.5", "NAVRL_MAX_TILT_DEG": "45.0",
    "NAVRL_GENERAL_GOAL_DIST_MIN": "5.0", "NAVRL_GENERAL_GOAL_DIST_MAX": "15.0", "NAVRL_SPEED_GOVERNOR": "off",
    "NAVRL_CRASH_DIAG": "1", "NAVRL_SEED": "1", "VNEXT_SEED": "7001", "VNEXT_START_OBSERVE_FRAC": "0.0",
    "VNEXT_MASK_LIBRARY": str(pathlib.Path.home() / "motar_tmp" / "cams3_20261127" / "mask_library_v1.npz"),
    "VNEXT_MASK_SHA256": "55c781136c3ce26635cab61d11c2e5fe4cbdcd28a7433cb6c315f858c603a351",
}

# ---- log format -------------------------------------------------------------------------------------------------------
F32_FIELDS = ("target_dist", "rel_speed", "mass_ruled_out", "track_gt_err", "obstacle_clear", "speed_xy", "move_angle",
              "unknown_frac", "target_dist_prev", "r_wrapper", "r_task", "z")
VEC_FIELDS = ("u_policy", "u_filt", "du")    # RewardComputer.step's u_policy / u_filtered / du, all 4 entries
BITS = ("crash", "contact", "oob", "final", "detected", "timeout", "tvis", "confirmed", "observe", "latched",
        "track_active", "scan", "box_clipped")
I8_FIELDS = ("outcome", "mode", "reason", "phase")
BYTES_PER_ENV_STEP = 4 * len(F32_FIELDS) + 4 * 4 * len(VEC_FIELDS) + 2 + len(I8_FIELDS)
PHASE_NONE, PHASE_GO, PHASE_STOPPED, PHASE_RETREAT, PHASE_HOLD = 0, 1, 2, 3, 4
GT_STOP_CLEAR_M = 0.60
VNEXT_SEED_OFFSET = 7000             # VNEXT_SEED = 7000 + seed (B0 preregistration section 3, train_vnext_c.sh)
CYCLE_NEAR_M, CYCLE_FAR_M, CYCLE_N, CYCLE_HOLD_M = 1.6, 2.6, 5, 2.5
WORKER_DONE = "[vnext-order] WORKER_DONE "
# v3 closed-loop FINAL hold on the measured GT state (module docstring); constants fitted/tuned on the run2 Isaac logs
# (two-lag speed response after delay + 1 steps) and checked on the CPU bench, never on interpreted seeds.
FINAL_LAW = dict(vmax=0.5, v_back=0.3, k_p=1.2, a_brake=0.4, lookahead_s=0.5, yaw_gain=2.0)
FINAL_HOLD_M = {"FINAL_030": 0.10, "FINAL_060": 0.60, "FINAL_075": 0.77}


# ==== small helpers (stdlib) ===========================================================================================
def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _load_private(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_PRIV = {}


def entry_module():
    """tools/vnext_entry.py loaded privately (stdlib only at import; it loads navrl_vnext privately itself)."""
    if "entry" not in _PRIV:
        _PRIV["entry"] = _load_private("vnext_order_entry", ENTRY_MODULE)
    return _PRIV["entry"]


def vnext_settings_module():
    return entry_module().vnext


def write_exclusive(path, data, mode="w"):
    """Create path; never overwrite (FileExistsError)."""
    path = pathlib.Path(path)
    with open(path, "xb" if "b" in mode else "x") as fh:
        fh.write(data)


def link_exclusive(tmp, final):
    """Move a finished temporary file to its final name without ever replacing an existing file."""
    os.link(str(tmp), str(final))           # FileExistsError if final exists
    os.unlink(str(tmp))


def crash_count():
    """Host kernel fault count (AGENTS.md); None if the kernel log is unreadable."""
    try:
        # Isaac Gym may change LC_CTYPE to C after task construction. Journal
        # text still contains UTF-8; fault tokens are ASCII and must survive it.
        out = subprocess.run(["journalctl", "-k", "-b", "0", "--no-pager"], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if out.returncode != 0:
        return None
    return sum(1 for line in out.stdout.splitlines() if re.search(CRASH_RE, line))


def kernel_fault_lines(n=50):
    try:
        out = subprocess.run(["journalctl", "-k", "-b", "0", "--no-pager"], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=60)
        if out.returncode != 0:
            return []
        return [l for l in out.stdout.splitlines() if re.search(CRASH_RE, l)][-n:]
    except (OSError, subprocess.TimeoutExpired):
        return []


def batch_id(behaviour, seed):
    return "%s_%d" % (behaviour, int(seed))


def file_names(behaviour, seed):
    b = batch_id(behaviour, seed)
    return "steps_%s.npz" % b, "episodes_%s.json" % b


# ==== plan =============================================================================================================
def plan(stage, drop_third=False, behaviours=None):
    """[(behaviour, seed)] of a stage in a fixed order (S_H behaviours by seed, then S_F)."""
    if stage not in STAGES:
        raise ValueError("unknown stage %r (one of %s)" % (stage, ", ".join(STAGES)))
    seeds = SEED_SETS[STAGES[stage][0]]
    out = []
    names = list(BEHAVIOURS) if behaviours is None else list(behaviours)
    for b in names:
        if b not in BEHAVIOURS:
            raise ValueError("unknown behaviour %r" % b)
    for b in names:
        grp = BEHAVIOURS[b]["seeds"]
        if grp == "SF":
            ss = seeds["SF"]
        elif grp == "SH1":
            ss = seeds["SH"][:1]
        elif grp == "SH3":
            ss = seeds["SH"] + (() if drop_third else seeds["SH3"])
        else:
            ss = seeds["SH"]
        out += [(b, int(s)) for s in ss]
    return out


def batch_max_steps(stage, behaviour, max_steps):
    """Steps one batch plays: Stage 0's FINAL controls (STAGE0_FULL_LENGTH) play whole episodes (the v3 Stage 0 stop
    rule evaluates V4 on them); every other batch plays the stage's --max-steps."""
    if stage in STAGE0_LIKE and behaviour in STAGE0_FULL_LENGTH:
        return EPISODE_STEPS
    return int(max_steps)


def seed_problems(seeds, dev):
    """Without a committed preregistration only the development seeds 69xxx may run."""
    if not dev:
        return []
    bad = [s for s in seeds if not DEV_SEED_RANGE[0] <= int(s) <= DEV_SEED_RANGE[1]]
    return ["--dev-no-prereg allows only development seeds %d-%d (got %s)" % (DEV_SEED_RANGE + (bad,))] if bad else []


# ==== environment ======================================================================================================
def ec1_from_receipt(path):
    """(env dict, receipt dict) from a B0 receipt (tools/vnext_entry.py write_receipt: 'env', 'settings', 'sha256')."""
    rec = json.loads(pathlib.Path(path).read_text())
    if not isinstance(rec.get("env"), dict) or not isinstance(rec.get("settings"), dict):
        raise ValueError("EC-1 receipt %s has no 'env' / 'settings' record" % path)
    if rec.get("kind") not in ("b0", None):
        raise ValueError("EC-1 receipt %s is of kind %r, expected b0" % (path, rec.get("kind")))
    env = {k: str(v) for k, v in rec["env"].items() if k.startswith(ENV_PREFIXES)}
    return env, rec


def behaviour_overrides(behaviour, seed):
    spec = BEHAVIOURS[behaviour]
    o = {"NAVRL_SEED": str(int(seed)), "VNEXT_SEED": str(VNEXT_SEED_OFFSET + int(seed)),
         "VNEXT_FILTER_LEVEL": spec["filt"], "VNEXT_STOP_HOLD_LATCH": str(spec["latch"]), "VNEXT_SCAN": str(spec["scan"])}
    if spec["start"] == "S_F":
        o.update({"VNEXT_TEST": "1", "VNEXT_TEST_START": "final",
                  "VNEXT_TEST_FORCE_FINAL": "1" if spec["force"] == "FINAL" else "0"})
    if spec["req"] in PLANNER_REQ and PLANNER_RECOVER is not None:
        o["VNEXT_RECOVER"] = str(PLANNER_RECOVER)
    return o


def allowed_keys(behaviour):
    """Draft section 3's allowed differences for one behaviour (VNEXT_RECOVER only for planner A when fixed)."""
    extra = ("VNEXT_RECOVER",) if (BEHAVIOURS[behaviour]["req"] in PLANNER_REQ and PLANNER_RECOVER is not None) else ()
    return ALLOWED_DIFF + extra


def child_vnext_env(base_env, behaviour, seed):
    """(NAVRL_/VNEXT_/AERIAL_ environment of one batch, difference record). Instrumentation names are dropped; the
    behaviour's switches and the seeds are set; anything else stays as in the EC-1 base."""
    env = {k: v for k, v in base_env.items() if k.startswith(ENV_PREFIXES) and k not in DROPPED}
    env.update(ORDER_ENV)
    env.update(behaviour_overrides(behaviour, seed))
    return env, env_difference(base_env, env, allowed_keys(behaviour))


def env_difference(base, child, allowed=ALLOWED_DIFF):
    keys = sorted(set(base) | set(child))
    diff = {k: [base.get(k), child.get(k)] for k in keys if base.get(k) != child.get(k)}
    dropped = sorted(k for k in diff if k in DROPPED and child.get(k) is None)
    changed = sorted(k for k in diff if k not in dropped)
    bad = [k for k in changed if k not in allowed]
    return {"changed": {k: diff[k] for k in changed}, "dropped": dropped, "outside_allowed": bad}


def full_child_env(vnext_env, backend):
    """os.environ without any NAVRL_/VNEXT_/AERIAL_ name, plus the batch's names and the run guards."""
    stripped = set(entry_module().env_strip_names(os.environ))
    env = {k: v for k, v in os.environ.items() if not k.startswith(ENV_PREFIXES) and k not in stripped}
    env.update(vnext_env)
    env["PYTHONNOUSERSITE"] = "1"
    env["PYTHONPATH"] = str(ROOT)
    if backend == "bench":
        env["CUDA_VISIBLE_DEVICES"] = ""
        env.setdefault("OMP_NUM_THREADS", "4")
    return env


def settings_problems(vnext_env, behaviour):
    """navrl_vnext.settings_from_env + task_env_problems on the batch environment, and the behaviour's switches."""
    vn = vnext_settings_module()
    try:
        s = vn.settings_from_env(vnext_env)
    except ValueError as exc:
        return None, [str(exc)]
    problems = vn.task_env_problems(vnext_env, settings=s)
    spec = BEHAVIOURS[behaviour]
    want = {"VNEXT_FILTER_LEVEL": spec["filt"], "VNEXT_STOP_HOLD_LATCH": bool(spec["latch"]),
            "VNEXT_SCAN": bool(spec["scan"]), "VNEXT_TEST_START": "final" if spec["start"] == "S_F" else "off",
            "VNEXT_TEST_FORCE_FINAL": spec["force"] == "FINAL", "VNEXT_TEST_TGT3": "off",
            "VNEXT_TEST_GT_STOP_S": 0.0, "VNEXT_TEST_D_STAR_M": 0.0, "VNEXT_START_OBSERVE_FRAC": 0.0,
            "VNEXT_OBS_DIGEST": "", "VNEXT_PROFILE": False}
    want.update({"VNEXT_DRIFT": "off", "VNEXT_DRIFT_MPS": 0.0, "VNEXT_TRACK_MEAS": "ray",
                 "VNEXT_TEST_NOSCAN": False})
    if spec["req"] in PLANNER_REQ:
        want["VNEXT_RECOVER"] = bool(int(PLANNER_RECOVER))
    for k, v in want.items():
        if s.get(k) != v:
            problems.append("%s=%r, behaviour %s needs %r" % (k, s.get(k), behaviour, v))
    if int(vnext_env.get("NAVRL_EPISODE_LEN_STEPS", "0")) != EPISODE_STEPS:
        problems.append("NAVRL_EPISODE_LEN_STEPS must be %d" % EPISODE_STEPS)
    if vnext_env.get("NAVRL_ALT_HOLD_VMAX") != ORDER_ENV["NAVRL_ALT_HOLD_VMAX"]:
        problems.append("NAVRL_ALT_HOLD_VMAX must be %s" % ORDER_ENV["NAVRL_ALT_HOLD_VMAX"])
    return s, problems


def source_pins():
    """SHA-256 of the sources the check runs (vnext_entry.source_hashes + this runner + the analysis)."""
    pins = entry_module().source_hashes()
    pins["vnext_order_run"] = sha256_file(THIS)
    ana = ROOT / "tools" / "vnext_order_analyse.py"
    pins["vnext_order_analyse"] = sha256_file(ana) if ana.is_file() else None
    return pins


def source_paths():
    """Receipt key -> repository path for every source bound by the ordering preregistration."""
    paths = {k: pathlib.Path(p).resolve().relative_to(ROOT).as_posix() for k, p in entry_module().HASHED.items()}
    # Same key set as vnext_entry.source_hashes(): every motar_vnext/**/*.py, subpackages included.
    paths.update({p.relative_to(ROOT).as_posix(): p.relative_to(ROOT).as_posix()
                  for p in sorted((ROOT / "motar_vnext").rglob("*.py"))})
    paths.update({"vnext_order_run": THIS.relative_to(ROOT).as_posix(),
                  "vnext_order_analyse": "tools/vnext_order_analyse.py"})
    return paths


def prereg_pin_problems(prereg, pins, paths=None, root=None):
    """Check all canonical pin rows, and require an exact launch pin for every source (including exceptions)."""
    root = pathlib.Path(root or ROOT).resolve()
    paths = source_paths() if paths is None else paths
    try:
        rows = PIN_ROW.findall(pathlib.Path(prereg).read_text(encoding="utf-8")) if prereg else []
    except OSError as exc:
        return ["cannot read ordering source pins: %s" % exc]
    problems, table = [], {}
    for rel, want in rows:
        p = pathlib.Path(rel)
        if p.is_absolute() or ".." in p.parts or root not in (root / p).resolve().parents:
            problems.append("ordering pin path must stay inside the repository: %s" % rel)
            continue
        if rel in table:
            problems.append("duplicate ordering source pin: %s" % rel)
            continue
        table[rel] = want
        if not (root / p).is_file():
            problems.append("ordering pinned file missing: %s" % rel)
        elif sha256_file(root / p) != want:
            problems.append("ordering pinned file changed: %s" % rel)
    for key, rel in paths.items():
        if rel not in table:
            problems.append("ordering preregistration missing exact source pin: %s (%s)" % (key, rel))
        elif pins.get(key) != table[rel]:
            problems.append("source %s differs from its exact ordering launch pin" % key)
    return problems


def pin_problems(pins, receipt, prereg=None):
    """B0 sources are frozen except named corrections bound to exact committed ordering launch pins."""
    problems = prereg_pin_problems(prereg, pins) if prereg else []
    if receipt is None:
        return problems
    rp = receipt.get("sha256") or {}
    keys = list(PIN_KEYS_ENV) + sorted(k for k in pins if k.startswith("motar_vnext/"))
    for k in keys:
        if not rp.get(k):
            problems.append("EC-1 receipt missing source pin: %s" % k)
        elif pins.get(k) != rp[k] and (k not in PIN_EXCEPTIONS or not prereg):
            problems.append("source %s differs from the EC-1 receipt (B0 ran other bytes; an exception needs its "
                            "exact ordering launch pin)" % k)
    return problems


def git(*args):
    return subprocess.run(["git", *args], cwd=str(ROOT), check=True, capture_output=True, text=True,
                          timeout=60).stdout.strip()


def git_state():
    try:
        return {"head": git("rev-parse", "HEAD"), "branch": git("rev-parse", "--abbrev-ref", "HEAD"),
                "status_lines": len([l for l in git("status", "--porcelain=v1").splitlines() if l.strip()])}
    except Exception as exc:  # pragma: no cover - environment dependent
        return {"error": repr(exc)}


def prereg_record(prereg):
    if not prereg:
        return None
    p = pathlib.Path(prereg).resolve()
    rec = {"path": str(p), "sha256": sha256_file(p) if p.is_file() else None}
    try:
        rel = p.relative_to(ROOT).as_posix()
        rec["rel"] = rel
        rec["last_commit"] = git("log", "-1", "--format=%H", "--", rel)
    except Exception:
        pass
    return rec


def prereg_kind_problems(prereg, repo=None):
    """The ordering driver is kind isaac_order; vnext_entry's training-only KINDS cannot validate this kind."""
    if not prereg:
        return []
    repo = pathlib.Path(repo or ROOT).resolve()
    p = pathlib.Path(prereg).resolve()
    try:
        rel = p.relative_to(repo).as_posix()
    except ValueError:
        return []                       # prereg_problems reports the repository boundary
    want = r"docs/plans/prereg_vnext_isaac_order_v[0-9]+_[0-9]{4}-[0-9]{2}-[0-9]{2}\.md"
    if not re.fullmatch(want, rel):
        return ["--kind isaac_order needs docs/plans/prereg_vnext_isaac_order_v<N>_<date>.md (got %s)" % rel]
    try:
        with open(p, encoding="utf-8") as fh:
            title = fh.readline().rstrip("\n")
    except OSError as exc:
        return ["ordering preregistration unreadable: %s" % exc]
    return [] if re.match(r"# ISAAC_ORDER(\s|—|$)", title) else ["ordering preregistration title must start with "
                                                              "'# ISAAC_ORDER' (got %r)" % title]


def guard_problems(backend, prereg, dev_no_prereg, check_tree=True, git_fn=None, environ=None, origin=None, repo=None,
                   stage=None):
    """Preregistration / worktree / PYTHONPATH refusals that need no torch import. Isaac without a preregistration only
    for the DEV stages (--dev; D-2026-12-01-4), which in turn refuse to run without --dev."""
    E = entry_module()
    problems = []
    if backend not in ("isaac", "bench"):
        return ["--backend must be isaac or bench"]
    isaac_dev = backend == "isaac" and stage in DEV_ISAAC_STAGES
    if backend == "isaac" and dev_no_prereg and not isaac_dev:
        problems.append("--dev / --dev-no-prereg on the isaac backend is allowed only for the DEV stages %s (judgement "
                        "stages need the committed preregistration)" % (DEV_ISAAC_STAGES,))
    if isaac_dev and not dev_no_prereg:
        problems.append("isaac DEV stage %s needs --dev (development run, labels DEV)" % stage)
    if isaac_dev and prereg:
        problems.append("isaac DEV stage %s takes no --prereg (development run)" % stage)
    if prereg or (backend == "isaac" and not isaac_dev):
        problems += [p.replace("--prereg is required", "--prereg is required (the ordering check)")
                     for p in E.prereg_problems(prereg, repo=repo, git_fn=git_fn)]
        problems += prereg_kind_problems(prereg, repo=repo)
    elif not dev_no_prereg:
        problems.append("--prereg PATH (the committed ordering preregistration) or, for the bench backend only, "
                        "--dev-no-prereg is required")
    if backend == "isaac":
        if check_tree:
            problems += E.worktree_problems(git_fn=git_fn)
        problems += E.pythonpath_problems(dict(os.environ if environ is None else environ), origin=origin)
    return problems


def cuda_count_problems(backend, count):
    if backend == "isaac":
        return entry_module().cuda_problems(count, [])
    if count != 0:
        return ["the bench backend is CPU only; CUDA must be hidden (CUDA_VISIBLE_DEVICES=\"\"), %d visible" % count]
    return []


# ==== torch side: requesters, capture, bench task =======================================================================
def _torch():
    import torch
    return torch


def final_hold_speed(d, v_close, d_hold, law=None):
    """v3 GT-scripted FINAL law (module docstring): e = d - d_hold - v_close * T_la; command
    min(vmax, k_p e, sqrt(2 a_b e)) for e > 0, max(-v_back, k_p e) otherwise. Returns (signed closing-speed command,
    e <= 0). Works on torch tensors (runner) and numpy arrays (development models)."""
    L = FINAL_LAW if law is None else law
    e = d - d_hold - v_close * L["lookahead_s"]
    try:
        import torch
        is_t = isinstance(e, torch.Tensor)
    except ImportError:  # pragma: no cover
        is_t = False
    if is_t:
        ep = e.clamp(min=0.0)
        fwd = torch.minimum(torch.minimum(torch.full_like(e, L["vmax"]), L["k_p"] * e), torch.sqrt(2 * L["a_brake"] * ep))
        back = torch.clamp(L["k_p"] * e, min=-L["v_back"])
        return torch.where(e > 0, fwd, back), e <= 0
    import numpy as np
    ep = np.maximum(e, 0.0)
    fwd = np.minimum(np.minimum(L["vmax"], L["k_p"] * e), np.sqrt(2 * L["a_brake"] * ep))
    back = np.maximum(L["k_p"] * e, -L["v_back"])
    return np.where(e > 0, fwd, back), e <= 0


class Requester:
    """Policy-shaped actions of one behaviour; GT allowed (scripted controls), never an actor input."""

    def __init__(self, behaviour, task, vn, rt):
        torch = _torch()
        self.b, self.spec = behaviour, BEHAVIOURS[behaviour]
        self.task, self.vn, self.rt = task, vn, rt
        N, dev = rt.N, rt.dev
        self.start_yaw = rt.out.yaw.clone()
        self.phase = torch.zeros(N, dtype=torch.int8, device=dev)
        req = self.spec["req"]
        if req in ("reckless", "reckless_gtstop") or req.startswith("final"):
            self.phase[:] = PHASE_GO
        self.cycles = torch.zeros(N, dtype=torch.long, device=dev)
        self.stop_step = torch.full((N,), -1, dtype=torch.long, device=dev)
        self.d_hold = float(req.split("_")[1]) if req.startswith("final_0") else 0.60
        if behaviour in FINAL_HOLD_M and abs(self.d_hold - FINAL_HOLD_M[behaviour]) > 1e-9:
            raise ValueError("FINAL hold target of %s differs from FINAL_HOLD_M" % behaviour)
        self.forced = torch.full((N,), -1, dtype=torch.long, device=dev)

    def _gt(self):
        torch = _torch()
        p, _, v, _ = self.rt.true_state(self.task)
        tgt = self.task.target_position.to(self.rt.dev, torch.float32)
        return p, v, tgt

    def _tgt_v(self):
        """GT target velocity (simulation side; zero for the test-only static target)."""
        return self.rt.tgt_v.clone()

    def _toward(self, p, tgt, v=None):
        """(3D centre distance d, horizontal unit vector to the target, bearing[, measured closing speed])."""
        torch = _torch()
        rel = tgt - p
        d = rel.norm(dim=-1)
        dxy = rel[:, :2].norm(dim=-1).clamp(min=1e-6)
        u = rel[:, :2] / dxy[:, None]
        brg = torch.atan2(rel[:, 1], rel[:, 0])
        if v is None:
            return d, u, brg
        v_close = ((v - self._tgt_v()) * rel).sum(-1) / d.clamp(min=1e-6)     # relative (moving target)
        return d, u, brg, v_close

    def _yaw_to(self, brg):
        torch = _torch()
        yaw = self.rt.out.yaw
        dy = torch.atan2(torch.sin(brg - yaw), torch.cos(brg - yaw))
        cap = float(self.rt.yaw_rate_max)
        return (FINAL_LAW["yaw_gain"] * dy).clamp(-cap, cap)

    def _final_speed(self, d, v_close, d_hold):
        """Closed-loop distance hold (v3): signed closing-speed command (negative = back away) and e <= 0."""
        return final_hold_speed(d, v_close, d_hold)

    def _to_actions(self, v_xy, yr):
        torch = _torch()
        v = torch.zeros(v_xy.shape[0], 3, device=v_xy.device)
        v[:, :2] = v_xy
        return self.vn.request_to_actions(v, yr, self.rt.out.yaw, self.rt.vmax, self.rt.yaw_rate_max)

    def actions(self, k, alive):
        torch = _torch()
        req, vn, task = self.spec["req"], self.vn, self.task
        N = self.rt.N
        self.forced[:] = -1
        if req in ("hover", "planner", "reckless", "strafe_blind", "strafe_aligned"):
            a = vn.scripted_actions(task, req, start_yaw=self.start_yaw)
        elif req == "reckless_gtstop":
            a = vn.scripted_actions(task, "reckless", start_yaw=self.start_yaw)
            p, _, _ = self._gt()
            lo, hi = self.rt.boxes(task)
            clr = vn.clearance(p, lo, hi, self.rt.floor_z)
            newly = alive & (self.phase == PHASE_GO) & (clr <= GT_STOP_CLEAR_M)
            self.stop_step = torch.where(newly, torch.full_like(self.stop_step, k), self.stop_step)
            self.phase = torch.where(newly, torch.full_like(self.phase, PHASE_STOPPED), self.phase)
            a = torch.where((self.phase == PHASE_STOPPED)[:, None], torch.zeros_like(a), a)
        elif req.startswith("final_0"):
            p, v, tgt = self._gt()
            d, u, brg, v_close = self._toward(p, tgt, v)
            vc, reached = self._final_speed(d, v_close, self.d_hold)
            newly = alive & (self.phase == PHASE_GO) & reached
            self.stop_step = torch.where(newly, torch.full_like(self.stop_step, k), self.stop_step)
            self.phase = torch.where(newly, torch.full_like(self.phase, PHASE_STOPPED), self.phase)
            a = self._to_actions(self._tgt_v()[:, :2] + u * vc[:, None], self._yaw_to(brg))   # closed loop, target frame
        elif req == "final_cycle":
            p, v, tgt = self._gt()
            d, u, brg, v_close = self._toward(p, tgt, v)
            go, ret, hold = self.phase == PHASE_GO, self.phase == PHASE_RETREAT, self.phase == PHASE_HOLD
            to_ret = alive & go & (d <= CYCLE_NEAR_M)
            done_ret = alive & ret & (d >= CYCLE_FAR_M)
            self.cycles = self.cycles + done_ret.long()
            to_hold = done_ret & (self.cycles >= CYCLE_N)
            to_go = done_ret & ~to_hold
            ph = self.phase.clone()
            ph = torch.where(to_ret, torch.full_like(ph, PHASE_RETREAT), ph)
            ph = torch.where(to_go, torch.full_like(ph, PHASE_GO), ph)
            ph = torch.where(to_hold, torch.full_like(ph, PHASE_HOLD), ph)
            self.phase = ph
            vc, _ = self._final_speed(d, v_close, 0.60)
            vc = torch.where(self.phase == PHASE_GO, vc, torch.zeros_like(vc))
            v_go = u * vc[:, None]
            v_ret = -u * 0.5
            v_hold = u * (0.8 * (d - CYCLE_HOLD_M)).clamp(-0.5, 0.5)[:, None]
            v = torch.where((self.phase == PHASE_GO)[:, None], v_go,
                            torch.where((self.phase == PHASE_RETREAT)[:, None], v_ret, v_hold))
            v = v + self._tgt_v()[:, :2]                                     # in the target's frame
            a = self._to_actions(v, self._yaw_to(brg))
            PA = vn._modules().PA
            fm = torch.where(self.phase == PHASE_GO, torch.full_like(self.forced, PA.FINAL),
                             torch.full_like(self.forced, PA.OBSERVE))
            self.forced = torch.where(alive, fm, self.forced)
        else:  # pragma: no cover
            raise ValueError(req)
        a = torch.where(alive[:, None], a, torch.zeros_like(a))
        return a

    def apply_forced_modes(self):
        """Runner-level per-env forced mode (FINAL_CYCLE): D's mode and this step's PipelineStep.mode, so that the
        D/F layer (command) and the reward (judge) of the coming step read it, as the committed FINAL switch does."""
        torch = _torch()
        on = self.forced >= 0
        if not bool(on.any()):
            return
        modes = self.rt.pipe.modes
        modes.mode = torch.where(on, self.forced.to(modes.mode.dtype), modes.mode)
        self.rt.out.mode = modes.mode.clone()


class Capture:
    """Instance-level wrappers of the runtime's OutcomeTracker.step and RewardComputer.step: every input, as passed by
    VNextRuntime.judge, plus the D mode, F reason, scan / latch / track bits and the true position of the step."""

    def __init__(self, task, rt):
        import inspect
        self.task, self.rt = task, rt
        self.rows = []
        self.cur = None
        self.mismatch = {"detected": 0, "target_dist": 0, "final": 0}
        o_orig, r_orig = rt.outc.step, rt.rew.step
        o_sig = inspect.signature(o_orig)

        def outc_step(*args, **kw):
            b = o_sig.bind(*args, **kw)
            b.apply_defaults()
            a = b.arguments
            fi = rt.finfo
            p = task.obs_dict["robot_position"].to(rt.dev).float()
            self.cur = {"crash": a["crash"], "contact": a["contact"], "oob": a["out_of_bounds"],
                        "final": a["final_mode"], "target_dist": a["target_dist"], "rel_speed": a["rel_speed"],
                        "detected": a["detected"], "timeout": a["timeout"],
                        "tvis": a["target_visible"] if a["target_visible"] is not None
                        else _torch().zeros_like(a["crash"]),
                        "mode": rt.out.mode, "reason": fi["reason"], "scan": fi["scan"],
                        # Log the actual judge arguments, including its fail-closed defaults, rather than nearby
                        # pipeline state: offline W must detect a broken latch/clipping wire.
                        "latched": a.get("stop_latched") if a.get("stop_latched") is not None
                        else _torch().zeros_like(a["crash"]),
                        "box_clipped": a.get("box_clipped") if a.get("box_clipped") is not None
                        else _torch().ones_like(a["crash"]),
                        "track_active": rt.pipe.track.active, "p": p}
            self.cur = {k: v.detach().clone() for k, v in self.cur.items()}
            oc = o_orig(*args, **kw)
            self.cur["outcome_wrapper"] = oc.detach().clone()
            return oc

        def rew_step(**kw):
            torch = _torch()
            c = self.cur
            self.mismatch["detected"] += int((kw["detected"].bool() != c["detected"].bool()).sum())
            self.mismatch["target_dist"] += int((kw["target_dist"] != c["target_dist"]).sum())
            self.mismatch["final"] += int((kw["final_mode"].bool() != c["final"].bool()).sum())
            for k in ("mass_ruled_out", "track_gt_err_m", "obstacle_clear_m", "speed_xy", "move_angle_from_cam_rad",
                      "unknown_frac", "target_dist_prev"):
                c[k] = kw[k].detach().clone()
            c["confirmed"] = kw["confirmed_track"].detach().clone()
            c["observe"] = kw["observe_mode"].detach().clone()
            c["u_policy"] = kw["u_policy"].detach().clone()
            c["u_filt"] = kw["u_filtered"].detach().clone()
            c["du"] = kw["du"].detach().clone()
            r, terms = r_orig(**kw)
            c["r_wrapper"] = r.detach().clone()
            c["terms"] = {k: v.detach().clone() for k, v in terms.items()}
            return r, terms

        rt.outc.step = outc_step
        rt.rew.step = rew_step

    def take(self):
        c, self.cur = self.cur, None
        if c is None or "r_wrapper" not in c:
            raise RuntimeError("vnext order: the step did not pass through judge (no capture)")
        return c


def bench_task_class(vn, num_bars, episode_len):
    """A CPU task with the NavRLTask surface navrl_vnext reads (cf. tests/test_vnext_isaac_wrapper.py FakeTask), a
    motar_vnext/bench.py layout and bench.dynamics_step. Env e has its 40 x 40 m arena at x offset 50 e."""
    torch = _torch()
    from motar_vnext import bench as Bn
    from motar_vnext import geometry as G
    from motar_vnext import scene as S
    from motar_vnext import obs_builder as OB

    class _TC:
        max_velocity = 2.0
        yaw_rate_max = 1.5708
        episode_len_steps = int(episode_len)
        flight_altitude = 1.5
        action_space_dim = 4
        success_radius = 0.40

    class _SimEnv:
        def __init__(self, n):
            self.sim_steps = torch.zeros(n, dtype=torch.long)

    dyn_cfg = Bn.BenchConfig(command_frame="H")

    class BenchNavTask:
        def __init__(self, num_envs, seed):
            n = int(num_envs)
            self.num_envs, self.device, self.step_dt = n, "cpu", 0.1
            self.task_config = _TC
            self.gen = torch.Generator().manual_seed(int(seed))
            off = torch.zeros(n, 3)
            off[:, 0] = 50.0 * torch.arange(n, dtype=torch.float32)
            self.env_offset = off
            self.centre = off[:, :2] + 20.0
            start_O = torch.zeros(n, 1, 2)
            sc = S.random_bar_scene(n, int(num_bars), 20.0, dyn_cfg.bar_r_range, clear_xy=start_O, clear_radius=1.2,
                                    generator=self.gen)
            act = sc.bar_r > 0
            K = int(num_bars)
            pos = torch.zeros(n, K, 3)
            pos[..., :2] = self.centre[:, None, :] + sc.bar_xy
            pos[..., 2] = 1.5
            half = torch.stack([sc.bar_r, sc.bar_r, torch.full_like(sc.bar_r, 1.5)], -1)
            park = torch.tensor([-1000.0, -1000.0, 1.5])
            pos = torch.where(act[..., None], pos, park + torch.zeros_like(pos))
            half = torch.where(act[..., None], half, torch.full_like(half, 0.01))
            self.obs_dict = {"env_bounds_min": off.clone(), "env_bounds_max": off + torch.tensor([40.0, 40.0, 3.0]),
                             "obstacle_position": pos, "asset_collision_half_extents": half,
                             "robot_position": torch.zeros(n, 3), "robot_orientation": torch.zeros(n, 4),
                             "robot_linvel": torch.zeros(n, 3), "robot_angvel": torch.zeros(n, 3),
                             "crashes": torch.zeros(n)}
            self.obs_dict["robot_orientation"][:, 3] = 1.0
            self.yaw = torch.zeros(n)
            self.yaw_rate = torch.zeros(n)
            self.tau_v = torch.full((n,), 0.25)
            self.terminations = self.obs_dict["crashes"]
            self.truncations = torch.zeros(n)
            self.rewards = torch.zeros(n)
            self.captured_now = torch.zeros(n, dtype=torch.bool)
            self.crashed_now = torch.zeros(n, dtype=torch.bool)
            self.target_position = torch.zeros(n, 3)
            self._bar_offset, self.n_bars_active = 0, K
            self.task_obs = {"observations": torch.zeros(n, OB.ACTOR_FLAT_DIM),
                             "states": torch.zeros(n, OB.CRITIC_DIM)}
            self._visible_now = torch.zeros(n, dtype=torch.bool)
            self.sim_env = _SimEnv(n)

        # -- the methods navrl_vnext wraps / replaces --
        def transform_action_to_command(self, actions):
            return actions

        def compute_state_reward_and_terminations(self):
            rel = self.obs_dict["robot_position"] - self.target_position
            self.captured_now = rel.norm(dim=-1) < self.task_config.success_radius
            self.rewards[:] = 0.0
            self.terminations[:] = 0.0

        def reset_idx(self, env_ids):
            ids = torch.as_tensor(env_ids).long().flatten()
            n = int(ids.numel())
            p = torch.zeros(n, 3)
            p[:, :2] = self.centre[ids]
            p[:, 2] = self.task_config.flight_altitude
            yaw = (torch.rand(n, generator=self.gen) * 2 - 1) * math.pi
            lo, hi = dyn_cfg.tau_v_range
            self.tau_v[ids] = lo + torch.rand(n, generator=self.gen) * (hi - lo)
            self.yaw[ids] = yaw
            self.yaw_rate[ids] = 0.0
            self.obs_dict["robot_position"][ids] = p
            z = torch.zeros(n)
            self.obs_dict["robot_orientation"][ids] = G.quat_from_euler(z, z, yaw)
            self.obs_dict["robot_linvel"][ids] = 0.0
            self.obs_dict["robot_angvel"][ids] = 0.0
            self.sim_env.sim_steps[ids] = 0
            ang = torch.rand(n, generator=self.gen) * 2 * math.pi
            fb = p.clone()
            fb[:, 0] += 8.0 * torch.cos(ang)
            fb[:, 1] += 8.0 * torch.sin(ang)
            self._fallback_goal = fb
            goal = self._sample_general_target(ids, p, self.obs_dict["env_bounds_min"][ids],
                                               self.obs_dict["env_bounds_max"][ids], None, None)
            self.target_position[ids] = goal

        def _sample_general_target(self, env_ids, start_pos, b_min, b_max, bars_xy, bar_half):
            return self._fallback_goal.clone()     # the original sampler's role: the placement fallback

        def process_obs_for_task(self):
            raise AssertionError("replaced by the vNext wrapper")

        def add_static_safety_reward(self):
            raise AssertionError("replaced by the vNext wrapper")

        # -- NavRLTask.step order --
        def reset(self):
            self.reset_idx(torch.arange(self.num_envs))
            self.process_obs_for_task()
            return self.task_obs, self.rewards, self.terminations, self.truncations, {}

        def step(self, actions):
            self.obs_dict["crashes"][:] = 0.0
            cmd = self.transform_action_to_command(actions)
            od, tc = self.obs_dict, self.task_config
            applied = torch.zeros(self.num_envs, 4)
            applied[:, 0] = cmd[:, 0] * tc.max_velocity
            applied[:, 1] = cmd[:, 1] * tc.max_velocity
            applied[:, 3] = cmd[:, 3] * tc.yaw_rate_max
            alive = torch.ones(self.num_envs)
            p, v, yaw, yr, acc = Bn.dynamics_step(od["robot_position"], od["robot_linvel"], self.yaw, self.yaw_rate,
                                                 applied, self.tau_v, alive, dyn_cfg)
            a_H = G.world_to_heading(acc, yaw)
            pitch = torch.atan2(a_H[:, 0], torch.full_like(a_H[:, 0], 9.81))
            roll = -torch.atan2(a_H[:, 1], torch.full_like(a_H[:, 1], 9.81))
            od["robot_position"] = p
            od["robot_linvel"] = v
            od["robot_orientation"] = G.quat_from_euler(roll, pitch, yaw)
            od["robot_angvel"] = torch.stack([torch.zeros_like(yr), torch.zeros_like(yr), yr], -1)
            self.yaw, self.yaw_rate = yaw, yr
            self.sim_env.sim_steps += 1
            self.compute_state_reward_and_terminations()
            self.truncations[:] = (self.sim_env.sim_steps >= tc.episode_len_steps).float()
            done = (self.terminations > 0) | (self.truncations > 0)
            if bool(done.any()):
                self.reset_idx(done.nonzero().flatten())
            self.process_obs_for_task()
            return self.task_obs, self.rewards, self.terminations, self.truncations, {}

    return BenchNavTask


def _round_bytes(x, nd):
    import numpy as np
    return np.round(np.asarray(x, dtype=np.float64), nd).tobytes()


def layout_record(task, rt, vn=None):
    """Per-env first-episode layout arrays and the V1 hash (positions rounded to 0.1 mm, angles / factors to 1e-6)."""
    torch = _torch()
    import numpy as np
    from motar_vnext import geometry as G
    lo, hi = rt.boxes(task)
    p, q, _, _ = rt.true_state(task)
    rec = {"start_pos": p.cpu().numpy(), "start_yaw": G.yaw_of(q).cpu().numpy(),
           "target_pos": task.target_position.to(rt.dev, torch.float32).cpu().numpy(),
           "target_q": rt.target_q.cpu().numpy(), "range_scale": rt.range_scale.cpu().numpy(),
           "delay": rt.delay.cpu().numpy().astype(np.int16), "mount_pitch": rt.mount_pitch.cpu().numpy(),
           "start_kind": rt.start_kind.cpu().numpy().astype(np.int8), "tdist0": rt.tdist_prev.cpu().numpy()}
    lo_n, hi_n = lo.cpu().numpy(), hi.cpu().numpy()
    hashes = []
    for e in range(rt.N):
        h = hashlib.sha256()
        for arr, nd in ((lo_n[e], 4), (hi_n[e], 4), (rec["start_pos"][e], 4), (rec["start_yaw"][e], 6),
                        (rec["target_pos"][e], 4), (rec["target_q"][e], 6), (rec["range_scale"][e], 6),
                        (rec["delay"][e], 0), (rec["mount_pitch"][e], 6), (rec["start_kind"][e], 0)):
            h.update(_round_bytes(arr, nd))
        hashes.append(h.hexdigest()[:16])
    # S_F diagnostics of the draft's stricter definition (descriptive): bearing offset and segment clearance
    tgt = task.target_position.to(rt.dev, torch.float32)
    rel = tgt - p
    brg = torch.atan2(rel[:, 1], rel[:, 0]) - G.yaw_of(q)
    rec["bearing_off_deg"] = torch.rad2deg(torch.atan2(torch.sin(brg), torch.cos(brg))).cpu().numpy()
    if vn is not None and hasattr(vn, "segment_box_clearance_xy"):     # v4: exact xy segment-to-box distance
        rec["segment_clear_m"] = vn.segment_box_clearance_xy(p[:, :2], tgt[:, None, :2], lo[..., :2], hi[..., :2]
                                                             )[:, 0].cpu().numpy()
        return rec, hashes
    seg = torch.linspace(0.0, 1.0, 26, device=rt.dev)
    pts = p[:, None, :] + rel[:, None, :] * seg[None, :, None]
    if lo.shape[1] > 0:
        gap = ((lo[:, None, :, :2] - pts[:, :, None, :2]).clamp(min=0.0)
               + (pts[:, :, None, :2] - hi[:, None, :, :2]).clamp(min=0.0)).norm(dim=-1)
        rec["segment_clear_m"] = gap.amin(-1).amin(-1).cpu().numpy()
    else:
        rec["segment_clear_m"] = np.full(rt.N, np.inf, dtype=np.float32)
    return rec, hashes


def run_episodes(task, vn, behaviour, max_steps, log=print):
    """Play the first episode of every env with the behaviour's requester; returns (arrays, per-env records, stats)."""
    torch = _torch()
    import numpy as np
    rt = task._vnext_rt
    if not rt.moving:
        # The ordering protocol is historical/static. Select its judgement
        # here; a static target alone must still be able to test the current
        # one-second follow contract in the general wrapper.
        from dataclasses import replace
        # D-2026-12-04-2 changed the defaults (0.30 m/s, contact reported); the historical protocol keeps 0.15 m/s
        # and the terminal CONTACT outcome it was registered with.
        rt.outc.cfg = replace(rt.outc.cfg,hold_s=2.0,hold_entry_r_m=None,stop_speed_mps=0.15,contact_terminal=True,
                              target_collision_r_m=None,safe_miss_closing_gate=False)   # D-2026-12-04-7: off
        rt.rew.cfg = replace(rt.rew.cfg,k_close=0.0)        # D-2026-12-04-4 penalty: not part of the protocol
    N, dev = rt.N, rt.dev
    OR = vn._modules().OR
    lay, hashes = layout_record(task, rt, vn)
    cap = Capture(task, rt)
    req = Requester(behaviour, task, vn, rt)
    alive = torch.ones(N, dtype=torch.bool, device=dev)
    end_step = torch.full((N,), -1, dtype=torch.long, device=dev)
    ret_task = torch.zeros(N, dtype=torch.float64, device=dev)
    term_sums = {}
    path_len = torch.zeros(N, dtype=torch.float64, device=dev)
    p_prev = rt.true_state(task)[0].clone()
    du_err, anomalies = 0.0, 0
    u_prev = torch.zeros(N, 4, device=dev)
    u_z_max = 0.0
    rows = []
    step_ms = []
    cuda = dev.type == "cuda"
    t_all = time.perf_counter()
    for k in range(int(max_steps)):
        if not bool(alive.any()):
            break
        if cuda:
            torch.cuda.synchronize(dev)
        t0 = time.perf_counter()
        a = req.actions(k, alive)
        req.apply_forced_modes()
        _, rew, term, trunc, _ = task.step(a)
        if cuda:
            torch.cuda.synchronize(dev)
        step_ms.append(1e3 * (time.perf_counter() - t0))
        c = cap.take()
        r_task = rew.to(dev).float().clone()
        oc = task._vnext_outcome.to(dev).long()
        c["r_task"] = r_task
        c["outcome"] = oc
        c["phase"] = req.phase.clone()
        du_err = max(du_err, float((c["du"] - (c["u_filt"] - u_prev))[alive].abs().max()) if bool(alive.any())
                     else 0.0)
        u_prev = c["u_filt"].clone()
        u_z_max = max(u_z_max, float(c["u_policy"][:, 2].abs().max()), float(c["u_filt"][:, 2].abs().max()))
        done_flag = (term.to(dev) > 0) | (trunc.to(dev) > 0)
        anomalies += int((alive & (done_flag != (oc != OR.NONE))).sum())
        ret_task += torch.where(alive, r_task.double(), torch.zeros_like(ret_task))
        for name, val in c["terms"].items():
            term_sums[name] = term_sums.get(name, torch.zeros(N, dtype=torch.float64, device=dev)) \
                + torch.where(alive, val.double(), torch.zeros(N, dtype=torch.float64, device=dev))
        path_len += torch.where(alive, (c["p"] - p_prev).norm(dim=-1).double(), torch.zeros_like(path_len))
        p_prev = c["p"]
        rows.append({k_: v for k_, v in c.items() if k_ != "terms"})
        newly = alive & (oc != OR.NONE)
        end_step = torch.where(newly, torch.full_like(end_step, k), end_step)
        alive = alive & ~newly
    wall = time.perf_counter() - t_all
    T = len(rows)

    def stack(key, idx=None):
        x = torch.stack([r[key] for r in rows], 0) if T else torch.zeros(0, N, device=dev)
        return x.cpu()

    arrays = {}
    for f in F32_FIELDS:
        src = {"track_gt_err": "track_gt_err_m", "obstacle_clear": "obstacle_clear_m", "move_angle":
               "move_angle_from_cam_rad"}.get(f, f)
        if f == "z":
            arrays[f] = stack("p")[..., 2].numpy().astype(np.float32) if T else np.zeros((0, N), np.float32)
        else:
            arrays[f] = stack(src).numpy().astype(np.float32)
    for f in VEC_FIELDS:
        arrays[f] = stack(f).numpy().astype(np.float32) if T else np.zeros((0, N, 4), np.float32)
    bits = np.zeros((T, N), dtype=np.uint16)
    for i, name in enumerate(BITS):
        arrays_b = stack(name).numpy().astype(bool) if T else np.zeros((0, N), bool)
        bits |= (arrays_b.astype(np.uint16) << np.uint16(i))
    arrays["bits"] = bits
    for f in I8_FIELDS:
        arrays[f] = stack(f).numpy().astype(np.int8) if T else np.zeros((0, N), np.int8)
    arrays["end_step"] = end_step.cpu().numpy().astype(np.int16)
    for key, val in lay.items():
        arrays["layout_" + key] = np.asarray(val)
    end = end_step.cpu().numpy()
    oc_end = [int(arrays["outcome"][int(e), i]) if e >= 0 else None for i, e in enumerate(end)]
    episodes = []
    names = OR.OUTCOME_NAMES
    for i in range(N):
        e = int(end[i])
        rec = {"env": i, "complete": e >= 0, "end_step": e, "steps": e + 1 if e >= 0 else T,
               "outcome": oc_end[i], "outcome_name": names[oc_end[i]] if oc_end[i] is not None else None,
               "return_isaac": float(ret_task[i]), "terms_isaac": {k: float(v[i]) for k, v in term_sums.items()},
               "layout_hash": hashes[i], "start_kind": int(lay["start_kind"][i]), "tdist0": float(lay["tdist0"][i]),
               "bearing_off_deg": float(lay["bearing_off_deg"][i]), "segment_clear_m": float(lay["segment_clear_m"][i]),
               "path_length_m": float(path_len[i]), "cycles": int(req.cycles[i]), "stop_step": int(req.stop_step[i])}
        episodes.append(rec)
    stats = {"steps_run": T, "wall_s": wall, "step_ms_mean": float(np.mean(step_ms)) if step_ms else None,
             "step_ms_median": float(np.median(step_ms)) if step_ms else None,
             "du_derivation_max_abs_err": du_err, "u_z_max_abs": u_z_max, "done_vs_outcome_anomalies": anomalies,
             "capture_mismatch": cap.mismatch, "unfinished_envs": int((end < 0).sum()),
             "placement_counts": rt.stats["place"].tolist(), "max_steps": int(max_steps)}
    return arrays, episodes, stats


# ==== worker ===========================================================================================================
def build_task(backend, behaviour, seed, envs, s, args):
    """(task, vn module, install info). Isaac Gym must be imported before torch on the isaac backend."""
    if backend == "isaac":
        from aerial_gym.rl_training.rl_games.navrl_import_origin import assert_runtime_origin
        from aerial_gym.rl_training.rl_games.quiet_rl_io import devnull_stdio, quiet_startup_enabled
        origin = assert_runtime_origin()
        if quiet_startup_enabled():
            with devnull_stdio():
                import isaacgym  # noqa: F401
        else:
            import isaacgym  # noqa: F401
        import aerial_gym
        package = pathlib.Path(aerial_gym.__file__).resolve()
        if ROOT not in package.parents:
            raise SystemExit("vnext order: aerial_gym imported from %s, outside %s" % (package, ROOT))
        torch = _torch()
        count = torch.cuda.device_count()
        problems = cuda_count_problems("isaac", count)
        if problems:
            raise SystemExit("vnext order: refused: " + "; ".join(problems))
        torch.backends.cuda.matmul.allow_tf32 = True        # rl_games' global setting (EC-1 TF32 row)
        torch.backends.cudnn.allow_tf32 = True
        from aerial_gym.config.task_config.navrl_task_config import task_config
        from aerial_gym.task.navrl_task import navrl_vnext as vn
        if pathlib.Path(vn.__file__).resolve() != VNEXT_MODULE.resolve():
            raise SystemExit("vnext order: navrl_vnext imported from %s" % vn.__file__)
        info = vn.install(s, task_config)
        info["import_origin"] = origin
        info["cuda_devices"] = [torch.cuda.get_device_name(i) for i in range(count)]
        from aerial_gym.registry.task_registry import task_registry
        task = task_registry.make_task("navrl_task", seed=int(seed), num_envs=int(envs), headless=True, use_warp=True)
        task.reset()
        return task, vn, info
    torch = _torch()
    if torch.cuda.is_available():
        raise SystemExit("vnext order: refused: " + "; ".join(cuda_count_problems("bench", torch.cuda.device_count())))
    vn = _PRIV.get("vn_bench")
    if vn is None:
        vn = _PRIV["vn_bench"] = _load_private("vnext_order_navrl_vnext", VNEXT_MODULE)
    cls = bench_task_class(vn, args.bench_bars, args.bench_episode_steps)
    info = vn.install_task(cls, s)
    task = cls(int(envs), int(seed))
    task.reset()
    return task, vn, info


def worker(args):
    import numpy as np
    out = pathlib.Path(os.path.expanduser(args.out)).resolve()
    if ROOT == out or ROOT in out.parents:
        raise SystemExit("vnext order: the output folder must be outside the repository")
    if not out.is_dir():
        raise SystemExit("vnext order: output folder %s does not exist (launch creates it)" % out)
    behaviour, seed = args.behaviour, int(args.seed)
    if behaviour not in BEHAVIOURS:
        raise SystemExit("vnext order: unknown behaviour %r" % behaviour)
    npz_name, json_name = file_names(behaviour, seed)
    for f in (npz_name, json_name):
        if (out / f).exists():
            raise SystemExit("vnext order: %s exists; refusing to overwrite" % (out / f))
    problems = guard_problems(args.backend, args.prereg, args.dev_no_prereg, stage=args.stage)
    problems += seed_problems([seed], args.dev_no_prereg)
    if args.backend == "isaac" and (args.bench_episode_steps != EPISODE_STEPS):
        problems.append("--bench-episode-steps applies to the bench backend only")
    if args.backend == "bench" and STAGES[args.stage][3]:
        problems.append("the bench backend never runs an interpreted stage (stage0 or bench_dev only)")
    if args.backend == "isaac" and args.stage in STAGE0_LIKE and \
            int(args.max_steps) != batch_max_steps(args.stage, behaviour, 120):
        problems.append("Isaac stage0 %s plays %d steps (v3 Stage 0 stop rule)" % (behaviour,
                                                                                batch_max_steps(args.stage, behaviour, 120)))
    venv = {k: v for k, v in os.environ.items() if k.startswith(ENV_PREFIXES)}
    s, sp = settings_problems(venv, behaviour)
    problems += sp
    receipt = None
    if args.ec1_receipt:
        base, receipt = ec1_from_receipt(args.ec1_receipt)
    elif args.backend == "isaac":
        problems.append("--ec1-receipt (B0's receipt.json) is required for the isaac backend")
        base = None
    else:
        base = dict(DEV_EC1_ENV)
    diff = (env_difference(base, {k: v for k, v in venv.items() if k not in DROPPED}, allowed_keys(behaviour))
            if base is not None else None)
    if diff is not None and diff["outside_allowed"]:
        problems.append("environment differs from the EC-1 base outside the allowed keys: %s"
                        % ", ".join(diff["outside_allowed"]))
    pins = source_pins()
    if args.backend == "isaac":
        if args.stage not in DEV_ISAAC_STAGES:           # DEV: pin differences are recorded (meta), not refused
            problems += pin_problems(pins, receipt, args.prereg)
        problems += entry_module().env_problems(os.environ)
        _, qp = qualification_problems(args, pins)
        problems += qp
        if base is not None and base.get("VNEXT_WARP", "0") != REQUIRED_WARP:
            problems.append("the EC-1 receipt must be B0's chosen Warp path (VNEXT_WARP=%s)" % REQUIRED_WARP)
    if problems:
        raise SystemExit("vnext order: refused:\n  - " + "\n  - ".join(problems))
    cb = crash_count()
    if cb is None and args.backend == "isaac":
        raise SystemExit("vnext order: unreadable host crash count before building the task; refusing")
    t0 = time.time()
    if args.backend == "bench":                 # the worker process only (never inside a test process)
        _torch().set_num_threads(int(os.environ.get("OMP_NUM_THREADS", "4")))
    task, vn, info = build_task(args.backend, behaviour, seed, args.envs, s, args)
    t_build = time.time() - t0
    torch = _torch()
    vram0 = None
    if args.backend == "isaac":
        free, total = torch.cuda.mem_get_info()
        vram0 = {"free_mib": free / 2 ** 20, "total_mib": total / 2 ** 20}
    arrays, episodes, stats = run_episodes(task, vn, behaviour, args.max_steps)
    vram = None
    if args.backend == "isaac":
        free, total = torch.cuda.mem_get_info()
        vram = {"start": vram0, "end_free_mib": free / 2 ** 20,
                "max_allocated_mib": torch.cuda.max_memory_allocated() / 2 ** 20,
                "max_reserved_mib": torch.cuda.max_memory_reserved() / 2 ** 20}
    ca = crash_count()
    tmp_npz = out / (".%s.partial-%d.npz" % (npz_name[:-4], os.getpid()))
    np.savez_compressed(str(tmp_npz), **arrays)
    npz_bytes = tmp_npz.stat().st_size
    raw_bytes = int(stats["steps_run"]) * int(args.envs) * BYTES_PER_ENV_STEP
    meta = {"format": FORMAT, "kind": ORDER_KIND, "behaviour": behaviour, "spec": BEHAVIOURS[behaviour], "seed": seed,
            "backend": args.backend, "stage": args.stage, "dev": bool(args.dev_no_prereg) or args.backend == "bench",
            "envs": int(args.envs), "max_steps": int(args.max_steps),
            "bench": ({"bars": args.bench_bars, "episode_steps": args.bench_episode_steps}
                      if args.backend == "bench" else None),
            "settings": {k: (list(v) if isinstance(v, tuple) else v) for k, v in s.items()},
            "outcome_config": asdict(task._vnext_rt.outc.cfg),
            "reward_config": asdict(task._vnext_rt.rew.cfg),
            "env_vnext": venv, "env_difference": diff,
            "ec1_receipt": ({"path": str(pathlib.Path(args.ec1_receipt).resolve()),
                             "sha256": sha256_file(args.ec1_receipt), "git_head": receipt.get("git_head")}
                            if receipt is not None else None),
            "prereg": prereg_record(args.prereg), "git": git_state(), "sha256": pins,
            "pin_exceptions": list(PIN_EXCEPTIONS), "pin_problems_vs_receipt": pin_problems(pins, receipt, args.prereg),
            "install": {k: v for k, v in info.items() if k != "settings"} if isinstance(info, dict) else None,
            "torch": torch.__version__, "tf32": {"matmul": bool(torch.backends.cuda.matmul.allow_tf32),
                                                 "cudnn": bool(torch.backends.cudnn.allow_tf32)},
            "build_s": t_build, "stats": stats, "vram": vram,
            "host_crash_count": {"before": cb, "after": ca}, "pid": os.getpid(),
            "log": {"file": npz_name, "sha256": sha256_file(tmp_npz), "bytes": npz_bytes,
                    "raw_bytes": raw_bytes, "bytes_per_env_step_raw": BYTES_PER_ENV_STEP,
                    "bytes_per_episode": npz_bytes / max(1, int(args.envs)),
                    "raw_bytes_per_episode": raw_bytes / max(1, int(args.envs)),
                    "fields": {"f32": list(F32_FIELDS), "vec4": list(VEC_FIELDS), "bits": list(BITS),
                               "int8": list(I8_FIELDS)}},
            "constants": {"gt_stop_clear_m": GT_STOP_CLEAR_M, "cycle": [CYCLE_NEAR_M, CYCLE_FAR_M, CYCLE_N,
                                                                         CYCLE_HOLD_M], "final_law": FINAL_LAW},
            "episodes": episodes, "complete": True}
    tmp_json = out / (".%s.partial-%d.json" % (json_name[:-5], os.getpid()))
    write_exclusive(tmp_json, json.dumps(meta, indent=1, default=_json_default) + "\n")
    link_exclusive(tmp_npz, out / npz_name)
    link_exclusive(tmp_json, out / json_name)
    print("[vnext-order] " + json.dumps({"batch": batch_id(behaviour, seed), "steps": stats["steps_run"],
                                         "wall_s": round(stats["wall_s"], 1), "unfinished": stats["unfinished_envs"],
                                         "log_bytes": npz_bytes, "crash": [cb, ca]}), flush=True)
    print(WORKER_DONE + batch_id(behaviour, seed), flush=True)
    if args.backend == "isaac":                  # skip Isaac Gym's interpreter teardown (it can exit nonzero)
        sys.stderr.flush()
        os._exit(0)
    return 0


def _json_default(o):
    try:
        import numpy as np
        if isinstance(o, np.generic):
            return o.item()
        if isinstance(o, np.ndarray):
            return o.tolist()
    except Exception:  # pragma: no cover
        pass
    return str(o)


# ==== launch (orchestrator) ============================================================================================
def _ppid_map():
    m = {}
    for d in pathlib.Path("/proc").iterdir():
        if not d.name.isdigit():
            continue
        try:
            fields = (d / "stat").read_text().rsplit(")", 1)[1].split()
            m[int(d.name)] = int(fields[1])
        except (OSError, IndexError, ValueError):
            continue
    return m


def tree_pids(root_pid):
    m = _ppid_map()
    out, todo = [], [root_pid]
    while todo:
        p = todo.pop()
        out.append(p)
        todo += [c for c, pp in m.items() if pp == p]
    return out


def tree_rss_kb(root_pid):
    total = 0
    for p in tree_pids(root_pid):
        try:
            for line in pathlib.Path("/proc/%d/status" % p).read_text().splitlines():
                if line.startswith("VmRSS:"):
                    total += int(line.split()[1])
        except (OSError, ValueError):
            continue
    return total


def nvidia_query():
    """(gpu used MiB, gpu total MiB, {pid: used MiB}, [compute app lines]) or None without nvidia-smi."""
    if shutil.which("nvidia-smi") is None:
        return None
    try:
        g = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=20)
        a = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory",
                            "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=20)
        if g.returncode or a.returncode:
            return None
        lines = g.stdout.strip().splitlines()
        if len(lines) != 1:
            return None
        used, total = (float(x) for x in lines[0].split(","))
        if not (math.isfinite(used) and math.isfinite(total) and 0 <= used <= total and total > 0):
            return None
        apps = [l.strip() for l in a.stdout.splitlines() if l.strip()]
        per = {}
        for line in apps:
            parts = [x.strip() for x in line.split(",")]
            if len(parts) < 3 or not parts[1]:
                return None
            pid, memory = int(parts[0]), float(parts[-1])
            if pid <= 0 or not math.isfinite(memory) or memory < 0:
                return None
            per[pid] = memory
        return used, total, per, apps
    except (OSError, subprocess.TimeoutExpired, ValueError, IndexError):
        return None


def gpu_guard_problems(increment_mib=None):
    """Record display use; refuse competing compute or insufficient measured stage-0 headroom."""
    q = nvidia_query()
    if q is None or q[0] is None or q[1] is None:
        return ["nvidia-smi not available (GPU guard)"], None
    used, total, _, apps = q
    problems = []
    others = [a for a in apps if "rustdesk" not in a.lower()]
    if others:
        problems.append("other CUDA compute processes: %s" % "; ".join(others))
    try:
        act = subprocess.run(["pgrep", "-f", "[r]unner.py .*--task navrl_task .*--train"], capture_output=True,
                             text=True, timeout=10).stdout.split()
    except OSError:
        act = []
    if act:
        problems.append("another NavRL training is running: %s" % " ".join(act))
    if used > VRAM_LIMIT_MIB or (increment_mib is not None and used + increment_mib > VRAM_LIMIT_MIB):
        problems.append("GPU baseline %.0f MiB + qualified increment %.0f MiB exceeds %d MiB"
                        % (used, increment_mib or 0.0, VRAM_LIMIT_MIB))
    load1 = os.getloadavg()[0]
    if load1 > LOAD_MAX:
        problems.append("1-min load average %.2f > %.1f (idle host required)" % (load1, LOAD_MAX))
    return problems, {"gpu_used_mib": used, "gpu_total_mib": total, "load1": load1,
                      "qualified_increment_mib": increment_mib}


def wait_for_load(args, out, bid, getload=None, sleep=None, clock=None):
    """v3 in-runner cool-down: wait until the 1-min load is <= LOAD_WAIT_MAX, inside the stage deadline. Returns
    (ok, record); record is appended to the ledger as a 'cooldown' event. ok False = the stage deadline came first."""
    getload = getload or (lambda: os.getloadavg()[0])
    sleep = sleep or time.sleep
    clock = clock or time.monotonic
    deadline = getattr(args, "_stage_deadline", None)
    t0 = clock()
    l0 = getload()
    load, polls = l0, 0
    while load > LOAD_WAIT_MAX:
        if deadline is not None and clock() + LOAD_WAIT_POLL_S >= deadline:
            rec = {"event": "cooldown", "batch": bid, "threshold": LOAD_WAIT_MAX, "load_start": l0, "load_end": load,
                   "waited_s": clock() - t0, "polls": polls, "status": "UNIT_WALL_CAP", "time": time.time()}
            _ledger(out, rec)
            return False, rec
        sleep(LOAD_WAIT_POLL_S)
        polls += 1
        load = getload()
    rec = {"event": "cooldown", "batch": bid, "threshold": LOAD_WAIT_MAX, "load_start": l0, "load_end": load,
           "waited_s": clock() - t0, "polls": polls, "status": "OK", "time": time.time()}
    _ledger(out, rec)
    return True, rec


def cuda_visible_count():
    q = nvidia_query()
    if q is None:
        return 0
    cvd = os.environ.get("CUDA_VISIBLE_DEVICES")
    try:
        n = len(subprocess.run(["nvidia-smi", "-L"], capture_output=True, text=True, timeout=20).stdout.splitlines())
    except (OSError, subprocess.TimeoutExpired):
        return 0
    if cvd is None:
        return n
    return len([x for x in cvd.split(",") if x.strip() != ""])


def _ledger(out, rec):
    with open(out / "batches.jsonl", "a") as fh:
        fh.write(json.dumps(rec, default=_json_default) + "\n")


def ledger_records(out):
    p = out / "batches.jsonl"
    if not p.is_file():
        return []
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()]


def qualification_problems(args, pins):
    """Stage 1 uses the measured incremental GPU peak of a complete, identical 128-env stage 0."""
    if args.backend != "isaac" or args.stage not in QUAL_STAGE:
        return None, []
    q0 = QUAL_STAGE[args.stage]
    dev = args.stage in DEV_ISAAC_STAGES
    qpath = getattr(args, "qualification_run", None)
    if not qpath:
        return None, ["interpreted isaac stages require --qualification-run <completed stage0 folder>"]
    out = pathlib.Path(qpath).expanduser().resolve()
    try:
        cfg = json.loads((out / "run_config.json").read_text())
        summary = json.loads((out / "summary.json").read_text())
        expected = set(batch_id(b, s) for b, s in plan(q0))
        if (cfg.get("backend"), cfg.get("stage"), cfg.get("envs"), args.envs, cfg.get("max_steps")) != (
                "isaac", q0, 128, 128, 120):
            return None, ["qualification must be Isaac stage0 with 128 envs x 120 steps; interpreted envs must be 128"]
        if cfg.get("sha256") != pins or set(cfg.get("batches", [])) != expected:
            return None, ["qualification source pins or full 12-behaviour batch set differ"]
        if any(summary["validity_holds"][v] is not True for v in ("V1", "V2", "V3")):
            return None, ["qualification analysis must hold V1, V2 and V3"]
        if cfg.get("batch_max_steps") != {batch_id(b, s): batch_max_steps(q0, b, 120) for b, s in plan(q0)}:
            return None, ["qualification must play the Stage 0 FINAL controls at full length (STAGE0_FULL_LENGTH)"]
        if summary["validity_holds"].get("V4") is not True and not dev:
            return None, ["Stage 0 stop rule: V4 (scripted control realisation) does not hold in Stage 0; Stage 1 is "
                          "refused"]
        sums = {}
        for line in (out / "SHA256SUMS_analysis").read_text().splitlines():
            h, _, name = line.partition("  ")
            sums[name] = h
        for name in ("summary.json", "analysis.json", "batches.jsonl"):
            if sums.get(name) != sha256_file(out / name):
                return None, ["qualification %s does not match SHA256SUMS_analysis" % name]
        v4 = json.loads((out / "analysis.json").read_text())["validity"]["V4"]
        low = {b: v4.get(b, {}).get("share") for b in STAGE0_FULL_LENGTH}
        if any(x is None or not x >= STAGE0_V4_MIN_SHARE for x in low.values()) and not dev:
            return None, ["Stage 0 stop rule: a FINAL control realised below %.0f %% in Stage 0 (%s); Stage 1 is refused"
                          % (100 * STAGE0_V4_MIN_SHARE, low)]
        if args.ec1_receipt and cfg.get("ec1_receipt", {}).get("sha256") != sha256_file(args.ec1_receipt):
            return None, ["qualification EC-1 receipt differs"]
        if ((not args.prereg and not dev) or cfg.get("prereg") != prereg_record(args.prereg)
                or cfg.get("order_env") != ORDER_ENV or cfg.get("planner_recover") != PLANNER_RECOVER):
            return None, ["qualification preregistration or fixed environment differs"]
        if args.ec1_receipt and cfg.get("ec1_env") != ec1_from_receipt(args.ec1_receipt)[0]:
            return None, ["qualification fixed EC-1 environment differs"]
        starts, ends = {}, {}
        for r in ledger_records(out):
            if r.get("event") == "start":
                starts[r["batch"]] = r
            elif r.get("event") == "end":
                ends[r["batch"]] = r
        increments = []
        for b, seed in plan(q0):
            bid = batch_id(b, seed)
            end = ends[bid]
            if end.get("status") != "COMPLETED":
                return None, ["qualification batch not completed: %s" % bid]
            npz, js = file_names(b, seed)
            meta = json.loads((out / js).read_text())
            if not meta.get("complete") or meta["log"]["sha256"] != sha256_file(out / npz):
                return None, ["qualification batch files incomplete or changed: %s" % bid]
            expected_env, _ = child_vnext_env(cfg["ec1_env"], b, seed)
            if (meta.get("sha256") != pins or meta.get("prereg") != cfg["prereg"]
                    or meta.get("env_vnext") != expected_env):
                return None, ["qualification batch source pins, preregistration or environment differ: %s" % bid]
            if any(end.get("files", {}).get(name) != sha256_file(out / name) for name in (npz, js)):
                return None, ["qualification ledger file binding differs: %s" % bid]
            peak, baseline = float(end["peak"]["gpu_used_mib"]), float(starts[bid]["guard"]["gpu_used_mib"])
            if not (math.isfinite(peak) and math.isfinite(baseline) and baseline >= 0 and baseline < peak <= VRAM_LIMIT_MIB):
                return None, ["qualification GPU peak invalid: %s" % bid]
            increments.append(peak - baseline)
        return max(increments), []
    except (OSError, ValueError, TypeError, KeyError) as exc:
        return None, ["qualification unreadable or incomplete: %s" % exc]


def compute_projection(stage0_dir, stage="v3", drop_third=None):  # noqa: C901
    """v3 compute rule (review r1 P2-1; constants above): returns the projection record from a completed Stage 0 folder.
    status COMPUTE_QUALIFIED with 'selected' (drop_63003 False first, then True) or HOLD_STAGE1. Never launches."""
    import statistics
    q = pathlib.Path(stage0_dir).expanduser().resolve()
    cfg = json.loads((q / "run_config.json").read_text())
    led = ledger_records(q)
    nonplanner, planner, builds, metas = [], [], [], []
    for b, s in plan(QUAL_STAGE.get(stage, "stage0")):
        _, js = file_names(b, s)
        meta = json.loads((q / js).read_text())
        sec, build = float(meta["stats"]["step_ms_mean"]) / 1000.0, float(meta["build_s"])
        if not all(math.isfinite(x) and x > 0 for x in (sec, build)):
            raise ValueError("missing, non-finite or non-positive measured cost in %s" % js)
        (planner if BEHAVIOURS[b]["req"] in PLANNER_REQ else nonplanner).append(sec)
        builds.append(build)
        metas.append({"file": js, "sha256": sha256_file(q / js), "step_s": sec, "build_s": build})
    starts = [r["time"] for r in led if r.get("event") == "start"]
    ends = [r["time"] for r in led if r.get("event") == "end"]
    if cfg.get("created"):
        import datetime
        created = datetime.datetime.strptime(cfg["created"], "%Y-%m-%dT%H:%M:%S%z").timestamp()
    else:
        created = min(starts)
    elapsed = max(ends) - min(min(starts), created)
    waits = [float(r["waited_s"]) for r in led if r.get("event") == "cooldown" and r.get("status") == "OK"]
    counted = waits[1:]
    w = max(COOLDOWN_FLOOR_S, statistics.median(counted)) if counted else COOLDOWN_FLOOR_S
    step = max(STEP_FLOOR_S, max(nonplanner))
    ratio = max(PLANNER_RATIO_FLOOR, max(p / n for p in planner for n in nonplanner))
    build = max(BUILD_FLOOR_S, max(builds))
    projections = []
    for drop in (False, True):
        bs = plan(stage, drop_third=drop)
        n_np = sum(BEHAVIOURS[b]["req"] not in PLANNER_REQ for b, _ in bs)
        n_pl = len(bs) - n_np
        compute = n_np * (build + EPISODE_STEPS * step) + n_pl * (build + EPISODE_STEPS * step * ratio)
        total = elapsed + compute + len(bs) * w
        projections.append({"drop_63003": drop, "batches": len(bs), "scripted_batches": n_np, "planner_batches": n_pl,
                            "compute_s": compute, "cooldown_s": len(bs) * w, "total_s": total,
                            "within_limit": total <= PROJECTION_LIMIT_S})
    sel = next((p for p in projections if p["within_limit"]), None)
    if drop_third is not None and sel is not None and sel["drop_63003"] != bool(drop_third):
        sel = None
    return {"rule": "v3 C5: total = Stage 0 elapsed + sum(build + 600 step [x ratio]) + batches x W; W = max(%.0f s, "
                    "median Stage 0 cool-down waits excluding the first)" % COOLDOWN_FLOOR_S,
            "stage0": str(q), "stage": stage, "stage0_elapsed_s": elapsed, "step_s": step, "planner_ratio": ratio,
            "build_s": build, "cooldown_waits_s": waits, "cooldown_counted_s": counted, "cooldown_allowance_s": w,
            "limit_s": PROJECTION_LIMIT_S, "projections": projections, "selected": sel, "measured_batches": metas,
            "requested_drop_63003": drop_third,
            "status": "COMPUTE_QUALIFIED" if sel else "HOLD_STAGE1"}


def run_config(args, batches, base_env, receipt, ec1_kind):
    return {"format": FORMAT, "kind": ORDER_KIND, "stage": args.stage, "backend": args.backend, "envs": int(args.envs),
            "max_steps": int(args.max_steps), "drop_63003": bool(args.drop_63003),
            "dev": bool(args.dev_no_prereg) or args.backend == "bench" or not STAGES[args.stage][3],
            "batches": [batch_id(b, s) for b, s in batches], "plan": [[b, s] for b, s in batches],
            "behaviours": BEHAVIOURS, "seed_set": SEED_SETS[STAGES[args.stage][0]],
            "prereg": prereg_record(args.prereg), "ec1": ec1_kind,
            "ec1_receipt": ({"path": str(pathlib.Path(args.ec1_receipt).resolve()),
                             "sha256": sha256_file(args.ec1_receipt)} if args.ec1_receipt else None),
            "ec1_env": base_env, "allowed_diff": list(ALLOWED_DIFF), "dropped": list(DROPPED),
            "planner_recover": PLANNER_RECOVER, "pin_exceptions": list(PIN_EXCEPTIONS),
            "order_env": dict(ORDER_ENV),
            "qualification_run": str(pathlib.Path(args.qualification_run).expanduser().resolve())
            if getattr(args, "qualification_run", None) else None,
            "vram_limit_mib": VRAM_LIMIT_MIB,
            "bench": ({"bars": args.bench_bars, "episode_steps": args.bench_episode_steps}
                      if args.backend == "bench" else None),
            "caps_s": CAP_S if args.backend == "isaac" else {"scripted": args.bench_cap_s, "planner": args.bench_cap_s},
            "stage_cap_s": STAGE_CAP_S.get(args.stage) if args.backend == "isaac" else None,
            "stage_deadline_unix": getattr(args, "_stage_deadline_unix", None),
            "cores": ISAAC_RUN_CORES if args.backend == "isaac" else BENCH_RUN_CORES,
            "rss_cap_gb": args.rss_cap_gb, "bytes_per_env_step_raw": BYTES_PER_ENV_STEP,
            "batch_max_steps": {batch_id(b, s): batch_max_steps(args.stage, b, args.max_steps) for b, s in batches},
            "load_wait": ({"threshold": LOAD_WAIT_MAX, "poll_s": LOAD_WAIT_POLL_S, "guard_max": LOAD_MAX}
                          if args.backend == "isaac" else None),
            "final_law": dict(FINAL_LAW), "final_hold_m": dict(FINAL_HOLD_M),
            "isaac_dev": bool(args.backend == "isaac" and args.stage in DEV_ISAAC_STAGES),
            "label_policy": ("DEV (D-2026-12-01-4): development run, no preregistration, never an ORDER_* result"
                             if (bool(args.dev_no_prereg) or args.backend == "bench" or not STAGES[args.stage][3])
                             else "judgement run under the committed preregistration"),
            "pin_differences_vs_b0_dev": getattr(args, "_pin_differences_dev", None)}


def launch(args):
    args._stage_deadline_unix = (time.time() + STAGE_CAP_S[args.stage]
                                 if args.backend == "isaac" and args.stage in STAGE_CAP_S else None)
    args._stage_deadline = (time.monotonic() + STAGE_CAP_S[args.stage]
                            if args.backend == "isaac" and args.stage in STAGE_CAP_S else None)
    out = pathlib.Path(os.path.expanduser(args.out)).resolve()
    if ROOT == out or ROOT in out.parents:
        raise SystemExit("vnext order: the output folder must be outside the repository")
    stage_set, d_envs, d_steps, interpreted = STAGES[args.stage]
    args.envs = args.envs or d_envs
    args.max_steps = args.max_steps or d_steps
    batches = plan(args.stage, drop_third=args.drop_63003,
                   behaviours=args.behaviours.split(",") if args.behaviours else None)
    problems = guard_problems(args.backend, args.prereg, args.dev_no_prereg, stage=args.stage)
    problems += seed_problems([s for _, s in batches], args.dev_no_prereg)
    if args.backend == "isaac":
        if args.stage == "bench_dev":
            problems.append("stage bench_dev is for the bench backend")
        isaac_dev = args.stage in DEV_ISAAC_STAGES
        if args.stage in SPENT_STAGES:
            problems.append("stage %s: its interpreted seeds were consumed by a measured run; never reused" % args.stage)
        if args.max_steps > EPISODE_STEPS or ((interpreted or args.stage == "dev_full")
                                             and args.max_steps != EPISODE_STEPS):
            problems.append("an interpreted stage plays whole episodes: --max-steps %d" % EPISODE_STEPS)
        if args.envs not in (128, 96) and (interpreted or isaac_dev):
            problems.append("--envs must be 128 or B0's fallback 96 in an interpreted stage")
        if args.bench_episode_steps != EPISODE_STEPS:
            problems.append("--bench-episode-steps applies to the bench backend only")
        if args.stage in STAGE0_LIKE and (args.envs != 128 or args.max_steps != 120 or len(batches) != 12):
            problems.append("Isaac stage0 qualification requires all 12 behaviours at 128 envs x 120 steps")
        args._qualification_increment, qp = qualification_problems(args, source_pins())
        problems += qp
        args._projection = None
        gated = interpreted or args.stage == "dev_full"
        if gated and not qp:
            try:
                args._projection = compute_projection(args.qualification_run, args.stage, args.drop_63003)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                problems.append("compute projection unreadable: %s" % exc)
            else:
                if args._projection["status"] != "COMPUTE_QUALIFIED":
                    problems.append("compute rule (v3 C5): projection not within %d s with the requested --drop-63003 "
                                    "%s: %s" % (PROJECTION_LIMIT_S, bool(args.drop_63003),
                                               [(p["drop_63003"], round(p["total_s"])) for p in
                                                args._projection["projections"]]))
        if gated and not args.resume and os.getloadavg()[0] > IDLE_LOAD_START_MAX:
            problems.append("an interpreted stage starts only on an idle host: 1-min load %.2f > %.1f"
                            % (os.getloadavg()[0], IDLE_LOAD_START_MAX))
    elif interpreted:
        problems.append("the bench backend never runs an interpreted stage (stage0 or bench_dev only)")
    if args.ec1_receipt:
        base_env, receipt = ec1_from_receipt(args.ec1_receipt)
        ec1_kind = "receipt"
        args._pin_differences_dev = None
        if args.backend == "isaac" and args.stage in DEV_ISAAC_STAGES:   # DEV: recorded in run_config, not refused
            args._pin_differences_dev = pin_problems(source_pins(), receipt, None)
        elif args.backend == "isaac":
            problems += pin_problems(source_pins(), receipt, args.prereg)
            if base_env.get("VNEXT_WARP", "0") != REQUIRED_WARP:
                problems.append("the EC-1 receipt has VNEXT_WARP=%r; B0 chose the Warp path (VNEXT_WARP=%s): use the "
                                "receipt of b0-main-warp" % (base_env.get("VNEXT_WARP"), REQUIRED_WARP))
    elif args.backend == "isaac":
        problems.append("--ec1-receipt (B0's receipt.json) is required for the isaac backend")
        base_env, receipt, ec1_kind = None, None, None
    else:
        base_env, receipt, ec1_kind = dict(DEV_EC1_ENV), None, "dev_default"
    if base_env is not None:
        for b, s in batches:
            venv, diff = child_vnext_env(base_env, b, s)
            if diff["outside_allowed"]:
                problems.append("%s: differs from EC-1 outside the allowed keys: %s"
                                % (batch_id(b, s), ", ".join(diff["outside_allowed"])))
            _, sp = settings_problems(venv, b)
            problems += ["%s: %s" % (batch_id(b, s), p) for p in sp]
    if args.backend == "isaac":
        n = cuda_visible_count()
        if n != 1:
            problems.append("exactly one CUDA device must be visible (nvidia-smi / CUDA_VISIBLE_DEVICES: %d)" % n)
    cfg = run_config(args, batches, base_env, receipt, ec1_kind) if base_env is not None else None
    if out.exists() and any(out.iterdir()):
        if not args.resume:
            problems.append("output folder %s exists and is not empty; refusing (use --resume to continue this run)"
                            % out)
        elif (out / "run_config.json").is_file() and cfg is not None:
            old = json.loads((out / "run_config.json").read_text())
            keep = ("format", "prereg", "ec1_receipt", "stage", "backend", "envs", "max_steps", "plan", "bench", "ec1_env",
                    "qualification_run", "stage_cap_s", "batch_max_steps", "final_law", "final_hold_m")
            changed = [k for k in keep if json.dumps(old.get(k), sort_keys=True, default=_json_default)
                       != json.dumps(cfg.get(k), sort_keys=True, default=_json_default)]
            if changed:
                problems.append("--resume with a different configuration (%s); refusing" % ", ".join(changed))
            if args.backend == "isaac":
                deadline = old.get("stage_deadline_unix")
                if not isinstance(deadline, (int, float)) or not math.isfinite(deadline):
                    problems.append("--resume needs this run's original stage deadline")
                else:
                    args._stage_deadline_unix = deadline
                    args._stage_deadline = time.monotonic() + max(0.0, deadline - time.time())
        else:
            problems.append("--resume needs this run's run_config.json in %s" % out)
    if problems:
        raise SystemExit("vnext order: refused:\n  - " + "\n  - ".join(problems))
    # disk preflight: projected raw log size + 1.0 GB
    need = sum(batch_max_steps(args.stage, b, args.max_steps) for b, _ in batches) * args.envs * BYTES_PER_ENV_STEP \
        + (1 << 30)
    out.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(str(out)).free
    if free < need:
        raise SystemExit("vnext order: free disk %.2f GB < projected %.2f GB + 1.0 GB" % (free / 1e9,
                                                                                         (need - (1 << 30)) / 1e9))
    if not (out / "run_config.json").is_file():
        cfg["created"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        cfg["git"] = git_state()
        cfg["sha256"] = source_pins()
        write_exclusive(out / "run_config.json", json.dumps(cfg, indent=1, default=_json_default) + "\n")
    if getattr(args, "_projection", None) is not None and not (out / "stage_projection.json").exists():
        write_exclusive(out / "stage_projection.json", json.dumps(args._projection, indent=1) + "\n")
    last_end = {}
    for r in ledger_records(out):
        if r.get("event") == "end":
            last_end[r["batch"]] = r.get("status")
        if r.get("status") == "VOID_HOST_FAULT":
            raise SystemExit("vnext order: this run has a VOID_HOST_FAULT attempt (%s); the stage is void, rerun on "
                             "the replacement seeds in a new folder" % r["batch"])
    done, failed = set(), set()
    for b, s in batches:
        bid = batch_id(b, s)
        npz, js = file_names(b, s)
        have = [(out / f).is_file() for f in (npz, js)]
        if all(have):
            done.add(bid)
        elif any(have) or last_end.get(bid) == "COMPLETED":
            raise SystemExit("vnext order: %s is recorded or partly present but its files are incomplete (%s, %s); "
                             "evidence missing, refusing" % (bid, npz, js))
        elif bid in last_end:
            failed.add(bid)
    host_before_all = crash_count()
    if host_before_all is None and args.backend == "isaac":
        raise SystemExit("vnext order: the kernel log is unreadable (host crash count); refusing")
    status_all = "COMPLETED"
    for b, s in batches:
        bid = batch_id(b, s)
        if bid in done:
            print("[vnext-order] %s already complete; skipped" % bid, flush=True)
            continue
        if bid in failed and not args.retry_failed:
            raise SystemExit("vnext order: %s has a failed attempt in the ledger; rerun needs --retry-failed (a new "
                             "attempt of the same seed: the preregistration must allow it)" % bid)
        if args._stage_deadline is not None and time.monotonic() >= args._stage_deadline:
            status_all = "UNIT_WALL_CAP"
            _ledger(out, {"event": "refused", "batch": bid, "status": status_all, "time": time.time()})
            break
        if args.backend == "isaac":
            ok, _ = wait_for_load(args, out, bid)
            if not ok:
                status_all = "UNIT_WALL_CAP"
                break
        rc, status = run_one(args, out, b, s, base_env, receipt)
        if status != "COMPLETED":
            status_all = status
            break
    if status_all == "COMPLETED" and all((out / f).is_file() for b, s in batches for f in file_names(b, s)):
        name = "SHA256SUMS_%s" % args.stage
        if not (out / name).exists():
            lines = []
            for b, s in batches:
                for f in file_names(b, s):
                    lines.append("%s  %s" % (sha256_file(out / f), f))
            lines.append("%s  %s" % (sha256_file(out / "run_config.json"), "run_config.json"))
            write_exclusive(out / name, "\n".join(lines) + "\n")
    print("[vnext-order] stage %s: %s" % (args.stage, status_all), flush=True)
    return 0 if status_all == "COMPLETED" else 1


def stop_owned_group(proc):
    """Terminate only this driver's child process group, including its timeout and Python worker."""
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        pass
    try:
        os.killpg(proc.pid, signal.SIGKILL)   # cover a descendant that outlived its timeout parent
    except ProcessLookupError:
        pass
    proc.wait(timeout=10)


def run_one(args, out, behaviour, seed, base_env, receipt):
    bid = batch_id(behaviour, seed)
    venv, diff = child_vnext_env(base_env, behaviour, seed)
    env = full_child_env(venv, args.backend)
    kind = "planner" if BEHAVIOURS[behaviour]["req"] in PLANNER_REQ else "scripted"
    cap = CAP_S[kind] if args.backend == "isaac" else int(args.bench_cap_s)
    cmd = [PYTHON if os.path.exists(PYTHON) else sys.executable, "-B", str(THIS), "worker", "--backend",
           args.backend, "--stage", args.stage, "--out", str(out), "--behaviour", behaviour, "--seed", str(seed),
           "--envs", str(args.envs), "--max-steps", str(batch_max_steps(args.stage, behaviour, args.max_steps))]
    if args.prereg:
        cmd += ["--prereg", str(pathlib.Path(args.prereg).resolve())]
    if args.dev_no_prereg:
        cmd += ["--dev-no-prereg"]
    if args.ec1_receipt:
        cmd += ["--ec1-receipt", str(pathlib.Path(args.ec1_receipt).resolve())]
    if getattr(args, "qualification_run", None):
        cmd += ["--qualification-run", str(pathlib.Path(args.qualification_run).expanduser().resolve())]
    if args.backend == "bench":
        cmd += ["--bench-bars", str(args.bench_bars), "--bench-episode-steps", str(args.bench_episode_steps)]
        cores, prefix = BENCH_RUN_CORES, ["nice", "-n", "10"]
    else:
        cores, prefix = ISAAC_RUN_CORES, []
    full = ["taskset", "-c", cores] + prefix + ["timeout", "-k", "30", "%ds" % cap] + cmd
    guard = None
    if args.backend == "isaac":
        gp, guard = gpu_guard_problems(increment_mib=getattr(args, "_qualification_increment", None))
        if gp:
            _ledger(out, {"event": "refused", "batch": bid, "problems": gp, "time": time.time()})
            raise SystemExit("vnext order: GPU guard before %s:\n  - %s" % (bid, "\n  - ".join(gp)))
    cb = crash_count()
    if cb is None and args.backend == "isaac":
        _ledger(out, {"event": "refused", "batch": bid, "status": "HOST_COUNT_UNREADABLE", "time": time.time()})
        raise SystemExit("vnext order: unreadable host crash count before %s; refusing" % bid)
    log_path = out / ("worker_%s.log" % bid)
    n = 1
    while log_path.exists():
        n += 1
        log_path = out / ("worker_%s.attempt%d.log" % (bid, n))
    _ledger(out, {"event": "start", "batch": bid, "cmd": full, "env_difference": diff, "crash_before": cb,
                  "guard": guard, "time": time.time(), "cap_s": cap})
    rss_cap_kb = int(args.rss_cap_gb * 1024 * 1024)
    peak = {"gpu_used_mib": 0.0, "proc_mib": 0.0, "rss_kb": 0}
    killed = None

    def preexec():
        if args.backend == "bench":
            import resource
            lim = int(BENCH_AS_CAP_GB * (1 << 30))
            resource.setrlimit(resource.RLIMIT_AS, (lim, lim))
    t0 = time.time()
    with open(log_path, "x") as logf:
        proc = subprocess.Popen(full, env=env, cwd=str(RL_DIR if args.backend == "isaac" else ROOT), stdout=logf,
                                stderr=subprocess.STDOUT, start_new_session=True, preexec_fn=preexec)
        while proc.poll() is None:
            if getattr(args, "_stage_deadline", None) is not None and time.monotonic() >= args._stage_deadline:
                killed = "UNIT_WALL_CAP"
                stop_owned_group(proc)
                break
            rss = tree_rss_kb(proc.pid)
            peak["rss_kb"] = max(peak["rss_kb"], rss)
            if rss > rss_cap_kb and killed is None:
                killed = "RSS_CAP"
                stop_owned_group(proc)
                break
            if args.backend == "isaac":
                q = nvidia_query()
                if q is None or q[0] is None:
                    killed = "GPU_QUERY_UNREADABLE"
                    stop_owned_group(proc)
                    break
                else:
                    used, _, per, _ = q
                    peak["gpu_used_mib"] = max(peak["gpu_used_mib"], used or 0.0)
                    pids = set(tree_pids(proc.pid))
                    peak["proc_mib"] = max(peak["proc_mib"], sum(v for p, v in per.items() if p in pids))
                    if used > VRAM_LIMIT_MIB:
                        killed = "VRAM_CAP"
                        stop_owned_group(proc)
                        break
            time.sleep(POLL_S)
        rc = proc.returncode
    ca = crash_count()
    npz, js = file_names(behaviour, seed)
    complete = (out / npz).is_file() and (out / js).is_file()
    done_line = (WORKER_DONE + bid) in log_path.read_text(errors="replace")
    if complete:
        try:
            meta = json.loads((out / js).read_text())
            complete = bool(meta.get("complete")) and meta["log"]["sha256"] == sha256_file(out / npz)
        except (ValueError, KeyError, OSError):
            complete = False
    if cb is None or ca is None:
        status = "HOST_COUNT_UNREADABLE" if args.backend == "isaac" else ("COMPLETED" if rc == 0 and complete
                                                                          else "EXITED_%d" % rc)
    elif ca > cb:
        status = "VOID_HOST_FAULT"
    elif killed:
        status = killed
    elif complete and (rc == 0 or done_line):
        status = "COMPLETED"           # a nonzero exit after the files and the done line (teardown) is recorded only
    elif rc in (124, 137):
        status = "TIMEOUT"
    else:
        status = "EXITED_%d" % rc
    guard_after = {"load1": os.getloadavg()[0]}
    if args.backend == "isaac":                  # post-process guard reading (run2 review F9a); never fatal here
        try:
            q = nvidia_query()
        except Exception:                          # noqa: BLE001
            q = None
        guard_after["gpu_used_mib"] = q[0] if q is not None else None
    rec = {"event": "end", "batch": bid, "status": status, "rc": rc, "worker_done_line": done_line,
           "guard_after": guard_after,
           "nonzero_exit_after_write": bool(status == "COMPLETED" and rc != 0), "wall_s": time.time() - t0,
           "crash_before": cb, "crash_after": ca, "peak": peak, "log": log_path.name, "time": time.time()}
    if complete:
        rec["files"] = {f: sha256_file(out / f) for f in (npz, js)}
    if status == "VOID_HOST_FAULT":
        hf = out / "host_faults.txt"
        with open(hf, "a") as fh:
            fh.write("%s %s crash count %s -> %s\n" % (time.strftime("%Y-%m-%dT%H:%M:%S"), bid, cb, ca))
            fh.write("\n".join(kernel_fault_lines()) + "\n")
    _ledger(out, rec)
    print("[vnext-order] %s: %s (rc %s, %.0f s, crash %s -> %s)" % (bid, status, rc, rec["wall_s"], cb, ca),
          flush=True)
    return rc, status


# ==== CLI ==============================================================================================================
def parse(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawTextHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_plan = sub.add_parser("plan")
    p_plan.add_argument("--stage", default="stage1", choices=sorted(STAGES))
    p_plan.add_argument("--drop-63003", action="store_true")
    p_proj = sub.add_parser("project")
    p_proj.add_argument("--qualification-run", required=True)
    p_proj.add_argument("--stage", default="v3", choices=sorted(QUAL_STAGE))
    for name in ("launch", "worker"):
        p = sub.add_parser(name)
        p.add_argument("--backend", required=True, choices=("isaac", "bench"))
        p.add_argument("--stage", required=True, choices=sorted(STAGES))
        p.add_argument("--out", required=True)
        p.add_argument("--prereg", default=None)
        p.add_argument("--dev-no-prereg", "--dev", dest="dev_no_prereg", action="store_true",
                       help="development run without a preregistration (bench; isaac DEV stages only)")
        p.add_argument("--ec1-receipt", default=None)
        p.add_argument("--qualification-run", default=None)
        p.add_argument("--envs", type=int, default=None)
        p.add_argument("--max-steps", type=int, default=None)
        p.add_argument("--bench-bars", type=int, default=205)
        p.add_argument("--bench-episode-steps", type=int, default=EPISODE_STEPS)
        if name == "launch":
            p.add_argument("--drop-63003", action="store_true")
            p.add_argument("--behaviours", default=None, help="comma list (development subsets only)")
            p.add_argument("--resume", action="store_true")
            p.add_argument("--retry-failed", action="store_true")
            p.add_argument("--rss-cap-gb", type=float, default=float(os.environ.get("VNEXT_RSS_CAP_GB",
                                                                                     RSS_CAP_GB_DEFAULT)))
            p.add_argument("--bench-cap-s", type=int, default=1800)
        else:
            p.add_argument("--behaviour", required=True)
            p.add_argument("--seed", required=True, type=int)
    a = ap.parse_args(argv)
    if a.cmd == "launch" and a.behaviours and STAGES[a.stage][3]:
        ap.error("--behaviours (a subset) is for development stages only")
    if a.cmd == "worker":
        a.envs = a.envs or STAGES[a.stage][1]
        a.max_steps = a.max_steps or STAGES[a.stage][2]
    return a


def main(argv=None):
    a = parse(argv)
    if a.cmd == "plan":
        b = plan(a.stage, drop_third=a.drop_63003)
        print(json.dumps({"stage": a.stage, "batches": [batch_id(x, s) for x, s in b], "n": len(b),
                          "bytes_per_env_step_raw": BYTES_PER_ENV_STEP}, indent=1))
        return 0
    if a.cmd == "project":
        rec = compute_projection(a.qualification_run, a.stage)
        print(json.dumps({k: v for k, v in rec.items() if k != "measured_batches"}, indent=1))
        return 0 if rec["status"] == "COMPUTE_QUALIFIED" else 1
    if a.cmd == "launch":
        return launch(a)
    return worker(a)


if __name__ == "__main__":
    sys.exit(main())
