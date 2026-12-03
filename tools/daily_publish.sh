#!/usr/bin/env bash
# STATUS (2026-12-04): the cron mode is RETIRED (D-2026-12-02-10; the crontab line was commented out on 2026-12-02).
# Run this file only for a publication the user asks for, with MOTAR_PUBLISH_BRANCH=vnext/dev and
# MOTAR_PUBLISH_REPO set to the research worktree (docs/OPERATIONS.md section 2). The defaults below still name
# the deleted camonly/s2b branch and its removed worktree; they are left unchanged as history. The PUBLIC_CPU
# timeout below (3000 s) is too short for the vNext suite; D-2026-12-02-10 runs an operator copy with 7200 s.
# Daily publish (user decision D-2026-11-29-1): fast-forward GitHub `main` to the local research branch after checks.
# Cron runs the COMMITTED copy of this file hourly (see docs/OPERATIONS.md §2), never the live worktree copy.
#
#   daily_publish.sh            # cron entry point: acts once the last success is >= MIN_INTERVAL_H old
#   daily_publish.sh --now      # ignore the interval and the failed-commit memory (still every check)
#   daily_publish.sh --dry-run  # every check, no push
#
# Order: interval -> GPU / disk / host guards -> fetch -> fast-forward test -> exposure gate (tools/publish_gate.py)
# -> checks in a throw-away clone of the exact commit -> guards again -> plain push of that SHA -> fetch.
# The PUBLIC_CPU suite gate is relative: a clean clone lacks the untracked raw results and checkpoints some tests
# read, so the gate is "no test that fails on the candidate unless it also fails on origin/main in the same clone
# environment". Each commit's failure list is cached in $STATE/suite_<sha>.fail, so origin/main is usually known
# already (it was the previous candidate).
# It never force-pushes, merges or writes a working tree. A failed commit is not retried until the branch moves.
# Records: $STATE/publish.log (one line per attempt), $STATE/last.json (read it at session start),
# $STATE/last_success, $STATE/last_failed_sha, $STATE/checks_<sha>.log (the newest 10 are kept).
set -u -o pipefail
umask 022
export LC_ALL=C PATH=/usr/local/bin:/usr/bin:/bin

BRANCH=${MOTAR_PUBLISH_BRANCH:-camonly/s2b}
REPO=${MOTAR_PUBLISH_REPO:-/home/fair/workspaces/aerial_gym_ws/src/MOTAR-camonly-s2b}
STATE=${MOTAR_PUBLISH_STATE:-$HOME/motar_tmp/daily_publish}
PY=${MOTAR_PUBLISH_PYTHON:-$HOME/miniconda3/envs/aerialgym/bin/python}
MIN_INTERVAL_H=20
MIN_FREE_KB=$((2500 * 1024))          # the checkout is ~0.6 GB; keep the disk above ~2.5 GB free
CORES=${MOTAR_PUBLISH_CORES:-6,7,12,13}
MEM_KB=$((40 * 1024 * 1024))   # virtual-memory cap per check process
NOW_FLAG=0; DRY=0
for a in "$@"; do
  case "$a" in --now) NOW_FLAG=1 ;; --dry-run) DRY=1; NOW_FLAG=1 ;; *) echo "unknown argument $a" >&2; exit 2 ;; esac
done
mkdir -p "$STATE"
exec 9>"$STATE/lock"
flock -n 9 || exit 0

