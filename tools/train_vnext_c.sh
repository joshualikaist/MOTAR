#!/usr/bin/env bash
# vNext C-plan Isaac Gym launcher (Isaac port stage 3, docs/evidence/vnext_2026-11-30/07_isaac_port_plan.md).
#
#   tools/train_vnext_c.sh --kind b0|c1 --prereg docs/plans/prereg_vnext_<kind>_v<N>_<date>.md [--seed N]
#                          [--max-epochs N] [--tag NAME] [--wall-h H] [--minibatch-fallback] [--preflight-only]
#                          [--init-checkpoint FULL_IMITATION.pth [--actor-freeze-epochs N]]  # C1 only; default20
#
# Every GPU run needs the user's approval and a committed preregistration (AGENTS.md); tools/vnext_entry.py refuses an
# uncommitted / modified preregistration, a dirty worktree and a wrong PYTHONPATH again before Isaac Gym starts.
#   b0  B0 smoke: --train for B0_EPOCHS (default 20, at most 50) epochs, per-stage timing (VNEXT_PROFILE=1), a [vnext]
#       report line every epoch (VRAM peak, ms per stage), per-step observation digests; T-GT3 twins pass
#       VNEXT_TEST=1 VNEXT_TEST_TGT3=gt|det|move (and VNEXT_TEST_NOSCAN=1 for a window over the non-scan modes) through
#       the environment (b0 only). Wall cap 0.5 h.
#   c1  C1 pilot: 3,000 epochs (--max-epochs to change, as preregistered), OBSERVE-band start share 0.25, ego-estimate
#       error X1 E1 (VNEXT_DRIFT=e1); refuses any test-only or evaluation-only VNEXT_* switch (here and in the entry).
#       Wall cap 8 h (--wall-h; the preregistration fixes the value to pass).
# Kind-to-preregistration binding (2026-12-01, B0 review r1 P3-9): --kind K needs docs/plans/prereg_vnext_<K>_v<N>_<date>.md
# whose first line starts with "# <K upper>" (checked here and, with the commit state, in the entry).
# --minibatch-fallback: ppo_vnext_c_mb1024.yaml (minibatch 1,024) instead of ppo_vnext_c.yaml; refused unless the
# preregistration names both that file and this flag.
# --preflight-only: run the argument, preregistration, PYTHONPATH and environment steps, print the resolved environment
# and the guard command, and exit 0 without touching the disk, the GPU or nvidia-smi (CPU tests).
# Environment: inherited names that change parsing or behaviour (vnext_entry.env_strip_names: AERIAL_*, PYTORCH_*, TORCH*,
# OMP_*, PYTHON* other than PYTHONPATH / PYTHONNOUSERSITE, NVIDIA_TF32_OVERRIDE, LD_PRELOAD, ...) and every NAVRL_* are
# unset (names in env_stripped.txt); the entry records the complete remaining environment in the receipt (env_full).
# Vertical speed cap NAVRL_ALT_HOLD_VMAX = VNEXT_ALT_HOLD_VMAX, default 0.5 m/s (matches the gateway; 2026-12-01).
# Caps: timeout -k 120 (wall cap), ulimit -c 0 (no core files), ulimit -n 8192, cores 0-3,8-11,14-23 (cpu4/5 excluded:
# host MCE hazard; 6,7,12,13 stay free for disjoint CPU work, D-2026-11-05-1), and tools/vnext_run_guard.py on 6,7,12,13:
# host RSS of the run's process tree, each process counted once (VNEXT_RSS_CAP_GB, default 24 GB; the former bash
# watchdog counted the python process twice, B0 review r1 P3-1) and, kind c1, the whole-GPU VRAM guard (1 s polls; stop
# VRAM_ABORT above VNEXT_VRAM_LIMIT_MIB, default 7,444 MiB, for > 5 s after epoch 1 or on a CUDA OOM; alarm when the
# settled memory exceeds B0's steady 6,672 MiB by > 400 MiB).
# Preflight: free disk >= projected run size + 1 GB (both the repository filesystem and the output folder), no other
# NavRL training, no other CUDA compute process (RustDesk excepted), kind c1: measured display baseline + planned
# incremental allocation <= 7,444 MiB (or a stricter VNEXT_VRAM_LIMIT_MIB). VNEXT_VRAM_PLAN is a required JSON planning
# record: planned_increment_mib (including first PPO update), basis, scope {target_motion: route, observation_schema:
# vnext-obs-v2, actor_vec_dim: 40, num_envs: 128, use_warp: true, minibatch_size: 2048 or 1024, vnext_warp: 0 or 1},
# evidence {path, sha256}. vnext_warp binds VNEXT_WARP (renderer/integrator), separate from runner --use_warp True.
# The evidence JSON repeats scope and gives measured_display_baseline_mib, measured_whole_gpu_peak_mib and
# first_ppo_update_included: true; the plan's increment cannot be smaller than measured peak minus baseline.
# Missing/unreadable plans or wrong scopes fail closed. Static B0's 7244 peak - 324 baseline = 6920 MiB is historical,
# not a moving/schema-v2 allocation qualification; a new B0 is needed. This check grants no run approval.
# Host crash count before and after (a rise voids the run: VOID_HOST_FAULT in report.json).
# Writes: the rl_games run folder under aerial_gym/rl_training/rl_games/runs/ (git-ignored) and, outside the repository,
# OUT=${VNEXT_OUT_ROOT:-$HOME/motar_tmp/vnext_20261130/runs}/<tag>/ (receipt.json, train.log, crash counts, digests,
# env_stripped.txt, guard.json / guard.log / vram_poll.csv / watchdog.log / vram_guard.log, report.json). Nothing else.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RL="${ROOT}/aerial_gym/rl_training/rl_games"
REAL_PYTHON="${VNEXT_PYTHON:-/home/fair/miniconda3/envs/aerialgym/bin/python}"
# Launcher-only input: preserve it through sanitisation without leaking an unknown VNEXT_* setting to the task.
VRAM_PLAN_PATH="${VNEXT_VRAM_PLAN:-}"
unset VNEXT_VRAM_PLAN
RUN_CORES="0-3,8-11,14-23"
GUARD_CORES="6,7,12,13"
CKPT_MB=15             # actor ~0.45 M + critic ~0.71 M parameters with Adam moments, rounded up (INFERRED)
EXTRA_MB=150           # TensorBoard events, logs, digests
OOM_RE='(CUDA|cuda|Warp).{0,80}out of memory|OutOfMemoryError|CUBLAS_STATUS_ALLOC_FAILED'

