#!/usr/bin/env bash
# vNext C-plan Isaac Gym launcher (Isaac port stage 3, docs/evidence/vnext_2026-11-30/07_isaac_port_plan.md).
#
#   tools/train_vnext_c.sh --kind b0|c1 --prereg docs/plans/<committed prereg>.md [--seed N] [--max-epochs N]
#                          [--tag NAME] [--wall-h H]
#
# Every GPU run needs the user's approval and a committed preregistration (AGENTS.md); tools/vnext_entry.py refuses an
# uncommitted / modified preregistration, a dirty worktree and a wrong PYTHONPATH again before Isaac Gym starts.
#   b0  B0 smoke: --train for B0_EPOCHS (default 20, at most 50) epochs, per-stage timing (VNEXT_PROFILE=1), a [vnext]
#       report line every epoch (VRAM peak, ms per stage), per-step observation digests; T-GT3 twins pass
#       VNEXT_TEST=1 VNEXT_TEST_TGT3=gt|det|move through the environment (b0 only). Wall cap 0.5 h.
#   c1  C1 pilot: 3,000 epochs (--max-epochs to change, as preregistered), OBSERVE-band start share 0.25; refuses any
#       test-only or evaluation-only VNEXT_* switch (here and in the entry). Wall cap 8 h (--wall-h).
# Caps: timeout -k 120 (wall cap), ulimit -c 0 (no core files), ulimit -n 8192, an RSS watchdog (VNEXT_RSS_CAP_GB,
# default 24 GB; RLIMIT_AS / ulimit -v is not used: CUDA reserves a huge virtual address space), cores
# 0-3,8-11,14-23 (cpu4/5 excluded: host MCE hazard; 6,7,12,13 stay free for disjoint CPU work, D-2026-11-05-1).
# Preflight: free disk >= projected run size + 1 GB (both the repository filesystem and the output folder), no other
# NavRL training, no other CUDA compute process (RustDesk excepted), host crash count before and after (a rise voids
# the run: VOID_HOST_FAULT in report.json).
# Writes: the rl_games run folder under aerial_gym/rl_training/rl_games/runs/ (git-ignored) and, outside the repository,
# OUT=${VNEXT_OUT_ROOT:-$HOME/motar_tmp/vnext_20261130/runs}/<tag>/ (receipt.json, train.log, crash counts, digests,
# watchdog log, report.json). Nothing else is written.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RL="${ROOT}/aerial_gym/rl_training/rl_games"
REAL_PYTHON="${VNEXT_PYTHON:-/home/fair/miniconda3/envs/aerialgym/bin/python}"
RUN_CORES="0-3,8-11,14-23"
CKPT_MB=15             # actor ~0.45 M + critic ~0.71 M parameters with Adam moments, rounded up (INFERRED)
EXTRA_MB=150           # TensorBoard events, logs, digests

KIND="" PREREG="" SEED=1 MAX_EPOCHS="" TAG="" WALL_H=""
while [[ $# -gt 0 ]]; do
    case "$1" in
        --kind) KIND="$2"; shift 2 ;;
        --prereg) PREREG="$2"; shift 2 ;;
        --seed) SEED="$2"; shift 2 ;;
        --max-epochs) MAX_EPOCHS="$2"; shift 2 ;;
        --tag) TAG="$2"; shift 2 ;;
        --wall-h) WALL_H="$2"; shift 2 ;;
        *) echo "[vnext-train] unknown argument $1" >&2; exit 2 ;;
    esac
done
case "${KIND}" in
    b0) MAX_EPOCHS="${MAX_EPOCHS:-20}"; WALL_H="${WALL_H:-0.5}" ;;
    c1) MAX_EPOCHS="${MAX_EPOCHS:-3000}"; WALL_H="${WALL_H:-8}" ;;
    *) echo "[vnext-train] --kind b0|c1 is required" >&2; exit 2 ;;
esac
[[ -n "${PREREG}" ]] || { echo "[vnext-train] --prereg PATH is required (a committed preregistration)" >&2; exit 2; }
PREREG="$(realpath -m "${PREREG}")"
[[ "${SEED}" =~ ^[0-9]+$ && "${MAX_EPOCHS}" =~ ^[0-9]+$ ]] || { echo "[vnext-train] seed / epochs must be integers" >&2; exit 2; }
TAG="${TAG:-vnext-c-${KIND}-s${SEED}-$(date +%y%m%d_%H%M%S)}"
[[ "${TAG}" =~ ^[A-Za-z0-9._-]+$ ]] || { echo "[vnext-train] tag has unusable characters" >&2; exit 2; }