ts() { date '+%Y-%m-%dT%H:%M:%S%z'; }
record() {  # verdict detail
  printf '%s %s branch=%s local=%s remote=%s %s\n' "$(ts)" "$1" "$BRANCH" "${LOCAL:-?}" "${REMOTE:-?}" "$2" \
    >> "$STATE/publish.log"
  "$PY" -I -c 'import json,sys; json.dump(dict(zip(["time","verdict","branch","local","remote","detail"], sys.argv[1:7])), open(sys.argv[7], "w"), indent=1)' \
    "$(ts)" "$1" "$BRANCH" "${LOCAL:-}" "${REMOTE:-}" "$2" "$STATE/last.json"
}
gpu_busy() {  # 0 = a research CUDA job runs or nvidia-smi failed (defer), 1 = idle
  # Research GPU jobs are Python processes (Isaac Gym, rl_games, torch); desktop programs that hold a CUDA context
  # all the time (RustDesk on the workstation) are not research jobs and must not block the publish forever.
  command -v nvidia-smi >/dev/null || return 1
  local apps; apps=$(timeout 30 nvidia-smi --query-compute-apps=pid,process_name --format=csv,noheader 2>/dev/null) \
    || return 0
  echo "$apps" | grep -qiE 'python|isaac|torch'
}
crashes() { journalctl -k -b 0 --no-pager 2>/dev/null | grep -cE "Machine check|segfault|general protection"; }
TREE=""
cleanup() { [ -n "$TREE" ] && rm -rf "$TREE"; }
trap cleanup EXIT

if [ "$NOW_FLAG" = 0 ] && [ -f "$STATE/last_success" ]; then
  age_h=$(( ( $(date +%s) - $(stat -c %Y "$STATE/last_success") ) / 3600 ))
  [ "$age_h" -lt "$MIN_INTERVAL_H" ] && exit 0
fi
if gpu_busy; then record DEFERRED_GPU_BUSY "a CUDA process is running or nvidia-smi failed"; exit 0; fi
free_kb=$(df -Pk "$STATE" | awk 'NR==2 {print $4}')
if [ "${free_kb:-0}" -lt "$MIN_FREE_KB" ]; then record DEFERRED_DISK "free ${free_kb} kB < ${MIN_FREE_KB} kB"; exit 0; fi

cd "$REPO" || { record FAIL "repository $REPO missing"; exit 1; }
export GIT_SSH_COMMAND='ssh -o BatchMode=yes -o ConnectTimeout=30'
timeout 120 git fetch -q origin main || { record FAIL "git fetch failed"; exit 1; }
LOCAL=$(git rev-parse --verify -q "refs/heads/$BRANCH") || { record FAIL "branch $BRANCH missing"; exit 1; }
REMOTE=$(git rev-parse --verify -q refs/remotes/origin/main) || { record FAIL "origin/main missing"; exit 1; }

if [ "$LOCAL" = "$REMOTE" ]; then
  record UP_TO_DATE "nothing to publish"; touch "$STATE/last_success"; exit 0
fi
if ! git merge-base --is-ancestor "$REMOTE" "$LOCAL"; then
  record BLOCKED_NOT_FAST_FORWARD "origin/main has commits not in $BRANCH; a person must merge"; exit 1
fi
if [ "$NOW_FLAG" = 0 ] && [ "$(cat "$STATE/last_failed_sha" 2>/dev/null)" = "$LOCAL" ]; then
  exit 0      # this exact commit already failed; wait for the branch to move (or run --now)
fi
fail() { echo "$LOCAL" > "$STATE/last_failed_sha"; record "$1" "$2"; exit 1; }
N=$(git rev-list --count "$REMOTE..$LOCAL")

# Exposure gate on what would become public (the committed gate, read from the commit being published).
GATE_OUT=$(git show "$LOCAL:tools/publish_gate.py" | "$PY" -I - "$REMOTE" "$LOCAL" 2>&1)
if [ $? -ne 0 ]; then
  fail REFUSED_EXPOSURE "commits=$N $(echo "$GATE_OUT" | tr '\n' ' ' | cut -c1-600)"
fi

# Checks in a throw-away local clone (with .git, so git-based tests work) at the exact commit.
TREE="$STATE/clone_${LOCAL:0:12}"
rm -rf "$TREE"
git clone -q --shared --no-checkout "$REPO" "$TREE" && git -C "$TREE" checkout -q --detach "$LOCAL" \
  || fail FAIL "clone/checkout failed"
