# Project state

Where MOTAR stands now, in at most 140 lines. It is not a log: history is in [`HISTORY.md`](HISTORY.md),
[`WORKLOG.md`](../WORKLOG.md) and the evidence folders; established results and their limits are in
[`EVIDENCE.md`](EVIDENCE.md). Every status below names its record. Where this file and a record disagree, the record
is right; where it and a [`DECISIONS.md`](DECISIONS.md) entry disagree, the entry is right.

**Last verified:** 2026-12-09 KST against `vnext/dev` `3906587a`, the run handoff named below and the decisions
through D-2026-12-09-4. The search-reward run was still running then; its outcome is in the WORKLOG entries written
after it ended. DECISIONS index rows dated after this line are newer than this file.

## Now

- **Line:** MOTAR vNext, OAK-D RGB-D camera + VIO, no LiDAR (D-2026-11-30-1). Branch `vnext/dev`, worktree
  `/home/fair/workspaces/aerial_gym_ws/src/MOTAR-vnext`.
- **Last launched run:** the search-reward DEV run (D-2026-12-08-2), CTRL `simple_v1` versus SEARCH
  `simple_search_v1`, both continuing from k24, 12 updates each, then a final test on fresh seeds. Launched
  2026-12-08 23:51 KST from the docs-only HEAD `3906587a` (reviewed code `f3d9279e`); hard limit 32,400 s.
  - Plan: `docs/evidence/vnext_search_reward_2026-12-08/PLAN_SEARCH_REWARD_2026-12-08.md` with amendments A1 and A2.
    Its label needs SEARCH CRASH ≤ 2 % and TARGET_COLLISION ≤ 10 % at each density (A2, D-2026-12-08-3).
  - Run handoff: `~/motar_tmp/vnext_search_reward_20261208/HANDOFF_RUN_2026-12-08.json`; output
    `~/motar_tmp/vnext_search_reward_20261208/run/`.
  - After the run: `analyze_run.py`, an independent results review with the reporting duties listed in the run
    handoff, the results record, the EXPERIMENTS lineage and a WORKLOG entry. The record also gives the combined
    collision reading and the split by what was hit (D-2026-12-09-1).
  - While any run is active, the source freeze applies ([`AGENTS.md`](../AGENTS.md), *While a GPU run or a guarded
    runner is active*).
- **Current policy:** the watch_v1 student after 24 PPO updates (k24),
  `~/motar_tmp/vnext_watch_train_20261208/run_r2/W/update_k24_W_state.pth`, SHA-256 `79cde655…6972`, actor digest
  `34e306fa…6b27`.
- **Last closed units:**
  - watch_v1 PPO to k24 (DEV): fixed-validation success 205/512 (40.0 %) → 320/512 (62.5 %). At k24, 170 / 205
    bars: TARGET_COLLISION 9/256 and 10/256, CRASH 1/256 and 1/256. Independent review PASS_WITH_LIMITS;
    INCOMPLETE_DEV (user stop at 24 of 48 updates; final test NOT_RUN).
    [`RESULT_WATCH_V1_K24_2026-12-08.md`](evidence/vnext_2026-11-30/student_imitation/RESULT_WATCH_V1_K24_2026-12-08.md)
  - k24 collision and timeout diagnosis (DEV): all 19 TARGET_COLLISION at k24 came from the target's own motion
    (14 "frozen by F", 5 "blind"). WORKLOG, 2026-12-08 entry "k24 contact/timeout diagnosis …".
  - search_v1 G0: **G0_HOLD**; independent results review NOT_RUN.
    [`RESULT_G0_2026-12-08.md`](evidence/vnext_search_v1_g0_2026-12-08/RESULT_G0_2026-12-08.md)
  - Publication: GitHub `main` = `7dcf34f2`, pushed 2026-12-08 21:09 KST (D-2026-12-08-2).
- **Waiting for the user:** the next step after G0_HOLD (RESULT_G0, "Next options"); whether new plans keep the
  per-class obstacle bars of spec §23.3 (teacher DEV gate: zero obstacle crashes; student acceptance: obstacle
  collision ≤ 5 %) under the combined bar of D-2026-12-09-1; any further push or merge into `main`.
- **Before the next GPU run (D-2026-12-09-1):** the shared helpers that hard-code 2 % take their caps from the plan,
  and the bench records which obstacle class gave a crash.

## Rules in force

Text and reasons are in [`DECISIONS.md`](DECISIONS.md); the outcome rules are summarised in spec §29
([`vnext_design_spec_2026-11-30.md`](plans/vnext_design_spec_2026-11-30.md)).