KIND="" PREREG="" SEED=1 MAX_EPOCHS="" TAG="" WALL_H="" PREFLIGHT_ONLY=0 MB_FALLBACK=0 INIT_CKPT="" ACTOR_FREEZE_EPOCHS=20 FREEZE_SET=0
while [[ $# -gt 0 ]]; do
    case "$1" in
        --kind) KIND="$2"; shift 2 ;;
        --prereg) PREREG="$2"; shift 2 ;;
        --seed) SEED="$2"; shift 2 ;;
        --max-epochs) MAX_EPOCHS="$2"; shift 2 ;;
        --tag) TAG="$2"; shift 2 ;;
        --wall-h) WALL_H="$2"; shift 2 ;;
        --minibatch-fallback) MB_FALLBACK=1; shift ;;
        --init-checkpoint)
            [[ -z "${INIT_CKPT}" ]] || { echo "[vnext-train] duplicate --init-checkpoint" >&2; exit 2; }
            INIT_CKPT="$2"; shift 2 ;;
        --actor-freeze-epochs) ACTOR_FREEZE_EPOCHS="$2"; FREEZE_SET=1; shift 2 ;;
        --preflight-only) PREFLIGHT_ONLY=1; shift ;;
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

# ---- kind-to-preregistration binding (vnext_entry.prereg_kind_problems repeats it with the commit state) -----------
REL="${PREREG#"${ROOT}/"}"
if [[ "${REL}" == "${PREREG}" || ! "${REL}" =~ ^docs/plans/prereg_vnext_${KIND}_v[0-9]+_[0-9]{4}-[0-9]{2}-[0-9]{2}\.md$ ]]; then
    echo "[vnext-train] --kind ${KIND} needs a ${KIND^^} preregistration docs/plans/prereg_vnext_${KIND}_v<N>_<YYYY-MM-DD>.md" \
         "(got ${PREREG})" >&2; exit 2
fi
TITLE="$(head -n 1 "${PREREG}" 2>/dev/null || true)"
case "${TITLE}" in
    "# ${KIND^^}"|"# ${KIND^^} "*|"# ${KIND^^}—"*) ;;
    *) echo "[vnext-train] --kind ${KIND}: the title of ${REL} does not start with '# ${KIND^^}'" >&2; exit 2 ;;
