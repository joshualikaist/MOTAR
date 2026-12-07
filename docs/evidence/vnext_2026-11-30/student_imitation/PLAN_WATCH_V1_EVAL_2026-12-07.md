# DEV run plan: watch_v1 success rule and latch switch, evaluation only, 2026-12-07

Status: **PLANNED_NOT_RUN**, label DEV (D-2026-12-03-1: a development run needs a short run plan before launch, no
per-run approval). Machine record with the exact seeds, parameters and caps:
[`PLAN_WATCH_V1_EVAL_2026-12-07.json`](PLAN_WATCH_V1_EVAL_2026-12-07.json). Driver: `tools/vnext_watch_eval.py`.
Branch `vnext/watch-v1` (worktree `src/MOTAR-vnext-watch`, base `e65fb4f1`). Written before any data of this unit.
No training is part of this plan.

## Why

Under the follow rule (`OutcomeTracker._step_follow`: FINAL, engaged STOP-HOLD latch, entry <= 0.60 m, 1 s
consecutive hold in (0.40, 0.70], relative speed <= 0.30 m/s, detector >= 80 %) the DAgger-best student succeeds in
about 2 % of episodes although about half come within 1.0 m ([hold diagnosis](RESULT_HOLD_DIAGNOSIS_2026-12-06.md);
31 of 33 hold breaks were relative-speed breaks under the latch). The user decided on 2026-12-07: drop the
relative-speed criterion, judge success on GT with the target exactly (fully) inside the camera field of view,
simplify the reward and verify it before training. Whether the latch stays on in training is decided by the user
after this evaluation.

## New opt-in rule and reward (defaults unchanged)

- `OutcomeConfig(success_rule="watch_v1")`. A step is watching when it is safe (no crash, contact, target collision
  or out-of-bounds), 0.40 m <= centre distance <= 0.80 m, all 8 corners of the oriented target body box
  (`target_half` rotated by the target attitude) project in front of the camera and inside the 624 x 468 image with
  an 8 px margin, and the line of sight is unblocked (`watch_los="corners"`: the centre ray and all 8 corner rays).
  SUCCESS at 10 cumulative watching steps (1 s at 0.1 s). No FINAL, latch, relative-speed or detector condition, no
  SAFE_MISS. CRASH > TARGET_COLLISION > OUT_OF_BOUNDS > SUCCESS > TIMEOUT unchanged. GT for judgement only.
- Why corner rays too: the frame test uses the 8 corners, so the occlusion test uses the same point set; with the
  centre ray only, a target half hidden behind a bar would count as fully watched. The counters report the steps lost
  only to a corner ray, so the effect of this choice is measured (`watch_los="centre"` remains available).
- `RewardConfig(reward_version="simple_v1")`, only with watch_v1: approach 1.0 x (max(d_prev, 0.6) - max(d, 0.6))
  after the first sighted step; first_sight +1 once; watch +0.2 per watching step; terminal SUCCESS +10, CRASH /
  TARGET_COLLISION / OUT_OF_BOUNDS -10, TIMEOUT 0; time -0.005 per step. CPU tests: `tests/test_vnext_watch_v1.py`.

## Conditions (paired: every condition plays the same prepared scenes)

| id | policy | success rule | STOP-HOLD latch | reward (logged only) |
|---|---|---|---|---|
| S_follow_latch (i) | student `run_T1/dagger_best.pth` sha256 `921e7fef…6710a`, deterministic | follow | ON | legacy |
| S_watch_latch (ii) | same | watch_v1 | ON | simple_v1 |
| S_watch_nolatch (iii) | same | watch_v1 | OFF (`stop_hold_latch=False`) | simple_v1 |
| T_follow | teacher T (eval arm T, own private latch) | follow | teacher's | legacy |
| T_watch | teacher T | watch_v1 | teacher's | simple_v1 |

The student runs through `tools/vnext_success_replay.cell` (the A8 / reward-contrast evaluation path) with the new
`outcome_cfg` / `planner_cfg` options; the teacher through `BatchedImitationRequester(beta=1)`. Latch OFF changes only
the latch: F still sees FINAL and its target keep-out; D's start-up SCAN still overrides every requester.

## Episodes and seeds

- 170 and 205 bars, 512 episodes per density: four 128-env cells each, fresh seeds 131001 (170 bars) and 131002
  (205 bars), env offsets 0/128/256/384, 600 steps. The seeds appear in no earlier PLAN/RESULT JSON (re-scanned by
  `tests/test_vnext_watch_eval.py`).
- R0 first: the recorded reward-contrast cell (seed 122001, 170 bars, offset 0; run_r1 k=0 shared validation, same
  base source) replayed under S_follow_latch. It must equal the record (per-episode outcomes, t_end, returns,
  observation digest, scene digest), otherwise the run stops before any other cell. R0 shows that the code changes
  leave the native follow / latch-ON path unchanged on CUDA; it is not part of the result tables.

## Reported (no gate, no decision label)

Per condition, density and pooled: success, crash, target collision, out of bounds, timeout (SAFE_MISS under follow)
with Wilson intervals; contact episodes; watch-step distribution and steps lost to frame / corner-only frame /
occlusion / corner-only occlusion / distance (all, and <= 1.0 m) / unsafe (watch_v1 conditions; NOT_RECORDED under
follow); intervention share (native definition: F reason or D RECOVER/HOLD over non-SCAN alive steps), latch and SCAN
step shares; median time to success; min-distance <= 1.0 m / <= 0.6 m shares; mean return and reward terms. Paired
success tables (i) vs (ii), (ii) vs (iii), (i) vs (iii), T_follow vs T_watch, (ii) vs T_watch, with exact McNemar p
(descriptive), and the 8-pattern table of (i)/(ii)/(iii).

## Caps and stop rules

One GPU job (the driver refuses if `nvidia-smi` lists a compute process other than the resident RustDesk); TF32 off;
`timeout -k 30 28800`, `taskset -c 0-3,6-11` (preparation process on 12-15, never 4/5), `prlimit --as=60e9`,
watchdog: whole-GPU 7900 MiB, RSS 15 GiB, available RAM 3 GiB, free disk 2 GB; 1800 s per cell, 1200 s per scene
preparation; kernel fault count before/after every cell and the launch (any increase voids the run); source tree and
HEAD frozen during the run (checked at the end). Outputs `~/motar_tmp/vnext_watch_v1_20261207/run_r1/` (per cell
PREPARED/RESULT JSON and compact kernel JSON, no per-step telemetry, about 50 MB). A short CUDA smoke (n 4, 120
steps, seeds 131901/131902, no R0) precedes the run and is not evidence.

## Limits

DEV, one checkpoint and one seed pair; descriptive only. The teacher has no latch-OFF condition. The judged body box
is the bounding box of the target (props included), not its visible silhouette. Results are recorded in a separate
commit with a short result MD/JSON and a WORKLOG entry; training is not started.