| Topic | Rule now | Decision | Run setting (code default) |
| --- | --- | --- | --- |
| Sensors | OAK-D RGB-D camera + VIO; ground truth never enters the actor observation | D-2026-11-30-1 | — |
| Target | a moving drone, 1.0–1.5 m/s on smooth pre-planned collision-free routes; ours ≤ 2.0 m/s | D-2026-12-01-5, D-2026-12-04-2 | — |
| Success | `watch_v1`: 1 s of cumulative watching (spec §29) | D-2026-12-07-2 | plan: `success_rule="watch_v1"`, `watch_los="corners"` (`"follow"`) |
| STOP-HOLD latch | OFF in watch_v1 runs | D-2026-12-07-3 | plan: `stop_hold_latch=false` (true) |
| Reward | `simple_v1`; `simple_search_v1` in the search-reward run | D-2026-12-07-2, D-2026-12-08-2 | plan: `reward_version` (`"legacy"`) |
| TARGET_COLLISION | centre distance ≤ 0.30 m; a failure that ends the episode | D-2026-12-04-3 | `TARGET_COLLISION_R_M = 0.30` |
| Environment, new plans | fixed vertical bars at the plan's density; no moving obstacles; every element listed in the plan | D-2026-12-09-4 | code default `moving_obstacles` is 2: plans set 0 |
| Collision bar, new plans | CRASH + TARGET_COLLISION ≤ 10 % at each density, the hard last line (a rate equal to it passes); every result splits collisions by what was hit | D-2026-12-09-1 (corrects the reading of D-2026-12-08-3) | — |
| Recorded bars | committed plans keep theirs; the search-reward run keeps its A2 label | D-2026-12-08-3, D-2026-12-09-1 | — |
| Teacher filter | fixes (a)+(b) ON for the teacher; the student filter is unchanged | D-2026-12-05-2 (CONFIRMED; `6fd6afe2`) | `teacher_safety_fixes=True` |
| Run classes | DEV: a run plan, descriptive labels, no gate claim; judgement: committed preregistration + independent review | D-2026-12-01-4, D-2026-12-09-3 | — |
| GPU | no per-run approval; all training, and by default evaluation, on the GPU | D-2026-12-03-1, D-2026-12-04-6 | — |
| Real-vehicle gateway | \|v_xy\| ≤ 2.0 m/s, \|v_z\| ≤ 0.5 m/s, yaw rate ≤ 90 deg/s | D-2026-12-09-2, D-2026-11-30-6 | `cmd_gateway.py` defaults |
| Publication | only on the user's request | D-2026-12-02-10 | — |
| Usage allowance | the user reports it; agents do not check it | D-2026-12-08-1 | — |

## Terms

| Term | Meaning in vNext now | Not to be confused with |
| --- | --- | --- |
| SUCCESS | `watch_v1`: 1 s of cumulative watching (spec §29) | STOP-HOLD `follow` success of records before 2026-12-07; the rates are not comparable |
| CRASH | collision with an obstacle (bars, trees, walls, floor, ceiling, moving obstacles); judged first | Policy F "crash", which also counted leaving the arena |
| TARGET_COLLISION (TC) | centre distance ≤ 0.30 m to the target drone; a failure | "target contact(s)" in the k24 result and older summaries, which means TC |
| contact flag | centre distance in (0.30, 0.40] m; reported, never a failure | TC |
| collision rate | CRASH + TC, the bar of D-2026-12-09-1 | either part alone |
| SAFE_MISS | `follow` only: a hold at (0.70, 0.85] m, not while closing | absent under `watch_v1` |
| capture | not a vNext outcome | Policy F: < 0.5 m ends the episode; camera-only line: ≤ 1.0 m at ≤ 1.0 m/s |
| d* | 0.60 m STOP-HOLD stop target (`follow` only) | the 0.40 m minimum distance (D-2026-11-30-3); filter F's target keep-out |
| DEV run | a run plan; descriptive labels; no gate claim | judgement run: committed preregistration + independent review |
| Policy F | the historical RGB-D + LiDAR policy | module F, the vNext safety filter (teacher F: fixes ON; student F: unchanged) |
| modules A–G | spec §21: A perception, B state estimate, C memory, D mode logic, E local motion, F filter, G command gateway | decision IDs D-…; cleanup items D1–D10 |
| A1, A2 … | amendments of one plan; name the unit ("SEARCH_REWARD A2") | the 2026-09 A-series experiments; success-replay DENSE_A3–A8 |
| C1′ | expert imitation → PPO stage (D-2026-12-02-2) | G0 criteria C1–C4; camera-only C0–C2; B1-R C1/C2 |
| R6 | filter v2, free sphere 0.20 m (D-2026-12-01-2) | BOIA gates |
| k24 | the watch_v1 student after 24 PPO updates; the current start policy | — |

## Branch

- Research commits land on `vnext/dev`. GitHub `main` (`origin/main`) = `7dcf34f2`, pushed 2026-12-08 21:09 KST as
  a fast-forward from `b5da757c` (WORKLOG, 2026-12-08 publication entry). `main` is published only when the user
  asks (D-2026-12-02-10). The local `main` branch is older. GitHub keeps `main` and `archive/*` tags only (user,
  2026-11-26).