esac
YAML="${RL}/ppo_vnext_c.yaml"
INIT_ARGS=()
if [[ -n "${INIT_CKPT}" ]]; then
    [[ "${KIND}" == "c1" ]] || { echo "[vnext-train] --init-checkpoint requires kind c1" >&2; exit 2; }
    [[ "${ACTOR_FREEZE_EPOCHS}" =~ ^(0|[1-9][0-9]{0,3})$ ]] && (( ACTOR_FREEZE_EPOCHS <= 1000 )) || {
        echo "[vnext-train] --actor-freeze-epochs must be in 0..1000" >&2; exit 2; }
    INIT_CKPT="$(realpath -e "${INIT_CKPT}")" || exit 2
    INIT_SHA="$(
        ulimit -v 16777216
        CUDA_VISIBLE_DEVICES="" PYTHONNOUSERSITE=1 PYTHONPATH="${ROOT}" timeout -k 10 120 \
            "${REAL_PYTHON}" -B "${ROOT}/tools/vnext_bc_check_ckpt.py" --print-model-sha "${INIT_CKPT}"
    )" || { echo "[vnext-train] imitation checkpoint refused" >&2; exit 2; }
    grep -qF "${INIT_SHA}" "${PREREG}" || {
        echo "[vnext-train] preregistration must name warm-start model SHA-256 ${INIT_SHA}" >&2; exit 2; }
    INIT_ARGS=(--checkpoint "${INIT_CKPT}")
elif (( FREEZE_SET )); then
    echo "[vnext-train] --actor-freeze-epochs requires --init-checkpoint" >&2; exit 2
fi
if (( MB_FALLBACK )); then
    YAML="${RL}/ppo_vnext_c_mb1024.yaml"
    if ! grep -qF "ppo_vnext_c_mb1024.yaml" "${PREREG}" || ! grep -qF -- "--minibatch-fallback" "${PREREG}"; then
        echo "[vnext-train] --minibatch-fallback: ${REL} must name ppo_vnext_c_mb1024.yaml and --minibatch-fallback" >&2
        exit 2
    fi
fi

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
RSS_CAP_GB="${VNEXT_RSS_CAP_GB:-24}"
[[ "${RSS_CAP_GB}" =~ ^[0-9]+$ ]] || { echo "[vnext-train] VNEXT_RSS_CAP_GB must be an integer (GB)" >&2; exit 2; }
VRAM_LIMIT_MIB=0
if [[ "${KIND}" == "c1" ]]; then
    VRAM_LIMIT_MIB="${VNEXT_VRAM_LIMIT_MIB:-7444}"
    [[ "${VRAM_LIMIT_MIB}" =~ ^[0-9]+$ ]] || { echo "[vnext-train] VNEXT_VRAM_LIMIT_MIB must be an integer" >&2; exit 2; }
    (( VRAM_LIMIT_MIB > 0 && VRAM_LIMIT_MIB <= 7444 )) || {
        echo "[vnext-train] VNEXT_VRAM_LIMIT_MIB must be in 1..7444 MiB" >&2; exit 2;
    }
fi

