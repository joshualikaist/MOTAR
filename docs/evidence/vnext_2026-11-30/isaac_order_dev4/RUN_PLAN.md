# v4 Isaac reward-ordering DEV run — run plan (D-2026-12-01-4: development run; GPU approval + this plan; results DEV)

- **Kind:** development run (sanity check of the §21.9 reward ordering on the corrected runtime). No preregistration, no
  pre-run review. Every label is `DEV_NOT_INTERPRETED` (the analysis prints `label_if_interpreted` for information only);
  never an `ORDER_*` result. Requires the user's GPU approval for exactly the two launches below.
- **Source:** `vnext/dev` at `9b11de6` (commits: planner-A/runtime FINAL stop fix `1ca6774`, S_F placement +
  runner DEV stages `9b11de6`). Launch from a new clean sparse clone of that commit (the runner refuses a dirty tree and a
  foreign `aerial_gym` import origin; source SHA-256 pins are recorded in every batch; pin differences against the B0
  receipt are recorded in `run_config.json` `pin_differences_vs_b0_dev`, not refused, because this is DEV).
- **What changed vs run3 (v3):**
  1. Runtime FINAL stop (user-approved before C1): planner A `final_law='hold'` (measured closing speed, look-ahead 0.5 s,
     k_p 1.2, braking 0.4 m/s², back-off 0.3 m/s) and STOP-HOLD trigger `stop_hold_rule='response'`
     (r_now − v·(0.4 s + v/(2·1.5 m/s²)) ≤ 0.60 m; detection this frame and unclipped box unchanged).
  2. Test-only S_F start: straight start→target path clears every bar footprint by ≥ 0.30 m (exact xy), drawn from 128
     candidates (resampling, not exclusion). Training / OBSERVE starts unchanged.
  3. Runner: Isaac DEV stages `dev_stage0` / `dev_full` (`--dev`, no `--prereg`), fresh seeds; all v3 caps, host-fault,
     clean-tree, GPU/VRAM guard, cool-down, idle start (≤ 1.0 load) and compute projection kept.
- **Seeds (new, development range; the judgement seeds 63101-63103/63111 stay unspent):** `dev_stage0` S_H 69741, S_F
  69751; `dev_full` S_H 69761, 69762 (+69763 for HOVER/A_R6), S_F 69771.

## Commands

```bash
H=9b11de6
C=/home/fair/motar_tmp/vnext_20261201_codex/order_clone_v4dev
R=/home/fair/motar_tmp/vnext_20261130/b0_run1/runs/b0-main-warp-s69601/receipt.json
O=/home/fair/motar_tmp/vnext_20261201_codex/isaac_order_dev4
PY=/home/fair/miniconda3/envs/aerialgym/bin/python
# 0. clean sparse clone (excluding historical results/**, as for v2/v3); verify HEAD, clean status, free disk
git clone --no-checkout /home/fair/workspaces/aerial_gym_ws/src/MOTAR-vnext "$C" && cd "$C" && \
  git sparse-checkout set --no-cone '/*' '!/results/' && git checkout "$H" && git status --porcelain --ignored | wc -l
df -B1 /                       # need >= 1,230,413,824 B free before dev_full (see Disk)
journalctl -k -b 0 --no-pager | grep -cE "Machine check|segfault|general protection"
# 1. DEV Stage 0 (12 batches, 128 envs x 120 steps; the 4 FINAL controls at 600)
cd "$C" && PYTHONNOUSERSITE=1 PYTHONPATH="$C" taskset -c 6,7,12,13 "$PY" -B tools/vnext_order_run.py launch \
  --backend isaac --stage dev_stage0 --dev --ec1-receipt "$R" --out "$O/dev_stage0" --envs 128 --max-steps 120
CUDA_VISIBLE_DEVICES="" PYTHONNOUSERSITE=1 PYTHONPATH="$C" taskset -c 6,7,12,13 bash -c \
  'ulimit -v 16777216; exec timeout -k 30 1800 "$1" -B tools/vnext_order_analyse.py --run "$2" --dev-floors' \
  _ "$PY" "$O/dev_stage0"
# 2. DEV full-size stage (20 batches, 128 envs x 600 steps); qualifies on dev_stage0 (memory b+M, V1-V3, hashes);
#    the runner computes the projection itself and refuses above 90 min or with the wrong --drop-63003 choice
PYTHONNOUSERSITE=1 PYTHONPATH="$C" "$PY" -B tools/vnext_order_run.py project --qualification-run "$O/dev_stage0" \
  --stage dev_full
cd "$C" && PYTHONNOUSERSITE=1 PYTHONPATH="$C" taskset -c 6,7,12,13 "$PY" -B tools/vnext_order_run.py launch \
  --backend isaac --stage dev_full --dev --ec1-receipt "$R" --qualification-run "$O/dev_stage0" --out "$O/dev_full" \
  --envs 128
CUDA_VISIBLE_DEVICES="" PYTHONNOUSERSITE=1 PYTHONPATH="$C" taskset -c 6,7,12,13 bash -c \
  'ulimit -v 16777216; exec timeout -k 30 1800 "$1" -B tools/vnext_order_analyse.py --run "$2"' \
  _ "$PY" "$O/dev_full"
```