# ---- PYTHONPATH guard (worktree import hazard): fail closed unless aerial_gym resolves inside this tree -------------
export PYTHONNOUSERSITE=1
export PYTHONPATH="${ROOT}"
ORIGIN="$("${REAL_PYTHON}" -c 'import importlib.util; print(importlib.util.find_spec("aerial_gym").origin)')"
case "${ORIGIN}" in
    "${ROOT}"/*) ;;
    *) echo "[vnext-train] aerial_gym resolves outside this tree: ${ORIGIN}" >&2; exit 2 ;;
esac

# ---- kind-specific refusals ----------------------------------------------------------------------------------------
if [[ "${KIND}" == "c1" ]]; then
    for name in $(compgen -e); do
        case "${name}" in
            VNEXT_TEST*|VNEXT_PROFILE|VNEXT_OBS_DIGEST)
                if [[ -n "${!name}" && "${!name}" != "0" && "${!name}" != "off" ]]; then
                    echo "[vnext-train] ${name} is test / evaluation only; a c1 training run refuses it" >&2; exit 2
                fi ;;
        esac
    done
elif (( MAX_EPOCHS > 50 )); then
    echo "[vnext-train] b0 is a smoke: at most 50 epochs" >&2; exit 2
fi

OUT_ROOT="${VNEXT_OUT_ROOT:-${HOME}/motar_tmp/vnext_20261130/runs}"
OUT="${OUT_ROOT}/${TAG}"
[[ -e "${OUT}" ]] && { echo "[vnext-train] output folder ${OUT} exists; refusing to overwrite" >&2; exit 2; }
case "$(realpath -m "${OUT}")" in
    "${ROOT}"|"${ROOT}"/*) echo "[vnext-train] the output folder must be outside the repository" >&2; exit 2 ;;
esac

# ---- preflight: disk, concurrent jobs, CUDA processes ---------------------------------------------------------------
N_CKPT=$(( MAX_EPOCHS / 250 + 3 ))
NEED_MB=$(( N_CKPT * CKPT_MB + EXTRA_MB + 1024 ))
mkdir -p "${OUT_ROOT}"
for fs in "${RL}" "${OUT_ROOT}"; do
    FREE_MB=$(df -Pm "${fs}" | awk 'NR==2 {print $4}')
    if (( FREE_MB < NEED_MB )); then
        echo "[vnext-train] free disk ${FREE_MB} MB on ${fs} < projected $(( NEED_MB - 1024 )) MB + 1024 MB" >&2; exit 3
    fi
done
ACTIVE="$(pgrep -f '[r]unner.py .*--task navrl_task .*--train' | tr '\n' ' ' || true)"
[[ -z "${ACTIVE// }" ]] || { echo "[vnext-train] another NavRL training is running: ${ACTIVE}" >&2; exit 3; }
if command -v nvidia-smi >/dev/null; then
    OTHERS="$(nvidia-smi --query-compute-apps=pid,process_name --format=csv,noheader 2>/dev/null \
        | grep -v -i rustdesk || true)"
    [[ -z "${OTHERS// }" ]] || { echo "[vnext-train] other CUDA compute processes: ${OTHERS}" >&2; exit 3; }
fi
crash_count() { journalctl -k -b 0 --no-pager 2>/dev/null | grep -cE "Machine check|segfault|general protection" || true; }

mkdir -p "${OUT}"
CRASH_BEFORE="$(crash_count)"
echo "${CRASH_BEFORE}" > "${OUT}/crash_count_before.txt"

# ---- environment contract (navrl_vnext.TASK_ENV_EXACT and the PPO contract of tools/vnext_entry.py) ------------------
for name in $(compgen -e); do
    case "${name}" in
        NAVRL_*) unset "${name}" ;;                    # start from a clean NavRL environment
    esac
done
export AERIAL_GYM_SIM_NAME=base_sim
export NAVRL_SEED="${SEED}"
export NAVRL_VISION=1 NAVRL_PERCEPTION=0 NAVRL_GENERAL_TRAIN=1 NAVRL_FOV_CURRICULUM_EPOCHS=0
export NAVRL_TARGET_DYNAMICS=legacy NAVRL_TARGET_SPEED_FINAL=0
export NAVRL_ARENA_XY=40 NAVRL_ARENA_Z=3 NAVRL_BAR_POOL=bars_h3_thin
export NAVRL_PLACEMENT_MODE=footprint_clearance NAVRL_PLACEMENT_SURFACE_CLEARANCE_M=0.45
export NAVRL_BAR_X_MIN=0.0 NAVRL_BAR_X_MAX=1.0
export NAVRL_DENSITY_CURRICULUM=0 NAVRL_NUM_BARS="${VNEXT_NUM_BARS:-205}" NAVRL_MAX_BARS="${VNEXT_NUM_BARS:-205}"
export NAVRL_EPISODE_LEN_STEPS=600 NAVRL_MAX_VELOCITY=1.5 NAVRL_YAW_RATE_MAX=1.5708
export NAVRL_ALT_HOLD_VMAX="${VNEXT_ALT_HOLD_VMAX:-1.0}" NAVRL_MAX_TILT_DEG=45.0
export NAVRL_GENERAL_GOAL_DIST_MIN="${VNEXT_TARGET_DIST_MIN_M:-5.0}" NAVRL_GENERAL_GOAL_DIST_MAX="${VNEXT_TARGET_DIST_MAX_M:-15.0}"
export NAVRL_SPEED_GOVERNOR=off NAVRL_CRASH_DIAG=1
# PPO (copied from train_navrl_v2_search.sh's safety switches; symmetric x/y for vNext)
export NAVRL_ACTION_POLICY=squashed_gaussian NAVRL_ACTION_STD=0.30,0.30,0.05,0.15 NAVRL_ACTION_MU_SCALE=1.0,1.0,1.0,1.0
export NAVRL_ENTROPY_COEF=0.0 NAVRL_LEARNING_RATE=3e-5 NAVRL_RESET_ACTOR_OPTIMIZER=0
export NAVRL_PPO_LOG_RATIO_CLAMP=10.0 NAVRL_PPO_KL_STOP=0.04 NAVRL_PPO_EPOCH_ROLLBACK=1
export NAVRL_PPO_ROLLBACK_LR_FACTOR=0.5 NAVRL_PPO_ROLLBACK_MIN_LR=1e-6 NAVRL_PPO_ROLLBACK_PATIENCE=5
export NAVRL_LATENT_MARGIN=2.0,2.0,2.0,2.0 NAVRL_LATENT_MARGIN_COEF=0.01
export NAVRL_SAVE_FREQUENCY=250
# vNext (navrl_vnext.PARAMETERS; unset names take the module defaults, the receipt records the resolved values)
export VNEXT_SEED="${VNEXT_SEED:-$(( 7000 + SEED ))}"
export VNEXT_MASK_LIBRARY="${VNEXT_MASK_LIBRARY-${HOME}/motar_tmp/cams3_20261127/mask_library_v1.npz}"
if [[ -n "${VNEXT_MASK_LIBRARY}" ]]; then
    export VNEXT_MASK_SHA256="${VNEXT_MASK_SHA256:-55c781136c3ce26635cab61d11c2e5fe4cbdcd28a7433cb6c315f858c603a351}"
fi
if [[ "${KIND}" == "b0" ]]; then
    export VNEXT_PROFILE=1 VNEXT_REPORT_EVERY=32
    export VNEXT_OBS_DIGEST="${VNEXT_OBS_DIGEST:-${OUT}/obs_digest.jsonl}"
    export VNEXT_START_OBSERVE_FRAC="${VNEXT_START_OBSERVE_FRAC:-0.0}"
else
    export VNEXT_REPORT_EVERY="${VNEXT_REPORT_EVERY:-3200}"
    export VNEXT_START_OBSERVE_FRAC="${VNEXT_START_OBSERVE_FRAC:-0.25}"
fi
export VNEXT_RECEIPT="${OUT}/receipt.json"
export AERIAL_RUN_TAG="${TAG}"

echo "[vnext-train] kind=${KIND} tag=${TAG} seed=${SEED} epochs=${MAX_EPOCHS} wall=${WALL_H}h warp=${VNEXT_WARP:-0}"
echo "[vnext-train] prereg=${PREREG} out=${OUT} aerial_gym=${ORIGIN} crash_before=${CRASH_BEFORE}"

# ---- run (capped) ----------------------------------------------------------------------------------------------------
ulimit -c 0
ulimit -n 8192
cd "${RL}"
WALL_S="$(awk -v h="${WALL_H}" 'BEGIN {printf "%d", h * 3600}')"
set +e
taskset -c "${RUN_CORES}" timeout -k 120 "${WALL_S}s" \
    "${REAL_PYTHON}" -B "${ROOT}/tools/vnext_entry.py" --kind "${KIND}" --prereg "${PREREG}" "${RL}/runner.py" \
    --file "${RL}/ppo_vnext_c.yaml" --task navrl_task --num_envs 128 --headless True --use_warp True --train \
    --seed "${SEED}" --max_epochs "${MAX_EPOCHS}" > "${OUT}/train.log" 2>&1 &
RUN_PID=$!
RSS_CAP_KB=$(( ${VNEXT_RSS_CAP_GB:-24} * 1024 * 1024 ))
(
    while kill -0 "${RUN_PID}" 2>/dev/null; do
        total=0
        for p in $(pgrep -P "${RUN_PID}" 2>/dev/null) $(pgrep -f "${ROOT}/tools/vnext_entry.py" 2>/dev/null); do
            r=$(awk '/VmRSS/ {print $2}' "/proc/${p}/status" 2>/dev/null || echo 0)
            total=$(( total + ${r:-0} ))
        done
        if (( total > RSS_CAP_KB )); then
            echo "$(date -Is) RSS ${total} kB > cap ${RSS_CAP_KB} kB; stopping" >> "${OUT}/watchdog.log"
            pkill -TERM -f "${ROOT}/tools/vnext_entry.py"; sleep 30; pkill -KILL -f "${ROOT}/tools/vnext_entry.py"
            break
        fi
        sleep 20
    done
) &
WATCH_PID=$!
tail -n +1 -f "${OUT}/train.log" --pid="${RUN_PID}" &
wait "${RUN_PID}"
RC=$?
kill "${WATCH_PID}" 2>/dev/null || true
set -e

CRASH_AFTER="$(crash_count)"
echo "${CRASH_AFTER}" > "${OUT}/crash_count_after.txt"
VERDICT="EXITED_${RC}"
if (( CRASH_AFTER > CRASH_BEFORE )); then
    VERDICT="VOID_HOST_FAULT"
    journalctl -k -b 0 --no-pager 2>/dev/null | grep -E "Machine check|segfault|general protection" | tail -n 50 \
        > "${OUT}/kernel_faults.txt" || true
elif (( RC == 124 || RC == 137 )); then
    VERDICT="WALL_CAP"
elif [[ -s "${OUT}/watchdog.log" ]]; then
    VERDICT="RSS_CAP"
elif (( RC == 0 )); then
    VERDICT="COMPLETED"
fi
"${REAL_PYTHON}" - "${OUT}" "${KIND}" "${TAG}" "${RC}" "${VERDICT}" "${CRASH_BEFORE}" "${CRASH_AFTER}" "${PREREG}" <<'PY'
import json, pathlib, sys
out, kind, tag, rc, verdict, cb, ca, prereg = sys.argv[1:]
lines = [l for l in pathlib.Path(out, "train.log").read_text(errors="replace").splitlines() if l.startswith("[vnext] steps=")]
rep = {"kind": kind, "tag": tag, "exit_code": int(rc), "verdict": verdict, "crash_count_before": int(cb or 0),
       "crash_count_after": int(ca or 0), "prereg": prereg, "last_vnext_report": lines[-1] if lines else None,
       "receipt": str(pathlib.Path(out, "receipt.json"))}
pathlib.Path(out, "report.json").write_text(json.dumps(rep, indent=1) + "\n")
print("[vnext-train] " + json.dumps({k: rep[k] for k in ("verdict", "exit_code", "crash_count_before", "crash_count_after")}))
PY
exit "${RC}"