OUT_ROOT="${VNEXT_OUT_ROOT:-${HOME}/motar_tmp/vnext_20261130/runs}"
OUT="${OUT_ROOT}/${TAG}"
[[ -e "${OUT}" ]] && { echo "[vnext-train] output folder ${OUT} exists; refusing to overwrite" >&2; exit 2; }
case "$(realpath -m "${OUT}")" in
    "${ROOT}"|"${ROOT}"/*) echo "[vnext-train] the output folder must be outside the repository" >&2; exit 2 ;;
esac

# ---- environment: inherited behaviour switches, then the NavRL contract (navrl_vnext.TASK_ENV_EXACT, the PPO contract
# of tools/vnext_entry.py) ---------------------------------------------------------------------------------------------
STRIPPED="$(env -u LD_PRELOAD "${REAL_PYTHON}" -I -B "${ROOT}/tools/vnext_entry.py" --env-strip-names)" \
    || { echo "[vnext-train] could not list the inherited variables to strip" >&2; exit 2; }
for name in ${STRIPPED}; do
    unset "${name}"
done
for name in $(compgen -e); do
    case "${name}" in
        NAVRL_*) unset "${name}"; STRIPPED="${STRIPPED} ${name}" ;;   # start from a clean NavRL environment
    esac
done
# Fresh C1 candidate: normalized translational surrogate of measured 1.1kg
# vehicle (T/W3.5 INFERRED), NOT a claim of matched frame inertia/geometry.
if [[ "${KIND}" == "c1" ]]; then
    export VNEXT_VEHICLE_PRIOR="${VNEXT_VEHICLE_PRIOR:-measured_v1}"
fi
case "${VNEXT_VEHICLE_PRIOR:-off}" in
    measured_v1)
        export NAVRL_VEH_RAND=1 NAVRL_VEH_RAND_SEED="${SEED}"
        export NAVRL_VEH_RAND_TW_NOMINAL=3.5 NAVRL_VEH_RAND_LIMIT_MODE=raise
        export NAVRL_VEH_RAND_TW_SCALE=0.20 NAVRL_VEH_RAND_MOTOR_IMBAL=0.05
        export NAVRL_VEH_RAND_TAU_MIN=0.020 NAVRL_VEH_RAND_TAU_MAX=0.060
        export NAVRL_GAIN_RAND=1 NAVRL_GAIN_RAND_SCALE=0.20 NAVRL_GAIN_RAND_SEED="${SEED}" ;;
    off) ;;
    *) echo "[vnext-train] unknown VNEXT_VEHICLE_PRIOR" >&2; exit 2 ;;
esac
export AERIAL_GYM_SIM_NAME=base_sim
export NAVRL_SEED="${SEED}"
export NAVRL_VISION=1 NAVRL_PERCEPTION=0 NAVRL_GENERAL_TRAIN=1 NAVRL_FOV_CURRICULUM_EPOCHS=0
# task-side target motion off: the vNext wrapper moves the target itself (GT-routed, U[1.0, 1.5] m/s per episode,
# motar_vnext/moving_target.py; D-2026-12-01-5). NAVRL_TARGET_SPEED_FINAL=0 does NOT mean a static target here.
export NAVRL_TARGET_DYNAMICS=legacy NAVRL_TARGET_SPEED_FINAL=0 NAVRL_TARGET_ROUTE_MODE=off
export NAVRL_ARENA_XY=40 NAVRL_ARENA_Z=3 NAVRL_BAR_POOL=bars_h3_thin
export NAVRL_PLACEMENT_MODE=footprint_clearance NAVRL_PLACEMENT_SURFACE_CLEARANCE_M=0.45
export NAVRL_BAR_X_MIN=0.0 NAVRL_BAR_X_MAX=1.0
export NAVRL_DENSITY_CURRICULUM=0 NAVRL_NUM_BARS="${VNEXT_NUM_BARS:-205}" NAVRL_MAX_BARS="${VNEXT_NUM_BARS:-205}"
export NAVRL_EPISODE_LEN_STEPS=600 NAVRL_MAX_VELOCITY=2.0 NAVRL_YAW_RATE_MAX=1.5708
export NAVRL_ALT_HOLD_VMAX="${VNEXT_ALT_HOLD_VMAX:-0.5}" NAVRL_MAX_TILT_DEG=45.0
export NAVRL_GENERAL_GOAL_DIST_MIN="${VNEXT_TARGET_DIST_MIN_M:-5.0}" NAVRL_GENERAL_GOAL_DIST_MAX="${VNEXT_TARGET_DIST_MAX_M:-15.0}"
export NAVRL_SPEED_GOVERNOR=off NAVRL_CRASH_DIAG=1
# PPO (copied from train_navrl_v2_search.sh's safety switches; symmetric x/y for vNext)
if [[ "${KIND}" == "c1" ]]; then
    export NAVRL_ACTION_STD=0.225,0.225,0.05,0.15 # D-2026-12-02-3: 0.45m/s at action scale2m/s
else
    export NAVRL_ACTION_STD=0.30,0.30,0.05,0.15 # historical B0 smoke contract
fi
export NAVRL_ACTION_POLICY=squashed_gaussian NAVRL_ACTION_MU_SCALE=1.0,1.0,1.0,1.0
export NAVRL_ENTROPY_COEF=0.0 NAVRL_LEARNING_RATE=3e-5 NAVRL_RESET_ACTOR_OPTIMIZER=0
export NAVRL_PPO_LOG_RATIO_CLAMP=10.0 NAVRL_PPO_KL_STOP=0.04 NAVRL_PPO_EPOCH_ROLLBACK=1
export NAVRL_PPO_ROLLBACK_LR_FACTOR=0.5 NAVRL_PPO_ROLLBACK_MIN_LR=1e-6 NAVRL_PPO_ROLLBACK_PATIENCE=5
if [[ -n "${INIT_CKPT}" ]]; then
    export NAVRL_PPO_KL_STOP=0.02 NAVRL_RESET_ACTOR_OPTIMIZER=1
    export NAVRL_ACTOR_FREEZE_EPOCHS="${ACTOR_FREEZE_EPOCHS}"
fi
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
    export VNEXT_DRIFT="${VNEXT_DRIFT:-e1}"
fi
export VNEXT_RECEIPT="${OUT}/receipt.json"
export AERIAL_RUN_TAG="${TAG}"

GUARD=("${REAL_PYTHON}" -I -B "${ROOT}/tools/vnext_run_guard.py" --out "${OUT}" --rss-cap-gb "${RSS_CAP_GB}"
       --vram-limit-mib "${VRAM_LIMIT_MIB}")
if [[ "${KIND}" == "c1" ]]; then
    GUARD+=(--vram-hold-s 5 --vram-every-s 1 --train-log "${OUT}/train.log" --active-after-epoch 1
            --alarm-ref-mib 6672 --alarm-margin-mib 400 --settle-s 60)
fi

echo "[vnext-train] kind=${KIND} tag=${TAG} seed=${SEED} epochs=${MAX_EPOCHS} wall=${WALL_H}h warp=${VNEXT_WARP:-0}" \
     "yaml=$(basename "${YAML}") vz_cap=${NAVRL_ALT_HOLD_VMAX} drift=${VNEXT_DRIFT:-off}"
echo "[vnext-train] prereg=${PREREG} out=${OUT} aerial_gym=${ORIGIN}"
echo "[vnext-train] vram_plan=${VRAM_PLAN_PATH:-NOT_SUPPLIED}"
if (( PREFLIGHT_ONLY )); then
    echo "[vnext-train] stripped: $(echo ${STRIPPED})"
    echo "[vnext-train] guard: ${GUARD[*]} --pid <run>"
    env | LC_ALL=C sort | grep -E '^(NAVRL_|VNEXT_|AERIAL_|PYTHON)' | sed 's/^/[vnext-train] env /'
    echo "[vnext-train] PREFLIGHT_ONLY: nothing launched"
    exit 0
fi

# ---- preflight: disk, concurrent jobs, CUDA processes, display memory -----------------------------------------------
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
DISPLAY_MIB="" DISPLAY_BUDGET=""
if command -v nvidia-smi >/dev/null; then
    OTHERS="$(nvidia-smi --query-compute-apps=pid,process_name --format=csv,noheader 2>/dev/null)" \
        || { echo "[vnext-train] CUDA compute process query failed (nvidia-smi)" >&2; exit 3; }
    OTHERS="$(printf '%s\n' "${OTHERS}" | grep -v -i rustdesk || true)"
    [[ -z "${OTHERS// }" ]] || { echo "[vnext-train] other CUDA compute processes: ${OTHERS}" >&2; exit 3; }
    DISPLAY_MIB="$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits 2>/dev/null \
        | tr -d ' ')" || { echo "[vnext-train] whole-GPU memory.used query failed (nvidia-smi)" >&2; exit 3; }
fi
if [[ "${KIND}" == "c1" ]]; then
    [[ "${DISPLAY_MIB}" =~ ^[0-9]+$ ]] || { echo "[vnext-train] whole-GPU memory.used unreadable (nvidia-smi)" >&2; exit 3; }
    PLAN_MINIBATCH=2048
    (( MB_FALLBACK )) && PLAN_MINIBATCH=1024
    DISPLAY_BUDGET="$("${REAL_PYTHON}" -I -B "${ROOT}/tools/vnext_display_budget.py" \
        --plan "${VRAM_PLAN_PATH}" --baseline-mib "${DISPLAY_MIB}" --limit-mib "${VRAM_LIMIT_MIB}" \
        --minibatch-size "${PLAN_MINIBATCH}" --vnext-warp "${VNEXT_WARP:-0}")" || exit 3
fi
crash_count() { journalctl -k -b 0 --no-pager 2>/dev/null | grep -cE "Machine check|segfault|general protection" || true; }

mkdir -p "${OUT}"
CRASH_BEFORE="$(crash_count)"
echo "${CRASH_BEFORE}" > "${OUT}/crash_count_before.txt"
echo "${DISPLAY_MIB}" > "${OUT}/display_mib_before.txt"
if [[ -n "${DISPLAY_BUDGET}" ]]; then
    echo "${DISPLAY_BUDGET}" > "${OUT}/display_budget.json"
    echo "[vnext-train] display budget: ${DISPLAY_BUDGET}"
fi
echo ${STRIPPED} | tr ' ' '\n' | sed '/^$/d' | LC_ALL=C sort -u > "${OUT}/env_stripped.txt"
echo "[vnext-train] crash_before=${CRASH_BEFORE} display_mib=${DISPLAY_MIB:-NOT_RECORDED}"

# ---- run (capped) ----------------------------------------------------------------------------------------------------
ulimit -c 0
ulimit -n 8192
cd "${RL}"
WALL_S="$(awk -v h="${WALL_H}" 'BEGIN {printf "%d", h * 3600}')"
set +e
taskset -c "${RUN_CORES}" timeout -k 120 "${WALL_S}s" \
    "${REAL_PYTHON}" -B "${ROOT}/tools/vnext_entry.py" --kind "${KIND}" --prereg "${PREREG}" "${RL}/runner.py" \
    --file "${YAML}" --task navrl_task --num_envs 128 --headless True --use_warp True --train \
    --seed "${SEED}" --max_epochs "${MAX_EPOCHS}" "${INIT_ARGS[@]}" > "${OUT}/train.log" 2>&1 &
RUN_PID=$!
taskset -c "${GUARD_CORES}" nice -n 5 "${GUARD[@]}" --pid "${RUN_PID}" > "${OUT}/guard.log" 2>&1 &
GUARD_PID=$!
tail -n +1 -f "${OUT}/train.log" --pid="${RUN_PID}" &
wait "${RUN_PID}"
RC=$?
kill -TERM "${GUARD_PID}" 2>/dev/null
wait "${GUARD_PID}" 2>/dev/null
set -e

CRASH_AFTER="$(crash_count)"
echo "${CRASH_AFTER}" > "${OUT}/crash_count_after.txt"
VERDICT="EXITED_${RC}"
if (( CRASH_AFTER > CRASH_BEFORE )); then
    VERDICT="VOID_HOST_FAULT"
    journalctl -k -b 0 --no-pager 2>/dev/null | grep -E "Machine check|segfault|general protection" | tail -n 50 \
        > "${OUT}/kernel_faults.txt" || true
elif grep -q "; stopping" "${OUT}/vram_guard.log" 2>/dev/null; then
    VERDICT="VRAM_ABORT"
elif [[ "${KIND}" == "c1" ]] && grep -qE "${OOM_RE}" "${OUT}/train.log" 2>/dev/null; then
    VERDICT="VRAM_ABORT"                       # a CUDA OOM that ended the process before the guard saw it
elif [[ -s "${OUT}/watchdog.log" ]]; then
    VERDICT="RSS_CAP"
elif (( RC == 124 || RC == 137 )); then
    VERDICT="WALL_CAP"
elif (( RC == 0 )); then
    VERDICT="COMPLETED"
fi
"${REAL_PYTHON}" -I - "${OUT}" "${KIND}" "${TAG}" "${RC}" "${VERDICT}" "${CRASH_BEFORE}" "${CRASH_AFTER}" "${PREREG}" \
    "${YAML}" "${DISPLAY_MIB}" <<'PY'
import json, pathlib, sys
out, kind, tag, rc, verdict, cb, ca, prereg, yaml, disp = sys.argv[1:]
o = pathlib.Path(out)
lines = [l for l in o.joinpath("train.log").read_text(errors="replace").splitlines() if l.startswith("[vnext] steps=")]
guard = json.loads(o.joinpath("guard.json").read_text()) if o.joinpath("guard.json").is_file() else None
stripped = o.joinpath("env_stripped.txt").read_text().split() if o.joinpath("env_stripped.txt").is_file() else None
rep = {"kind": kind, "tag": tag, "exit_code": int(rc), "verdict": verdict, "crash_count_before": int(cb or 0),
       "crash_count_after": int(ca or 0), "prereg": prereg, "yaml": yaml,
       "minibatch_fallback": pathlib.Path(yaml).name == "ppo_vnext_c_mb1024.yaml",
       "display_mib_before": int(disp) if disp.isdigit() else None, "guard": guard, "env_stripped": stripped,
       "last_vnext_report": lines[-1] if lines else None, "receipt": str(o / "receipt.json")}
o.joinpath("report.json").write_text(json.dumps(rep, indent=1) + "\n")
print("[vnext-train] " + json.dumps({k: rep[k] for k in ("verdict", "exit_code", "crash_count_before", "crash_count_after")}))
PY
exit "${RC}"