CHECKLOG="$STATE/checks_${LOCAL:0:12}.log"
: > "$CHECKLOG"
C0=$(crashes)
run() { echo "## $*" >> "$CHECKLOG"
  (cd "$TREE" && ulimit -v "$MEM_KB" && CUDA_VISIBLE_DEVICES="" PYTHONNOUSERSITE=1 PYTHONPATH="$TREE" \
    OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 taskset -c "$CORES" nice -n 19 timeout -k 30 "$@") >> "$CHECKLOG" 2>&1; }
suite_failures() {  # sha -> writes $STATE/suite_<sha>.fail (sorted failing test ids); 1 if the suite did not finish
  local sha=$1 out="$STATE/suite_$1.fail" log="$STATE/suite_${1:0:12}.log"
  [ -f "$out" ] && return 0
  git -C "$TREE" checkout -q --detach "$sha" || return 1
  (cd "$TREE" && ulimit -v "$MEM_KB" && CUDA_VISIBLE_DEVICES="" PYTHONNOUSERSITE=1 PYTHONPATH="$TREE" \
    OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 taskset -c "$CORES" nice -n 19 timeout -k 30 3000 "$PY" -B tools/run_tests.py) \
    > "$log" 2>&1
  grep -qE '^Ran [0-9]+ tests' "$log" || return 1
  grep -E '^(FAIL|ERROR): ' "$log" | sed 's/ (cause=.*//' | sort -u > "$out.tmp" && mv "$out.tmp" "$out"
}
FAILED=""
run 600 "$PY" -B tools/check_public_docs.py                || FAILED="$FAILED check_public_docs"
run 300 "$PY" -B tools/field_data_check.py                 || FAILED="$FAILED field_data_check"
run 300 "$PY" -B tools/build_field_page_20261126.py --check || FAILED="$FAILED field_page"
run 300 node tests/test_status_site.js                      || FAILED="$FAILED status_site_js"
gpu_busy && { record DEFERRED_GPU_BUSY "a CUDA process started during the checks"; exit 0; }
NEWFAIL=""
if suite_failures "$LOCAL" && suite_failures "$REMOTE"; then
  NEWFAIL=$(comm -23 "$STATE/suite_$LOCAL.fail" "$STATE/suite_$REMOTE.fail" | tr '\n' ';')
  [ -n "$NEWFAIL" ] && FAILED="$FAILED public_cpu_new_failures:[$NEWFAIL]"
else
  FAILED="$FAILED public_cpu_suite_incomplete"
fi
C1=$(crashes)
rm -rf "$TREE"; TREE=""
for pat in checks_ suite_; do ls -1t "$STATE"/$pat*.log 2>/dev/null | tail -n +11 | xargs -r rm -f; done
ls -1t "$STATE"/suite_*.fail 2>/dev/null | tail -n +21 | xargs -r rm -f
if [ "$C1" != "$C0" ]; then fail HOST_FAULT "kernel crash count $C0 -> $C1 during the checks; not evidence"; fi
if gpu_busy; then record DEFERRED_GPU_BUSY "a CUDA process started during the checks"; exit 0; fi
[ -n "$FAILED" ] && fail CHECKS_FAILED "commits=$N failed:$FAILED log=$CHECKLOG"
if [ "$DRY" = 1 ]; then record DRY_RUN_PASS "commits=$N gate+checks passed, not pushed log=$CHECKLOG"; exit 0; fi

# Plain push of the checked SHA: GitHub rejects it unless it is a fast-forward of main.
if timeout 300 git push -q origin "$LOCAL:refs/heads/main"; then
  timeout 120 git fetch -q origin main
  rm -f "$STATE/last_failed_sha"
  record PUSHED "commits=$N ${REMOTE:0:7}..${LOCAL:0:7} log=$CHECKLOG"; touch "$STATE/last_success"; exit 0
fi
fail FAIL "git push rejected or failed (commits=$N)"