## Known problems

- **PUBLIC_CPU baseline** (recorded 2026-12-08 for `7dcf34f2`): 5,413 tests, 31 failures + 15 errors, 45 distinct
  ids, identical to origin/main `b5da757c`. Id list:
  `~/motar_tmp/publish_20261208/publish_state_7dcf34f2/suite_7dcf34f293fd7db5159c738b530712f17f9039aa.fail`
  (sha256 `6ebdc19f…`). PUBLIC_CPU passes when it adds no failure or error id to this list (D-2026-12-09-3).
- **`--family vnext`** at `641bdb06`: 895 tests, 894 s, 1 failure, `test_vnext_design_page`: its record cited
  `WORKLOG.md` lines that moved to `docs/worklog/WORKLOG_2026-11.md` in the 2026-12-04 split. The 2026-12-09
  cleanup repoints them; the id stays in the baseline until a full run confirms the fix.
- **SITL launch file:** `ros1/motar_vnext_ros/launch/sitl_r250.launch` still sets `vxy_max` 1.5 m/s; the gateway
  default is 2.0 m/s (D-2026-12-09-2).
- **Spec header:** line 5 of the design spec still names the 2026-12-02 contract; §29 states the current outcome
  rules. Changing the header text needs the user (the spec is append-only).
- **Search-reward package test gaps** (review r2 P3-1, A2 P3-1): test-only, to add after the run (WORKLOG 2026-12-08).
- **Host faults:** cpu4/5 have a machine-check history; never pin work to them ([`AGENTS.md`](../AGENTS.md),
  *Concurrent work*), and check the kernel crash count before and after long runs.
- **No external backup.** Raw results are local only (BACKUP_DECLINED_BY_USER).

## Historical lines

| Line | Status | Record |
| --- | --- | --- |
| Policy F (RGB-D camera + LiDAR) | measurement programme ended 2026-09-26 | [`EVIDENCE.md`](EVIDENCE.md) |
| Camera-only line, simulation (until 2026-11-30) | CAM-S3-E: S3-W crash 25.4 %, BAR_NOT_MET_POINT; W − S0 NO_IMPROVEMENT; pointer STRUCTURAL_NEXT; results review PASS_WITH_LIMITS | [`evidence/camonly_2026-11-04/cams3/`](evidence/camonly_2026-11-04/cams3/REVIEW_E_results_r1.md) |
| Camera-only line, vehicle runtime | RT-S3W: S3-W observation and action match the training-side functions on 7 analytic CPU scenes (built from the runtime's own configuration); review GO for a desk / hand-held shadow test only; no flight approved | [`evidence/camonly_2026-11-04/rt_s3w/`](evidence/camonly_2026-11-04/rt_s3w/REVIEW_r1.md) |
| Outdoor depth (hand-held, 2026-11-26) | Ground read as near obstacles depends strongly on the assumed camera height; sky false-near returns are a few percent of frame-bins | [`evidence/camonly_2026-11-04/outdoor_1126/`](evidence/camonly_2026-11-04/outdoor_1126/README.md) |
| Target-motion replication | REPLICATED, 7 seeds | [`../results/target_motion_replication_7seed/`](../results/target_motion_replication_7seed/README.md) |
| Classical baselines B1-R | Policy F above both reactive baselines; C1/C2 SUPERIOR | [`evidence/b1r_v1/`](evidence/b1r_v1/analysis_summary.json) |
| BOIA (RGB-D + LiDAR) | Shadow-only; Q02-B and Q03 review FAIL / HOLD; G5 HOLD | [`research/boia-progress.md`](research/boia-progress.md) |
| Sensor-fusion corrections S-L1 | S-L1A/B/C/D v1 GO in their recorded scopes | [`evidence/s_l1c_v2_2026-10-18/`](evidence/s_l1c_v2_2026-10-18/QUALIFICATION.md) |
| KROC2027 study | H-A supported; H-A2/I_A and H-B inconclusive | [`evidence/mt_precision_review_2026-10-16/`](evidence/mt_precision_review_2026-10-16/README.md) |

All families, with what to read first and what compares, are in [`EXPERIMENTS.md`](EXPERIMENTS.md).

## Where things are

- Rules for agents: [`AGENTS.md`](../AGENTS.md). Commands, test profiles and run rules: [`OPERATIONS.md`](OPERATIONS.md).
- Code of the vNext line: [`CODE_MAP.md`](CODE_MAP.md). Decisions: [`DECISIONS.md`](DECISIONS.md). Plans:
  [`plans/`](plans/). Evidence: [`evidence/`](evidence/). Direction: [`ROADMAP.md`](ROADMAP.md).
- Tasks: Beads (`bd ready`, `bd show <id>`); the database is untracked and local, in the main checkout's `.beads/`.