The DEV Stage 0 V4 / 95 % rule is **recorded, not refusing** for `dev_full` (DEV is for looking); V1-V3, the memory
qualification and the hash checks still refuse. Do not use `--retry-failed`; a failed batch is recorded as is.

Note: the sparse-checkout pattern `'!/results/'` must leave every runtime source, config and resource present; check
`git -C "$C" status --porcelain --ignored` is empty and `ls "$C"/aerial_gym "$C"/motar_vnext "$C"/tools` before launch.
Bench evidence ran on the working tree just before these commits (runner bytes differ from `9b11de6` only in the
`project --stage` choices line).

## Expected time (INFERRED; the runner's projection is binding)

- `dev_stage0`: run3's Stage 0 (same shape) took 522 s from first start to last end, with cool-downs 0-50 s → ≈ 9-12 min
  (cap 40 min).
- `dev_full`: run2's measured costs (0.136196 s/step, planner ratio 2.5, build 30 s): compute 2,847 s; cool-down allowance
  W = max(30 s, median Stage 0 waits excluding the first) ≈ 30 s → 600 s; plus Stage 0 elapsed ≈ 600 s →
  **≈ 4,050 s ≈ 67 min ≤ 90** (cap 90 min). Idle start requires 1-min load ≤ 1.0 before `dev_full`.
- Analyses: < 5 min each (CPU, 16 GiB, 30-min timeout). Total ≈ 80-90 min wall incl. waits.

## Disk

- Free now (`df -B1 /`, 2026-12-01 v4 prep): 2,316,255,232 B.
- New sparse clone ≈ 272,867,957 B (v2 sparse clone size; note `order_clone_v3` occupies 1,195,014,807 B — the user may
  decide to free it; this plan deletes nothing).
- `dev_stage0` preflight: (8·120 + 4·600)·128·102 + 2³⁰ = 1,117,609,984 B; outputs ≤ 43,868,160 B (run3: 12.9 MB).
- `dev_full` preflight: 20·128·600·102 + 2³⁰ = 1,230,413,824 B; outputs ≤ 156,672,000 B (run2 stage1: 39.5 MB).
- Minimum free before the clone: 272,867,957 + 43,868,160 + 1,230,413,824 + 1,000,000 = **1,548,149,941 B**; available
  2.32 GB → OK at the time of writing; re-check before each step.

## Host / safety

- CPU cores: runner 0-3,8-11,14-23; driver/analysis 6,7,12,13; never cpu4/5. Per process `timeout -k 30` (360 s scripted,
  720 s planner), RSS cap 24 GiB, VRAM cap 7,444 MiB with b+M rule, kernel fault count before/after every process (a
  rise → VOID_HOST_FAULT, stop). No other GPU/CPU compute during the run (timing descriptive).
- Freeze the worktree during the run; results recorded afterwards in a separate local commit (DEV evidence folder).
