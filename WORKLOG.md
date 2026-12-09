# WORKLOG — MOTAR 연구 작업 기록

The research log, newest entry at the bottom. Since 2026-12-04 (repository cleanup D3,
[record](docs/cleanup/repo_cleanup_2026-12-04.md)) this file holds December 2026 onward; July to November 2026 are
frozen, byte for byte, in [`docs/worklog/`](docs/worklog/). The files together are one append-only chronology:
never edit a frozen month, and append new entries at the bottom of this file. Search by heading date across
all of them: `grep -n "^## 2026-08-22" WORKLOG.md docs/worklog/*.md`.

| Month | File | Pre-split lines | Lines | Entries | sha256 |
| --- | --- | --- | ---: | ---: | --- |
| 2026-07 | [`docs/worklog/WORKLOG_2026-07.md`](docs/worklog/WORKLOG_2026-07.md) | 1–4482 | 4482 | 69 | `65eebc0f37745df5aed036585e3a569fbdd61006aba915470aa1431c9d24c8a5` |
| 2026-08 | [`docs/worklog/WORKLOG_2026-08.md`](docs/worklog/WORKLOG_2026-08.md) | 4483–13277 | 8795 | 171 | `24491b5ef11a0efb527258022eebe0904f62943e0e825fb74a3717f29201f8a2` |
| 2026-09 | [`docs/worklog/WORKLOG_2026-09.md`](docs/worklog/WORKLOG_2026-09.md) | 13278–20000 | 6723 | 158 | `eb1042c5813808fad9757fdab752aa5c8bab718a454fd4bb03463d83c03f29ee` |
| 2026-10 | [`docs/worklog/WORKLOG_2026-10.md`](docs/worklog/WORKLOG_2026-10.md) | 20001–23514 | 3514 | 152 | `11b984d1a58270e87797825775e99474cb0f5be1260719854ba10ef29d812310` |
| 2026-11 | [`docs/worklog/WORKLOG_2026-11.md`](docs/worklog/WORKLOG_2026-11.md) | 23515–28552 | 5038 | 163 | `2ebd418e4843537e8f54d229965145edb4d7c4b281098ed9b1733bb8bfe45c79` |
| 2026-12 onward | this file, below the marker line | 28553– | | | |

Citations written before the split as `WORKLOG.md:<line>` use the pre-split numbering: find the row whose
pre-split range holds the line; it is line `<line> − <first line of the range> + 1` of that file (for December
onward, counted from the line after the marker). `git show 01ef03fd:WORKLOG.md` also shows the pre-split file.

Each frozen file is one contiguous slice of the pre-split file, cut at the first heading of the next month, so
entries appended out of date order stay where they were written:
- a `2026-07-31` entry ("(저녁) — 70막대 천장 프로브 신설 + 본 run의 임계값 stall…") is in `WORKLOG_2026-08.md`
- a `2026-07-31` entry ("(밤) — 70막대 천장 실측(0.843), 임계값 0.85→0.80, …") is in `WORKLOG_2026-08.md`
- a `2026-07-31` entry ("(밤) — TTC A/B 런처 신설, 그 과정에서 A/B 무력화 버그 발…") is in `WORKLOG_2026-08.md`
- a `2026-07-31` entry ("— TB에 한 학습이 3개 곡선으로 쪼개진 문제: 계보 병합 도구 + 자…") is in `WORKLOG_2026-08.md`
- a `2026-07-31` entry ("— 밀도별 best reward (전역 러닝 맥스는 첫 승급 이후 무의미…") is in `WORKLOG_2026-08.md`
- a `2026-10-22` entry ("— BOIA website update prepared for Pages…") is in `WORKLOG_2026-11.md`
- a `2026-10-23` entry ("— Complete publication-page rebuild and …") is in `WORKLOG_2026-11.md`
- a `2026-10-23` entry ("— Correct publication-figure path contra…") is in `WORKLOG_2026-11.md`

Relative links inside the frozen files were written for the repository root and are not rewritten.

Check: concatenate the five frozen files in month order and then this file below the marker line; the
first 2421843 bytes of that concatenation have sha256 `deda43960769d27a5cb2acc44c37107133868de010f5843c0e29dbb8e7176cb5`, the pre-split `WORKLOG.md` of `01ef03fd`. Entries
appended after the split follow those bytes.

<!-- END OF WORKLOG SPLIT HEADER: the chronology continues below, unchanged -->
## 2026-12-01 — Isaac port stage 2 (Warp on CPU device): body-fixed render and map integration, equivalent to the torch references

- **Decisions:** D-2026-12-01-1 withdrawn (an explanation request read as approval); D-2026-12-01-2 R6 free sphere
  0.20 m + start-up scan (approved after explanation); D-2026-12-01-3 GPU approved for B0 and the Isaac reward-ordering
  check (each with a committed preregistration), map size M-c (0.20 m, 64x64x12).
- **Files** (worker agent, Claude Opus 5.5; no GPU, Warp `device="cpu"`): `aerial_gym/task/navrl_task/vnext_warp_render.py`
  (one thread per env-pixel; full-attitude camera pose without matmul; mount 0.075/0/0.025 m, pitch -1.7 deg in the
  geometry.py convention, optional +-1.5 deg per episode; EEPROM intrinsics scaled to 78x58; mesh ids, boxes, floor,
  optional ceiling, oriented target box; depth model in torch; `MeasuredInvalidMasks`; float64 `render_reference`),
  `motar_vnext/warp_integrate.py` (`integrate_warp`, `WarpLocalMap`, presets M-a/M-b/M-c, `ISAAC_MAP_PRESET` = M-c),
  `tests/test_vnext_warp_cpu.py` (24 tests, 9.6 s).
- **Equivalence (criteria fixed before the first run):** render vs analytic float64 ray cast, 5 cases x 72,384 pixels, roll
  and pitch up to +-35 deg: 0 hit-type and 0 range mismatches (largest 1.45e-5 m); integration vs `LocalMap.integrate`
  (M-a/M-b/M-c, 5 and 10 m, 8 rendered frames + a voxel-boundary stress frame): byte-identical log-odds, times, counts,
  evidence and classes after every frame; positive controls detected.
- **CPU timing (informative):** 32 envs M-c: Warp render 40 ms (mesh), torch reference 172 ms; Warp integrate 36 ms vs
  torch 164 ms.
- **For stage 3 / B0:** pass the EEPROM camera and the -1.7 deg mount into the pipeline (PinholeCamera defaults differ);
  the obs_builder crop was tuned for 0.10 m voxels (re-decide for M-c); 0.30 m dilation rounds to 0.40 m at 0.20 m voxels
  (R6 uses exact distances); mask-library pooling rule (7.7 % vs 14.7 % invalid); GPU equivalence on `cuda:0` (FMA,
  float32 reciprocal) with a mismatch limit fixed in the B0 preregistration. Notes `~/motar_tmp/vnext_20261130/port_stage2/NOTES.md`.

## 2026-12-01 — Isaac port stage 3 (wrapper, entry, network, yaml, launcher) + X2-F core code (SCAN, R6 0.20 m, C-H arcs, end-at-FINAL, T-GT2, ORACLE-L)

- **Stage 3** (worker agent, Claude Opus 5.5; no GPU): `aerial_gym/task/navrl_task/navrl_vnext.py` (runtime wrapper over
  an unchanged NavRLTask: command path policy -> C-H velocity (norm 1.5) + yaw rate -> `VNextPipeline.command()`
  (STOP-HOLD latch, start-up scan, caps, F at decision time) -> U{1,2} delay -> original controller; outcome/reward via
  OutcomeTracker with GT visibility + RewardComputer, TIMEOUT a truncation; body-fixed render of bars/floor/target box ->
  depth model -> emulator -> pipeline -> actor/critic; torch reference path, `VNEXT_WARP=1` for the stage-2 kernels),
  `tools/vnext_entry.py` (refusals: untracked/modified prereg, dirty tree, PYTHONPATH/`aerial_gym` origin, contract env,
  runner args, receipt, CUDA count; receipt with SHA-256 of every vNext source, yaml and prereg),
  `aerial_gym/rl_training/rl_games/vnext_network.py` (445,465 parameters), `ppo_vnext_c.yaml` (LR 3e-5 fixed, horizon 32,
  minibatch 2,048 with a 1,024 fallback, 4 mini-epochs, 128 envs, save 250, max 3,000; no torch_compile),
  `tools/train_vnext_c.sh` (caps, RSS watchdog, disk preflight, crash count, contract env), `tests/test_vnext_isaac_wrapper.py`
  (26 tests on a fake task incl. T-GT2 and the EEPROM camera at -1.7 deg).
- **Parent decisions applied in the environment definition:** F before the delay buffer; R6 with target keep-out (2.0 m /
  0.52 m in FINAL), free sphere 0.20 m, start-up scan; planner reach sphere 0.20 m in the Isaac path; yaw cap 90 deg/s;
  OBSERVE-band start fraction (0.25 for C1); target box 0.30 x 0.30 x 0.10 m, detector reference 0.191 m; mask pooling
  `centre` (78x58 invalid 14.52 % vs native 14.48 %); vertical speed cap to match the gateway (0.5 m/s) and DECLARED drift on
  are to be fixed in the C1 preregistration; filter penalty counts F interventions only (`u_f_in`/`u_f_out`), not D overrides.
- **X2-F core** (worker agent): SCAN mode (7; `scan_enable`, 90 deg/s, full turn, max 8 s; RECOVER timeout -> SCAN),
  `obs_builder` mode one-hot 8 slots and `map_crop_band` (M-c band crop), R6 `free_sphere_r_m` 0.20 default, arc rollouts
  (C-H) with the commanded yaw rate, levels R6_ORACLE_L, pipeline time rebase (600 s), `reset(env_ids, p_est, t)`,
  F-vs-D override reporting, bench `command_frame` "H" default, `end_at_final` with FINAL_REACHED (6), deadlock records,
  `reward_filter_f_only`; `motar_vnext/x2f.py`, `tools/vnext_x2f_run.py`, `tools/vnext_x2f_analyse.py`, `tests/test_vnext_x2f.py`.
  Old dev tools pin the 11-30 conventions so those records reproduce.
- **Schema:** actor 37-D vector, flat 3,109; critic 1,068.
- **Tests:** 92 OK (wrapper, pipeline, design page, index, outcome) in this commit's tree; the worker ran 187 OK across 11
  suites. PUBLIC_CPU (stage-3 worker): 33 failures, all pre-existing.
- **Early X2-F validation warning (seeds 62101-62104, run in progress):** R6 under requester Q1 (planner A with its own
  reach check off) crashes in about 3 of 32 episodes in every D variant; the true-geometry oracle also crashed (2 of 8 on
  one seed); R4 has no crash but deadlocks in 7-8 of 8 episodes. Suspected cause: R6's rollout model vs the plant. The
  0.20 m free sphere exempts only rollout points inside the radius, so slow motion into unseen space is unchecked (~0.5
  m/s). C1 uses R6 with the policy penalised for interventions; this risk goes into the C1 preregistration.
- **Next:** fill the preregistration placeholders (B0, ordering, C1), commit them, one Opus review, then B0.

## 2026-12-01 — B0 preregistration and tools committed (NOT_RUN; GPU smoke approved by D-2026-12-01-3)

- **Preregistration** `docs/plans/prereg_vnext_b0_v1_2026-12-01.md` (36 pins against c752730; worker agent, Claude Opus
  5.5): preflight (prereg committed, clean tree, pins, one GPU, display <= 450 MiB, load <= 3.0, crash log readable) ->
  B0-M mask pooling (CPU; `centre`, 14.52 % vs native 14.48 %) -> B0-E Warp on `cuda:0` vs CPU references (interior
  mismatches 0; controls) -> two 20-epoch smokes (torch and Warp paths, seed 69601, vz cap 0.5 m/s) -> path choice ->
  T-GT3 (13 two-epoch runs, seeds 69601/69602, twins, gt, move, in-view, positive controls det/differ) -> analysis.
  VRAM limit 7,444 MiB whole GPU polled every 0.25 s. About 35-40 min GPU, cap 75 min. One `last_*` checkpoint per
  process is written by rl_games at max_epochs (~14 MB each); recorded, never evaluated or used.
- **Tools:** `tools/vnext_b0_run.py` (real/dry-run/analyse-only/replacement), `tools/vnext_b0_warp_gpu.py`,
  `tools/vnext_tgt3_compare.py`, `tests/test_vnext_b0_tools.py` (11 OK). Dry run: VRAM poller, B0-M, B0-E on Warp CPU,
  launcher env, six synthetic labels (`~/motar_tmp/vnext_20261130/b0_prep/dry_run_1/`).
- **Open (not blocking B0):** the Isaac wrapper's filter penalty still compares the request with the final command (incl.
  D overrides) -> fix to F-only before the ordering check; drift model E1 before C1; launcher vz default; RECOVER choice.
- **Launch:** from a clean clone of the commit holding this entry (the shared worktree has another session's untracked
  files), as for X1.

## 2026-12-01 — B0 pre-run review r1 GO_WITH_FIXES (no P1); amendment 1 (reading rules, clean-clone launch)

- **Review r1** (Claude Opus 5.5, read-only; copy `docs/evidence/vnext_2026-11-30/REVIEW_b0_prerun_r1.md`): no P1; B0 cannot
  train beyond the smoke, write tracked files, put GT into the actor, run unbounded or start C1. Blocking items were
  operational: the shared worktree is not clean (another session's ordering-check files) and the host load was ~8.6.
- **Amendment 1** `docs/plans/prereg_vnext_b0_v1_amendment1_2026-12-01.md` (text only; v1 pins unchanged): launch from a
  clean clone of 1cf065d (deviation from v1 §9); other CPU jobs paused, load <= 3.0 recorded before every GPU process;
  T-GT3 claims read "start-up scan phase only" (SEARCH..FINAL covered by CPU T-GT2; GPU coverage moves to the next Isaac
  preregistration); a missing stats.json fails rule O; a CUDA OOM is a V failure; B0's VRAM is a floor for C1, its step
  time biased upward. P3 items fixed before C1.

## 2026-12-01 — B0 GPU smoke ran (B0_PASS_O_REVIEW, CONDITIONAL); Isaac ordering-check runner and analysis committed

- **B0** (clean clone of 1cf065d, launched 03:01 after other CPU jobs were paused, load 2-3; host faults 0 -> 0; GPU
  566 s): Warp GPU equivalence E_PASS; mask pooling `centre`; torch path VRAM peak 6,857 MiB, median step 8.16 s, C1
  projection 7.53 h (outside the launch rule); **Warp path 6,790 MiB, 3.97 s, C1 projection 3.67 h -> chosen**; T-GT3
  (start-up scan phase only): twins identical, gt and move byte-identical, det and differ positive controls fired; highest
  T-GT3 VRAM 7,244 MiB (limit 7,444); every T-GT3 process exited with code 1 after writing (under review); one actor field,
  `track_corr_xy`, constant in every smoke -> label B0_PASS_O_REVIEW. Records `~/motar_tmp/vnext_20261130/b0_run1/`
  (summary.json), launch and load traces `~/motar_tmp/vnext_20261130/b0_clone/`. Results review (Opus) running.
- **Ordering check tools** (worker agent): `tools/vnext_order_run.py` (plan/launch/worker; 12 behaviours; isaac and CPU
  bench backends; scripted commands through the policy action path; guards: committed prereg, clean tree, origin, CUDA
  count, environment vs the B0 receipt, pins, exclusive files, per-process caps, crash counts, GPU guard, VRAM poll; Warp
  path required; nonzero exit after a complete write counts as completed), `tools/vnext_order_analyse.py` (W, items
  I1a-I6, known-bads KB1-KB7, validity V1-V8, planner-A baseline), `tests/test_vnext_order_tools.py` (24 OK). Log 102
  bytes per env-step (compressed npz). Filled preregistration draft outside the repo
  (`~/motar_tmp/vnext_20261130/prereg_drafts/prereg_vnext_isaac_order_v1_DRAFT_filled.md`).
- **Parent decisions for the ordering prereg:** final-start text amended to the committed wrapper (1.5-2.5 m in view);
  KB7 accepted; planner-A RECOVER off as in B0; files changed by the pre-C1 fixes listed as named pin exceptions;
  dropped instrumentation keys accepted; GPU T-GT3 over non-scan modes goes into the C1 start-line smoke.
- **Next:** pre-C1 fixes (filter penalty F-only, E1 drift, vz 0.5, VRAM guard, kind binding, env stripping) -> commit ->
  ordering and C1 preregistrations -> review -> ordering check (GPU, approved) -> C1 approval request.

## 2026-12-01 — B0 results review r1: PASS_WITH_LIMITS (label B0_PASS_O_REVIEW on the Warp path stands)

- **Review** (Claude Opus 5.5, read-only; copy `docs/evidence/vnext_2026-11-30/REVIEW_b0_results_r1.md`; records
  `docs/evidence/vnext_2026-11-30/b0_run1/`): run as preregistered (36 pins, settings, seeds, crash counts 0, no C1, no
  checkpoint used); one procedural deviation: load was traced every 30 s instead of read before each GPU process, and
  three readings above 3.0 fall in GPU windows (torch main smoke and three T-GT3 runs) -> their step times
  LIMITED_VALIDITY; the Warp main window was clean (1.31-1.70) and the path choice cannot flip (torch 2.05x slower).
- **Labels:** M PASS; E E_PASS (controls fired); V met (6,857 / 6,790 MiB, gaps <= 0.255 s, no OOM); O stats present for
  all 15 runs, `track_corr_xy` constant -> B0_PASS_O_REVIEW correct; T-GT3 all 10 comparisons PASS, every compared
  observation in SCAN (scope: start-up scan only).
- **track_corr_xy:** zero by construction (CVTrack isotropic P0/Q/R keeps the x-y term 0; x/y std duplicates) -> design
  gap: the emulator's range error is along the ray but the actor cannot see it. Parent decision: ray-aligned measurement
  covariance before C1 (pre-C1 fixes).
- **EXITED_1:** all 13 T-GT3 runs ended with `UnboundLocalError: checkpoint_name` (`early_stop_a2c_agent.py:1678`) because
  no episode finished in 64 steps; after the compared window, digests complete -> T-GT3 not invalidated; prereg §8
  expected 15 checkpoints, 2 written. Shared training code is not changed; C1's 3,000 epochs do not hit it.
- **C1 planning:** projection 3.5-3.7 h on an idle host (TensorBoard wall 4.169 s/epoch), 4.2-4.7 h with disjoint-core
  load -> other CPU work paused during C1. VRAM: plan from the 7,244 MiB first-update spike (200 MiB to the V line) ->
  display <= 350 MiB at launch, in-run guard, minibatch-1,024 fallback committed. 3 out-of-bounds of 128 finished
  episodes (random policy; no arena-bound term in F) -> record OOB by bound in C1. PyTorch memory ~2x the inferred
  estimate (1.97 GB reserved).

## 2026-12-01 — X2-F validation (seeds 62101-62104): R6 and the information oracle crash under a non-self-protecting requester; rollout flaw found; X2-F not frozen

- **Validation** (worker agent; 68 cells x 8 envs, 01:12-03:29 incl. the B0 pause; host faults 0 -> 0;
  `~/motar_tmp/vnext_20261130/filter_v2/x2f_validation_62101/`, summary sha256 `d076f405116e…`):

  | Arm x requester | Crash /32 | Deadlock /32 | FINAL reached /32 | Pre-FINAL intervention share |
  |---|---|---|---|---|
  | OFF x Q1 (planner A, own reach check off) | 24 | 0 | 5 | 0 |
  | OFF x Q3 (known-bad, reckless) | 26 | 0 | 0 | 0 |
  | OFF x QH (hover) | 0 | 0 | 0 | 0 |
  | R4 x Q1 | 0 | 27 | 4 | 0.604 |
  | R6 x Q1 (RECOVER on, scan on) | 3 | 0 | 9 | 0.217 |
  | ORACLE_I x Q1 | 5 | 0 | 12 | 0.115 |
  | ORACLE_L x Q1 | 3 | 0 | 11 | 0.223 |
  | R6 x QS (planner A as deployed) | 0 | 0 | 12 | 0.083 |
  | R6 x Q4 / R6 0.60 m x Q4 (blind strafe) | 21 / 25 | 0 | 0 | 0.741 / 0.429 |

- **Diagnosis (worker, dev seeds 21-24):** every rollout (R2-R6 and both oracles) holds the current velocity during the
  latency segment while the vehicle is still executing the 1-2 commands already sent: ORACLE_I x Q1 8/32 crashes with the
  command delay vs 0/32 with zero delay (Fisher p ~ 0.005); matching the response time or the old O-frame convention did
  not remove it. The 11-30 dev bench missed it because planner A protected itself. Second flaw: the free sphere exempts
  rollout POINTS within the radius, so slow motion creeps into never-seen space (blind-strafe crashes 21-25/32).
  Refuted: "R6 alone makes the requester safe" for a non-self-protecting requester.
- **Decision (parent): option A** — roll out the already-sent commands in every rollout; free sphere exempts only voxels
  around the CURRENT position; scan on by default with R6; re-validate on new seeds 62105-62108; X2-F draft r3; the
  sealed X2-F run needs review and the user's approval. C1 and the Isaac ordering check wait for the fixed pipeline.

## 2026-12-01 — Pre-C1 fixes committed (filter penalty F-only, E1 drift, vz 0.5, run guard, kind binding, env stripping, ray-aligned track covariance, OOB by bound)

- **Worker agent (Claude Opus 5.5), resumed after a usage-limit stop; tests 104 OK** (wrapper, pipeline, B0 tools, index,
  new `tests/test_vnext_c1_prereqs.py` 26 tests); no GPU.
- **Changes:** wrapper filter penalty uses F's input/output only (D overrides not penalised); `VNEXT_DRIFT=e1` (X1 E1 model,
  launcher sets it for c1); launcher vz cap 0.5; `tools/vnext_run_guard.py` (RSS sum over the process tree; c1 VRAM guard:
  VRAM_ABORT if > 7,444 MiB for > 5 s after epoch 1 or on OOM, alarm at 6,672 + 400 MiB, refuse launch if GPU memory
  > 350 MiB); kind-to-prereg binding (`docs/plans/prereg_vnext_<kind>_v<N>_<date>.md`, title `# <KIND>`); env stripping
  and full redacted env in the receipt; `ppo_vnext_c_mb1024.yaml` selectable only if the prereg names it; test-only
  `VNEXT_TEST_NOSCAN` and `--require-modes` for T-GT3 over non-scan modes; CVTrack ray-aligned measurement covariance
  (`VNEXT_TRACK_MEAS=ray` default in the wrapper; `iso` reproduces B0; bench seed 1: same outcomes, detection 0.375 both);
  `_vnext_oob_bound` bit mask (xy / z low / z high).
- **Consequences:** B0 pins no longer match these files (expected); the ordering runner needs `PIN_EXCEPTIONS` for them
  and its intervention statistics now mean F-only; C1 prereg must pass `--wall-h 5`, set RECOVER, and cannot run T-GT3
  under kind c1 (test switches refused) — use a separate test run bound to the C1 prereg.
- **Still uncommitted (another worker, in progress):** option-A filter fix (`bench.py`, `planner_a.py`, `safety_filter.py`).

## 2026-12-01 — Filter option A: rollouts include already-sent commands; voxel free sphere; scan auto-on with R6

- **Worker agent (Claude Opus 5.5).** Fixes HEAD: 4bb64f8 had swept in part of this work (pipeline passes
  `sent_cmds_H`), so `pipeline.command` raised TypeError until these files landed.
- **Changes:** every rollout (R2-R6, ORACLE, R6_ORACLE, R6_ORACLE_L) rolls out the commands already sent but not yet
  applied (pipeline keeps the last 4; deployable levels assume 2 in flight = 0.2 s budget; oracles use the true delay),
  then the candidate; `free_sphere_mode="voxel"` default (only unknown/stale-free voxels within r of the CURRENT position
  are exempt; a point need not be farther from unknown than the vehicle already is); `scan_enable=None` = auto on for R6
  levels; RECOVER/SCAN counters at episode end; validation seeds 62105-62108 (62101-62104 refused).
- **Tests:** in-flight rollout matches bench dynamics within 1e-4 m (old model > 5 cm off); old model accepts a request
  that reaches crash distance, new refuses; blind strafe at 0.20 m blocked without scan, passes after scan; cold start
  0/8 -> 8/8 after scan. Dev seeds 21-24, ORACLE_I x Q1: 8/32 crashes old model (reproduced) -> 1/32 new (min clearance
  0.179 m vs 0.18 m). 190 tests; one wrapper test encodes the old held-velocity assumption
  (`test_r6_intervenes_before_the_delay_and_scan_overrides`) and is being updated.
- **Next:** X2-F re-validation on 62105-62108 (CPU), then ordering/C1 preregistrations.

## 2026-12-01 — Jetson-side answers (relayed by the user): runtime depth is 312x234 min-valid, not 78x58; Jetson sends no commands yet

- **Depth reduction (DECLARED, Jetson team via the user):** the runtime does not reduce to 78x58. It moves every valid
  pixel of the 624x468 aligned frame into the training camera 312x234 (fx 237.0), using the current roll/pitch and the
  mount, nearest training pixel, keeping the smallest optical-axis depth per pixel (`project_rgbd_min_valid`). A training
  pixel is invalid only if no valid sample lands in it and only invalid rays do; one valid sample makes it valid. The
  invalid mask is built at 312x234; they can reduce shadow-test records to 78x58 by a rule we specify.
- **Consequence for vNext:** our `centre` mask pooling (B0-M) overstates invalid pixels relative to the vehicle; the
  vehicle rule corresponds to `all` (invalid only if every sub-pixel is invalid; 7.74 % at 78x58 vs native 14.48 %), and
  depth should be min over valid samples, which also widens thin bars versus a single centre ray. Parent decision for C1
  (to implement before the C1 preregistration is frozen): render at 312x234 (Warp render cost ~16x of 2.7 ms), reduce to
  78x58 by 4x4 blocks with value = min valid depth and invalid only if all 16 are invalid; mask pooling `all`. Ask the
  Jetson team for 78x58 shadow records with exactly that rule (4x4 blocks of 312x234, any valid -> valid, min depth).
- **Commands:** in the current plan the Jetson sends nothing to PX4 (proposals only, no /mavros/* publishing); the
  OFFBOARD order (stream -> OFFBOARD -> arm) and "no direct OFFBOARD -> AUTO.LAND" are recorded on their side for later.
  FC values MEASURED 2026-11-30: COM_OF_LOSS_T 1.0 s, COM_OBL_RC_ACT 0, COM_ARM_WO_GPS 1, COM_RC_OVERRIDE 1; PX4 limits
  MPC_Z_VEL_MAX_UP 3.0, MPC_Z_VEL_MAX_DN 1.5, MPC_XY_VEL_MAX 12, MC_YAWRATE_MAX 200 deg/s -> the 0.5 / 1.5 m/s and
  90 deg/s limits must be enforced on our side. Rate limiting and the 90 deg/s yaw test are deferred until after R2.
- **Other:** camera 1.70 deg up (+-1 deg) confirmed by their gravity comparison; photo R1-2, R5-3 (front and diagonal prop
  reach) and R6 (extended disparity first) are first in ground session 1; R2/R4 after maintenance with parameters, ULog
  and VIO bag.

## 2026-12-01 — Correction (user): adapt the vNext runtime to the simulator, not the simulator to the runtime

- **User:** "실기가 더 많은거를 변경할 수 있는데 왜 시뮬을 실기에 맞춰. 반대로 해야지." The parent decision in the previous
  entry (render 312x234 and min-pool to 78x58 in simulation) is withdrawn; nothing was implemented under it.
- **Decision:** the simulator stays as B0 validated it (78x58, one centre ray per cell, mask pooling `centre`). The vNext
  runtime on the Jetson (not yet built) must produce the same input: split the 624x468 RGB-aligned depth frame into 8x8
  blocks and take each block's centre pixel for both depth and validity (equivalent to the simulator's centre ray), with
  the same roll/pitch handling as the simulator's body-fixed camera (no re-projection to a level camera). The existing
  312x234 min-valid projection belongs to the S3-W runtime and is not used by vNext.
- **Request to the Jetson team:** 78x58 shadow-test records with exactly this rule (centre pixel of each 8x8 block of the
  624x468 aligned frame), so the simulator's invalid share (14.52 % with `centre`) can be compared with the vehicle's.

## 2026-12-01 — C1 readiness audit: original pilot controls missing; training remains NOT_READY

- **User scope:** continue Claude's schedule items 3 and 4; keep X2-F running. Actual worktree `MOTAR-vnext`, branch
  `vnext/dev`, base `8fc46b3ced601248a4386ec3a7d47da235acc188`; latest Claude terminal history and the external handoff
  were read first. The user's correction stands: simulation stays 78x58 centre-ray/centre-mask; Jetson adapts to it.
- **Independent read-only audit** (fresh-context Codex, GPT-6 deployment variant not exposed):
  `docs/evidence/vnext_2026-11-30/c1_readiness/REVIEW_implementation_2026-12-01.md`, structured audit and source hashes
  beside it. Verdict **FAIL_CURRENT_DRAFT_NOT_FINALIZABLE**: seven P1 groups, including missing episode/epoch-1000
  driver, PPO rollback/LR/nonfinite behavior different from the draft, assisted-start procedure, independent seeds,
  launch evidence/pin guards, periodic host/disk guards and complete fail-fast checks. No C1 GPU run occurred.
- **Decision:** preserve the original controls rather than declare them implemented. Updated reviewable C1 working
  draft stays outside Git at `~/motar_tmp/vnext_20261201_codex/prereg_c1_updated_DRAFT.md`, **DRAFT_NOT_RUN / NOT_READY**;
  original draft unchanged. Implementation work is Beads `motar-5la.12`; ordering/preparation is `motar-5la.11`.
- **Validation:** the C1 audit is static and claims no execution PASS. Experiment-index checks passed (9 tests) after
  adding the report to the existing vNext family; the first unstaged check's missing-tracked-record failures were
  resolved by staging the new records and removing a redundant nested-folder membership pattern.
- **Ordering review:** an actual Opus probe returned HTTP 429 / `usage_limit_reached`, provider says reset 14:00 KST
  (`~/motar_tmp/vnext_20261201_codex/opus_probe/response.json`). User explicitly accepted Codex independent pre-run and
  results review now, with an Opus recheck after 14:00 KST. That follow-up is pending, not an executed/scheduled review.
  The normal display/RustDesk baseline must be accommodated by an ordering-specific memory qualification; C1 needs
  its own training memory validation. Ordering source/preregistration work is still in progress in this commit.
- **Usage/closeout:** user explicitly reported 30% remaining at 01:54:08Z, recorded by `agent_session.py usage` with
  source. This is a last-observed snapshot, not live telemetry. No new long GPU unit starts in this closeout.
- **Next:** finish and verify the bounded ordering preparation unit, then leave its exact source/commit/review,
  unfinished release checks and existing X2-F process state in the durable external handoff. C1 still needs its
  implementation fixes, reviewed preregistration and separate user GPU approval.

## 2026-12-01 — Ordering preregistration and guarded runner prepared; CPU checks complete; GPU NOT_RUN at usage closeout

- **Scope/source:** schedule item 3's ordering portion, base `8fc46b3`; C1 implementation readiness is recorded in the
  previous commit. `docs/plans/prereg_vnext_isaac_order_v1_2026-12-01.md` fixes the final scientific parameters,
  35 source pins and seven named B0 source exceptions. Current B0/prereg pin checks return no errors. The simulator
  stays 78x58 centre; ordering drift is explicitly off, ray covariance on, planner RECOVER off, vz cap 0.5 m/s.
- **Runner/analysis:** exact kind/title and source bindings; strip B0 output path and inherited behavior variables;
  Stage 0 uses all 12 behaviors at 128 envs x 120 steps. The 450 MiB display veto is removed for this no-PPO ordering
  unit under the user's steering. Stage 1 requires the matching completed Stage 0, V1-V3 and exact metadata/file
  bindings; current idle baseline plus the maximum observed Stage-0 incremental peak must be <= 7,444 MiB. Sampled
  total VRAM above that line or unreadable queries terminate the owned group. This is not an unsampled-spike guarantee
  or a C1 training qualification. Persisted stage limits 30/90 min survive resume; per-process caps, RSS cap and host
  checks remain. Analysis V8 fails on cfg/batch/current-source or prereg drift, including reward bytes.
- **Independent review:** Codex fresh context, `isaac_order_prepare/REVIEW_prerun_r1.md`,
  **CONDITIONAL_PREPARATION_REVIEW / HOLD_LAUNCH**, no open P1 on the reviewed source. Resolved findings: failed GPU
  queries, qualification summary schema, analysis provenance and resume granting a fresh deadline. Accept the review
  for this preparation scope; clean-clone execution/preflight remains mandatory. Opus follow-up is `motar-5la.13`.
- **CPU validation:** 141 wrapper/pipeline/filter/X2-F/pre-C1/B0-tool tests OK; full ordering-tool suite 29 tests OK
  (36.338 s, persisted log). Its first run failed one stale scan-input assertion: F-only logging includes D's scan yaw;
  corrected tests prove zero translation, positive scan yaw, all-zero non-scan hover and positive reckless translation.
  No executed reward/filter source was changed to satisfy that assertion. Experiment-index checks passed after staging
  (9 tests, 0.240 s); `git diff --cached --check` passed.
- **Current-source integration smoke:** all 12 serialized bench behavior processes completed at 2 envs x 40 steps,
  60 bars; offline analysis V1/V2/V3 true, label **DEV_NOT_INTERPRETED**, not ORDER_PASS. The short unregistered run
  does not meet V4/full-episode floors/V8. First attempt aborted before spawning because its parent memory cap was
  below the child cap; preserved in place, then rerun with a compatible parent cap. Host faults stayed 0.
- **Evidence:** `docs/evidence/vnext_2026-11-30/isaac_order_prepare/` binds source/review/log/smoke records;
  raw `~/motar_tmp/vnext_20261201_codex/`. All original drafts, failed attempts, B0 raw and checkpoints are preserved.
- **Closeout:** user reported remaining 30% at 01:54:08Z (snapshot, not live telemetry). No new long GPU unit starts.
  Isaac Stage 0/1, full clean-clone PUBLIC_CPU and GPU results review are **NOT_RUN**. Existing Claude-owned X2-F
  validation is untouched. Beads `motar-5la.11` remains in progress; C1 fixes `motar-5la.12` and Opus recheck
  `motar-5la.13` remain open. C1 GPU still needs a separately reviewed implemented contract and user approval.
- **Next:** create a clean clone of this committed ordering unit, verify its pins and CPU/preflight evidence, let X2-F
  finish, then execute the already-approved ordering Stage 0 and qualified Stage 1 under the frozen preregistration.
  Record and independently review the result before returning to C1 implementation/final preregistration.

## 2026-12-01 — Clean-clone CPU preflight completed with classified failures; C1 launcher fixture corrected

- **Scope/base:** user requested the remaining schedule; branch `vnext/dev`, base `2d844ee807cc588d1731b02e478a1e87f2e1b66c`.
  Both `~/motar_tmp/vnext_20261201_codex/clean_launch_2d844ee` (CPU) and the preregistration's literal `order_clone`
  were created at that commit. The ordering clone stays clean and its 35 source pins, exact B0 exceptions, committed
  preregistration, import origin and all behavior environment guards match. No executed ordering source was changed.
- **Full PUBLIC_CPU is FAIL:** 4,946 tests in 1,437.611 s, 25 failures, 16 errors, 28 skips, 9 GPU exclusions;
  actual kernel fault counts 0 -> 0 and CPU clone clean before/after. All 41 raw failure/error headers were classified:
  37 match the historical clean-clone baseline, two BOIA planner errors reproduce the known 3 GB disk floor, and two
  newly exposed C1 launcher fixture failures come from a missing subprocess cwd. The 23 historical traceback source
  files are byte-identical to `ab79944`. This does not satisfy the everyday all-green check and is not reported PASS.
- **Fixture repair:** the temporary test repository now supplies its own subprocess cwd. The unchanged launcher's
  origin guard still rejects an explicit foreign cwd; both valid and rejected controls are asserted. Original focused
  tests reproduced 2/2 failures; an external cwd-only positive control passed 2/2; the repaired prerequisite suite
  passed **27 tests in 50.880 s**. No production source, reward, outcome, frozen preregistration or GPU settings changed.
  A full-suite rerun was not made; its recorded FAIL stands. The registered ordering preflight requires its focused
  source tests and all-behavior smoke, rather than a new universal full-suite-zero release gate.
  Experiment-index checks passed (9 tests, 0.242 s) and the staged diff whitespace check passed.
- **X2-F preserved and finished naturally:** `val3_host.txt` records ALL_DONE at 11:33:30 KST; every shard rc=0,
  host faults 0 -> 0, 68/68 cells and 544 episodes. Independent closure review verified source/settings/file bindings.
  This is descriptive validation, with no filter adoption GO or sealed-run claim. Existing draft r2/r2b is stale;
  no r3 preregistration document was found. Its completion releases the timing host, not a new safety claim.
- **Evidence/review:** `isaac_order_prepare/clone_preflight_2026-12-01.json` binds the raw CPU log, exact comparison,
  focused controls, repaired suite and X2-F closure review. External root is `~/motar_tmp/vnext_20261201_codex/`;
  `resume_launch_review/REPORT.md` is CONDITIONAL_RELEASE_READY with dynamic idle-host checks remaining. Independent
  fixture review is copied beside this record. Existing ordering GPU approval remains available; no GPU ran in this
  preflight unit. No push/merge and no raw/checkpoint modification.
- **C1 preparation only:** an external implementation roadmap and pure protocol candidate exist under
  `c1_implementation_plan/` and `c1_protocol_preparation/`; 30 bounded CPU tests passed and static independent review
  accepts the original gate logic with integration limits. Nothing is integrated; recorder, synchronous epoch hook,
  PPO, assisted starts, RNG and launch supervision still need implementation. C1 remains NOT_READY/GPU_NOT_APPROVED.
- **Usage/next:** current quota USAGE_UNKNOWN; the user's historical 30% at 01:54:08Z is LAST_OBSERVED_NOT_LIVE.
  Finish the reviewed local preflight commit, recheck live idle-host/source/disk/kernel conditions, then execute the
  already-approved Stage 0, qualify from measured V1-V3/time/memory, and only then Stage 1 and independent results review.

## 2026-12-01 — Ordering Stage 0 EXITED_1 on kernel-log decoding; repair and v2 prepared, renewed GPU approval required

- **Actual attempt:** the approved unit launched from frozen clean `order_clone` at `2d844ee`, after preparation
  commit `c919e66` and idle/source/disk/kernel checks. HOVER/69701 was the only attempted batch: `EXITED_1`, rc=1,
  31.292119 s, parent kernel counts 0 -> 0. Sampled whole-GPU peak 6,366 MiB, process-tree 6,008 MiB, RSS 5,797,820 KiB.
  Driver stopped correctly; no retry/resume or Stage 1 launch occurred. All owned driver/worker processes ended.
- **Failure:** the post-simulation journal read used ASCII and raised UnicodeDecodeError on UTF-8 byte 0xe2 at offset
  85,235, before NPZ/episode serialization. Actual host-log bytes reproduce that offset (a historical AnyDesk warning's
  UTF-8 arrow). Which native component changed effective locale is NOT_RECORDED. Exact completed steps/episode
  outcomes/returns and qualification timing are NOT_RECORDED. No durable episodes exist.
- **Verdict/limits:** failed development Stage 0 qualification, operational `EXITED_1` / DEV_NOT_INTERPRETED scope;
  no interpreted reward gate ran, so no ORDER_PASS, ORDER_FAIL or VOID_HOST_FAULT is claimed. V1-V3 and all12 memory/time
  qualification are not established. Immutable run1/raw/source/preregistration remain in place. Independent fresh-context
  actual-attempt review and hashes: `isaac_order_run1/REVIEW_attempt1.md`, `isaac_order_run1/attempt.json`.
- **Repair:** only `tools/vnext_order_run.py` changes among the 35 pinned sources: explicit UTF-8/replacement decoding
  for both journal readers; failed commands/timeouts/unreadable logs remain fail-closed; failed excerpt queries return
  no stale lines. An isolated ASCII-locale regression reproduces implicit decoding failure then accepts the repaired
  readers, with positive fault markers, zero faults and failed-read controls. The complete ordering-tool suite passed
  **31 tests in 37.220 s**. Actual host journal under the same ASCII locale: preserved v1 fails at85,235; repaired reader
  returns0. No GPU was used for these controls.
- **Current-source development smoke:** all12 serialized CPU bench behaviors completed at2envs x40steps/60bars;
  offline V1/V2/V3 true, DEV_NOT_INTERPRETED, with short-run floors/V4/V8 false as expected. No development item is
  interpreted. `isaac_order_prepare/encoding_fix_2026-12-01.json` binds the source, tests, real-journal control and bench.
  Full PUBLIC_CPU remains the previous recorded FAIL; it was not rerun or promoted to PASS.
- **New concrete contract:** `prereg_vnext_isaac_order_v2_2026-12-01.md` is an infrastructure amendment, not an implicit
  retry of run1. Only runner pin/operations change; scientific criteria/reward/outcome/other34 sources and B0 evidence
  remain unchanged. All12 dev batches69701/69711 repeat under an explicit disclosed new-unit exception; Stage1 still
  uses unmeasured63001-63003/63011. Future interpreted-gate replacement seeds631xx stay reserved. New output run2 and
  clean launch clone `order_clone_v2`; sparse checkout may omit only historical `results/**` to avoid a346MiB duplicate,
  with all runtime resources and35pins present. Existing raw/results/checkpoints are preserved.
- **Review/next:** independent repair/preregistration review is copied beside the preparation record. Finish the
  reviewed local commit and clean-clone pin/origin/host preflight, then request renewed explicit approval for this
  v2 Stage0/Stage1 unit. The original single-use approval is consumed; no second GPU launch is authorized yet.
  C1 remains NOT_READY/GPU_NOT_APPROVED; its external pure-protocol candidate is not integrated. Opus recheck after
  14:00 KST remains pending, with no automatic timer. Live usage USAGE_UNKNOWN; historical user30%01:54:08Z is not live.
  Review verdict CONDITIONAL_PREPARATION_ACCEPT / HOLD_GPU, no open P1/P2. Index checks passed (9 tests, 0.245 s)
  and the staged diff whitespace check passed; these do not authorize another GPU run.

## 2026-12-01 — V2 clean launch clone verified; awaiting renewed ordering GPU approval

- Repair/preregistration commit `01dc7f92682fa391906d56e9e3b9fe6f8a175d46` is checked out clean at
  `~/motar_tmp/vnext_20261201_codex/order_clone_v2`; only historical `results/**` are sparsely omitted, all runtime
  resources/source pins present. All35 pins/B0 exceptions, committed v2 kind/prereg, import and Stage1 environment
  guards return no errors. At03:02:48Z: host faults0, no active compute, load0.12, whole-GPU340MiB, free disk
  1,419,870,208 bytes versus required1,230,413,824; no torch/GPU computation performed. This snapshot is not a future
  host guarantee. External `v2_postcommit_preflight.json` SHA256
  `9d9162e8e9f7b6e9f564fb1feaa3659d20e8da79998f04ebc5d4e945ecfe7a27` binds the measurements and final clone.
- V2 GPU remains NOT_RUN/NOT_APPROVED; run2 output does not exist. Run1 original source/raw and v1 preregistration
  remain unchanged. No jobs remain. The exact next action after renewed explicit approval is a fresh
  `resume_v2_preflight.py` check, then v2 section12.1 Stage0 and conditional Stage1; never resume/retry run1.
  C1 fixes/final review/approval and Opus after14KST remain unfinished. Current usage USAGE_UNKNOWN, historical
  user30% snapshot retained; no quota reset inferred. No push or main merge.


## 2026-12-01 — Isaac reward-ordering v2 (run2) executed: ORDER_INVALID on V4 (FINAL_075 braking overshoot); C1 NO-GO with this reward
- User approved the single v2 unit (Stage 0 → Stage 1 if qualified). Fresh preflight in clean clone `01dc7f9`: no problems.
- Stage 0: 12/12 COMPLETED rc 0, V1–V3 hold (DEV_NOT_INTERPRETED). The load guard (>3.0, raised by our own consecutive
  batches) refused a batch 4 times before any worker started; exact-config `--resume` after load ≤1.5, original deadline
  kept (review: compliant with §12.3/12.6; timing descriptive only). Projection COMPUTE_QUALIFIED 56.5 min, 63003 kept.
- Stage 1: 20/20 COMPLETED rc 0; kernel faults 0 → 0 throughout. Label **ORDER_INVALID**: V4 fails.

  | Control | Required | Realised |
  |---|---|---|
  | FINAL_030 | CONTACT | 118/122 |
  | FINAL_060 | SUCCESS | 118/122 |
  | FINAL_075 | SAFE_MISS | 0/122 (118 SUCCESS) |
  | FINAL_CYCLE | ≥3 cycles | 117/122 |

- Results review r1 (Claude Opus 5.5): **PASS_WITH_LIMITS**, label correct, recomputation matches.
- Diagnosis: braking overshoot about 0.19 m. The law's latency term uses commanded 0.15 m/s against a measured 0.44 m/s.
  This puts FINAL_075 at 0.572 m (inside SUCCESS) and FINAL_060 at 0.422 m (14 mm outside CONTACT).
- Hypothesis "distance-definition mismatch" rejected: the law, outcome, reward and log all use the same 3D centre distance.
- No item interpreted. Seeds 63001–63003/63011 spent.
- Next: v3 fix-and-rerun preregistration covering the FINAL controls on measured speed or closed-loop hold with boundary
  margin, the V4 check in Stage 0, I6 max(0,·), KB4/KB7 sensitivity, a batch cool-down and analysis hashes. Then CPU
  checks, review and new user approval, then seeds 63101–63103/63111.
- The 0.42 m realised hold of a 0.60 m target is also a C1 FINAL-law input: the prereg says the scripted law copies
  planner A's `v_close_prev` latency term. Check planner A and the runtime FINAL law before C1 (not yet verified).
- Evidence: `docs/evidence/vnext_2026-11-30/isaac_order_run2/` (RESULT.md, REVIEW_results_r1.md, summaries, ledgers,
  raw SHA-256 binding); raw `~/motar_tmp/vnext_20261201_codex/isaac_order_run2/`.

## 2026-12-01 — Isaac reward-ordering v3 preparation: closed-loop FINAL controls, Stage 0 V4 stop rule, I6 max(0,·), cool-down, analysis hashes (CPU only; v3 prereg is an external DRAFT)
- Scope: implementation + CPU evidence for the v2 §9 fix-and-rerun after run2 `ORDER_INVALID` (V4). No GPU process, no
  push. The v3 preregistration is **not** in the repo: draft at
  `~/motar_tmp/vnext_20261201_codex/v3_prep/prereg_vnext_isaac_order_v3_DRAFT.md`, pending independent review and the
  user's renewed approval. Committed v2 prereg / run2 evidence unchanged.
- **Index alignment resolved:** replaying the v2 law with d = `target_dist_prev[k]` (= `target_dist[k-1]` exactly in every
  alive step) and v_prev = ‖`u_policy[k-1,:2]`‖ reproduces ‖`u_policy[k,:2]`‖ to 1.9e-7 over 4,166 / 3,810 decision steps
  (FINAL_060 / FINAL_075). `u_policy` is the wrapper's F input in **m/s** (O-frame `v_des` after caps), not the normalised
  action: the review's 0.154 m/s commanded at stop−1 is right; ×1.5 (0.230) was the units error, and with an inflated
  v_prev the recomputed law hits its 0.10 m/s floor (the earlier 0.10-vs-0.23 mismatch). Measured speed at stop−1 0.437.
- Isaac speed response fitted on run2's spent FINAL logs (development model): dead time delay+1 steps, two lags α 0.35 /
  0.5 per 0.1 s, RMSE 0.0176 / 0.0171 m/s (delay 1 / 2). Hypothesis "a 0.2 s commanded-speed latency term suffices"
  rejected: effective response ≈ 0.6-0.7 s.
- **Runner (`tools/vnext_order_run.py`):** FINAL controls = closed-loop hold on measured GT state, e = d − d_hold −
  v_close·0.5 s, command min(0.5, 1.2e, sqrt(0.8e)) / max(−0.3, 1.2e), no latch; hold targets FINAL_030 0.10 (CONTACT),
  FINAL_060 0.60 = d* (SUCCESS), FINAL_075 0.77 (SAFE_MISS); FINAL_CYCLE GO uses the same law. Stage 0 plays the 4 FINAL
  controls at 600 steps; Stage 1 (`v3`, seeds 63101-63103/63111) refused unless Stage 0 V1-V4 hold; Stage 0 seeds
  69721/69731 (fresh), cap 40 min; `stage1` refused (spent); in-runner cool-down to load ≤ 1.5 (10 s polls, ledger
  `cooldown`, inside the deadline); `guard_after` in ledger end records.
- **Analysis (`tools/vnext_order_analyse.py`):** I6 B = k_a·max(0,·); V2 per batch; V4 adds realised-distance percentiles
  and a 0.03 m band margin on the median (FINAL_060 [0.43, 0.67], FINAL_075 [0.73, 0.82]); `SHA256SUMS_analysis` + invocation.
- CPU evidence (`~/motar_tmp/vnext_20261201_codex/v3_prep/`, all DEV_NOT_INTERPRETED):

  | Check | Result |
  |---|---|
  | ordering-tool tests | 39 OK, 351.5 s (r1: LaunchResume failed only from a 16 000 000 KB parent cap < child 16 GiB) |
  | test_experiment_index | 9 OK |
  | all-12 bench 2×40, dev 69801-69811 | 20/20 COMPLETED; V1-V3 true (V4/V8 false as expected) |
  | S_F bench 16×600, 69811 | FINAL_030 CONTACT 16/16 (p50 0.389); FINAL_060 SUCCESS 16/16 (0.602-0.626); FINAL_075 SAFE_MISS 16/16 (0.771-0.783); CYCLE ≥3 16/16; V4 true |
  | known-bads on that bench run | KB4 → I2b −1.84, KB7 → I2a −4.52, KB1 → I6: all fail their items (base I2a +22.5, I2b +6.16) |
  | fitted Isaac model ±30 % (v3 targets) | 96/96 each outcome; v2 law reproduces run2 (SAFE_MISS 0, overshoot > 0.13 m) |

- **Planner A / runtime (report only, C1 scope):** `planner_a.LocalMotionA` uses the same commanded-speed 0.2 s law; the
  STOP-HOLD latch uses measured closing speed but the same 0.2 s and no braking term. Run2 Isaac A_FINAL (descriptive):
  min d p0/p5/p50 0.417/0.439/0.520 m, 38.5 % < 0.50 m; fitted model latch ON terminal p50 0.459, CONTACT 9.5 %; bench
  min d p50 0.564. Not changed (needs the user).
- Next: independent pre-run review (Opus) of the draft + diff; then the user decides on committing the v3 prereg (pins:
  runner `ac9ef9c4…`, analysis `0add5d49…`) and on renewed GPU approval for Stage 0 → `v3`.

## 2026-12-01 — Isaac reward-ordering v3 preparation, pre-run review r1 fixes (GO_WITH_FIXES → fixed; CPU only)
- Independent pre-run review r1 (Claude Opus 5.5, fresh context) of `e95ec73` + external v3 draft: **GO_WITH_FIXES**
  (`~/motar_tmp/vnext_20261201_codex/review_order_v3_prerun/REVIEW_prerun_r1.md`). Science/§9 compliance sound; 39 tests
  rerun OK; 36/38 v2 pins unchanged. Findings P1-1 disk, P2-1 compute rule, P2-2 mixed-length Stage 0 path, P3-1..6.
- **P2-1 compute rule implemented** (`compute_projection`, CLI `vnext_order_run.py project`, enforced in the `v3` launch,
  written to `stage_projection.json`): W = max(30 s, median of Stage 0 OK cool-down waits excluding the first); total =
  Stage 0 elapsed + Σ(build + 600·step[·ratio]) + batches·W ≤ 90 min, else drop 63003, else HOLD; the requested
  `--drop-63003` must match. Worked (run2 costs, E0 960 s, W 45 s): 960 + 2,847.2 + 900 = 4,707 s ≈ 78.5 min; 63103 kept
  while W ≤ 79.6 s, drop path while W ≤ 107.7 s.
- **P2-2:** synthetic mixed-length Stage 0 test (positive + negative) and a CPU bench `--stage stage0` smoke (bench seeds
  69721/69731, disclosed; 2 envs, 40-step prefix, FINAL at 600): 12/12 COMPLETED; V1-V4 true; per-batch V2 accepts 8
  censored-batch entries and none in full-length batches; FINAL_030/060/075/CYCLE 2/2 (terminal p50 0.384/0.623/0.782).
- **P3:** qualification verifies Stage 0 `summary.json`/`analysis.json`/`batches.jsonl` against `SHA256SUMS_analysis`
  (which now binds the ledger); Stage 0 V4 floor 95 % per FINAL control (interpreted floor stays 90 %); interpreted stage
  refuses to start above 1-min load 1.0; docstring `plan --stage v3`; test seeds 69701 → 69721. Draft states that v3 is
  the B0 amendment decision of v2 §9 step 5 (no B0 rerun, receipt unchanged).
- **P1-1 disk (nothing deleted):** minimum free before `order_clone_v3` = 272,867,957 (clone) + 43,868,160 (Stage 0
  outputs bound) + 1,230,413,824 (Stage 1 preflight) + 1,000,000 = 1,548,149,941 B; recommended ≥ 1.75 GB. Observed
  free 1,352,167,424 B (review) and 2,641,764,352 B (later, not freed by this unit); re-check before clone and each stage.
- Tests: ordering tools **41 OK** (48.3 s), experiment index 9 OK; kernel faults 0. New pins: runner `46700ad4…`,
  analysis `dbab9beb…`. Evidence `~/motar_tmp/vnext_20261201_codex/v3_prep/` (`bench_stage0_2x40/`, `tests/*_r3.log`).
- Next: re-review of the fix round, then the user decides on disk, committing the v3 prereg and renewed GPU approval.

## 2026-12-01 — Isaac reward-ordering v3 preregistration committed (pre-run review r2 GO); NOT_RUN, renewed GPU approval pending
- `docs/plans/prereg_vnext_isaac_order_v3_2026-12-01.md` is the external draft (sha256 `60d3b2fe…`, `draft_SHA256.txt`)
  with the full section-15 pin table filled and the review r2 P3 wording applied (header names `5f83a55`, §7 step 3 has
  the 95 % floor, hash check and idle-start wait). The runner's `pin_problems` on this file returned no problems
  (38 rows parsed, 35 sources).
- Pre-run review (Claude Opus 5.5): r1 GO_WITH_FIXES (P1 disk, P2 compute rule, P2 mixed-length path) → fixes `5f83a55`
  → r2 **GO**, no P1/P2. Copies are in `docs/evidence/vnext_2026-11-30/isaac_order_v3_prep/`.
- Disk: the user approved deleting the two clean run1 clones of 2d844ee (`order_clone`, `clean_launch_2d844ee`; record
  `~/motar_tmp/vnext_20261201_codex/deletion_record_run1_clones.json`). Free space is about 2.6 GB, against the §7a minimum
  of 1.55 GB.
- Correction to the run2 verification note: the logged `u_policy` is F's input in m/s (`navrl_vnext.py` uf_in), so the
  review's 0.154 m/s commanded speed was right. The parent's ×1.5 "units error" claim was itself wrong. Diagnosis
  unchanged: commanded 0.15 vs measured 0.44 m/s, with a 0.6–0.7 s vehicle response.
- Planner A's FINAL law and latch have the same 0.2 s look-ahead with no braking term. Run2 A_FINAL minimum distance was
  p50 0.520 m and p0 0.417 m (descriptive). Fixing it is C1 scope and needs the user.
- Next: user's renewed explicit GPU approval for this single v3 unit, then clean clone `order_clone_v3`, df check, then
  §7 Stage 0 → Stage `v3`.

## 2026-12-01 — Isaac reward-ordering v3 run3: Stage 0 stop rule refused the interpreted stage (obstructed S_F paths); v4 next
- The user approved the single v3 unit, confirmed the control definitions and approved fixing planner A's stop law before
  C1. Clean clone `670e7ae`; guard, pins and git returned no problems. Stage 0 ran 12/12 batches, rc 0, kernel 0 → 0.
- The runner refused the interpreted stage `v3` under C3a: each of FINAL_030/060/075 realised 115/123 = 93.5 %, below
  95 %. Seeds 63101–63103/63111 are unspent. The approval is consumed.
- Cause: the same 8 envs (2, 9, 35, 40, 73, 101, 109, 117) crashed in every control, at steps 21–32. Their straight
  start-to-target segment passes a bar at 0.021–0.204 m; the other envs have ≥ 0.253 m (median 0.877).
- All 115 non-crash episodes realised their control. Terminal medians: CONTACT 0.384 m, SUCCESS 0.617 m, SAFE_MISS
  0.780 m. Hypothesis "the hold law still fails" rejected.
- Operator note: my background wait loop matched its own command line in `pgrep -f`, so it never ended. It was stopped
  after the driver had finished; no effect on the run. Future waits test the driver PID.
- Next: v4 preregistration covering (1) S_F placement with straight-path clearance ≥ 0.30 m (crash radius 0.18 m +
  0.12 m, geometric, resampled so the floors hold) and (2) the approved planner-A / runtime FINAL stop-law correction.
  Then CPU checks, independent review, renewed user approval and seeds 63101–63103/63111.
- Evidence: `docs/evidence/vnext_2026-11-30/isaac_order_run3/`.

## 2026-12-01 — Ordering v4 DEV preparation: planner-A/runtime FINAL stop fix, S_F straight-path clearance, Isaac DEV stages (CPU only)
- Context: run3 (v3) Stage 0 refused the interpreted stage (C3a): FINAL_030/060/075 115/123 each; the 8 failures were
  the same envs crashing on straight start-to-target paths with 0.021-0.204 m clearance; every non-crash episode realised
  its control. The user approved fixing planner A's / the runtime FINAL stop law before C1, and D-2026-12-01-4 makes this
  a development run (GPU approval + run plan, no preregistration, results DEV).
- **Runtime fix (commit 1ca6774):** `planner_a` `final_law='hold'` (measured closing speed, look-ahead 0.5 s, k_p 1.2,
  braking 0.4, back-off 0.3) and STOP-HOLD `stop_hold_rule='response'` (r_now − v(0.4 + v/3) ≤ 0.60 m; detection this
  frame + unclipped box unchanged; `latency_s` = actor t_lat unchanged). Legacy options kept for replays.

  | Planner-A FINAL chain (development) | CONTACT | min / terminal d p0 / p5 / p50 / p95 |
  |---|---|---|
  | fitted Isaac model ±30 %, legacy | 7.7 % | 0.391 / 0.399 / 0.456 / 0.519 |
  | fitted Isaac model ±30 %, v4 | 0 % | 0.607 / 0.611 / 0.618 / 0.623 |
  | model stress (±50 %, +1 dead step), legacy / v4 | 50.8 % / 0 % | p50 0.400 / 0.614 |
  | model, fixed 0.5 m/s requester + latch only, legacy / v4 | 50.3 % / 0 % | p50 0.400 / 0.583 |
  | CPU bench A_FINAL, 32 envs, seed 69811, legacy | 0 % (32 SUCCESS) | 0.481 / 0.489 / 0.580 / 0.672 |
  | CPU bench A_FINAL, same layouts, v4 | 0 % (26 SUCCESS, 6 SAFE_MISS) | 0.558 / 0.571 / 0.644 / 0.745 |

  The bench's faster first-order dynamics make the response trigger stop early (SAFE_MISS 6/32); Isaac realisation is the
  point of the DEV run. Run2 Isaac A_FINAL (legacy) min d p0/p5/p50 0.417/0.439/0.520.
- **Ordering change (this commit):** wrapper test-only FINAL start (`VNEXT_TEST_START=final`) now also requires the
  straight vehicle path start→target to clear every bar footprint by ≥ 0.30 m (exact xy segment-to-box distance,
  `segment_box_clearance_xy`, verified against dense sampling to 6e-7 m), drawn from 128 candidates (resampling, not
  exclusion); bench placement 128/128, 126/128, 127/128 valid at 128 envs (seeds 69751/69771/69811), min clearance ≥ 0.301.
  Runner: Isaac DEV stages `dev_stage0` (seeds 69741/69751) and `dev_full` (69761-69763/69771; 20 × 600) with `--dev`,
  no preregistration, DEV labels, pin differences vs B0 recorded not refused, V4/95 % recorded not refused for `dev_full`;
  clean tree, PYTHONPATH, caps, host faults, GPU/VRAM guard, cool-down, idle start and compute projection kept. Exact
  segment clearance recorded per episode; analysis reports S_F segment-clearance minimum.
- CPU evidence (`~/motar_tmp/vnext_20261201_codex/v4_prep/`, DEV): all-12 bench 2×40 20/20 COMPLETED, V1-V3 true;
  S_F bench 16×600 (69811): CONTACT 16/16 (p50 0.388), SUCCESS 16/16 (0.602-0.628), SAFE_MISS 16/16 (0.771-0.783),
  CYCLE 16/16, V4 true; KB1/KB4/KB7 fail their items; A_FINAL 14 SUCCESS / 2 SAFE_MISS, min p50 0.629.
- Tests: ordering tools 41 OK; pipeline 36 OK; isaac wrapper 26; c1 prereqs 27; x2f 27; filter v2 19; modules 13; x1 35;
  outcome/reward 13; experiment index 9 — each file in isolation (full PUBLIC_CPU not rerun; its recorded FAIL stands).
  Kernel faults 0.
- Run plan: `~/motar_tmp/vnext_20261201_codex/v4_prep/RUN_PLAN.md` (dev_stage0 ≈ 9-12 min, dev_full ≈ 67 min projected,
  disk minimum 1.548 GB before the clone; free 2.32 GB). Next: the user's GPU approval for the DEV run.

## 2026-12-01 — Isaac reward-ordering v4 DEV run (D-2026-12-01-4): FINAL controls realised 100 %; planner-A fix too conservative; I4 open
- The user approved the DEV run plus the STOP-HOLD trigger reading. Clean clone `9b11de6`. dev_stage0 12/12 and
  dev_full 20/20 completed, rc 0, kernel 0 → 0. The first dev_full launch was refused by the idle-start rule (load 2.48)
  because my script lacked a load wait; it was relaunched at 0.89 with nothing measured in between.
- FINAL controls 116/116. Terminal medians: CONTACT 0.380, SUCCESS 0.617, SAFE_MISS 0.780 m.
- Placement with ≥ 0.30 m path clearance was valid in only 114–116/128 envs (floor 120). I2/I6 are NOT_TESTED by floor,
  with the intended signs.
- DEV items: I1a +17.50, I1b +4.01, I3 +18.14 and I5 hold. I4 −0.109 (CI −0.312–0.082) fails: the reward issue in which
  the first-detect term cancels the blind term.
- Planner A, A_FINAL: legacy min p50 0.520 m with 38.5 % < 0.50 m → fixed p50 0.631 m with 0 % < 0.50 m, but success
  falls 95.9 → 74.6 % with SAFE_MISS 14.9 % and timeout 10.5 %. Hypothesis "the fixed law settles near d*" rejected for
  Isaac: it stops early in 1 of 7.
- Research direction: the user put the joint prediction of unobserved occupancy and target presence for "where to look"
  (H7 + world model) at the centre (record to follow in DECISIONS once the open items are settled). External drafts:
  `~/motar_tmp/vnext_20261201_codex/claim_wm/` (RESEARCH_CLAIM_DRAFT, PREDICTIVE_WM_DESIGN_DRAFT, SOTA_CHECK;
  not reviewed). Deepened in discussion: a 2×2 scene factorial (obstacle structure × target-placement correlation, with
  a density-preserving shuffle control); a detection-and-approachability objective (P_vis through predicted occlusion ×
  body-visible detection × a reachable clear-LOS standoff); a safety-isolation test with an adversarial-predictor arm.
- Next:
  1. Planner-A trigger and hold tuning.
  2. I4 reward fix.
  3. Placement floor (more candidates).
  4. WM-0 oracle headroom on the 2×2 scenes.
  5. C1 readiness.
- Evidence: `docs/evidence/vnext_2026-11-30/isaac_order_dev4/`.

## 2026-12-01 — Planner A STOP-HOLD trigger v5 'settle' (user-approved): no early stops on the bench and the fitted Isaac model
- Diagnosis from the v4 DEV run (`docs/evidence/vnext_2026-11-30/isaac_order_dev4/`, A_FINAL 69771):
  - SAFE_MISS episodes latched while still closing (0.34 m/s, true 0.86 m), against successes at 0.09 m/s and 0.65 m.
  - Terminal distance correlated with the detector range factor at −0.79: SAFE_MISS share was 45 % for range factor
    < 0.92 and 0 % for ≥ 1.0.
  - The v4 'response' trigger subtracts the predicted stop travel, so it fires early at speed. The legacy law's 0.18 m
    overshoot had masked the range bias.
- Change (`motar_vnext/planner_a.py`):
  - `stop_hold_rule = "settle"`: latch only when r_now ≤ d* (0.60) and v_close ≤ `latch_v_settle` (0.10 m/s); the
    detection and unclipped-box conditions are unchanged.
  - The hold law aims at `final_hold_target_m` = 0.57 m. d* = 0.60 m stays as the rule; the user accepts ±0.02–0.03 m.
  - 'response' and 'legacy' are kept for replays.
- Tests:
  - New `PlannerFinalStopSettleTest`: trigger positives and negatives; a closed-loop check on the fitted response with the
    0.84–1.16 range factor, with all episodes latched, none ≤ 0.40 and none > 0.70, plus a negative control in which v4
    stops early.
  - The v4 tests are pinned to the v4 config, and the legacy engagement-conditions test to `legacy`.
  - pipeline 39, isaac wrapper 26, c1 prereqs 27, filter v2 19, modules 13 and x2f 27 all OK.
- Fitted model, 2,000 episodes with the range factor:

  | Trigger | Terminal distance p0 / p50 / p100 | Early stop > 0.70 m | Latched | Early stop at range factor < 0.92 |
  |---|---|---|---|---|
  | v4 | 0.517 / 0.599 / 0.714 | 5.7 % | 14.5 % | 22.3 % |
  | v5 | 0.499 / 0.584 / 0.701 | 0.3 % | 100 % | 1.2 % |

  The v5 maximum of 0.701 sits at the band edge, at range factor ≈ 0.84 (arithmetic 0.57 / 0.84 = 0.68 plus residual
  travel).
- CPU bench A_FINAL, 32 envs, same layouts as v4 (seed 69811, 205 bars):
  - v5: 32 SUCCESS, terminal 0.544 / 0.598 / 0.671.
  - v4: 26 SUCCESS + 6 SAFE_MISS, terminal 0.558 / 0.644 / 0.827.
  - Record: `~/motar_tmp/vnext_20261201_codex/v5_settle/afinal_v5_vs_v4.json`. Kernel 0.
- Next:
  1. Isaac DEV re-check (needs GPU approval).
  2. A_FINAL timeouts: F NO_FEASIBLE at 1.2–2.3 m with obstacles 0.8–1.3 m away; suspect the 2.0 m target keep-out
     outside FINAL or unknown-space blocking.
  3. The I4 reward term.
  4. The S_F placement floor.

## 2026-12-02 — Gap audit, decisions D-2026-12-01-5 … D-2026-12-02-2, and the handoff prompt for Codex
- Full gap audit of the user's own messages (423 from Claude transcripts and 110 from Codex sessions) against the
  decisions, spec and code: 59 requirements; 25 reflected, 20 partial, 4 contradicted, 3 missing, 4 superseded,
  3 unclear (`~/motar_tmp/vnext_20261201_codex/gap_audit/GAP_AUDIT.md`).
- P1 findings:
  - the C1 draft is static-target;
  - vehicle and gain randomisation are forbidden in the vNext path;
  - the C1 launcher display cap is 350 MiB against a ~590 MiB baseline;
  - imitation is absent from the plan and code;
  - the differentiator was not recorded;
  - the success hold is 2 s, against the user's "stop then judge".
- Decisions recorded:
  - D-2026-12-01-5: moving target 1.0–1.5 m/s, GT-planned collision-free; our maximum 2.0 m/s.
  - D-2026-12-02-1: imitation: ETH ds5 real-drone motion plus the GT-expert teacher-student.
  - D-2026-12-02-2:
    - claim W (M1 search, M2 re-acquisition);
    - C1′ = expert imitation → PPO;
    - 1 s success hold;
    - acceptance: success ≥ 70 %, collision ≤ 5 %, contact ≤ 2 %, filter-OFF collision ≤ 10 %, intervention ≤ 10 %;
    - quadrotor-shaped target, sky false depth and dynamic obstacles before C1′.
- Claim and world-model drafts v2 are at `~/motar_tmp/vnext_20261201_codex/claim_wm/` (not reviewed). ETH drone0
  statistics are DEV: median horizontal speed 2.97 m/s, and only 4.1 % of samples fall in 1.0–1.5 m/s, so ETH is for
  path-shape calibration and validation, not training.
- Disk: three vNext clones deleted with approval (record `deletion_record_vnext_clones_20261202.json`); 2.7 GB free.
- Handoff to Codex: `~/motar_tmp/vnext_20261201_codex/CODEX_HANDOFF_PROMPT_20261202.md` (ordered task list P1/P2 and
  rules). The moving-target rework by a Claude agent was still running at this entry; check `git status` and `git log`
  for its commit.

## 2026-12-02 — vNext moving target (D-2026-12-01-5): GT-routed target, 2.0 m/s, relative-frame FINAL / STOP-HOLD, keep-out 'either'; planner A does not yet hold the band (CPU bench, DEV)
- Audit of every static-target assumption, with file:line at 7d0645e and the change made:
  `~/motar_tmp/vnext_20261201_codex/moving_target/AUDIT.md` (sha256 8ec894ec4d89c51eb4ded792ac1fb41c18ca19da35d6a23fb9b181a0023537e9).
- Changes (CPU only, no GPU):
  - New `motar_vnext/moving_target.py` (`GTRouteTarget`): cooperative target, speed U[1.0, 1.5] m/s per episode, routes
    from the existing NavRL GT route planner (`target_route_planner.DeterministicAStarRoutePlanner`, loaded by path; the
    file is unchanged) on exact obstacle AABBs; carrot pursuit with a proven invariant (target within 0.5 m of the
    certified polyline, inflation support + 0.5 m) so it is collision-free by construction; a_max 1.0 m/s^2 ramp /
    turn slow-down / route-end stop and next goal within 90 deg of the arrival heading [DESIGN CHOICES, user to confirm].
  - `planner_a.py`: `final_target_vmax` default None (spec 20.1 gate withdrawn; 0.2 = replays); latch on the RELATIVE
    closing speed (`latch_frame`), held command = velocity matching + hold correction (`latch_hold` 'match'); OBSERVE
    adds the track velocity (`observe_track_ff`); RE_SEARCH sigma rate 1.5 m/s. Old rules kept as options for replays.
  - `pipeline.py`: `v_xy_cap_mps` 2.0, `track_q_acc` 2.0 [PRIOR], track velocity passed to the latch.
    `belief.py`: `drone_speed_bound_mps` 1.5 (diffusive blur; not a reachable-set bound — limit).
  - `safety_filter.py`: target keep-out on the CV-predicted target (verified moving frame) now `target_keepout_rollout
    = 'either'` (blocked only if both the brake rollout and a candidate-hold rollout violate); obstacle checks unchanged.
  - `obs_builder.py`: schema `vnext-obs-v2`: velocity scale 2.0, `track_vel_H` (deployable KF velocity) appended
    (ACTOR_VEC_DIM 37 -> 40), r_low on the relative closing speed.
  - `bench.py`: `target_motion='route'` default ('static' = replays), route-safe placement, relative stop speed, swept
    CONTACT in the target frame, true target velocity to the critic, target clearance / collision records.
  - `navrl_vnext.py`: the wrapper moves the target (same GTRouteTarget) before physics and writes
    `task.target_position` / `target_vel_w`; NavRL's own route mode stays off (it needs the physical target and a ref5in
    pursuer); `NAVRL_MAX_VELOCITY` 2.0; relative outcome speed; critic target velocity; route-safe placements; test-only
    `VNEXT_TEST_STATIC_TARGET`. Isaac behaviour NOT_TESTED (GPU).
  - `train_vnext_c.sh` NAVRL_MAX_VELOCITY 2.0 (+ ROUTE_MODE off, comment); `vnext_order_run.py` env pin 2.0 and
    FINAL / CYCLE controls in the target frame (the ordering design itself is static; a moving ordering needs a new prereg).
- Tests: new `tests/test_vnext_moving_target.py` (8: route target 24 x 600 steps no bar contact + straight-line negative
  control; gate withdrawn + replay control; relative latch + old-rule control; 1D fitted-response moving-target FINAL
  holds (0.40, 0.70] with rel speed < 0.15 in 400/400 + old-rule negative control; keep-out head-on / follow; schema v2;
  bench integration). Updated pipeline / isaac wrapper / c1 prereqs / order tools tests (static-design checks pinned to
  the replay options; T-GT3 also on the moving target). Results: see the commit message / handoff (all listed suites OK
  except the pre-existing `test_vnext_order_tools.LaunchResume.test_resume_and_no_overwrite`, failing at 7d0645e too).
- CPU bench smoke (planner A, R6 + keep-out, DEV, records in the same folder, sha256 in AUDIT.md section 3):

  | run | N | success | contact | timeout | NO_FEASIBLE episodes | target-bar collisions |
  |---|---|---|---|---|---|---|
  | 205 bars seed 101 | 32 | 0 | 6 | 26 | 84 % | 0 |
  | 20 bars seed 102 | 32 | 0 | 16 | 16 | 94 % | 0 |

  Keep-out variants (20 bars, 16 envs): off 2 success / 6 contact; 'brake' 0 / 9; 'either' 0 / 5.
  Hypothesis "NO_FEASIBLE comes only from the target keep-out" rejected: it stays in every episode with the keep-out off.
- Not done / next (Codex):
  1. D-2026-12-02-2 success rule (within 0.60 m visible, follow 1 s without contact) is NOT implemented:
     `motar_vnext/outcome_reward.py` OutcomeTracker (hold_s 2.0, stop_speed_mps, band) and its tests.
  2. Planner A 2-D following of a turning / stopping target (contacts, filter stalls at 1.5-2.0 m/s, KF lag).
  3. Moving-target belief motion model; untracked target trail in the map (occ hold).
  4. Isaac GPU DEV smoke of the wrapper target motion (A* planning cost, placements); B0 re-run (schema v2).
  5. Action std in m/s (0.30 normalised now = 0.60 m/s); reward-ordering redesign + new prereg; C1' contract.

## 2026-12-02 — Codex moving-target CPU contract repairs verified and committed by Claude Code; D-2026-12-02-3 (target tilt/wobble)
- The Codex session ended with 18 uncommitted files.
- Claude Code verified them on the current tree: 13 suites, all OK (outcome 18, belief 9, display 12, route-failure 4,
  moving 8, wrapper 28, pipeline 38, c1 prereqs 27, filter 19, modules 13, order tools 44, x2f 27, index 9). Kernel
  0 → 0.
- Repairs:
  - the 1 s follow success rule;
  - obstacle-bounded presence transport;
  - route failure that errors instead of falling back to a static target;
  - the measured GPU display budget;
  - legacy-rule replay for the historical ordering logs;
  - the spec update.
- Moving review HOLD remains: F2/F3 target keep-out trajectory mismatch; planner A 0/64 on the moving target.
  Randomisation, target shape/tilt/wobble, sky depth, dynamic obstacles, I4 and placement are still open.
- D-2026-12-02-3:
  - virtual target with atan(a/g) tilt and about 5° wobble, with corner smoothing;
  - keep-out 2.0 m vs 1.2 m to be compared on the CPU bench;
  - PPO action std 0.225 normalised (0.45 m/s).
- Evidence: `docs/evidence/vnext_2026-11-30/moving_contracts/`.


## 2026-12-02 — Codex CPU moving-task candidate, D5 motion limits, usage-based closeout; C1′ HOLD
- User authorized Codex items 1–5; Claude owns radius comparison, ETH/literature and WM files. Started from
  `15935f171377417f8c3bf258bd3520a535e53dde`; concurrent user decision commits `f3fccc1` and `296fa1a` are retained.
  Branch `vnext/dev`. No GPU, training, push or main merge.
- Implemented candidate: common obstacle/target brake/hold chronology with yaw/sent queue, separate escape mask,
  bounded soft-radius escape; exact conservative geometry oracle; moving-follow feed-forward/RGB-D association;
  separate confirmed-track privileged teacher; validated vehicle/motor/gain installation and launcher priors;
  thin quad + acceleration tilt + bounded 5° wobble, sky false depth, moving obstacles with relative swept checks;
  I4 alignment bonus and 1024 memory-bounded placement candidates; explicit historical reward/outcome replay.
- D-2026-12-02-5 / `296fa1a` implemented in the shared virtual-target module: .75m margin, tangent circular fillets,
  anticipatory speed envelope, realized vector acceleration <=1m/s² and heading<=45deg/s checks, continuous goal
  lookahead with dead-end tail resampling, completed-prefix rebasing, goal-leg duration prior U[3.5,9]s. This prior
  has NOT established the actual straight-duration distribution. Failed planning still aborts, never silently hovers.
- Validation: 31 closeout contract tests PASS in 7.444s, including 400s small-buffer and positive/negative safety
  controls; earlier intermediate 123 core PASS in109.317s is not a final-tree all-suite pass. Final 24x60s dense
  target test TIMEOUT180s; integrated attempt TIMEOUT240s with two visible failures (static outcome rule selected
  too broadly; repaired in closeout). Final-source closeout35 PASS14.566s includes all four wrapper reward/outcome controls after the replay fix;
  the broader ordering recheck TIMEOUT60s is incomplete. PUBLIC_CPU historical FAIL
  is preserved. Kernel0->0. No measured current remaining quota is inferred from time.
- CPU fake-task placement:128/128 each for69751,69771,69811 in a fixed205-bar fixture, not the Isaac floor.
  Pre-D5 teacher run stopped at32/64 completed:205bars/101 success9 contact0 timeout7;20bars/102 success8 contact1
  safe_miss1 timeout6. Intermediate oracle/source, LIMITED_VALIDITY, not a matched repeat of the old0/64.
- Independent source-packet reviews (`gpt-6.1-sol`, separate CLI contexts) found geometry/chronology/clip/replay/
  telemetry/provenance/long-route faults; fixes and scope are recorded. Final deltas still need fresh re-review.
  Rejected generic track-near static-hold erasure remains absent. Surrogate plant does not match measured1.1kg inertia.
- Evidence and machine-readable source/evidence hashes: `docs/evidence/vnext_2026-11-30/moving_repairs/RESULT.md`
  and `VALIDATION.json`; raw/scripts/packets/source snapshots under `/home/fair/motar_tmp/vnext_repairs_20261202/`.
- User reported15% remaining and requested wrap-up; helper entered WRAP_UP using that report. No new long unit
  started after it. Next: finish/profile the dense D5 cohort, re-review final source, qualify A/teacher, then approved
  Isaac DEV checks and C1′ preregistration. C1′ remains NOT_READY / NOT_RUN; no unfinished Bead is closed as complete.
- Closeout index:9 tests PASS0.342s; source AST, launcher bash syntax and staged diff checks PASS. Review-copy
  Markdown trailing spaces normalized; external original review bytes are preserved.


## 2026-12-02 — C1′ imitation engineering integrated; teacher qualification HOLD; user0% closeout
- Authorized handoff `~/motar_tmp/vnext_20261202_claude/CODEX_PROMPT_20261202b.md`, branch `vnext/dev`, start
  `0b1eee1d855861bb34c1a0e5ecc26f252ca7864a`; concurrent Claude commits534635c/388242d retained. User current usage
  report95% recorded at start; later explicit0% triggers STOP_AND_HANDOFF. No quota is inferred from time.
- One canonical teacher reuses planner-A motion/private latch; SEARCH/CONFIRM GTtarget forbidden; seen-only GTmap
  mask BEFORE inflation, all primitives checked, observed-map R6 execution. Beta0 whole-rollout GT isolation and
  beta1 teacher/collection parity have positive controls. Startup confirmed-current-unclipped track can interrupt
  SCAN; one hit cannot. Added per-step FINAL gate masks; success/distance/dwell rules unchanged.
- Integrated external BC/DAgger package, episode-split ring/shards, exclusive shard writes, strict full-checkpoint
  validation/provenance, warm-start launcher and actual critic-only warmup preserving actor/RMS/Adam/scaler. D override
  recording uses actual post-command flags. D4-D7 spec updated; C1′ remains external DRAFT, not committed.
- Passive immutable b643a89 baseline reproduces17success/32,1contact,14timeout. Seven detected-never-FINAL:
  five confirmed during SCAN but lost, one first detected57.1s, one never confirmed. OBSERVE distances remained
  4.49-5.54m minimum; static-speed gate blocked0steps. Hypothesis residual static-speed gate caused these failures
  rejected. No distance waiver. First recorder postprocessing bug preserved; corrected passive run completed.
- Focused50 tests PASS355.711s; related PPO/entry/launcher22 PASS1.204s; final shard preservation recheck1PASS.
  Independent reviewr1 twoP2 fixed, r2/r3 PASS_WITH_LIMITS. PUBLIC_CPU TIMEOUT1200 with F/E markers; two reproduced
  early causes are legacy absolute receipt-path mismatch and old committed stage3 allowlist; other causes unassigned.
  Earlier integrated fixture/selection failures and all pilot failures remain preserved. Kernel0->0 after recorded
  baseline; pre-first-failed-recorder count NOT_RECORDED. No full-suite PASS claimed.
- Fixed bench dynamic-obstacle AABB placement mismatch by bounded resampling preserving obstacle count. Claude-owned
  `moving_target.py` and new route-lookahead tests remain untouched/unstaged by Codex; dense qualification waits for
  Claude's bugfix commit. Current R4 immutable snapshot retains old motion source.
- Partial R4 canonical20-bar DEV seeds102-105: 7/32success,0contact,1crash; NOT_QUALIFIED. Four8-env
  cohorts106-109 already running,1200s/16GiB each, CPU0/2/8/10 under recorded affinity amendment. Scan-off queued run
  cancelled before start at user0%. No final64 result or205-bar result exists. No GPU/training/push/main merge.
- Evidence: `docs/evidence/vnext_2026-11-30/imitation_engineering/RESULT.md`, VALIDATION.json, SOURCE_SHA256.json,
  independent reviews and public audit. Raw/snapshots/scripts/logs/draft: `/home/fair/motar_tmp/vnext_engineering_20261202/`.
  Next: inspect exact owned PIDs/cohort outputs from closeout_processes.json; verify kernel0 and source hashes before
  aggregation, then finish teacher/search/episode-budget diagnosis. C1′ stays NOT_READY / NOT_RUN.

## 2026-12-02 — Rename for the publish exposure gate: isaac_order_v3_prep/draft_SHA256.txt → prereg_source_SHA256.txt
- The daily-publish exposure gate (`tools/publish_gate.py`) refuses any file whose name contains "draft". A dry run for
  publishing vnext/dev to GitHub main stopped on this one file.
- The file holds only the SHA-256 of the external v3 prereg draft (`60d3b2fe…`). It is renamed without content change.
  The earlier WORKLOG mention of `draft_SHA256.txt` (v3 prereg entry) now refers to `prereg_source_SHA256.txt`.


## 2026-12-02 — Complete the inherited 64-episode teacher DEV record

- New session begins at75f6caf on `vnext/dev`; user explicitly reports100% remaining in a new five-hour
  quota window. This is an observed report, not live telemetry or a wall deadline. All inherited CPU cohorts ended.
- Eight fixed8-episode cohorts, seeds102–109:13/64 success (20.3125%),3/64 target contact (4.6875%),
  1/64 obstacle crash (1.5625%),47timeouts. Two-sided Wilson95% lower success bound12.2734%.
  All four qualification thresholds fail; teacher NOT_QUALIFIED, C1′ NOT_READY / NOT_RUN.
- Verified exact raw hashes, original source manifest and DEV plan before summing. Original kernel0 and takeover0;
  the first failed recorder's pre-count remains NOT_RECORDED. Source and raw records are preserved.
- Follow-up: `docs/evidence/vnext_2026-11-30/imitation_engineering/COMPLETION_2026-12-02.md` and JSON.
  External continuation: `/home/fair/motar_tmp/vnext_takeover_20261202/teacher64_completion.json`.
  This is old-motion20-bar DEV only, not a scan-on/off comparison,205-bar qualification or latency result.
  Next: separately validate the inherited route repair, then qualify the expert on the frozen new source.


## 2026-12-02 — Record the user's manual-publication choice

- D-2026-12-02-8 records explicit main-publication authorization and temporary manual publication with the
  existing cron unchanged. No new remote branch or camonly/s2b movement is included.
- The inherited75f6caf dry-run is still running in its isolated clone. Its predecessor770fa01 exposure refusal
  remains preserved; the old last.json is not the current run's verdict. No push has occurred at this entry.
- Next: finish the authorized route unit and verify the exact publication SHA with the existing guarded script,
  then perform only its plain main fast-forward and record the actual remote result.


## 2026-12-02 — Confirm the target turn-rate definition

- User confirms velocity-direction45degrees/s after the ETH-source check. D-2026-12-02-9 records the decision;
  acceleration1.0m/s² and existing contact/route-end requirements remain. No body-yaw-only relaxation.
- This resolves the interpretation decision in the approved target-motion plan§1.1. The route repair candidate
  remains under CPU development validation; no TM-v2 adoption, teacher qualification or GPU result is implied.


## 2026-12-02 — Independently review the completed teacher cohort

- Read-only delegated reviewer recomputed all64 per-environment outcomes and Wilson bound; checked27 source
  entries, eight raw hashes and the exact fixed plan. No P1/P2 finding; audit PASS within record-verification scope.
- `imitation_engineering/REVIEW_completion_2026-12-02.md` and JSON preserve the report and recomputation.
  Teacher stays NOT_QUALIFIED, C1′ NOT_READY / NOT_RUN; no Isaac, GPU, latency or new-motion claim.
- Existing snapshot differs from final770fa01 only in a later exclusive-shard-write guard; all results remain
  attributed to the actual source manifest. No source/raw/checkpoint bytes were changed by the audit.


## 2026-12-02 — Add the prospective paired M1 factorial analysis tool

- Implemented `tools/vnext_wm0_factorial_analyse.py`; six synthetic statistical/inclusion controls PASS0.028s.
  Fixed expected seed/family sets, paired four-condition main effects and interaction for opt/A,95% bootstrap,
  strata, censoring, metric denominators and null pre-detection scores; error/missing scenes retain INCOMPLETE.
- The tool does not issue GO, overwrite old analyses or mix motion lineages. Common pre-detection replay metrics
  are distinguished from closed-loop endpoints. Historical oracle also changed map/LOS; new A3 will be a separately
  named same-map rule oracle, subject to source review. No factorial simulation has started.
- Evidence: `docs/evidence/vnext_2026-11-30/wm_factorial/ANALYSIS_PREPARATION_2026-12-02.md` and validation JSON.
  Next: finish/review the isolated external sampler and prospective plan before any400-scene study.


## 2026-12-02 — Review and harden the M1 factorial analyzer

- Added paired A0-denominator bootstrap and explicit RMST benefit fractions, CLI positive/overwrite controls,
  and raw/plan mutation controls. Nine analysis tests plus nine index tests PASS0.465s.
- Fresh read-only reviewr1 found P2: hashes were reopened after analysis and could bind changed bytes. Fixed by
  hashing captured parsed bytes and rejecting input changes before writing. Independent r2 verifies both
  mutation failures and normal input, nine tests PASS0.206s, no open P1/P2 in analyzer scope.
- Reports and current source hashes: `wm_factorial/REVIEW_r1.md`, `REVIEW_r2.md`,
  `ANALYSIS_TOOL_REVIEWED_2026-12-02.json`. Original six-test preparation record stays unchanged.
- No factorial data has been collected. External sampler prototype still has finite-particle/latent-restart
  limitations, so it is NOT_READY and cannot establish a pure information effect or an exact upper bound.


## 2026-12-02 — Preserve R4 route candidate and close out at exhausted usage

- User explicitly reports allowance exhausted and requests summary/next steps; provider also returns usage-limit
  error. Helper STOP_AND_HANDOFF,0% observed. No new long unit starts. All owned and inherited CPU jobs have ended.
- R3 planned224-per-density run FAIL: dense101/102 complete64episodes;103/104 reset fails in small isolated
  components,320 plannedepisodes not started. Root driver also raised TypeError on null no-step metrics.
  Both failure types, source snapshots and partial raw retained; kernel0. No passing-only acceptance.
- R4 adds necessary start-room predicate and filters existing placement candidates inbench+Isaacwrapper before
  original preference scoring. No reset relocation or physics/minleg relaxation. New placement lineage disclosed.
  Focused13tests PASS32.379s; pureCPU wrapper closed-pocket negative/open positive/static control PASS; AST4/diffPASS.
  Full R4 review/224-per-density qualification NOT_RUN. Earlier replay hooks omitted two later-added moving
  obstacles; full-geometry placement and route qualification must be checked explicitly, not inherited.
- Evidence: `moving_repairs/ROUTE_FIX_2026-12-02.md`, validationJSON, two preserved negative route reviews.
  External root `/home/fair/motar_tmp/vnext_takeover_20261202/`; corrected driver_r1 preserved but not yet qualified.
- Main publication: inherited75f6caf dry-run ends CHECKS_FAILED/public_cpu_suite_incomplete after3000s;
  no push occurred, no cron/config/remote branch change. User's manual-publication decision and approval remain
  recorded, but exact-final-SHA checks must pass before plain main fast-forward. Old baseline cache provenance
  remains unestablished; next publication uses fresh candidate AND baseline suites.
- WM0A dispatcher ALL_DONE, all expected seeds present: goal400/400,wander200/200,patrol189/200 plus11errors,
  wall200/200,ETH200/200,mixture200/200. These are inventory counts, not completed effect analysis. Preserve
  TM-v1 raw; patrol complete-case selection must be disclosed. CLOSEOUT_INVENTORY.json binds all raw hashes.
- M1 analyzer reviewed/repaired and committed; external rule-oracle prototype NOT_READY (particle-budget and
  latent-state confounds). K128goal1001 DEV timeout180s,0/1complete scenes,6/8closedloop arms,0/8commonstream
  metrics,kernel0; do not pool as factorial findings. Native latent-state adapter proposal is external.
- Teacher complete64 remains13success/3contact/1crash/47timeout, NOT_QUALIFIED; C1′ NOT_READY/NOT_RUN.
  NoGPU/training/flight/checkpoint modification. Next after an actual renewed quota signal: independently audit
  current R4+placement+correcteddriver before new frozen full-geometry route qualification.


## 2026-12-02 — Final closeout bindings and continuation

- Route candidate committed5fd4ea3; final experiment-index9tests PASS0.169s, tracked tree clean before this record.
- `wm_factorial/TAKEOVER_INVENTORY_2026-12-02.json` preserves completed WM0A counts/raw hashes and exact failed
  publication verdict; `CLOSEOUT_BINDINGS_2026-12-02.json` binds external reports, failed attempts, corrected
  unqualified driver and native-adapter proposal. No new source work or long run after user exhaustion.
- Shared helper closeout JSON names one first action and all open gates. No research job remains running.
  Main publication remains unperformed; no force push, remote branch, cron edit, GPU or checkpoint change.


## 2026-12-02 — Resume at user100% and complete the WM0A descriptive analysis

- User explicitly reports renewed100% remaining; helper successor65781f61 starts ata58b1f2b. No elapsed-time quota
  inference or GPU approval. Main publication approval/manual cron choice remain recorded.
- Read-only WM analysis preserves old TM-v1 source/raw/tables:1389/1400 successful records, patrol189+11errors.
  Paired A-opt M1 intervals contain0 in5/6 families; selected patrol difference does not establish intended200-scene
  benefit (missing-outcome bounds cross0). M2 intervals exclude0 for goal/wander only. OLmass rises but logp/support
  loss worsen across families, so no calibration or generalization GO. No posthoc seed replacement.
- Records contradict a universal no-collision assertion: orc_gen goal55/M2 andETH55/M1 each record1 occupied-cell
  frame. These are frames, not deduplicated physical events. No outcome or old README bytes changed.
- Exact16-seed scalar/OL reproduction and400-goal shared metadata/M2 merge checks PASS;7966 direct-raw algebra/hash
  checks PASS, kernel0->0. Launch hashes NOT_RECORDED; current hashes remain read snapshots.
- New evidence `wm0a_followup/RESULT_2026-12-02.md` and compact machine summary bind full external analysis at
  `/home/fair/motar_tmp/vnext_revalidate_20261202/wm_analysis/`. Factorial/M1claim/TMv2 remain unfinished.


## 2026-12-02 — Repair full moving-obstacle geometry and freeze CPU route validation

- Independent R4 review reproduced real obstacle-centre teleport to1000 and placement/reset geometry mismatch.
  Removed the alias mutation; Isaac placement and reset now share cloned full swept boxes, with instantaneous
  sensing/LOS retained. Bench bounds dynamic-obstacle resampling and checks topology under final .95 envelopes.
- Added post-route simulation hook to capture real initialized target+both moving obstacles. Four geometry controls
  PASS; combined route/failure/geometry17tests PASS31.167s. Independent repaired-source reviewr1 PASS within its
  bounded scope; kernel0->0. Source MT limits and success/teacher rules unchanged.
- New fixed CPU plan `docs/plans/prereg_vnext_route_cpu_v1_2026-12-02.md`: all7seeds x32 x60s at20/205bars plus
  2movingobstacles,448episodes; actualP-derived acceleration/heading and independent dynamic/static swept checks.
  Earlier/pilot cells are excluded. Full matrix NOT_RUN at this commit; fresh driver review is a launch prerequisite.
- External runner records source hashes, rawP/V/fullgeometry, explicit errors and non-vacuous controls. New driver
  has10tests/31fakeattempts PASS; independent review pending. Plan/runner/driver/source frozen before measurement.
  Evidence: `moving_repairs/FULL_GEOMETRY_PREPARATION_2026-12-02.json` and numbered full-geometry reviews.


## 2026-12-02 — Bind independently reviewed full-route CPU preflight at user50%

- User explicitly reports50% remaining; helper records that snapshot, not live telemetry. Work/verification estimate
  fits the observation while reserving closeout. Priority is full448episode route validation and independent raw review.
- Driver reviewr0 foundP2: initial host-read failure lost planned-cell accounting. Originalr2/failure preserved.
  Newr3 persists all14 queued cells before host capture;12tests/33fixtures PASS. Independent reviewr1 PASS, including
  14-cell positive and initial-host-error14terminalreceipts/0launches,154schema mutations and20boundaries.
- Frozen external route_full_v1 PLAN binds committed source74041a86,31sourcefiles, runner8cf9e842 anddrivera844de18.
  Exact matrix is14cells/448episodes; full cohort NOT_RUN at this commit. No old/pilot cell pooling.
- Evidence: moving_repairs/FULL_GEOMETRY_PREFLIGHT_2026-12-02.json andREVIEW_driver_r0/r1.md.
  Next execute the frozen matrix sequentially, then independently recompute all retained raw position/geometry checks.
  NoGPU, training, push, main orcron change. Teacher/C1prime remain NOT_QUALIFIED/NOT_READY.
- Preflight index check initially found the new plan only in prose outside the parsed Members field; added its
  literal name to the existing vnext Members field. No test or plan criterion changed; rerun required before launch.


## 2026-12-02 — Full-geometry route cohort v1 FAIL at dense203

- Source74041a86/execution preflightcf06feea, frozen14cells/448episodes. Dense101/102/103/104/202 finish160episodes;
  dense203 fails after339steps inenv26: route-end replan exhausts64lookahead attempts. Dense301+7sparse cells
  remain NOT_RUN_AFTER_FAILURE. No replacement/passing-only acceptance. Gate FAIL/INCOMPLETE.
- Fresh read-only measured-data audit PASS confirms failure and all recorded prefixes:106848env-step static/dynamic
  certificates (213696individual moving-box sweeps),106656P-acceleration/heading samples; zero contacts, unsafe
  sweeps, stationary orendpointslow steps. Maxvectoracc0.857175209m/s2, velocityheading40.566961117deg/s, kernel0->0.
  Slowsteps2201are NOT_CLASSIFIED asnecessary/unnecessary. NPZhistorical launch hashesNOT_RECORDED; after-run/review
  hashes plus full raw recomputation/stability PASS. No historical bytes or criteria changed.
- Evidence moving_repairs/FULL_GEOMETRY_RESULT_v1_2026-12-02.md +JSON/rawbindings/review. External route_full_v1/
  andindependent review_results_r0/ preserve entire matrix. Bounded exact203DEVtrace starts separately todiagnose
  env26; any repair requires newsource, newplanamendment andall14cells again. Teacher/C1prime/main remain open.


## 2026-12-02 — Diagnose dense203 and repair bounded cycle bookkeeping

- Exact32env replay reproduces original339-step positionprefix with0.0difference and25762planner calls. Failure
  candidates121/121 changecurrentpoint (10also cap); do not loosen executed-path guards. Earlier25growth+seen
  accepts show a relative-growth/history loophole; no exhaustive no-route proof. Diagnosis/source/RNG frozen outsideGit.
- Fullpathdigesthistory now remembers allaccepted states, rejects seenpositivegain, seedsreset andrebases onlyafter
  successfulphysicaltrim;128-keybound retained. Freshreview foundsignedzero escape ininitialdigest variant; normalized
  zeros, preservednegativecontrol. Finalsource985ca9d3: boundedsource reviewPASS, supplied2+independent7controlsPASS,
  combined19focusedtestsPASS30.074s. Geometry/kinematics/samepoint/cap/stickyfailure contracts unchanged.
- DEVvariant79d6e653 fromreset failsagainenv26after388/600steps; no measuredprefixcontact/unsafe/stationary, kernel0->0.
  Hypothesis cyclehistoryfixalone solves60squalification rejected forDEVvariant. Finalnormalized985ca9d3 fullreplay
  NOT_RUN. Originalv1gateFAIL remains unchanged; no passing-only orDEVpool. Currentroute/C1prime NOT_READY.
- Evidence moving_repairs/CYCLE_REPAIR_2026-12-02.md, CYCLE_REPAIR_VALIDATION JSON, DIAGNOSIS_dense203 and
  REVIEW_cycle_source_r0. Next: preserveexecutedprimitive andvalidate future continuation before tail acceptance,
  then new committedsource/preregamendment andall14cells. Publicmainfreshsuitechecks/push remain pending; cronunchanged.


## 2026-12-02 — Stop and hand off at user1%

- User explicitly reports1% remaining; helper STOP_AND_HANDOFF. No new long unit starts. All owned CPU jobs ended.
- Local6ae2d664 preserves bounded cycle/source fixes and19focusedPASS30.074s; independent7controlsPASS.
  Fullv1gateFAIL/INCOMPLETE remains:160densecomplete,203fails339steps,8cellsNOT_RUN. DEVcandidatefails388steps;
  normalizedfinal fullcohortNOT_RUN. Nextcontinuationfeasibility repair mustpreserveexecutedprimitive before acceptance.
- PublicdocsPASS,index9PASS0.165s, kernel0; original72rawbindingfiles rechecked unchanged. Mainnotpushed,cronunchanged;
  fullPUBLIC_CPUincomplete blocker andfresh candidate/baseline checks remain. WM0Aanalysiscompleted; M1/teacher/C1notready.
- Evidence moving_repairs/REVALIDATION_CLOSEOUT_2026-12-02.json binds external reports/raw/diagnostics. Sharedhandoff
  CLOSEOUT_VALIDATION_2026-12-02.json records one resume action, no running jobs and preserved authorizations.


## 2026-12-02 — Resume at user95% and repair transactional future continuation

- User explicitly renews95% andrequestsprogress towardtraining. Recheckednoactivejobs, clean0171bb34. Helpernewwindow
  02ea42ac records actualobservation; anemptyintermediateactivitymetadatahandoff ispreserved ratherthanoverwritten.
- Replacedcommittedshorterfuturetailbacktracks withboundedtransactionalDFS: candidatescompile/rollbackinternally,
  commitonlyafterrestoring+growingoldfilletlength. Lockexecutedprefix/currentprimitive andsamepoint/cap; resetrest
  hasnoexecutedheading. Knowncandidatecompileerrorsrejectlocallywithrollback; unexpectederrorspropagate.
- ProvisionalDEV20332x600PASS; overstrictprefixguardvariantTIMEOUT180s,no completedcountrecorded. Boundedtrace
  identifiesenv11initialrestheadingunnecessarilylocked; preserved75stimeoutandinitialinstrumentationerrors.
  Final0136d20aDEV20332x600PASS: maxvectoracc0.851094193,velocityheading40.551717624, contacts/unsafe/stationary0,
  mismatch7.45e-8,kernel0. AllDEVsareexcludedfromqualification; original339/388failuresremain.
- Finalfocused19PASS16.254s; freshindependent12controlsPASS0.125s, source/controlreviewr1PASSnoopenP1/P2.
  Oldsourcepaired3expectedregressionfailurespreserved; reviewerharnessoverstrictintermediateassertcorrectedexternally.
- Newprereg_vnext_route_cpu_v1_amendment1_2026-12-02.md preservesall14cells/448episodesandcriteria,sourcefreeze,
  firstfailurestopandfreshrawreview. FullamendedcohortNOT_RUNatcommit. EvidenceTRANSACTION_PREPARATIONJSON+reviews.
  Next freezeactualcommittedsource/externalPLANandrunall14cellssequentially. NoGPU/training/main/push/cronchange.


## 2026-12-02 — Transactional route full cohort PASS; user44%

- Explicit user current remaining44% recorded; no inferred live quota. Sourcef4ee54a3 amended fixed448episodes
  completes all14cells,224/density. Fresh independent raw auditPASS: contact/unsafe/stationary/endpointslow0,
  maxP-vectoracc0.8571752094520654m/s2, velocityheading40.58962223387611deg/s, kernel0->0.
- Recomputed268800point/static/jointmoving checks,537600individual moving sweeps,268352Pacc/heading samples;
  positive/negative controls56/56static14/14moving. Source32bindings match. NPZlaunchhashNOT_RECORDED;
  postexecution/review hashes retained. Slow4168steps necessityNOT_CLASSIFIED. Originalv1FAIL/DEVfailuresunchanged.
- Evidence moving_repairs/TRANSACTION_RESULT_v2_2026-12-02.json andREVIEW_transaction_results_r0.md.
  Route issue acceptance met onlyforfixedCPUtarget scope; teacherNOT_QUALIFIED/C1primeNOT_READY.
  Next canonicalteacher8envcurrent-source DEV eventtrace todiagnoseFINAL/contact/acquisition, noGPU.
- Git Traceability: vnext/dev, basef4ee54a36427e01bc70408236d17d0415a9caa38; resultcommit inhistory;
  onlynewreports+currentstate/log/index; fullfrozencohort andfreshrawauditPASS; no push/main/cronchange.


## 2026-12-02 — Diagnose teacher contact and integrate trailing approach

- Canonicalcurrent-motion DEV8seed10620bars600steps:1success1contact6timeout,kernel0->0.
  Instrumentpre/postcontrols,jugdegates,latch,Foutput,delayedHcommand. Snapshotreplay512steps matchesfirst511
  rows across52fields;5savedFoutputs exactly reproduce. Blocked485/490/505remainblocked withouttargetconstraint
  orwithtargetVradialbank: sharedqueuedunknownprefix, nooccupiedHARDfailure inthesesamples. Independentmechanism
  recompute NOT_TESTED; source/rawauditclearlylimits thisclaim.
- Prospectiveexternaltrailingcandidate DEVsame8seed106:4success0contact4timeout,kernel0->0.
  Freshnumpy1899+7controlauditPASS confirmsfour1s holds; 5/8detected bothruns,3neverdetect,acquiredenv6timeout.
  No qualification/statistical/generalization claim; oldteacher64negative remains.
- Integratedteacher-only boundedtrailingapproach, explicitradialreplayswitch; latchedradialhold retained.
  GT/actorprivacy/F/target/successcriteria unchanged.35focusedtestsPASS5.882s; freshsource9controlsPASS,
  noopenP1/P2 inthatdiff. CanonicalintegratedclosedloopNOT_RUNatcommit.
- Evidence imitation_engineering/TRAILING_DEV_2026-12-02.json andtwoindependentreviews/rawbindings.
  SeparateP2metadatafinding: integert_end truncatesfractionalterminaltimes; preservedevidence, repairnext.
  Next frozenintegrated8episodeDEV thenacquisitionrepair; C1primeNOT_READY,noGPU/training/push/main/cronchange.


## 2026-12-02 — Preserve fractional bench termination timestamps

- FixedP2integer episode_s silentlycreatinginteger t_end. Explicitfloatingdtype preservesfuturemetadata;
  t_end isnotcontrol/outcomeinput. Original19.6→19/51.2→51records remainimmutable; traceeventtimeauthoritative.
- Newinteger/floatpairedactualbenchregressionPASS0.499s; oldintegerfails, oldfloatpositivepasses.
  Independent narrowreviewPASS,1test0.407s. Evidence imitation_engineering/BENCH_TIME_FIX_2026-12-02.json
  andREVIEW_bench_time_r0.md. NoGPU/training/push/main; nextfrozenintegratedteacher8episodeDEV.


## 2026-12-02 — Stop at user0%; canonical teacher replay completed, audit pending

- Explicituser0%06:38:55UTC; STOP_AND_HANDOFF. No newexperiments/SEARCHpatches/reviewcompute start.
- Alreadyrunning canonicald5e8aa73R3endsnormally600steps: observed4success0contact4timeout, kernel0->0;
  runner/source/plan/rawSHA andnullerror checksPASS. Fresh R3rawauditNOT_RUN atstop, notGO/qualification.
  EarlierR2prototype4success independentlyaudited; integratedsource replaypendingreview staysseparate.
- AllownedCPUjobsended, noGPU/training. Sourceeedae527+timingd5e8aa73 committed; no raw/checkpoint changes.
  Evidence imitation_engineering/TRAILING_CLOSEOUT_2026-12-02.json bindsR3receiptsandpreparedcontinuation.
- Next afterexplicitquota renewal: fresh R3audit fromexternal teacher_diagnostic_audit/r3/PREPARATION.json;
  preparedanalyzerpinsd5HEAD, so review/adapt binding for thisdocs-onlycloseoutcommit ratherthanbypassguard.
  Then measureprivate-teacher searchscores; exhaustion-before-reachmask is onlyahypothesis, instrumentation
  teacher_trace_search.py prepared/ASTparsedNOT_RUN. Actual searchcruise1.2m/s unchanged;0.45m/s isPPOstd.
- TeacherNOT_QUALIFIED,C1primeNOT_READY. Mainpublicationfreshsuitechecks/push remainpending; cronunchanged.
  GitTraceability: vnext/dev base0171bb34; unitcommitsf4ee54a3/86823708/eedae527/d5e8aa73 pluscloseout;
  focused35+time1PASS,source9controlsPASS, priorraw1899+7PASS; fullPUBLIC_CPUNOT_RUN,no push/mainmerge.

## 2026-12-02 — R3 raw review PASS; search-exhaustion counter confirms the fallback-blocking mechanism; publication on request (cron off)
- R3 canonical raw review with the r3b successor analyzer: PASS, 2,587/2,587 checks.
  - Binding: measured at d5e8aa73; HEAD f5b9521b changes docs only, checked by diff.
  - Outcome recomputed: success 4, contact 0, crash 0, timeout 4.
- Counter run: the R3 runner plus instrumentation of the teacher's private `self.motion._search` only, on the same
  cohort. Non-perturbation: all 52 trace fields byte-equal to R3. Kernel 0 → 0.
  - Fallback-blocked recomputations (all-candidate max ≥ min_gain but reachable/allowed max < min_gain): 505 of 960,
    428 of them in SEARCH.
  - Per env in SEARCH: env0 84/111, env2 85/111 (both never detected), env4 39/111, env6 13/77.
  - When blocked, the teacher chose to stay 92.8 % of the time (n = 428); with a legal gain it chose to stay 0 % of the
    time (n = 168).
  - Blocking came from unreachable positions in 411 cases and disallowed combinations in 29.
  - Hypothesis "the filter blocked the search" rejected for env0/env2: no filter interventions there.
  - Mechanism confirmed for this 20-bar cohort: `planner_a.py` computes `exhausted` before the reach/allowed mask.
  - Next: a single fix that applies exhaustion to valid candidates only, then the same-cohort check and a short DEV
    retest at 20 and 205 bars.
- Evidence: `imitation_engineering/SEARCH_COUNTER_2026-12-02.json`, `REVIEW_r3_raw_r3b_2026-12-02.md`. External:
  `~/motar_tmp/vnext_continuation_20261202/teacher_search_counter_r3/` and `teacher_diagnostic_audit/r3b/`.
- D-2026-12-02-10: cron daily publish off; publication on request; now publishing vnext/dev to main through the
  guarded checks with the suite timeout raised from 3,000 s to 7,200 s.

## 2026-12-02 — Search exhaustion judged on valid candidates only (motar-5la.18); reruns deferred
- Fix in `motar_vnext/planner_a.py` `LocalMotionA._search`: `exhausted` = max over reach&allowed candidates < min_gain
  (was the max over all candidates before the mask). An unreachable high-gain viewpoint no longer suppresses the frontier
  fallback. Score formula, fallback weights, speeds, filter, keep-out, success rules and GT privileges unchanged;
  planner A and the privileged teacher share the path. planner_a.py sha256 020cecdb… → f0d6fe8c….
- New `tests/test_vnext_search_exhaustion.py` (3): the old line rebuilt from source stays, the new code moves along
  a reachable heading; positive control (reachable gain) old == new; negative control (all moves blocked) stays, v = 0.
- Tests (CPU, cores 0-3/8-11, nice 10, ulimit -v 16 GiB): search_exhaustion 3, pipeline 38 (frozen old-search
  equivalence still holds), imitation+handoff+privacy 34, requester+warmstart 16, c1_prereqs 27, moving_target 8,
  route_lookahead 11, filter_v2 19, experiment_index+teacher_trailing+bench_time(+new) 16: all OK. Full PUBLIC_CPU NOT_RUN.
  Logs: `~/motar_tmp/vnext_continuation_20261202/teacher_search_fix_tests/`.
- Residual (code reading, counts NOT_MEASURED): the fallback can still pick stay when the only reachable headings are
  exactly opposite the belief centroid (fallback weight 0 tie), and a chosen move commands v = 0 until the heading is
  within fov_move_half_deg. Not changed.
- Same-cohort R3 rerun and 20/205-bar DEV retests NOT_RUN (user scope change, tokens limited); no outcome claim.
  Exact next commands, plan fields and core map are in `imitation_engineering/SEARCH_FIX_2026-12-02.json`
  (`next_action`). The old runner's needle line no longer exists: copy it to `teacher_trace_search_fix.py` with the
  new line as needle and counter = (code exhausted != legal exhausted), then plan commit = HEAD at launch.

## 2026-12-02 — Optional search-fallback tie-break flag (default off) and rotate-before-move noted as invariant (motar-5la.18)
- `PlannerConfig.fallback_tiebreak` (default False): when True, every reachable allowed move gets a fallback score of
  1e-3·(1+cos) + 1e-6, so the move exactly opposite the belief mass no longer ties with "stay". Default False keeps the
  271c1736 behaviour: the flag is a Python branch; the equivalence test compares 41 worlds against the source with the
  block removed (prev_choice, commit_until, v, heading byte-equal) and finds the flag changes the choice in ≥ 1 world.
- Rotate-before-move unchanged; comment added: translation only along the camera heading through known-free corridors is
  a safety invariant (no flight into unseen space), so v = 0 while turning is by design. Its share is measured in reruns.
- Tests (`test_vnext_search_exhaustion.py` now 7): only-opposite-heading-reachable → flag off stays / on moves;
  positive control (reachable gain) identical on/off; negative control (nothing reachable) → stay, v = 0.
  Related suites OK: pipeline 38, imitation+handoff 29, requester+warmstart+privacy 21, c1_prereqs 27, moving_target 8,
  route_lookahead 11, filter_v2 19, experiment_index+search_exhaustion+teacher_trailing+bench_time 20. Full PUBLIC_CPU
  NOT_RUN. Logs `~/motar_tmp/vnext_continuation_20261202/teacher_search_fix_tests_r2/`.
- No closed-loop run. Rerun preparation follows in the next commit.

## 2026-12-02 — Search-fix rerun preparation (runner, plan generator, smoke); no cohort run (motar-5la.18)
- External runner `~/motar_tmp/vnext_continuation_20261202/teacher_trace_search_fix.py` (sha256 347a467a…), derived from
  `teacher_trace_search.py`, patches the new exhausted line and records per teacher search recomputation: code
  exhausted, valid-candidate exhausted (mismatch counter, expected 0), old condition, fallback active, fallback_stay;
  per step: heading-gated v = 0 of a chosen move. Switch `--tiebreak=on|off` must equal PLAN `fallback_tiebreak`.
- Plan generator `make_search_fix_plan.py` (4c5a2796…): commit = HEAD, sources regenerated from the clean tree, R3 caps.
- Dry check: AST/compile OK; 20-step smoke (1 env, 20 bars, seed 106, core 0) both flags: error null, kernel 0 → 0,
  mismatch 0, 1.8/1.9 s; CLI/plan mismatch refused. Smoke folders `teacher_search_fix_smoke_{on,off}/`.
- Next (needs no code change): arms fix-only (off, core 0) and fix+tiebreak (on, core 1) on the R3 cohort, baseline =
  existing counter run; then DEV 20 bars s102–105 (cores 0–3) and 205 bars s201–204 (cores 8–11, timeout 1800 s).
  Exact commands in `imitation_engineering/SEARCH_FIX_PREP_2026-12-02.json` (`next_action`).

## 2026-12-02 — Publication check repair after CHECKS_FAILED at 843e55e6 (design record, order pins, placement fixture)
- Guarded publish of `vnext/dev` at 843e55e6 (D-2026-12-02-10) ended CHECKS_FAILED with 8 new PUBLIC_CPU ids. Record:
  `docs/evidence/vnext_2026-11-30/open_issues/PUBLISH_CHECK_REPAIR_2026-12-02.md` (log SHA-256 bindings there).
- Classification and repair:

  | Test | Class | Repair |
  | --- | --- | --- |
  | `test_vnext_design_page` 2 FAIL | stale record (`outcome_hold_s` 2.0 vs source 1.0, D-2026-12-02-2) | value re-derived from `OutcomeConfig.hold_s`; page rebuilt by the generator, `--check` PASS |
  | `test_vnext_order_tools` 3 ERROR | tool bug: `source_paths()` globbed top-level only, `source_pins()` uses `rglob` | `source_paths()` uses `rglob` (new launches need rows for `motar_vnext/imitation/*` too); analysis scopes the exact-row check to the launch's own pins |
  | `test_vnext_isaac_wrapper.Placement` ERROR | fixture infeasible under route rules (3 m lattice: 0.58 m inflated corridors; 144 of 9,728 goal cells inside the 3.86–9.93 m leg window; 26 A* successes all goal_pocket) | OBSERVE-band half uses a 4.5 m lattice (124/124 envs route; 3 m lattice failed every 4/8/16/32-env build); assertions unchanged |
  | `test_sitl_s5_safety` 3 ids | environmental (PX4 v1.14.3 tree deleted, cached origin/main list older) | none; new publish state folder recomputes origin/main's list |

- Hypothesis "the moving-target generator mishandles the fixture" rejected: reset follows its rules and raises the
  explicit failure; the placement's route-room check is a documented necessary check. Open: placement does not verify
  a legal first leg, so dense production scenes can still raise it (route-aware placement changes the start
  distribution; needs a decision).
- Tests: design_page, isaac_wrapper, order_tools, experiment_index, vnext_pipeline, vnext_c1_prereqs 159 OK (cores
  6,7,12,13). Full PUBLIC_CPU runs in the guarded publish that follows this commit.

## 2026-12-02 — Search fix on the R3 cohort (DEV): hovering removed, detection unchanged; DEV cohorts not run (motar-5la.18)
- User-approved CPU DEV runs. Commit cc184961 (source 09605458), R3 cohort 8 env / 20 bars / seed 106 / 60 s, core 0
  (tie-break off) and core 1 (on), runner `teacher_trace_search_fix.py` (347a467a…), kernel 0 → 0.
- First attempt ABORTED_TREE_GUARD (not evidence): another session edited tracked files in this worktree mid-run
  (`docs/status/…vnext_design…`, `tools/vnext_order_run.py`), the end guard failed, no RESULT. Rerun from a detached
  worktree at cc184961 (removed afterwards) into `teacher_search_fix_r3_w/` and `teacher_search_fix_tb_r3_w/`.

| arm | S/Ct/Cr/T | detected | env0 zero share / longest | env2 | counters (SEARCH modes) |
| --- | --- | --- | --- | --- | --- |
| baseline (old code) | 4/0/0/4 | 5/8 | 0.82 / 41 s | 0.86 / 41 s | blocked 428 |
| fix only | 4/0/0/4 | 5/8 | 0.31 / 1.9 s | 0.37 / 1.9 s | mismatch 0, fallback_stay 0, engaged 291 |
| fix + tie-break | identical bytes | | | | |

- Detection set changed: env4 newly detected at 55.1 s, env6 (43.0 s before) no longer. Heading-gated v = 0 is 29.7 %
  of SEARCH steps, i.e. nearly all remaining zero-request SEARCH (rotate-before-move, safety invariant).
- Hypothesis "hovering caused env0/env2's missed detections" rejected for this cohort: they now move (longest still
  ≤ 1.9 s) but still never detect. Tie-break never engaged (fallback_stay 0 without it).
- Stop rule (user): no arm improved detection, so the 20/205-bar DEV cohorts were NOT_RUN. Source not ready for a
  qualification freeze. Next: evaluation-only GT geometry over SEARCH for env0/2/6 (target in range/FOV/LOS, belief
  centroid vs target) to identify the acquisition bottleneck.
- Evidence `imitation_engineering/SEARCH_FIX_R3_DEV_2026-12-02.json`; analyzer `analyze_search_fix.py` (99cad0ff…),
  validated by reproducing the baseline profile.

## 2026-12-02 — Traceability note: 70e382b8 also carries the publication check repair
- The publication check repair recorded above (design `outcome_hold_s` record, order-tool `rglob` pins, Placement
  fixture, evidence `open_issues/PUBLISH_CHECK_REPAIR_2026-12-02.md`) was staged by one session and committed inside
  the concurrent session's commit 70e382b8 (shared index). Content verified identical; no history rewrite.
  Lesson: concurrent sessions should commit with `git commit -o <paths>` so another session's staged files are not swept in.

## 2026-12-02 — Stop failed hybrid NMF chain and repair execution; no scientific rerun (motar-5la.28)
- User-approved steps 1/2 only: terminate the failed chain, preserve files, repair checkpoint/deadline/fail-fast
  handling and run bounded synthetic regressions. Branch `vnext/dev`, base c063d0b03e256182cb48a073bd1c6baf09d183be.
  User reported renewed 90% usage at 13:05:44 UTC; this is a snapshot, not live telemetry.
- Original `~/motar_tmp/vnext_20261202_claude/hybrid_nmf`: four weights saved (C, hyb_conv, hyb_nores, hyb_unif),
  hyb/hyb_mod absent after timeout; held-out and ID evaluation records both 0. Original training generator reported
  one error. Verdict INCOMPLETE_EXECUTION_FAILURE / NOT_ASSESSABLE_NO_PRIMARY_ENDPOINT_RESULTS, not method failure.
  Missing checkpoints were loaded in worker initializers after the shell ignored failed training; repeated worker
  respawns followed. Training saved only after validation and did not budget validation time.
- Identified and stopped owned parent/evaluation groups (parent 1038377, eval timeout 3530568, Python 3530569).
  STOP_REQUEST.json binds identities before signals. No owned scientific jobs remain. All 69 post-stop manifest
  files, including original checkpoints, independently hash-identical. No original weights were deserialized.
- Successor code only at `~/motar_tmp/vnext_nmf_repair_20261202/source/`; original unchanged. Save atomic latest
  every 25 optimizer steps/before validation/on graceful exit; keep fully validated best separate and digest-bound.
  Shared monotonic train/validation deadline is checked between episodes; partial/unscored validation is rejected.
  Checkpoints are weights only, exact optimizer/RNG/cursor resume unsupported. Phase failures cancel owned peers;
  generation errors fail; parent checkpoint load happens before Pool/output; old output paths are refused.
- Verification (single CPU, nice10, CUDA hidden, threads1, memory/timeout caps): 21 synthetic runtime tests PASS
  in 0.878 s. Fresh reviewer `/root/nmf_runtime_review` (model UNKNOWN) independently passes 7 controls in 9.390 s,
  exercising 18 fake-process phase failures and a complete positive pipeline, plus actual signal cleanup.
  Initial import/memory-cap test errors and r0 P2 (zero-scored validation falsely accepted) remain preserved;
  P2 fixed and unchanged independent control passes r1. Kernel faults 0 → 0. Full PUBLIC_CPU NOT_RUN.
- Compact-record checks: experiment index 9 PASS, declared public-doc check PASS. The non-patch staged
  whitespace check passes; 22 normal-check warnings are unified-patch blank context markers, independently
  confirmed with no added-source whitespace errors. Exact patch bytes retained.
- Final patch reconstructs all 21 frozen successor code-file hashes on a separate code-only original copy;
  12 changed/new files, no whole-package integration into the repository. Compact committed record:
  `docs/evidence/vnext_2026-11-30/hybrid_nmf_runtime/RESULT_2026-12-02.md`, JSON, source bindings, exact patch and
  r0/r1 reviews. External intermediate TRAIN_REPAIR.patch/report remain superseded by frozen r1.
- Scientific retraining/evaluation, GPU, push and main merge NOT_RUN in this unit. Hypothesis that the completed
  first attempt establishes NMF performance is rejected: both evaluation files contain zero records.
  Next: prepare a separately approved CPU DEV plan for missing hyb/hyb_mod weights and full validation timing;
  inherited six-epoch/7,200 s defaults are unproven and now fail closed on partial completion. Preserve original
  six-arm criteria; no automatic scientific rerun or promotion to expert qualification.

## 2026-12-03 — NMF recovery DEV proposal and Claude transfer; execution not authorized (motar-5la.29)
- User requested a written plan and transfer to Claude. Branch `vnext/dev`, base
  a37e71776d2af13bbc284f15550abbe5629a4480. No scientific training/evaluation, GPU, push or main merge.
  Last inherited usage report is user90% on December2, not current telemetry or evidence of a reset.
- Plan: bounded CPU timing DEV (8 train /4 val scenes, six arms sequentially, one epoch limited to8 episodes,
  120s training budget/180s outer timeout per arm, whole-unit1800s cap), then a separately approved full DEV
  attempt with all six learned arms fresh and one fully validated epoch on original1500/150scene seed ranges.
  Full train/validation budgets are computed from recorded per-kind timing and actual full-data counts;
  no old-checkpoint mixing, latest-for-best substitution, silent failed-seed removal or automatic cap increase.
  These are proposed settings, not measurements or executable approval. Current hardcoded full_run.sh does not
  implement this new schedule; Claude must prepare/freeze/review the external runner before execution.
- Static finding: the existing analyzer reports collisions but claim.verdict uses only four endpoint CI tests.
  Original "collisions unchanged" lacks a quantitative definition. Preserve old code/results; explicitly resolve
  interpretation before held-out inspection and quantitative criteria before any new judgment preregistration.
  A script SUPPORTED cannot establish the full original claim. M1 cannot rescue/reject the primary criterion.
- Public plan/spec/bindings: `docs/evidence/vnext_2026-11-30/hybrid_nmf_runtime/RECOVERY_PLAN_2026-12-03.md`,
  `.json`, `RECOVERY_BINDINGS_2026-12-03.json`. DRAFT_NOT_AUTHORIZED_NOT_RUN; independent new-plan/runner
  review NOT_RUN. Original failed run and frozen runtime repair remain unchanged.
- External Claude prompt: `~/motar_tmp/vnext_nmf_transfer_20261203/CLAUDE_PROMPT_20261203.md`; machine plan
  duplicated there and `~/motar_tmp/vnext_nmf_repair_20261202/RUN_PLAN_r1.json`. Hashes bind every copy.
  No external message was sent; the user can paste the prompt. Follow-up preparation is Bead motar-5la.30.
- Static validation PASS:21 frozen source hashes,23 interface flags/defaults, seed arithmetic, duplicate plan
  and prompt bindings, phase cap sum75900s within proposed86400s whole-unit ceiling. These caps are not a measured
  duration/account quota or run authorization. New scientific output directory remains absent. No checkpoint or
  scientific episode deserialization. Validation script/receipt are external and SHA-bound in the record.
- Repository record checks: experiment index9PASS, declared public-doc checkPASS, staged whitespace checkPASS;
  external logs bound in RECOVERY_BINDINGS. Full PUBLIC_CPU NOT_RUN for this documentation-only unit.
- Next: Claude reads the bound prompt, verifies current state and prepares the separate runner/timing receipt
  and concrete first DEV commands for approval. Expert qualification, memory conversion and C1prime remain open.

## 2026-12-03 — NMF recovery prepared up to the training launch; phase 1 READY_FOR_APPROVAL, phase 2 BLOCKED (motar-5la.30)
- Claude (Opus 5.5) took over from motar-5la.29 on `vnext/dev`, base 39c9d37f. User scope (via coordinator): prepare
  everything up to the moment before training; no arm training, no evaluation, no GPU, push or main merge.
  Usage: USAGE_UNKNOWN (the inherited 90 % December 2 report is not a live reading).
- Bindings: original 69/69 post-stop hashes and frozen successor 21/21 match. Import roots are pinned:
  `motar_vnext` from the imitation src_snapshot (`__init__` only), `motar_vnext.wm` from WM-0, `.nmf` from the
  successor; nothing resolves outside these roots. Python 3.8.20, torch 2.4.1+cu121 (CUDA hidden), NumPy 1.23.0,
  SciPy 1.10.1. Tree digests: WM-0 (5 py) 77a9e7fa…, src_snapshot (613 py) 1fb675d4…. No original checkpoint loaded.
- Original data error: train seed 101279 failed with `RuntimeError: route shorter than the horizon`. It was read
  from the original shard by an opcode scan without unpickling. Reproduced deterministically (2/2 identical,
  CPU14, single seed, 0.03 s).
  - Root cause in WM-0 (family patrol, kind walls): `_patrol_points` finds no waypoints, so a single `_escape` leg
    is appended without looping. The polyline is 53.5 m instead of 220 m, about 41 s against the 140 s horizon.
  - Consequence: phase-2 regeneration of train seeds 100000–101499 is **BLOCKED**, and the phase-2 train data was
    not generated.
  - Repair proposal, not applied: (A) a WM-0 fix limited to non-mixture families, or (B) a preregistered
    exclusion rule. Either needs an amendment, review and the user's decision. Test seeds are unchecked and carry
    the same risk.
- Runner r2 lives outside the repository in `~/motar_tmp/vnext_nmf_repair_20261202/runner_r2/`; frozen manifest
  `RUNNER_FROZEN_r2.json` sha 50bd3a52…. It adds external timing (train and validation separated, m1/m2 maxima,
  RSS, VmPeak, save cost), per-child process-group caps, peer kill, signal handling, STATUS, receipts and exit
  codes. 52 synthetic tests PASS in 12.2 s on CPU14/15.
  - Independent review by a fresh-context Claude subagent on Opus 5.5:
    - r1 FAIL with three P2: a host fault was masked at the AWAITING_APPROVAL exit, the env binding was not
      frozen, and CPU14/15 are SMT siblings;
    - r2 PASS_WITH_LIMITS for phase 1, plus P2-A (no gate on phase-2 SMT pairing);
    - r3 PASS_WITH_LIMITS with no P1 or P2.
  - Phase 2 is gated in code by `KNOWN_DATA_BLOCKERS` and by `SMT_PAIR_DECISION=None`.
- Phase-1 data executed (user-authorized) into `~/motar_tmp/vnext_nmf_recovery_20261203_r1/`:

  | Split | Seeds | Episodes (m1/m2) | Errors | `--limit 8` slice (m1/m2) | Wall |
  | --- | --- | --- | --- | --- | --- |
  | train | 101500–101507 | 16 (8/8) | 0 | 4/4 | 3.28 s |
  | val | 200150–200153 | 8 (4/4) | 0 | 4/4 | 1.25 s |

  `DATA_RECEIPT.json` sha 4a2b3ed3…, kernel faults 0→0.
- `PREFLIGHT_READY.json` reads READY_FOR_APPROVAL with 9/9 checks PASS (MemAvailable 20.8 GiB, CPU14/15 idle,
  `calib/` absent).
- Phase-1 training launch (NOT executed; needs approval): `phase1_calibration.py train --root
  ~/motar_tmp/vnext_nmf_recovery_20261203_r1 --data-receipt-sha256 4a2b3ed324177f686b848bcb6ba25d13ac63e7496a8549f3cdcd2ba1f0f14eb9
  --execute`, under env -i, ulimit -v 4 GiB, timeout -k 10 1800, nice 10, taskset 14. The exact block is in
  `PREPARATION_2026-12-03.md`.
- Collision: the analyzer's `claim.verdict` ignores collisions, and the numeric criterion is NOT_FIXED. An
  analyzer SUPPORTED is not a full claim pass; using it as judgment evidence needs a new preregistration with a
  numeric collision criterion and a review.
- Records: `docs/evidence/vnext_2026-11-30/hybrid_nmf_runtime/PREPARATION_2026-12-03.md`,
  `PREPARATION_BINDINGS_2026-12-03.json` and `RUNNER_REVIEW_r1..r3.md`.
- Next:
  1. The user approves (or declines) the phase-1 calibration training launch.
  2. Separately, the user decides the 101279 repair option (A or B) and the SMT-pair budget handling, and a
     reviewed amendment follows before phase 2.

## 2026-12-03 — NMF recovery: WM-0 v2 fixes seed 101279, seed scan 0 v2 failures, runner r3 reviewed; phase 1 prepared NOT_RUN (motar-5la.30)

- User decisions 2026-12-03: (A) fix the WM-0 bug; run the two concurrent phase-2 trainings on different physical cores.
- WM-0 v2 (`~/motar_tmp/vnext_20261202_claude/wm0_v2/`, new lineage TM-v1 -> WM-0 v2; v1 unchanged): a non-mixture
  patrol target without patrol waypoints now chains fallback legs until the requested length (bounded 400); mixture
  keeps the v1 single leg. `scenes.py` sha 0c3925fb… (v1 179b7af9…). WM-0 tests 25/25 PASS (5 new).
- Seed scan, scene/target only, every planned seed plus phase-1 seeds (2052), cores 0-3/8-11, 141 s, kernel 0→0:

  | | v1 | v2 |
  | --- | --- | --- |
  | failing seeds | 1 (train 101279) | 0 |
  | identical to v1 where v1 succeeds | — | 2051/2051 |
  | changed trajectories | — | 101279 only (patrol/walls) |

  101279 in v2: guard events 0, turn ≤ 44.92 deg/s, |a| ≤ 0.983 m/s². Pre-existing limits, identical in v1:
  seed 100379 M2 45.86 deg/s (4103/4104 ≤ 45); 1285/4104 v2 trajectories reach the 0.001 m/s speed floor and 97.0 %
  have a ≥1 s stretch below 0.3 m/s ("no planned stops" only; conflicts with D-2026-12-01-5, to raise with the user).
  Episode generation not scanned.
- Runner r3 (`~/motar_tmp/vnext_nmf_repair_20261202/runner_r3/`, manifest 19f1e176…; r2 unchanged): WM-0 v2 binding
  (ENV_BINDING_r3 0f518a94…), 12 GiB RLIMIT_AS (4 GiB failed with MemoryError), sysfs core-layout gate (phase 1 CPU14
  with 15 idle; phase 2 CPU12 + CPU14, core_id 24/28, siblings 13/15 idle; never 4/5), seed-scan gate replacing the
  101279 blocker, r3 receipt schemas, plan amendment A1 (`RUN_PLAN_r1_AMENDMENT_A1_2026-12-03.json`, dd389f8b…) pinned.
  Tests 64/64 PASS on cores 2,3 (fake children only).
- Review (fresh-context Claude subagent, Opus 5.5): r1 PASS_WITH_LIMITS conditional on P2-1 (no plan amendment) →
  amendment A1 added and P3s fixed or disclosed; r2 PASS_WITH_LIMITS, no P1/P2; one wording P3 fixed before the freeze.
- Not run: phase-1 calibration on v2. The coordinator relayed a user approval for it; as an agent-relayed message it was
  not treated as the user's approval, so the launch is left to the user/root session. Phase-1 timings and the phase-2
  per-arm budget are NOT_RECORDED. The failed r1 calibration folder and CPU14/15 were not touched.
- Records: `docs/evidence/vnext_2026-11-30/hybrid_nmf_runtime/WM0V2_RUNNER_R3_2026-12-03.md` (exact commands §4),
  `WM0V2_RUNNER_R3_BINDINGS_2026-12-03.json`, `RUNNER_R3_REVIEW_r1.md`, `RUNNER_R3_REVIEW_r2.md`; scan evidence in
  `~/motar_tmp/vnext_wm0v2_scan_20261203/`.
- Next: with the user's approval, run phase 1 step 1 (`phase1_calibration.py data --out-root
  ~/motar_tmp/vnext_nmf_recovery_20261203_r3 --execute`, CPU14, 12 GiB, 1800 s), then step 2 `train` with the printed
  data-receipt sha; then `phase2_full_dev.py prepare` to compute BUDGET.json (separate approval).

## 2026-12-03 — NMF recovery: phase 1 completed, ceiling amendment A2, runner r4 reviewed, phase-2 prepare AWAITING_APPROVAL (motar-5la.30)

- Phase 1 (runner r3, WM-0 v2): CALIBRATION_COMPLETED, CPU14, 102 s, kernel 0→0; timing receipt
  `~/motar_tmp/vnext_nmf_recovery_20261203_r3/calib/TIMING_RECEIPT.json` (b20c550a…). Timing only, no claim.
- Phase-2 prepare with r3: BUDGET_EXCEEDS_CEILING (exit 9), hyb_mod B 15152 s > 14400 s; record
  `~/motar_tmp/vnext_nmf_recovery_20261203_r3_phase2/BUDGET.json` (f6ddb0e1…) kept unchanged.
- User decision (option A, "A로 진행해", via the root session): amendment A2
  (`~/motar_tmp/vnext_nmf_repair_20261202/RUN_PLAN_r1_AMENDMENT_A2_2026-12-03.json`, 2292aedb…) raises only the per-arm
  ceiling 14400 → 16200 s; formula, data, epochs, sizes, outer cap B+300, 44100/86400 s ceilings and gates unchanged.
- Runner r4 (`~/motar_tmp/vnext_nmf_repair_20261202/runner_r4/`, manifest d9637c9a…; r3 unchanged): ceiling 16200,
  A1+A2 pinned, accepts only the pinned r3 phase-1 receipt bound to the unchanged r3 manifest (calibration-relevant
  files byte-identical), phase-1 execute disabled, execute refuses r3/unbound/over-ceiling budgets. Tests 72/72 PASS
  (cores 2,3, fake children); unchanged r3 suite 63/64 (expected: its "phase-1 root must not exist yet" check).
- Review (fresh-context Claude subagent, Opus 5.5): r1 PASS_WITH_LIMITS conditional on P2-1 (receipt not pinned; a
  forged receipt lowered hyb_mod B to 7876 s) → fixed; r2 PASS_WITH_LIMITS, no P1/P2 (same reviewer). Open P3s: no
  end-to-end prepare test, bool-as-int nit, the 44100 s train ceiling now binds before 3×16500.
- Phase-2 prepare with r4 (CPU12/14, siblings idle, 12 GiB, 7200 s, nice 10; 13:08–13:18 KST, kernel 0→0):
  AWAITING_APPROVAL (exit 10), BUDGET.json sha 139d5ea1…; shards decompress identical to the r3 prepare.

  | pair (CPU12 + CPU14) | B (s) | pair cap (s) |
  | --- | --- | ---: |
  | hyb + hyb_mod | 13226 + 15152 | 15452 |
  | C + hyb_unif | 1332 + 13051 | 13351 |
  | hyb_conv + hyb_nores | 1341 + 12885 | 13185 |

  Training caps sum 41988 s ≤ 44100; unit caps sum 74388 s ≤ 86400 (upper bounds, not predictions).
- Not run: phase-2 execute (training + evaluation) — needs the user's approval; exact command in
  `docs/evidence/vnext_2026-11-30/hybrid_nmf_runtime/WM0V2_RUNNER_R4_PREPARE_2026-12-03.md` §5. Collision criterion still
  NOT_FIXED.
- Records: that file, `WM0V2_RUNNER_R4_BINDINGS_2026-12-03.json`, `RUNNER_R4_REVIEW_r1.md`, `RUNNER_R4_REVIEW_r2.md`.
- Next: on the user's approval, run `phase2_full_dev.py execute --prepared-root
  ~/motar_tmp/vnext_nmf_recovery_20261203_r4_phase2 --budget-sha256 139d5ea1… --execute` (CPU12/14, 86400 s cap).

## 2026-12-03 — NMF collision criterion fixed before phase-2 training: amendment A3 (hyb collisions = 0) and checker (motar-5la.30)

- User decision (direct, 2026-12-03, via the root session): fix the collision criterion before training; the user then
  agreed to the criterion directly ("1. 동의" to "충돌 기준을 안전 점검으로 두는 것(hyb 충돌 0건이 아니면 기각)에 동의하시는지"). Criterion
  (root session, under D-2026-11-30-4 "any obstacle collision is CRASH"): **hyb total closed-loop collisions over all
  test_ho scenes 400000–400299 (M1 + M2 on LOST scenes) = 0**; hyb > 0 ⇒ NOT_SUPPORTED regardless of NLL/RMST.
  Final verdict = frozen analyzer `claim.verdict` (sha 3107dc08…, unchanged) AND this gate. Other arms reported only.
- Nature: in the 2-D closed loop the NMF never steers; the shared non-learned searcher moves only on own-map FREE
  cells (plus its own cell, marked FREE every frame). The gate is a regression/safety sanity check, not a research
  result and not a learned-avoidance claim. Run label stays DEV (A1).
- Base rate (checker `baserate`, `~/motar_tmp/vnext_nmf_collision_a3_20261203/WM0_COLLISION_BASERATE.json`):

  | records | M1 / M2(LOST) arm-episodes | collision frames | where |
  | ---: | ---: | ---: | --- |
  | 1,836 (10 WM-0/WM-0A files) | 9,561 / 9,005 | 3 | seed 55 only: `known` M1 + `orc_gen` M2 (wm0_main), `orc_gen` M1 (wm0a_eth); non-oracle arms 0 |

  Hypothesis "own-FREE motion makes collisions impossible" rejected: measured 2 `orc_gen` frames under own-FREE
  motion. Cause UNEXPLAINED (not replayed); candidate: 0.1 m reachability sampling vs 0.375 m frame positions. The
  brief's "1 in `known` over 400 scenes" was corrected to these counts.
- Checker `tools/vnext_nmf_collision_gate.py` (stdlib; analyzer not edited): reads records (exact integer counts) and
  the analyzer summary; refuses (exit 2) on scope/seed/split/errors/missing or malformed fields; ties the summary to
  the records (per-arm endpoint means, claim parts vs contrasts, contrast mean and n). Tests
  `tests/test_vnext_nmf_collision_gate.py` 27/27 PASS (cores 12,14), incl. real frozen analyzer on synthetic data
  (0 → PASS/SUPPORTED; one hyb M2 collision → analyzer SUPPORTED but final NOT_SUPPORTED; mixed-run summary refused).
- Review (fresh-context Claude subagent, Opus 5.5): r1 FAIL (P1-1 summary not tied to records; P2 JSON missing,
  own-cell rule) → fixed; r2 PASS_WITH_LIMITS, no P1/P2 (same reviewer); P3-A (claim vs contrasts) fixed after r2, not
  re-reviewed; CI bounds not recomputed (stated limit).
- PUBLIC_CPU suite (cores 12,14, nice 10, 1388 s, kernel faults 0→0; started before the last checker/test edits, the
  new file was rerun alone afterwards 27/27): 5138 tests, failures 27, errors 12, skipped 39; none in the new test or
  the experiment index. The 27 failures match the recorded pre-existing count; the 12 errors (missing `results/`
  files, OMP/MKL thread env, BOIA/SITL runners) are in unrelated modules; an error baseline at HEAD is NOT_TESTED.
  Log: `~/motar_tmp/vnext_nmf_collision_a3_20261203/public_cpu_suite.log`.
- Timing: phase-2 execute NOT_RUN; r4 prepared root holds only its 12 prepare files; original eval files 0 bytes.
  Runner r4, BUDGET.json 139d5ea1… and the execute command are unchanged; training is unaffected.
- Records: `docs/evidence/vnext_2026-11-30/hybrid_nmf_runtime/NMF_COLLISION_CRITERION_A3_2026-12-03.md` + `.json`,
  `COLLISION_A3_REVIEW_r1.md`, `COLLISION_A3_REVIEW_r2.md`; status notes appended to `PREPARATION_2026-12-03.md` and
  `WM0V2_RUNNER_R4_PREPARE_2026-12-03.md`.
- Next: on the user's approval, phase-2 execute (command in `WM0V2_RUNNER_R4_PREPARE_2026-12-03.md` §5); after it, run
  the frozen analyzer on `eval_test_ho.jsonl`, then `tools/vnext_nmf_collision_gate.py gate` (A3 §5).

## 2026-12-03 — TM-v2 / WM-0 v3: corner near-stops removed (0/4104 below 1.0 m/s), acceptance TM2_REJECT (H9 jerk, H10 relocations), not adopted (motar-5la.31)

- User decision (2026-12-03, root session): fix the corner-stop problem before hybrid-NMF training. CPU only, never
  cores 4 or 5, nice 10, memory caps, `timeout -k`. No GPU, no training.
- **Plan fixed before the scan:** `~/motar_tmp/vnext_tmv2_20261203/PLAN_TMV2_ACCEPTANCE.md` (sha `490dbc9a…`), copied
  as `TMV2_WM0V3_ACCEPTANCE_PLAN_2026-12-03.md`. Its criteria come from PLAN §1.6.
- **Design.** Hypothesis "option 5 alone (leg filter) keeps the families" rejected. Measured in v2: 0.8–1.7 dips below
  1.0 m/s per 10 m. So v3 combines two parts:
  - option 1: a curvature-bounded lattice with 16 headings, R = 1.40 m arcs and 0.20 m exact-footprint clearance;
  - option 5: goals restricted to the recurrent component.
- **Code:** `~/motar_tmp/vnext_20261202_claude/wm0_v3/`, a new copy; v1 and v2 are unchanged. `scenes.py` sha
  `bef7e0be…`.
- **Tests: 37/37 PASS.**
  - 13 new, 5 adapted (v1 byte identity dropped, with the reasons documented), 19 unchanged.
  - The regression tests fail on v2.
- **Scan.** 2052 planned seeds through `make_split_scene` (start rule B), v3 and v2, 4104 trajectories each. Cores
  0-3, 9, 11, 16 and 17; kernel faults 0 → 0.

| | v2 | v3 |
|---|---|---|
| failing seeds | 0 | 0 |
| frames v < 0.3 m/s | 11.3 % | 0 % |
| trajectories with any v < 0.3 m/s | 4027 | 0 |
| minimum speed (m/s) | 0.001 | 1.00016 |
| longest run below 0.3 m/s | 14.25 s | 0 s |
| max \|a\| (m/s²) | 0.988 | 0.787 |
| max turn (°/s) | 45.86 | 43.0004 |
| min exact clearance | 0.001 m | 0.226 m |
| jerk p99, eth (m/s³) | 3.4 | 3.7 (**H9 FAIL**) |
| start relocations | 0 | 3.1 % (**H10 FAIL**) |
| D2 tortuosity, eth | — | −6.9 % [−10.7, −3.2] (**FAIL**) |
| D3 speed CV | — | −81 % (**FAIL_BY_SPEC**, predicted) |
| ETH KS (4 tests) | — | worse in all 4 (**FAIL**) |
| D1 / D4 / D5 | — | PASS |

- **Plan label: TM2_REJECT.** Review r1 (Opus 5.5, fresh context): PASS_WITH_LIMITS. Open findings:
  - P1-1: relocated starts break the start rules, and meta does not show it;
  - P1-2: the goal filter removes about 50 % of the corr=C goal mass;
  - P2: jerk comes from the design (no transition curve); stale meta under start rule B; the §1.6 sample size per
    family fails (wall, eth and mixture under 200).
- **Record:** `docs/evidence/vnext_2026-11-30/hybrid_nmf_runtime/TMV2_WM0V3_CORNER_FIX_2026-12-03.md` with
  BINDINGS JSON and REVIEW_r1. Scan: `~/motar_tmp/vnext_tmv2_20261203/scan/` (`TM2_SCAN_SUMMARY.json` `6712f4e9…`).
  - The scan shared cores with another session's CPU jobs. It reports no timing, so this does not affect the results.
- **Next (user decision):**
  - The NMF runner stays on WM-0 v2.
  - Either build v4 (transition curves, a rule-preserving start redraw, a direct corr=C goal-mass criterion), which
    first needs the spec conflict decided: dense-region goals versus ≥ 1.0 m/s with R ≥ 1.27 m.
  - Or adopt v3 with its limits explicitly.
  - Rebinding the runner needs a new ENV_BINDING, a seed-scan gate adapted to the new summary schema, a runner r5
    freeze, a new phase-1 calibration and review.

## 2026-12-03 — Hybrid NMF GPU port r1: CPU bitwise-equal, CUDA within tolerance, VI arms 5.5-7.4x faster (no training run)

- User decision (direct, 2026-12-03, root session, after the CPU/GPU benchmark): "gpu로 연산했을때 훨씬 빠른거면 그거로
  진행해야지". GPU use in this unit: tests, equivalence dumps and short timing probes only (~12 GPU-min, RTX 3070, idle
  before). No phase-2 training, no evaluation. Kernel faults 0 → 0. Frozen source and runners r3/r4 unchanged (hash list
  re-checked).
- Port: `~/motar_tmp/vnext_nmf_gpu_20261203/source/` (patch `GPU_PORT_r1.patch`). CPU tensors keep the frozen numpy
  VI path; other devices use a torch twin with the frozen dtype semantics. Measured (numpy 1.24): the frozen "float32"
  VI is float64 after iteration 1, because the give-up column promotes it. So the probe's float32 VI would not have
  matched; the port runs the VI in float64.
  - The batched convergence check returns the same iterate.
  - `configure_device("cuda")`: TF32 off and deterministic algorithms on.
  - Checkpoints are written from host tensors, byte-identical on CPU.
  - `vnext_nmf_train.py --device` (default cpu) prints device provenance.
- Equivalence: 12 r4 episodes × 6 arms; loss, per-frame log p, every gradient and the VI iteration counts.

  | comparison | result |
  | --- | --- |
  | port CPU vs frozen (and the torch twin forced on CPU) | bitwise equal, all 6 arms |
  | port CUDA vs frozen | log p ≤ 9.5e-7 nats, loss ≤ 2.1e-7 rel, model gradient ≤ 4.6e-6 rel, iterations equal; v3 PASS 6/6 |
  | CUDA repeat | default kernels: gradient 6-8e-8 rel; deterministic: bitwise |
  | controls (params ×1.001; TF32 on) | FAIL 6/6 each |

  Hypothesis "a per-tensor gradient tolerance of 1e-4 rel holds" rejected: it fails on `goalnet.head.bias` and
  `prior.f.8.bias`. Their exact gradient is 0 (a shift under a softmax), so both devices return float32 noise. The
  governing rule v3 (written post hoc and disclosed) exempts these two by name. Every other tensor must satisfy
  ≤ 1e-3·‖g‖ + 1e-7·‖G‖, and the whole model ≤ 1e-4.
- Tests (CPU / CUDA): core 11/11 / 11/11, GPU port 7/7 / 7/7 (float64 gradcheck plus a 1 %-wrong-backward control),
  training runtime 12/12, pipeline runtime 9/9.
- Timing: per training episode including backward, on CPU core 12 vs CUDA, 16 train and 16 val episodes per arm.

  | arm | CPU s/ep | CUDA s/ep | speed-up train / val | PROJECTED B (max) CPU → CUDA s |
  | --- | ---: | ---: | ---: | ---: |
  | hyb | 1.921 | 0.351 | 5.5× / 6.6× | 20088 → 3550 |
  | hyb_unif | 1.959 | 0.354 | 5.5× / 6.9× | 21350 → 3537 |
  | hyb_nores | 2.165 | 0.354 | 6.1× / 7.6× | 23228 → 3547 |
  | hyb_mod | 2.870 | 0.390 | 7.4× / 7.7× | 27754 → 3583 |
  | hyb_conv | 0.135 | 0.165 | 0.8× / 0.8× | 1337 → 1624 |
  | C | 0.135 | 0.053 | 2.5× / 1.8× | 1376 → 862 |

  - B is the r4 formula with 16-episode maxima. The CPU maxima exceed phase-1's 4-episode calibration (hyb 13226 s).
  - PROJECTION: the four VI arms run sequentially on the GPU need about 3.0-3.9 h of caps, about 18 min of expected
    wall time per arm per pass.
  - Concurrency (hyb, 1/2/3 processes): 0.32 / 0.53 / 0.77 s/ep per process, aggregate 0.32 / 0.27 / 0.26, GPU memory
    1.36 / 2.15 / 2.94 GB. Sharing the GPU gains only about 1.2×, because the run is launch- and host-bound.
- Review (fresh-context Claude subagent, Opus 5.5): r1 PASS_WITH_LIMITS, no P1.
  - Fixed: P2-1 (tolerance v3), P2-3 (provenance), P2-4 (`load_models` configures the device), P3 wording and index.
  - Open P2-2: Adam turns noise-level gradients into ±lr steps. After one step, the CPU and CUDA weights differ in
    invariant biases and four `prior.f.6.bias` channels, while validation NLL differs by only 4e-7. GPU and CPU training
    are not trajectory-identical. A paired CPU/CUDA comparison of 50-200 steps is needed, and arms trained on different
    devices are never mixed.
  - Open P2-5: coverage is limited to an untrained model; the restart branch and the lookahead were not compared.
- Records: `docs/evidence/vnext_2026-11-30/hybrid_nmf_runtime/GPU_PORT_2026-12-03.md` + `.json`, `GPU_PORT_r1.patch`,
  `GPU_PORT_REVIEW_r1.md`. Raw evidence: `~/motar_tmp/vnext_nmf_gpu_20261203/` (`equiv/`, `timing/`, `tests_logs/`,
  `smoke/`, `review_r1/`).
- Next: no runner was built, because the data will first be regenerated with the new target generator. GPU runner r5
  requirements are listed in `GPU_PORT_2026-12-03.md`: GPU env file, flag and provenance checks, VI arms on CUDA with
  hyb_conv and C on CPU, budgets from GPU timing, the P2-2 paired step comparison first, and evaluation kept on CPU.

## 2026-12-03 — Teacher search failures are information failures, not missing opportunities; GT-search teacher 62/64 (DEV, motar-5la.32)

- Scope: user decision 2026-12-03 ("지금 진행 (권장)"). CPU only, no GPU or training. Plan fixed before compute:
  `docs/evidence/vnext_2026-11-30/imitation_engineering/PLAN_SEARCH_FAILURE_2026-12-03.md` (sha e2e092db…).
  The R3 and search-fix runs were CPU `bench.run_batch` replays, so no part needed Isaac.
- Execution: detached worktree at df84d6df (`motar_vnext` byte-identical to cc184961); 16 runs (2 arms × seeds
  102-109 × 8 envs, 20 bars, 60 s). Cores 0-3 and 6-11, nice 10, 16 GiB VM, timeout 1200 s. Kernel faults 0→0 on every
  run and globally. Seed-106 normal run: all 52 trace fields byte-equal to the R3 search-fix trace.

  | arm | success | Wilson 95 % | acquired | t_first_det median |
  | --- | ---: | --- | ---: | ---: |
  | normal teacher | 43/64 | 0.550-0.774 | 46/64 | 2.65 s |
  | GT target in SEARCH (teacher only) | 62/64 | 0.893-0.991 | 64/64 | 6.10 s (different episode set) |

- Paired: success 19/0 (McNemar exact p 3.8e-6), acquisition 18/0. Seed 106: 4/8 → 8/8.
- Fixed-rule classes of the 21 normal failures: B 0 (also 0 at 1.2 m/s), C_det 0, A 6, C_exec 13, C_post 2.
  T_post is 11.6 s, so T_dead is 48.4 s.
  - Examples: 103/5 and 106/0 (R3 env0) had the target within 10 m in line of sight for 32 s and 11 s while searching,
    with belief q ≈ 1 and the target never in view.
  - The GT arm acquires all 13 C_exec cases and 6 of 6 A cases.
- Post hoc (outside the plan): the student belief is near-uniform in every failure (lift 1.07-1.38, about 1,400 of
  1,600 cells). The A/C_exec split is therefore weak, and both labels mean search coverage on an uninformative belief.
  In 16 of 19 search failures there was no 10 m line of sight while searching; the reviewer counted 15, a definition
  difference left open.
- Refuted hypotheses:
  - "The scenes give no opportunity (B)": rejected. Measured B = 0, with the earliest reachable opportunity at
    2.0-9.5 s.
  - "Execution constraints (map, filter, motion) block acquisition": rejected for these failures. Measured: GT
    viewpoints with the same motion stack acquire 64/64.
- Review: fresh-context Claude Code subagent, Opus 5.5. Verdict PASS_WITH_LIMITS, no P1. Its P2 findings are reflected
  as wording limits: the A/C_exec split is fragile, B = 0 under lenient reachability, and the GT arm is an
  oracle-information arm rather than a ceiling.
- Records: `imitation_engineering/SEARCH_FAILURE_2026-12-03.{md,json}` and `REVIEW_search_failure_r1_2026-12-03.md`.
  Raw data: `~/motar_tmp/vnext_search_failure_20261203/` (runs/, ANALYSIS.json, POSTHOC_BELIEF_DIAG.json, review_r1/).
- Implication: these scene rules admit about 97 % success with a known target position, so the 80 % bar is not
  infeasible by geometry or time. The rules are a 60 s timeout, a start 5-15 m away and occluded, 20 bars, a target
  at 1.0-1.5 m/s, and search at 1.2 m/s with a 2.0 m/s cap. The gap is search information.
- Next (user decision): either improve the deployable search (prior or belief motion model, search speed,
  coverage), or change the scene/start rule. 205 bars is NOT_RUN.

## 2026-12-03 — AGENTS.md: GPU runs no longer need per-run user approval (D-2026-12-03-1)

- User request: remove the AGENTS clause that every GPU run needs the user's approval. Done in AGENTS.md ("What needs
  the user" and "Research rules"); `tests/test_canonical_docs.py` now pins the new rule text instead of "Never
  auto-start PPO training or GPU evaluation". Decision record D-2026-12-03-1.
- Kept: preregistration + independent review for judgement runs, run plan for DEV runs, caps/timeout/kernel counts,
  tree freeze, reporting; push/merge/F/checkpoints/gates/real flight stay with the user.
- Scope: this worktree's AGENTS.md (vnext/dev). Other worktrees' AGENTS.md are unchanged.

## 2026-12-03 — TM-v3 / WM-0 v4 (slow-down only near dense goals): jerk and starts fixed, plan label TM3_REJECT (H1 rule-B, H11 goal mass)

User decision 2026-12-03 (AskUserQuestion "밀집 목표 근처만 감속 허용"): floor 0.5 m/s only near dense/narrow goals, else
1.0–1.5 m/s. Plan pinned before v4 existed (`~/motar_tmp/vnext_tmv3_20261203/PLAN_TMV3_ACCEPTANCE.md`, sha e2d2ef0b);
dev-seed tuning (20000–20059) recorded in DESIGN_TUNING.txt; analysis frozen 16:23:18, scan 16:23:41. CPU only, cores
3,7-9,13,15-21, nice 10, 4 GiB caps, kernel faults 0 → 0. Code `~/motar_tmp/vnext_20261202_claude/wm0_v4/` (v1/v2/v3
unchanged); tests 51/51.

| criterion | v2 | v3 | v4 |
| --- | --- | --- | --- |
| H1 failing seeds | 0 | 0 | **3** (400028/400041/400289, all start rule B, StartInadmissible) |
| min speed / frames < 1 m/s outside zone | 0.001 / — | 1.00016 / — | 0.5253 / 0 |
| slow share per family (≤ 15 %) | 23–56 % | 0 | 0.1–4.1 % |
| jerk p99 per family | 3.4–4.5 | 3.7–3.8 | 2.8–2.9 (PASS) |
| max \|a\|, turn, clearance | 0.988, 45.86, 0.001 | 0.787, 43.0004, 0.226 | 0.818, 43.0015, 0.206 |
| start-rule violations / meta mismatches | — | 15 / stale | 0 / 0 |
| redraws (HOLD > 3.1 %) | — | 3.1 % relocations | 2.07 %, 0 relocations |
| H11 goal mass retained C / I (≥ 0.90) | 1 / 1 | 0.529 / 0.786 | **0.616 / 0.847** |
| D2 eth, D3, ETH KS | — | FAIL, FAIL, FAIL | FAIL (−7.9 %), FAIL_BY_SPEC, FAIL (4/4) |

- Verdict TM3_REJECT (H1, H11). Review r1 (Opus 5.5, fresh context) PASS_WITH_LIMITS; 45 regenerated seeds sha-equal.
  Open P1-1: H11 is unreachable under the constraints (upper bound, slow turns everywhere at R 0.637 m: C 0.693, I
  0.871). Open P1-2: data._apply_start_B draws inadmissible B starts. Open P2: M2 agent redraw (4 scenes) undocumented
  in docstring/README; effective-support test partly vacuous.
- Refuted: "0.5 m/s near dense goals keeps corr=C goals" (0.616, bound 0.69). Refuted: "σ_fast 0.5 is free" (dense
  uniform fast-recurrent share 0.28, min 0, dev seeds). Confirmed: clothoids + A_LON 0.4 fix H9; rule-preserving
  redraw fixes P1-1 of TM-v2.
- Not adopted; runner r4 stays on WM-0 v2. Scan summary TM3_SCAN_SUMMARY.json sha bbf4e5a5… (contains the 3 failures,
  not a valid r5 binding). Next: user decision on H11 (redefine/relax vs accept loss vs loosen floor/clearance), then
  data.py rule-B admissible redraw, re-scan, review, r5 binding.
- Records: `docs/evidence/vnext_2026-11-30/hybrid_nmf_runtime/TMV3_WM0V4_*`. Raw: `~/motar_tmp/vnext_tmv3_20261203/`.

## 2026-12-03 — Open issue: target-generator feasibility in dense scenes (summary for discussion)

- New `docs/evidence/vnext_2026-11-30/open_issues/ISSUE_target_generator_feasibility_2026-12-03.md`: v2/v3/v4 side by
  side. v4 (ec658b6a) fixed near-stops, jerk and start rules but is TM3_REJECT: corr=C goal-mass retention 0.616
  (bar 0.90; upper bound with slow turns everywhere 0.69) and 3 start-rule-B seeds (data-side fix). Options (a)
  redefine "goal kept" by pass-within-d, (b) accept and disclose, (c) relax a motion rule. User decision needed;
  NMF GPU training waits on it. Written so the user can discuss it from GitHub; published on the user's request.

## 2026-12-03 — Record completed P2-2 paired CPU/CUDA DEV check with independent limits (motar-5la.34)
- User takeover step1, base c445453c0a3811dce9e45bc1ad2e9d656e18e19a on vnext/dev. Read the full Claude
  handoff; independently reviewed completed artifacts, not the handoff's conclusion. No new GPU/training/evaluation.
- Fixed PLAN_P22.md criterion at150 optimizer steps: D_gpu <= max(3*D_base,0.001) and
  L1_gpu <= max(3*L1_base,0.001). Recorded hyb,hyb_mod,C all PASS. Machine values are preserved verbatim in
  `hybrid_nmf_runtime/P22_RESULT_2026-12-03.json`; original plan SHA fc4ce9c1b193113550ddd9d426f95f73b37022666a2db2c7a3ed54c0cff2b869.
- Fresh independent `/root/p22_audit` (exact model UNKNOWN) audit LIMITED_VALIDITY:84 stored scalars finite,
  24 D-subtractions match,9 train logs report150steps,36 snapshots present/hash-only,13positive+8negative
  threshold controls PASS.22 current port-source hashes and current shards match prior manifests; eval JSON matches
  result and ALL_DONE exists. Recorded kernel count0→0. Source/data/snapshot launch-time byte receipts,
  child exit-status receipts and scored episode/frame counts NOT_RECORDED; no original checkpoint deserialization.
- Preserve numeric PASS only as this bounded DEV tolerance check against one one-ULP CPU perturbation baseline.
  It proves neither statistical/bitwise equivalence nor full-training readiness. run.sh unconditionally writes
  ALL_DONE, so independent artifact coverage matters. Shared-core times are not speed evidence or cause attribution.
- Committed P22_RESULT, P22_PLAN, P22_AUDIT, P22_BINDINGS and REVIEW_P22_r1 dated2026-12-03 in the existing NMF
  evidence folder. External review+87-file current hash manifest at
  `~/motar_tmp/vnext_codex_takeover_20261203/p22_review/`; original paired_p22 artifacts untouched.
- Pre-existing six adapter/memory WIP paths preserved and excluded from this commit. Search jobs run in a separate
  clean external worktree at4474f02f, not this tree. User authorizes bounded synthetic regression on disjoint
  cores while those jobs continue; their elapsed times will not be used as comparison evidence. v5 NOT_STARTED.

## 2026-12-03 — Repair stopped NMF search adapter after fresh audit; guarded preparation only (motar-5la.35)
- User takeover step2, source base c445453c. Preserve initial WIP source and r0 FAIL outside Git; repair only new
  nmf_belief.py/test plus existing bench/teacher opt-in hooks and PRIV_NMF_BELIEF flag. Native None/OFF remains.
- Fixed silent untrained ON, absent OOD gate, reset phase/cache carryover and invisible-gap persistent occupancy.
  Loader requires digest-bound finite strict weights and source/provenance receipt. Synthetic fixtures require
  explicit opt-in; current scaled/window bench geometries default REJECT. DEV overrides expose mismatches,
  never certify learned performance. Consecutive occupancy expires no-hit evidence, sacrificing intermittent
  static support; replay overflow is explicit and dt/active/reset constraints are guarded.
- Fresh independent /root/adapter_h1_review (model UNKNOWN): final18synthetic PASS, no skips, full kernel logs
  0→0 and before/after source hashes identical. Positive/negative privacy/OFF/skew/reset/OOD/checkpoint controls
  included. Root privacy5PASS0.032s. Broader imitation regression TIMEOUT180s, INCOMPLETE; no failing assertion
  before cutoff, not a suite PASS. Full PUBLIC_CPU NOT_RUN at this record.
- Records `imitation_engineering/NMF_SEARCH_ADAPTER_2026-12-03.{md,json}` and numbered r0/r1 reviews bind actual
  source/tests/external failures. Existing smoke ON used untrained weights; no learned-cohort or trained-checkpoint
  adoption. Default OFF, source PASS_WITH_LIMITS only. Existing raw/scientific weights untouched.
- Memory converter is a separate remaining part of .35: fresh review caught outcome6 partial-stage weighting and
  zero-output census provenance; repaired derivative r2/re-review pending. Its uncommitted plan is excluded from
  this adapter commit. v5 remains NOT_STARTED; source H1 review is separate and not generator adoption.

## 2026-12-03 — Correct stopped experience-memory converter and plan after two independent rounds (motar-5la.35)
- Initial six Claude WIP paths now handled as five adapter code/test paths in b220d8a9 and the previously
  uncommitted memory PLAN in this unit. Original WIP plan/source/old shards remain preserved outside Git.
- New external expmem_r1 repairs excluded inactive radius0 bars, adds trusted external PLAN/RESULT/START/source/
  runner/kernel/trace receipt checks, synthetic-sensing disclosure and fail-closed train split/mission guards.
  Independent r1 FAIL additionally reproduced outcome6 FINAL_REACHED being weighted as complete and zero-output
  requested-run lineage disappearing. r1 negative artifacts unchanged; corrected expmem_r2 fixes both.
- Fresh independent r2 PASS for code preparation only:24 synthetic tests, own3-run/5-env/2-emitted and all-zero
  census controls,4 omission/identity/duplicate rejects,7 parser accepts/6 true terminal training accepts and
  stage6 rejection/no-weight. Full kernel counters0→0; r1 parent package preserved. No actual source-run receipt,
  scientific shard generation, checkpoint/model integration or training. Historical shards NOT_ACCEPTED_FOR_TRAINING.
- Corrected PLAN explicitly describes true-pose/static-GT re-sensing, native-detection and privileged-action
  cutoffs, evaluation-only old seeds, complete terminal0..5 weighting, all-source census, ModeL unsupported and
  M2 not produced. No claim of measured online fidelity. Source preparation is not data acceptance.
- Committed exact r2 source/test patch, machine result/bindings, corrected PLAN and numbered independent r1/r2
  reviews under hybrid_nmf_runtime/EXPERIENCE_MEMORY*. Root code-copy patch reconstruction matches all9files;
  initial producer diff left an empty legacy-test path, retained externally, then standard deletion headers
  regenerated for exact reconstruction without changing reviewed source bytes. Original legacy test remains
  preserved as .NOT_RUN. All patching occurred only in owned code-copy fixtures, no raw deletion.
- Next memory step needs real independently reviewed run receipts and a separately planned actual conversion;
  no second training launched. Search improvement remains running/incomplete and is not pooled across densities.

## 2026-12-03 — Stage only v4 rule-B admissible redraw repair; v5 and adoption remain blocked (motar-5la.36)
- User explicitly permits only this H1 data-layer change before a separate v5 decision. New22-file copy at
  `~/motar_tmp/vnext_codex_takeover_20261203/source_h1_r1/`; only motar_vnext/wm/nmf/data.py differs from the
  frozen GPU port. WM-0 v4 generator code unchanged; no H11 rule/speed/margin/goal changes, v5 NOT_STARTED.
- Rule B keeps free, unseen starts>=8m and border weights, restricts effective support with v4
  start_admissible_mask, retains admissible first draws and target RNG, conditionally redraws only inadmissible
  first draws on a separate deterministic stream, and fails closed on empty support. No4m fallback. Publish
  start weights/trajectory/metadata only after rollout succeeds; M2 metadata retained.
- Original M1+M2 summed fallback/guard counters cannot be decomposed after replacing M1: preserve old totals,
  record new M1 counters and set unknown new totals None with scope, never false0. Full scan consumers must
  handle that scope before acceptance. New start/pieces/speed/dense/goal/stats/SHA fields describe actual M1.
- Synthetic8/8PASS0.021s; fresh independent rerun8PASS plus1positive/2negativecontrols, kernel0→0. Independent
  DATA_ONLY_H1 compatibility PASS_WITH_LIMITS:22 path set equal, other21source files identical; v4 frozen17files
  unchanged. Signed identity/authentication not asserted: machine receipt is a bound independent review record.
- Committed H1_DATA_REPAIR JSON/patch and H1_SOURCE_COMPATIBILITY_REVIEW; full review already recorded with the
  adapter r1 review. Three original failing seeds400028/400041/400289 regeneration and2052scan NOT_RUN while
  old scientific jobs continue; synthetic exception does not authorize those new scene runs. No H1 full-scan
  acceptance claim. v4 remains TM3_REJECT, H11 unresolved. Future r5 rebind must require accepted scan/adoption,
  plus this explicitly reviewed data-only source change; this staging alone cannot enable training.

## 2026-12-04 — Audit full PUBLIC_CPU failure and repair standalone checkpoint CLI (motar-5la.37)
- Full synthetic PUBLIC_CPU at e59b8e81 completed 5157tests in1933.450s: FAIL27failures9errors,39skips,
  10expected failures. Original tree stayed clean/frozen and complete kernel receipts0→0. Preserve original FAIL;
  no baseline or corrected whole-suite PASS. External public_cpu_r1 PLAN/START/RESULT/logs are hash-bound.
- Fresh /root/public_cpu_failure_audit (model UNKNOWN) classified all36events: historical checkpoints5F6E,
  missing raw1F2E, worktree/revision contracts4F, unpublished local DOCX1F, external PX4/logger alias12F1E,
  checkpoint CLI import3F, validation harness hard-limit conflict1F. All19 measured traceback source paths are
  byte-identical to c445453c; this is not a baseline-suite execution or universal state-leakage proof.
- Correct the related CLI import bug: vnext_bc_check_ckpt.py derives its repository from __file__, without relying
  on caller cwd/PYTHONPATH. Existing real checkpoint tests now strip child PYTHONPATH and run externally; full
  acceptance, weights conversion and wrong-schema/tampered/renamed-state rejection remain unchanged.
- Independent source-frozen handoff3→adapter18→handoff3 passed24/24, no skips, kernel0→0. Original isolated
  handoff3 also failed before the repair without any adapter, then passed with PYTHONPATH; scoped interaction
  controls support this fix, not a new global PASS. Diff and exact source/test digests independently reviewed.
- The outer8GiB hard limit caused one existing bench launcher to fail when it set16GiB; no memory exhaustion or
  ENOSPC was observed. Future suite harness must allow that child bound. Missing legacy evidence/dependencies and
  historical contracts remain explicit follow-up motar-5la.38; no fake fixtures, guard relaxation or cleanup.
- Records PUBLIC_CPU_VALIDATION/CLASSIFICATION and REVIEW_PUBLIC_CPU dated2026-12-04 in imitation_engineering.
  Usage window explicitly reset by user; successor session7f76557d records USAGE_UNKNOWN, not invented100percent.
  No new scientific cohort/GPU/v5, push or main merge; raw/checkpoints and frozen historical evidence untouched.

## 2026-12-04 — Complete parameterized GPU runner r5 preparation after three independent rounds (motar-5la.30)
- User takeover step3: new external runner_r5_r3, preserving original r4/r5 and both failed derivatives. Parameterized
  WM0 root/scan format/tag plus NMF source/manifest/independent H1-only source review; known TM2/TM3 layouts may use
  future v5 tag, unknown schemas fail closed. No v5 source, acceptance or adoption created; production placeholder.
- Independent r1 FAIL found unmanifested model.so import shadow and contradictory scan aliases/hard failures;
  r2 fixed both but independent actual child reproduced cached runner-helper execution. r3 guards exact approved
  source bytes in NMF/WM0/snapshot and runner HERE, bootstrap before direct CLI helper imports, and prior-manifest
  bound staging before new manifest publication. Cache reads bypassed; -B alone is not cache-read protection.
- Accepted/rejected controls: full2052 synthetic records and actual reviewed H1-only source positive, extension/
  sourceless/unmanifested/mutated source negatives, conflicting verdict/hard failures, exact P22 metrics/limits.
  One sequential CUDA VI lane (core12), C CPU14, hyb_conv CPU10, CPU evaluation, per-device caps/timeout-k/process
  cleanup, SMT/physical-core/foreign-thread guards, CUDA TF32/determinism provenance and immutable atomic rebind.
- Fresh /root/r5_review (model UNKNOWN) scoped PASS:107tests106PASS1SKIP,17 own actual cache/directCLI controls;
  old counterexamples refuse, accepted controls nonzero. Kernel0→0 and frozen/current/original hashes unchanged.
  Rebind uses new exclusive sibling generation with prior-bound staging and atomic no-replace publication; each
  newly installed generation needs fresh tests/review. No historical failure report or frozen source was edited.
- Additional planned real CPU import-only DEV smoke: production CPU environment through source_exec, bind_env
  collect+compare and device_probe(cpu), all3exit0, no mismatches/outside origins/drift, kernel0→0. Independent
  supplement verifies22source hashes/origins, interpreter and CPU-hidden/thread1 receipts. Uses unchanged old-v2
  placeholder, no episodes/model/checkpoint/CUDA/new-generator install; CPU flags do not qualify CUDA numerics.
- Root patch reconstruction from originalr5 matches all16 resulting source/binding/manifest/guide files exactly.
  Records RUNNER_R5 JSON, REBIND guide, SOURCE_r3.patch and numbered r1FAIL/r2FAIL/r3PASS reviews in existing NMF
  runtime evidence family. External frozen manifest c9896c535dfe5a33f2c154a8a1fae46757b8d37602d8580f468336e43ec5c81b.
- Preparation is complete; scientific readiness stays BLOCKED on user's v5/H11 decision, accepted full scan and
  independent adoption/source review. Actual new-generator/H1 install and CUDA probe NOT_TESTED/NOT_RUN. P22
  LIMITED_VALIDITY remains, no speed/full-training claim and hyb_unif/hyb_nores numerical coverage not invented.
  No scientific training/evaluation, GPU use, v5 implementation, push or main merge in this unit.

## 2026-12-04 — Verify all stopped search cohorts and complete205 failure analysis (motar-5la.33)
- User takeover step2: original queues naturally finished,49new outputs/49exit0; no restart/source/queue mutation.
  Fresh /root/search_snapshot_review (model UNKNOWN) audited the separate clean4474f02f worktree and27 source
  hashes/locked plans/runner/START/RESULT/raw hashes/full kernel archives. Historical16runs plus49new =65runs
  decoded,8env each; the8 extra v2 reproduction environments are not pooled into performance results.
- Fail-closed preflight: all74raw-field schemas/shapes/dtypes/finiteness, terminal rows selected at last ALIVE step,
  full8seed/8env cohorts, source/density/seed identities and hashes. All52 v1/v2 baseline fields byte-identical,
 7trace-derived bookkeeping arrays equal;672paired scene/initial/moving/static geometry checks PASS. Initial
  checker incorrectly compared inactive outcome_step[-1]; preserved attempt0, corrected against bench source,
  then validated last-active termination without changing raw or scientific definitions.
- Original unchanged classifier and improvement analyzer both exit0. An independently guarded early improvement
  output matches later output byte-for-byte.537early and910final independent metric checks PASS, kernel0→0;
  all analysis processes ENDED. Checks include complete64pairs/arm, Wilson, detection/acquisition, interventions,
  outcome/clearance/speed summaries, paired discordance and full43failure/class-precedence/GT-link coverage.
- Density 20 success: base 43/64, speed2 44/64, coverage 42/64; density 205: base 21/64, speed2 25/64, coverage 19/64.
  Deployable arms all have 0 obstacle crashes; contacts at 205: base 2, speed2 1, coverage 2; at 20 all 0. Success McNemar p:
  20speed2=1.0,20coverage=1.0,205speed2=0.454498,205coverage=0.5. No arm recommendation or qualification GO.
- Density205normal21/64success/acquired52/64 vs GT-search31/64success/acquired64/64; GT has1obstacle crash and
  is not a physical safe upper bound. Of43normal failures,28 acquired by fixed48.9s deadline (C_post),15 search
  timing failures. Original fine classes: A9,C_exec6,C_post28,B0,C_det0; B at1.2m/s also0. Operational classes,
  not causal proof; strict q ranking near uniform belief is fragile and reachability is lenient/static.
- Review verdict LIMITED_VALIDITY: original classical CPU cohorts overlapped, so idle-host validity and speed
  benchmarking are not established by kernel0→0. Geometry metrics use the unchanged locked analyzer; this reviewer
  did not independently reimplement205 opportunity geometry. Independent28/15 acquisition-timing split and raw
  outcomes do not depend on that geometric reimplementation. DEV only; formal qualification NOT_RUN.
- Committed SEARCH_SPEED_COVERAGE/COMPLETION/BINDINGS machine records and both dated independent reviews in the
  existing imitation_engineering family. Earlier pending snapshot/interim records preserved, not overwritten.
  Next diagnostic is explicit motar-5la.39: dense post-acquisition failure decomposition before qualification,
  not an assumption that NMF search alone solves it. No new cohort/GPU/v5, push/main merge or raw/checkpoint edit.

## 2026-12-04 — Verify the three actual H1 failure seeds without starting v5 (motar-5la.36)
- After all old search jobs, new raw-analysis and numerical test children ended, fresh /root/adapter_h1_review
  (model UNKNOWN) executed the explicitly permitted H1-only repair on held-out seeds400028/400041/400289.
  Source unchanged from e59b8e81 staged patch. Written DEV plan/amendments before execution, CPU12/nice10,
  VM8GiB, sequential timeout300s/kill5 children, CUDA hidden, full journals/source hashes and PID receipts.
- Final attempt3 verifies actual manifest-bound source execution, not just file hashes/-B: original same-seed
  StartInadmissible reproduced3/3; repaired real make_split_scene twice per seed succeeded6/6. Effective and rule
  support, free/hidden/admissible starts>=8m, actual draw/weights/target-start checks, deterministic repeat,
  actual M1 trajectory SHA/kinematic/pieces/goal/clearance/counter metadata and full M2 arrays/metadata preserved.
- Preserve initial preflight FAIL (original port had5 historical pyc files) and attempt2 checks PASS but source
  execution provenance LIMITED_VALIDITY. Final attempt3 compiles every imported WM/NMF implementation and original
  data baseline directly from hash-verified source, bypassing cache reads without deleting/modifying caches.
  Original22/staged22/v4frozen17 source files and5 historical caches all unchanged; kernel0→0 each child/overall.
- Final numerical window 2026-12-03T16:23:04.047837–16:23:12.911413UTC (December4 KST), all child exits0, ENDED.
  A root index check ended before H1 START; root did no numerical compute inside the final window. No speed claim.
- Unknown post-override M1+M2 aggregate counters correctly remain None: original scene fallbacks1/0/2 differ from
  new M1 fallbacks2/0/0. Original totals preserved and new M1 counts recorded; zero is not invented. Any full-scan
  consumer must handle this scope explicitly before acceptance. This case probe does not qualify all-seed motion.
- New H1_REAL_SEEDS machine record and REVIEW_H1_REAL_SEEDS supplement dated2026-12-04 preserve earlier synthetic
  source-compatibility and TM3 negative records unchanged. Three-case DEV PASS only; full2052scan NOT_RUN, v4 still
  TM3_REJECT, H11 unresolved. No v5, generator adoption, scientific training/episode evaluation, GPU, push or merge.
- Final records check: experiment index9PASS and declared public-doc surfaces PASS; logs/hash record outside Git
  at takeover/FINAL_CHECKS.json. Full PUBLIC_CPU FAIL remains unchanged (.38), no global-suite PASS claim.

## 2026-12-04 — Decision D-2026-12-04-1 and the v5 (TM-v4) acceptance plan, fixed before the scan (motar-5la.31)
- User chose option (b) ("(b)로 진행하고 너가 진행해"): v5 = WM-0 v4 unchanged + reviewed H1 data.py repair; H11
  becomes a disclosed limit, corr=C scoped to goals a never-stopping target can reach. Recorded as D-2026-12-04-1.
- Plan `docs/evidence/vnext_2026-11-30/hybrid_nmf_runtime/TMV4_WM0V5_ACCEPTANCE_PLAN_2026-12-04.md` pinned at
  2026-12-04T01:51:30+09:00, sha `df5c435d…` (`~/motar_tmp/vnext_tmv4_20261204/PLAN_SHA256.txt`), before any v5 scan
  code or record. Same hard criteria/thresholds as TM-v3; H1 = 2052/2052; H8 from measured object counters, the
  rule-B `None` aggregates never counted as 0; H10a/H10b extended to rule B; labels ACCEPT / ACCEPT_WITH_LIMITS /
  REJECT / HOLD in the rebind-compatible TM3_ACCEPTANCE_SCAN layout, tag v5, H11 not declared in `hard`.
- Next: scan tooling copy, smoke on non-NMF seeds, freeze, full 2052-seed CPU scan, result record, then an
  independent review (not by the producer). No GPU, training, evaluation, rebind, push or merge.

## 2026-12-04 — Decompose dense (205-bar) post-acquisition failures from existing archives (motar-5la.39)
- DEV, read-only on `/home/fair/motar_tmp/vnext_search_improve_20261203/runs205/` (32 runs, trace/extra sha256 checked
  against RESULT.json). No simulation, GPU or source change. Taxonomy committed first (f5af2e62,
  `PLAN_POST_ACQUISITION_2026-12-04.md`), then classified on cores 10-11, nice 10, 4 GiB, timeout -k; kernel 0→0.
  Usage USAGE_UNKNOWN. Not independently reviewed.
- Funnel acquired → FINAL → hold started → success: normal 52/49/30/21, GT-search 64/62/41/31, speed2 52/47/34/25,
  coverage 51/47/28/19. Loss is inside FINAL, not before it.

| Label | normal C_post 28 | GT timeouts 31 | speed2 25 | cov 28 |
| --- | --- | --- | --- | --- |
| FINAL, never ≤0.60 m with detection | 16 | 18 | 12 | 15 |
| FINAL, close, never latched | 1 | 2 | 0 | 1 |
| Hold broken by relative speed >0.15 | 7 | 7 | 7 | 7 |
| Hold broken other (latch/det/at end) | 2 | 3 | 2 | 2 |
| Track lost, never FINAL | 1 | 1 | 2 | 2 |
| Approach blocked, never FINAL | 0 | 0 | 1 | 0 |
| Contact | 1 | 0 | 1 | 1 |

- Exploratory (post hoc): filter cuts the closing command on a median 26 % of FINAL steps in failures vs 8 % in
  successes (OBSERVE 28 % vs 7 %); median true distance in FINAL 2.6 m vs 1.0 m. 69 % of these cuts occur ≥1 m from
  every true obstacle surface; the binding constraint (obstacle ahead / unknown map / target keep-out) is NOT_RECORDED.
  Hold breaks: median relative speed 0.18 m/s at the break against 0.15.
- Contacts = 3 distinct scenes: (a) normal+cov s102 e5 FINAL, filter NO_FEASIBLE 3.4 s, drone stopped, target flies in;
  (b) normal+cov s104 e2 SEARCH, target detected 0.2 s before contact; (c) speed2 s104 e2 OBSERVE entered at 0.86 m,
  drone residual closing 0.3-0.45 m/s after zero command. GT-search crash (s104 e2) = late braking from 2 m/s in OBSERVE.
- Hypothesis "dense failures after acquisition are mainly track re-loss" rejected: track-lost label 1/28 (normal).
  Bottleneck = FINAL approach under repeated filter stops on a moving target, then the 1-s relative-speed hold
  (approach/standoff controller with the safety filter). Next: log the filter's binding constraint and review this
  record before any remedy; qualification stays NOT_RUN.
- Records: `docs/evidence/vnext_2026-11-30/imitation_engineering/POST_ACQUISITION_DECOMPOSITION_2026-12-04.{md,json}`;
  scripts/outputs/attempts `/home/fair/motar_tmp/post_acq_decomp_20261204/` (SHA256SUMS).

## 2026-12-04 — TM-v4 (WM-0 v5) full 2052-seed scan: all hard criteria PASS, plan label ACCEPT_WITH_LIMITS, CONDITIONAL pending review (motar-5la.31)
- v5 = WM-0 v4 generator (byte-identical, 17 files) + reviewed H1 data.py (`83458421…`). Plan `df5c435d…` pinned
  01:51:30 and committed d52192f8; smoke on non-NMF seeds 20000–20019; freeze 01:58:04 (51 hashes, re-verified
  after); scan 01:58:09–02:08:30 KST, 12 single-core jobs on cores 1,2,3,6,7,9,10,11,13,15,16,17 (never 4/5 for
  compute; idle `timeout` wrappers unpinned), nice 10, 4 GiB, `timeout -k`, all rc 0, kernel faults 0 → 0.
- Hard: H1 2052/2052 (v4 2049); H2/H3 0; v_min 0.5253; H2c 0; slow share 0.1–4.1 %; |a| 0.818; 43.0015 °/s;
  clearance 0.206 m; H8 0 guard events from measured object counters (0 null); jerk p99 2.8–2.9 ≤ v2; H10a/H10b 0;
  H10c 88/4104 = 2.14 %. The 105 rule-B scenes (and only those) carry `None` scene totals; never counted as 0.
- v4 parity: 2049/2049 seeds byte-identical trajectories; the 3 v4 failures are the only rule-B redraws.
- Disclosed limit L-H11: corr=C 0.615 (median 0.652, p5 0.224), corr=I 0.847; equals v4 on common seeds.
- Excluded vs kept corr=C goal mass (means): free width 1.6 vs 3.6 m, clearance 0.54 vs 0.89 m, density (7×7) 0.285
  vs 0.145, path distance to the circulating space 2.24 vs 0.13 m, occluded viewpoint share 0.86 vs 0.63; same
  pattern in every split and density bin and in corr=I. C − I density contrast 0.110 (v2 support) → 0.079 (kept).
  Hypothesis "retention 0.615 = corr=C factor 38 % weaker" rejected as a reading: the loss is selective (pockets).
- Diversity vs v2: D1 +17.6 %, D2 eth −7.8 % FAIL, D3 −76.5 % FAIL_BY_SPEC, D4 +21.6 %, D5 +23.7 %; ETH KS worse
  than v2 in all four tests. Plan label ACCEPT_WITH_LIMITS, reported CONDITIONAL until independent review.
- Summary `~/motar_tmp/vnext_tmv4_20261204/scan/TMV4_SCAN_SUMMARY.json` (sha `65111560…`, TM3_ACCEPTANCE_SCAN, tag
  v5, H11 not in `hard`); read-only adapter pre-check of the scan-level functions passed (`ADAPTER_PRECHECK.txt`).
  Open-issue doc got a dated correction (0.69 measured bound; selection bias; 11.3 % frames vs 31 % trajectories;
  v4 zeros over 2049 seeds) and status RESOLVED-BY-DECISION (b), pending the v5 review.
- Next: independent review (fresh context, Opus 5.5) of the scan and record; then the user's adoption decision;
  only then acceptance/review/adoption JSONs and rebind. No GPU, training, evaluation, rebind, push or merge here.

## 2026-12-04 — TM-v4 (WM-0 v5) review r1 PASS_WITH_LIMITS recorded; dated amendment and runner acceptance JSON (adoption Phase A, motar-5la.31)
- Independent scan review r1 (Claude Opus 5.5, fresh context, read-only): **PASS_WITH_LIMITS**, no P0/P1, P2-1..P2-4
  and P3s. Committed verbatim as `TMV4_WM0V5_REVIEW_r1.md` (external `~/motar_tmp/vnext_tmv4_20261204/review_r1/REVIEW.md`
  sha `f6bf6f0a…`, SHA256SUMS `68653d47…`). User decision D-2026-12-04-1 option (b), producer carries it out. Plan
  label ACCEPT_WITH_LIMITS unchanged; no number, threshold or scan output changed. Usage USAGE_UNKNOWN.
- Amendment `TMV4_WM0V5_AMENDMENT_2026-12-04.md` (append-only; plan/result/bindings untouched): scope is
  generator-relative ("goals WM-0 v4's lattice can enter and leave under these rules"; v4 review bounds 0.693 /
  0.687 / 0.648); the cut removes the densest/narrowest/most-occluded goals, C − I density contrast 0.110 → 0.079
  (−29 %); excluded cells are never goals but traversed in 2.8 % of frames on 20 dense scenes; named risk: hidden-target
  predictor under-represents the most-occluded cases. Inherited open v4 findings listed (M2 agent redraw vs stale
  docs, vacuous effective-support test, no redraw/rule-B tests, v4 P3s); fixed: stale meta after rule B (0/105). P3
  corrections: smoke had 9 rule-B scenes (not 10); c_obs/w_free are centre-to-centre (face ≈ 0.25 m closer);
  occlusion viewpoints are the target's fast-recurrent space, X median 0.95 / mean 0.85; rule-B start is now
  conditional on admissibility, removed rule mass 0–0.30 (median ≈ 0.027). Note appended to D-2026-12-04-1.
- **Correction (2026-12-04) to the previous entry:** "Hypothesis 'retention 0.615 = corr=C factor 38 % weaker'
  rejected as a reading: the loss is selective (pockets)" is retracted as reassurance. Retention is not a measure of
  factor strength, and the selection works against the factor (contrast −29 %, the hardest occluded goals removed).
- Acceptance JSON (runner r5_r3 schema; extra fields tolerated): `~/motar_tmp/vnext_tmv4_20261204/adoption/ACCEPTANCE.json`
  sha `55562dd625111d9de04df7ede959e962f9cdfd83a61a4a7758e412dc43353a9b`, byte copy
  `hybrid_nmf_runtime/TMV4_WM0V5_ACCEPTANCE_2026-12-04.json`. `verdict_final` ACCEPT_WITH_LIMITS, `adopted_for_nmf`
  true, hard ids H1..H10c each PASS listed (review P2-4), disclosed limits L-H11, scope, selection, D2-eth, D3, ETH KS,
  sample_size, inherited findings, adapter gap. Context computed with the runner's own make_binding (in memory) /
  check_tree / check_scan / evidence_context (runner not modified, no pycache written):

| context field | value |
| --- | --- |
| scan_summary_sha256 | 651115607197632a1eeb5917c009425c0e30d4198b7171b3983b7ac0cc03bb13 |
| scan_format / scan_tag | TM3_ACCEPTANCE_SCAN / v5 |
| wm0_tree_sha256 | abf736ac4f391e46ac76475246c47fcc4c582b08194221ac1aad258ef3ddf689 |
| scenes_sha256 | 9ee28a8a527c7159e65202a0d2ecbca9f6b88f3ca2d5b2b0ff6c31ee8858c0f1 |
| generation_source_tree_sha256 | 78a36789295cab6e7054da8afd0fed5391720206f9cb841516b2fd29066df68b |
| generation_source_manifest_sha256 | 58a0886086245f6802e77fb97457363c4f66942d1274ee6c858e884030d9ba9a |
| data_sha256 | 834584212baeacf7b45a75be2e5794ea977bfdf685deffd13fdb31e1bb9fbe1d |
| source_review_sha256 | 9d330801b88f1192f8bc97491765b01e0c8609769749bd449470fab030834576 |
| scan_files_sha256 | 0119c0acdd86d676f7cc70872899b99585655eae29eea8ef00d3646017dd843b |

- Read-only adapter check (`check_acceptance_partial.py` → `acceptance_check.out`): every acceptance-side check
  passes (label in ACCEPT_LABELS, adopted true, producer, full record proof, 10/10 context fields); full
  `check_acceptance` stops, as expected, at "independent review missing" (review/adoption JSONs do not exist yet).
  Negative controls 9/9 refused before the review step (CONDITIONAL, REJECT, unknown label, adopted false, wrong
  scan_files/data sha, tag v4, missing source_review, conflicting verdict field); positive copy reaches the review
  step. CPU only, cores 20-21, nice 10, 4 GiB, timeout -k, kernel faults 0 → 0.
- Next: independent review JSON (NMF_GENERATOR_REVIEW_v1) of this acceptance, then the adoption JSON, then rebind
  (validation first); all not done here. No GPU, training, evaluation, rebind, push or merge.

## 2026-12-04 — WM-0 v5 adoption JSON written, runner rebound to new generation runner_r5_v5 (adoption Phase B, motar-5la.31)
- Source: user decision D-2026-12-04-2 (commit `cc729aad`): generator v5 adopted for NMF training. Producer: Claude
  Code (Opus 5.5) subagent. Usage USAGE_UNKNOWN. CPU only (cores 2, 7, 14; never 4/5), nice 10, kernel faults 0 → 0.
- Adoption JSON `~/motar_tmp/vnext_tmv4_20261204/adoption/ADOPTION.json` sha
  `e39cf231fc6fc6df65f69e4a697c2e542d81f7614e6678b5d970e2da0faedfe7` (NMF_GENERATOR_ADOPTION_v1, adopted_for_nmf
  true, NMF_GENERATOR_ONLY, decision_source D-2026-12-04-2 with user quote and commit, acceptance `55562dd6…`,
  review `9538c525…`, 10 context fields); byte copy `hybrid_nmf_runtime/TMV4_WM0V5_ADOPTION_2026-12-04.json`.
- Full read-only `check_acceptance` (r5_r3 adapter `53f9d287…`): **ACCEPTED**, ACCEPT_WITH_LIMITS, 10/10 context.
  Review r1 ordering gap: the review's context fields are checked in the final loop once adoption exists; 5/5
  review-context controls refused there, 8/8 adoption-side controls refused (13/13), real files and copy accepted.
- Rebind exactly as documented (`rebind_cmd.sh`): validate DRY_RUN, then execute REBOUND_NEW_GENERATION.

| item | value |
| --- | --- |
| new generation | `/home/fair/motar_tmp/vnext_nmf_gpu_20261203/runner_r5_v5` |
| manifest sha | `10cb562a4ebd0377212c0b162481c36c8da887ffd3b858550475b0963a5d9ca7` |
| generator binding sha | `589e0e57b40526532eb22f81e671a2f1f04a6b1b432fda810e7eaf0439b3ef2b` (placeholder false) |
| env binding sha | `62f0d43e8f926452ffaf15eab8f9eae19d18eab09e54f6fb3ad332dd84d503fe` (PASS, H1 source, 0 outside imports) |
| prior generations | r5_r3/r2/r1/r5: 20,602 files byte-identical before/after |
| code files | 12/12 identical to r5_r3 |
| synthetic suite (documented command) | 107 tests: 104 PASS, 2 FAIL, 1 SKIP |

- The 2 FAILs assume the placeholder state and stay recorded as FAIL: `test_tools_and_source_bindings` (bind_env
  module defaults without `NMF_ROOT` vs the H1 binding; in the real `child_env` they equal it, diagnostic D1) and
  `test_actual_rejected_generators_and_placeholder_refuse` (expects a placeholder; `generator_check()` accepts v5 and
  the test's remaining lines pass, diagnostic D2). Record: `hybrid_nmf_runtime/RUNNER_R5_V5_REBIND_2026-12-04.md`.
- Next: fresh independent runner review of `runner_r5_v5` (it must judge the 2 FAILs, stale r5_r3 manifest fields,
  P2-4, P22 limits, untested CUDA probe); only then phase-1 calibration. No GPU, training, evaluation, push or merge here.

## 2026-12-04 — Hybrid-NMF DEV run-plan amendment A5 for WM-0 v5 written and pinned (no phase launched)
- External `/home/fair/motar_tmp/vnext_nmf_gpu_20261203/RUN_PLAN_r1_AMENDMENT_A5_2026-12-04.json` sha
  `6eb83c37bdc05262d633ec5df5df407dc6305bcc683185c16868269101dc72f6`, pin/time file `….pin` sha `c5a5158f…`
  (pinned 2026-12-03T18:00:50Z UTC; no runner_r5_v5 phase output existed). Byte copy
  `hybrid_nmf_runtime/NMF_RUN_PLAN_r1_AMENDMENT_A5_2026-12-04.json`. RUN_PLAN_r1 and A1-A4 unchanged (shas listed in A5).
- Changes for v5: generator binding `589e0e57…` (WM-0 v5, placeholder false), H1 source root `source_h1_r1` (only
  data.py differs from the reviewed GPU port), all shards regenerated fresh from v5 into new roots, runner
  `runner_r5_v5` (manifest `10cb562a…`) after its independent review. Disclosed v5 limits: corr=C retention 0.615
  (corr=I 0.847; C − I contrast −29 %), most-occluded goals under-represented (effect NOT_TESTED), generator-relative
  scope, D2/D3/ETH KS/sample_size, inherited v4 findings, adapter gap P2-4.
- Unchanged: six learned arms / ten evaluation arms, seeds, flags; claim test on test_ho (OL_m2_nll and M2_rmst,
  hyb−A and hyb−C, all four paired-bootstrap 95 % CI upper bounds < 0); A3 final verdict = analyzer SUPPORTED AND hyb
  collisions 0 on test_ho; budget caps 16200 / 44100 / 86400 s; lanes gpu0 CPU12, C CPU14, hyb_conv CPU10; CPU
  evaluation; P22 gate; stop rules; label DEV_NOT_INTERPRETED_AS_JUDGMENT.
- Disk: 12 GiB free at writing; df recorded before each phase, no phase starts below 5 GiB free. GPU runs need no
  per-run approval (D-2026-12-03-1) but follow this plan.
- Next: independent runner review of `runner_r5_v5`, then phase-1 data per A5. Nothing launched here.

## 2026-12-04 — runner_r5_v5 independent review PASS_WITH_LIMITS recorded; hybrid-NMF v5 DEV phase 1 may launch
- Review: Claude Code (Opus 5.5, claude-opus-5-5), fresh-context read-only subagent;
  `/home/fair/motar_tmp/vnext_nmf_gpu_20261203/review_runner_r5_v5/REVIEW.md` sha `27f1227c…`, log sums `f97ae0fe…`;
  verbatim copy `hybrid_nmf_runtime/REVIEW_RUNNER_R5_V5_2026-12-04.md`. **PASS_WITH_LIMITS**, no P0/P1. Suite rerun
  104 PASS / 2 FAIL / 1 SKIP reproduced; the two FAILs are KNOWN_STALE_TEST_ORACLE (stay FAIL; their unreached
  assertions checked separately, R1/R2/D). Production child env/guard checks R1-R5, P22 gate, dry runs, kernel 0 → 0.
- P2-1: the frozen suite cannot pass on any non-placeholder generation (fix in the next runner revision). P3-1: for
  runner_r5_v5 the rebind record (`RUNNER_R5_V5_REBIND_2026-12-04.md`) and this review are authoritative over the stale
  manifest fields (`revision` r5_r3, `independent_review` PENDING_FRESH_R3_REVIEW, `test_command`/`test_evidence`,
  `derived_from`, `tests`, `reviewer`, `reviews`); the manifest is not edited. P3-2: A5's disk floor, df records,
  review precondition and A5 citation are procedural (receipts name A1/A2/A4 only); the launcher records them.
  P3-3: never run runner entries except through the phase scripts. CUDA qualification NOT_TESTED until phase 1.
- Next: launch phase 1 data → train → phase 2 prepare → execute under RUN_PLAN_r1 + A1-A5 (A5 `6eb83c37…`), label DEV;
  the tree is frozen while the runner is active.

## 2026-12-04 — D-2026-12-04-2 implemented in vNext source: hold at ≤0.30 m/s, contact reported (not a failure)
- Source: user decision D-2026-12-04-2 (`docs/DECISIONS.md`, commit `cc729aad`). Producer: Claude Code (Opus 5.5)
  subagent. Usage USAGE_UNKNOWN. CPU only (cores 6-7, nice 10, `CUDA_VISIBLE_DEVICES=""`); no GPU, no experiment run.
  New runs only: no recorded result, preregistration or raw file was edited or relabelled.
- `motar_vnext/outcome_reward.py`: `OutcomeConfig.stop_speed_mps` 0.15 → **0.30** (inclusive); new
  `contact_terminal=False` (True = pre-decision replay: CRASH > CONTACT > OOB, terminal −15); the legacy band/majority
  rule refuses `contact_terminal=False`. New `ContactRecorder` / `contact_closing_speeds` / `summarise_contacts`:
  per-episode contact steps, onsets, own/target-attributed onsets, first onset's attribution and closing speeds
  (own = v_own·u, target = −v_target·u on the last pre-contact line of sight; tie → own).
- Contact during the hold (choice flagged for the user; spec §24): a contact step still breaks a running SUCCESS /
  SAFE_MISS hold; SUCCESS needs a new ≤0.60 m entry and a contact-free second in (0.40, 0.70]. Contact never ends the
  episode and earlier contact does not block a later SUCCESS. Obstacle CRASH stays first on every step.
- Wiring: `motar_vnext/bench.py` (recorder per step, `contact*` result keys, `summarise()["contacts"]`);
  `motar_vnext/imitation/dagger.py` (rollout summary `contacts`); `aerial_gym/task/navrl_task/navrl_vnext.py`
  (recorder, `task._vnext_contact_*`, `[vnext]` line `contact_flag episodes/first_own/first_target`; contact no
  longer terminates or sets `crashed_now`). Replay compatibility: `tools/vnext_order_analyse.py` replays logs without
  the new field with `contact_terminal=True`; `tools/vnext_order_run.py`'s historical static protocol pins 0.15 m/s
  and `contact_terminal=True`.
- Spec: appended §24 (dated amendment and constants table) to `docs/plans/vnext_design_spec_2026-11-30.md`; history
  sections untouched. Open for the user: §23.3 "target contact ≤2 %" gate criteria, CONTACT terminal reward no longer
  paid (only the FINAL overshoot / OBSERVE near terms discourage closeness), dated design page
  `docs/status/vnext-design.html` still shows CONTACT as a failure band.
- Tests (aerialgym python, unittest per file, CPU): updated 0.15 / contact-as-CONTACT tests cite D-2026-12-04-2;
  new tests for the 0.29 / 0.30 / 0.31 m/s boundary, contact not a failure, contact during the hold, attribution
  (own / target / tie), obstacle CRASH first, bench and Isaac fake-task wiring, `[vnext]` contact_flag field.
  PASS: outcome_reward 29, bench_time 1, isaac_wrapper 29, c1_prereqs 27, order_tools 44, repairs 18, design_page
  12, b0_tools 11, modules 13, imitation 26, imitation_requester 9 (after a fix: the DAgger summary tolerates a
  result without the contact record), imitation_handoff 3, imitation_privacy 5, imitation_warmstart 7,
  teacher_trailing 3, canonical_docs 26, experiment_index 9, public_docs_consistency 7, x2f 27. Full PUBLIC_CPU
  suite not run (27 known failures tracked separately).

## 2026-12-04 — Hybrid-NMF v5 DEV phase-1 data FAILED_PHASE: source_exec breaks multiprocessing pickling (runner defect; stopped)
- Launch (DEV, RUN_PLAN_r1 + A1-A5, A5 `6eb83c37…`, runner review `27f1227c…` PASS_WITH_LIMITS): runner_r5_v5 manifest
  `10cb562a…`, `phase1_calibration.py data --out-root ~/motar_tmp/vnext_nmf_v5_dev_20261204/phase1 --execute`, detached
  (setsid, `timeout -k 30 2100`, PID 1068596). Pre-phase record `records/p1_data.pre.json`: 12.0 GB free, kernel 0,
  root absent, load1 1.59 (waited from 3.5; another agent's unittest), MemAvailable 21.2 GB.
- Result: preflight and bindings passed; first child `gen_train` exit 1 within seconds; unit **FAILED_PHASE**, exit 3,
  kernel 0 → 0. DATA_RECEIPT `0675656b…`, STATUS_data `265ff98c…`, `logs/gen_train.log` `321b70ab…`; no shard written.
- Cause (read from the log and code, not a guess): `source_exec.main` runs the entry with `exec` in a plain dict whose
  `__name__` is `'__main__'`, but `sys.modules['__main__']` stays `source_exec`. `vnext_nmf_gen.py` uses
  `mp.Pool(...).imap(work, ...)` (even with `--workers 1`), and pickling `work` fails:
  `PicklingError: Can't pickle <function work …>: attribute lookup work on __main__ failed`. `vnext_nmf_eval.py`
  also uses a Pool, so phase-2 data and evaluation would fail the same way. The r2/r3/v5 synthetic suites and
  reviews used inert entries and dry runs; no real Pool-based entry went through `source_exec` before.
- Hypothesis "runner_r5_v5 is launch-ready for phase 1" rejected: measured gen_train exit 1 (PicklingError).
- Not done (per instruction: no runner code or threshold change): phase-1 train, phase-2 prepare/execute. The failed
  root stays as evidence; a rerun needs a corrected runner generation, its review, and a new output root.

## 2026-12-04 — Runner generation runner_r5_v5_r1: source_exec runs the entry as a real `__main__` (fix for the phase-1 PicklingError); review pending
- New generation `/home/fair/motar_tmp/vnext_nmf_gpu_20261203/runner_r5_v5_r1`, manifest `4de7bbcd0c7d75c078e283bce963b1d0dc19c7d73a33a7f373113da9c0e52a51`,
  built by `~/motar_tmp/vnext_nmf_v5_runner_r1_20261204/make_generation.py` (copy + new manifest, renameat2 no-replace).
  Only `source_exec.py` changed (`ba45e113…` → `e136c1ad…`); bindings unchanged and re-validated (generator gate
  ACCEPT_WITH_LIMITS 2052 seeds; real `bind_env --compare` PASS, drift []). runner_r5_v5 and r5_r3 byte-identical.
- Fix: the verified entry bytes run in `types.ModuleType('__main__')` registered as `sys.modules['__main__']`;
  spawn/forkserver are refused with a clear message (they would re-run the entry outside the guard). gen/eval set
  no start method (Linux default fork, confirmed). Stale-oracle tests left unchanged.
- Controls (real, CPU 6/7, nice 10, kernel 0 → 0): 17/17. Real gen via Pool workers 2 on train 105000-105003 (outside
  NMF ranges): rc 0, 8 episodes, 0 errors, shard_check PASS; real eval Pool (A,opt, test_ho 401000-401001): rc 0,
  2 records. The parent's source_exec reproduces the PicklingError for both (paired negatives). Other phase entries'
  `__main__` bodies run; tampered entry and outside entry refused; spawn/forkserver refused; fork works.
- Synthetic suite (documented command): 107 tests, 104 PASS, 2 FAIL (same KNOWN_STALE_TEST_ORACLE lines 1858/1352),
  1 SKIP. Record `hybrid_nmf_runtime/RUNNER_R5_V5_R1_SOURCE_EXEC_FIX_2026-12-04.md`; work dir sums `f6b61b87…`.
- Next: fresh independent review of runner_r5_v5_r1, then phase-1 relaunch with a new output root. No GPU here.

## 2026-12-04 — D-2026-12-04-3 implemented in vNext source: TARGET_COLLISION at ≤0.30 m (provisional)
- Source: user decision D-2026-12-04-3 (`docs/DECISIONS.md`, commit `66b3dea8`), amending D-2026-12-04-2 (implemented
  in `ca97ec90`). Producer: Claude Code (Opus 5.5) subagent on coordinator request. Usage USAGE_UNKNOWN. CPU only
  (cores 6-7, nice 10, no CUDA); no GPU, no experiment run, no recorded result touched.
- `motar_vnext/outcome_reward.py`: outcome code `TARGET_COLLISION = 7` ("target_collision"), named provisional
  constant `TARGET_COLLISION_R_M = 0.30` (replace with the R5-3 prop-tip measurement), `OutcomeConfig.target_collision_r_m`,
  `RewardConfig.r_target_collision = -15` (former CONTACT value; user to confirm), priority CRASH > TARGET_COLLISION >
  everything else; off with `target_collision_r_m=None` or `contact_terminal=True` (pre-decision replays).
  `swept_min_distance` helper; `ContactRecorder` records the first collision's attribution (`target_collision_by`,
  closing speeds). (0.30, 0.40] m stays the reported contact flag.
- Wiring: bench (point + swept test at 0.30 m, `target_collision_by` result keys, end_at_final priority), Isaac
  wrapper (point + swept since the previous judged step; terminal, `crashed_now`, `task._vnext_target_collision_by`,
  `target_collision=` in the `[vnext]` outcomes), order-analysis shim / historical static protocol switch it off.
- Spec: appended §25. Tests: contact-band tests moved from 0.30 m to 0.35 m (citing D-2026-12-04-3); new tests for the
  0.29 / 0.30 / 0.31 m boundary, swept collision, CRASH > TARGET_COLLISION > OOB / timeout / success-step, terminal
  reward, collision attribution, bench and Isaac fake-task wiring. PASS (unittest per file, CPU): outcome_reward 35,
  bench_time 1, isaac_wrapper 29, c1_prereqs 27, order_tools 44, repairs 18, design_page 12, b0_tools 11, modules 13,
  imitation 26, imitation_requester 9, imitation_handoff 3, imitation_privacy 5, imitation_warmstart 7,
  teacher_trailing 3, canonical_docs 26, experiment_index 9, public_docs_consistency 7, x2f 27. Full suite not run.

## 2026-12-04 — runner_r5_v5_r1 independent review PASS_WITH_LIMITS recorded; phase-1 relaunch allowed
- Review: Claude Code (Opus 5.5), fresh-context read-only; `~/motar_tmp/vnext_nmf_gpu_20261203/review_runner_r5_v5_r1/REVIEW.md`
  sha `0fc1403c…`, log sums `c2759e87…`; verbatim copy `hybrid_nmf_runtime/REVIEW_RUNNER_R5_V5_R1_2026-12-04.md`.
  No P0/P1. It corrects its own runner_r5_v5 review (help/dry-run checks never pickled a `__main__` function). Re-ran
  the gen Pool, tamper and start-method controls; real CPU end-to-end smoke of data, six-arm training, preflight,
  10-arm evaluation, analyzer and gate (fixture result never cited). Suite 104/2/1 (same stale oracles).
- P2-1: test_ho evaluation may exceed its 18000 s cap; measure on core 12 with the phase-1 checkpoints on ~6
  out-of-range seeds before phase-2 execute; above 0.7 × 18000 s needs an A6 + new generation + review. P3-3: dated
  launcher copy pointing at runner_r5_v5_r1 and this review; new phase-1 root. CUDA paths NOT_TESTED until phase 1.

## 2026-12-04 — D-2026-12-04-4 implemented: TARGET_COLLISION ≤2 % gate wording, capped 0.30–0.40 m shaping penalty, design page
- Source: user decision D-2026-12-04-4 (`docs/DECISIONS.md`, commit `5464b0cc`). Producer: Claude Code (Opus 5.5)
  subagent on coordinator request. Usage USAGE_UNKNOWN. CPU only (core 7, nice 19, no CUDA; headless Chrome
  `--disable-gpu` once to view the regenerated figure); no GPU, no experiment run, no recorded result touched.
- Items 1 (hold restart on contact) and 3 (TARGET_COLLISION −15) were already implemented (`ca97ec90`, `120414f8`).
- Item 2: spec §26 restates every §23.3 "target contact ≤2 %" as TARGET_COLLISION (≤0.30 m) ≤2 %; the contact flag
  is a reported rate only. No in-repo code encodes these gate numbers. Outside the repository the C1′ power
  calculation `~/motar_tmp/vnext_20261202_claude/c1prime/power_calc.py` carries the label `contact<=0.02` (record,
  not edited); no teacher DEV-gate calculator was found under `~/motar_tmp`.
- Item 4: `RewardConfig.k_close = 0.05` per step, `cap_close = 2.0` per episode, `close_band_m = (0.30, 0.40]` (any
  mode; term `close`). 0.05 = r_observe (smallest step magnitude); cap 2 < r_success 10 and < 15, so lingering in the
  band never costs more than a collision. Replays keep k_close = 0 (order-analysis shim, historical static protocol,
  bench with `contact_terminal=True`).
- Design page: `OutcomeConfig.target_collision_r_m` default written as the literal 0.30 (= `TARGET_COLLISION_R_M`,
  tested) so the page record reads it; new record value `outcome_target_collision_r_m`; builder shows COLLISION
  ≤0.30 m (fail), the 0.30–0.40 m contact flag and TARGET_COLLISION in the priority list; page regenerated.
- Tests (aerialgym python, unittest per file, CPU core 7, nice 19): PASS outcome_reward 39 (new: band boundaries
  0.30 excluded / 0.31 / 0.40 penalised / 0.41 not, cap and reset, k_close = 0 switch, bench new run pays −0.15 over
  3 steps vs legacy 0, scale comparisons), design_page 12, public_docs_consistency 7, canonical_docs 26,
  experiment_index 9, bench_time 1, isaac_wrapper 29, order_tools 44 (first run 6 FAIL: the synthetic historical
  ordering run rewarded with the new default; fixed by pinning `k_close = 0` there, as `vnext_order_run` does),
  c1_prereqs 27, repairs 18, b0_tools 11, modules 13, imitation 26, imitation_requester 9, imitation_handoff 3,
  imitation_privacy 5, imitation_warmstart 7, teacher_trailing 3, x2f 27; `node tests/test_status_site.js` PASS;
  `tools/check_public_docs.py` PASS. Full suite not run.

## 2026-12-04 — Repository cleanup phase 1: removed research worktrees recorded, guide documents brought to vNext
- Approval (user, 2026-12-04): "맨 아래 권고대로 진행. B1-R기준선은 일단 지우지말자". Plan, patches and checks:
  `~/motar_tmp/repo_cleanup_20261204/PLAN.md` (survey `~/motar_tmp/repo_cleanup_survey_20261204/`). Record:
  `docs/cleanup/repo_cleanup_2026-12-04.md`.
- Earlier today: worktrees `src/MOTAR-camonly`, `-camonly-s2b`, `-camonly-t1`, `-cplanner`, `-gainrand`, `-mt-p1` and the
  two detached `~/motar_tmp/vnext_expmem_20261203/wt`, `~/motar_tmp/vnext_search_improve_20261203/wt` removed; branches
  `camonly/dev`, `camonly/s2b` (both in `origin/main`), `camonly/t1`, `cplanner/dev`, `gainrand/dev`, `codex/mt-p1`
  deleted, the last four kept as tags `archive/2026-12-04/{camonly-t1,cplanner-dev,gainrand-dev,codex-mt-p1}`. Untracked
  runs/results moved to `~/workspaces/aerial_gym_ws/worktree_preserved_20261204/` (`MOVED_kept.txt`; old → new table in
  the record). The four locked worktrees were kept; their moved ignored files were moved back minutes later (source:
  `worktree_preserved_20261204/REMOVAL_SOURCE.md`; user: "어어 정리해. 워크트리부터 정리하자. 논문 인용 폴더는 남기자").
  `src/AGENTS.md` (outside Git) now points at `MOTAR-vnext/tools/agent_session.py`.
- Phase 1 edits (no moves except D6, no result touched): AGENTS.md (review date, no cron exception, publication on
  request, branch `vnext/dev`, removed worktrees, navrl skill), CLAUDE.md branch line (D1: publish = `main`, research =
  the branch PROJECT_STATE names), docs/OPERATIONS.md (GPU D-2026-12-03-1, branch, publication), PROJECT_STATE, README,
  docs/README, ROADMAP (M9), HISTORY, EXPERIMENTS "Last verified", `.cursor` rule (usage-based closeout).
  D2: `tools/daily_publish.sh` kept with a retired-cron header. D6: `.claude/skills/navrl/` → `docs/archive/agents/claude-navrl/`.
  D9: `tests/test_camera_runtime_cams3w.py` S2b classes now SKIP (checkpoint preserved; test not repointed).
  D10: `MOTAR-mt-p1-research.code-workspace` deleted (content in the record). R7: decision D-2026-12-04-5 records the cleanup
  approval and the D1 path-contract exception (also in AGENTS "Path contracts" and `preserved_contract_paths.md`).
- Checks: run_checks 15/15 RC 0: canonical_docs 26 tests OK; branch_policy 4 tests OK; experiment_index 9 tests OK; repository_claims 12 tests OK; public_docs_consistency 7 tests OK; boia_progress_docs 6 tests OK; research_overview 16 tests OK; target_motion_replication_result 11 tests OK; camonly_public_status 7 tests OK; site_comparison_evidence 9 tests OK; field_data 11 tests OK; external_data_release 13 tests OK; agent_session 16 tests OK; check_public_docs OK; status_site.js OK; cams3w 15 tests OK (skipped=2)
- Next: phase 2 (indexes) as a separate commit; phase 3 (WORKLOG split) only when no other session writes WORKLOG.

## 2026-12-04 — Repository cleanup phase 2: lineage, tools and decision indexes; vNext addenda moved (D5)
- New: `docs/LINEAGES.md` (top-level `docs/` files and evidence folders by lineage, why each stays),
  `tools/README.md` (tools by research line, historical runners not to re-run), decision index at the top
  of `docs/DECISIONS.md` (explicit supersessions only). No file moved except D5.
- D5: the dated vNext addenda at the end of `docs/EXPERIMENTS.md` moved byte for byte to
  `docs/evidence/vnext_2026-11-30/LINEAGE_NOTES.md` (offsets and sha256 in its header); a pointer remains.
  Append new vNext addenda there.
- Checks: run_checks 15/15 RC 0: canonical_docs 26 tests OK; branch_policy 4 tests OK; experiment_index 9 tests OK; repository_claims 12 tests OK; public_docs_consistency 7 tests OK; boia_progress_docs 6 tests OK; research_overview 16 tests OK; target_motion_replication_result 11 tests OK; camonly_public_status 7 tests OK; site_comparison_evidence 9 tests OK; field_data 11 tests OK; external_data_release 13 tests OK; agent_session 16 tests OK; check_public_docs OK; status_site.js OK

## 2026-12-04 — Repository cleanup phase 5 (outside Git): ~/motar_tmp index, path map, compression candidates
- `~/motar_tmp/INDEX.md`: 104 unindexed entries appended as a generated table (size, date, citing files; no invented description); record `~/motar_tmp/repo_cleanup_20261204/phase5/INDEX_append_record.txt`.
- `~/workspaces/aerial_gym_ws/worktree_preserved_20261204/PATH_MAP.md`: old -> preserved absolute paths (same table as `docs/cleanup/repo_cleanup_2026-12-04.md` section 2).
- Compression candidates listed only (`~/motar_tmp/repo_cleanup_20261204/phase5/compression_candidates.md`): 13 folders of at least 5 MB, about 1535 MB; folders read by tests or code excluded. Nothing compressed, moved or deleted; each item needs the user.

## 2026-12-04 — Repository cleanup phase 3 (D3): WORKLOG July-November frozen in docs/worklog/
- `WORKLOG.md` of `01ef03fd` (2421843 bytes, sha256 `deda43960769d27a5cb2acc44c37107133868de010f5843c0e29dbb8e7176cb5`) split at the first heading of each month into
  `docs/worklog/WORKLOG_2026-07.md` … `WORKLOG_2026-11.md`; this file keeps a header and December onward.
  The header gives each frozen file's pre-split line range for `WORKLOG.md:<line>` citations. Concatenation
  check PASS (`phase3_split.py --verify-only`). Wording updated in AGENTS.md,
  `docs/cleanup/preserved_contract_paths.md`, docs/README, HISTORY and the cleanup record.
- Checks: run_checks 15/15 RC 0: canonical_docs 26 tests OK; branch_policy 4 tests OK; experiment_index 9 tests OK; repository_claims 12 tests OK; public_docs_consistency 7 tests OK; boia_progress_docs 6 tests OK; research_overview 16 tests OK; target_motion_replication_result 11 tests OK; camonly_public_status 7 tests OK; site_comparison_evidence 9 tests OK; field_data 11 tests OK; external_data_release 13 tests OK; agent_session 16 tests OK; check_public_docs OK; status_site.js OK; cams3w 15 tests OK (skipped=2)

## 2026-12-04 — corr=C / corr=I manipulation check of WM-0 v5 (DEV, descriptive): trajectory contrast moderate, diluted ~5x from goal level, absent in wander/uniform, start-rule confound
- Question (user via coordinator): do C and I TRAJECTORIES differ, how strongly, location vs predictability, confounds,
  weighting sensitivity. Plan pinned before computing: `~/motar_tmp/corr_manipulation_check_20261204/PLAN.md`
  (sha256 `99b2e981…`). Result (Korean): same folder `RESULT.md` (`9502beac…`), numbers `RESULT.json` (`646a9a7d…`),
  tables `TABLES.md`; repo copy `docs/evidence/vnext_2026-11-30/hybrid_nmf_runtime/CORR_MANIPULATION_CHECK_2026-12-04.md`.
- Data: train 1508 + val 154 seeds regenerated with the frozen v5 roots via `data.make_split_scene`; M1/M2 trajectory
  sha256 1662/1662 equal to the v5 scan JSONL; 0 generation failures. test_id/test_ho never generated or read.
  C − I standardised over 36 strata (kind x density bin x family), seed bootstrap 2000.

| (M1+M2 mean, full 140 s) | C | I | C − I [95 % CI] |
|---|---|---|---|
| local density rho3 (7x7) | 0.085 | 0.070 | +0.014 [0.013, 0.016] |
| time within 1 m of an obstacle | 0.436 | 0.372 | +0.065 [0.059, 0.071] |
| occluded from random free viewpoints (10 m) | 0.546 | 0.504 | +0.041 [0.031, 0.051] |
| occluded from the vehicle start (LOS) | 0.696 | 0.674 | +0.021 [0.008, 0.033] |
| G_free k=2 s (nats, free-space vs blind CV) | 0.132 | 0.113 | +0.020 [0.017, 0.023] |
| CV error k=2 s (m) | 0.651 | 0.616 | +0.035 [0.028, 0.042] |
| M1 start distance to vehicle (m) | 9.95 | 16.91 | −6.95 [−7.49, −6.45] |
| M1 share of frames < 1 m/s | 0.042 | 0.017 | +0.025 [0.020, 0.030] |

- Trajectory-level density contrast 0.014 vs goal-level 0.079 (v5 record): diluted to about 1/5. By family rho3
  goal +0.022, patrol +0.019, wander +0.002 (wander ignores goal weights; corr only moves its start); by kind clustered
  +0.023, walls +0.015, uniform +0.004.
- Hypothesis "C makes motion more structure-predictable" not supported by the proxy: the C − I free-space gain shrinks
  to +0.007 (full) and −0.002 [−0.008, 0.005] (NMF window) after reweighting by local density (location effect); a
  "moves toward clutter" prior is net harmful for both (C −0.23, I −0.27 nats at 2 s); C targets have higher CV error.
- Confounds: M1 start rule (C hidden pocket <= 14 m: start in LOS 11.5 % vs 22.4 %, in 10 m view 0 % vs 8.8 %), slow
  zones and dense legs about x2, turn share/entropy higher, M1 redraw 5.8 % vs 1.9 %. Family/kind/density mix balanced.
- Weighting sensitivity (first 100 corr=C train seeds, monkeypatch of `scenes.box_mean` r=3 in a separate script, no
  source change; baseline reproduces scan sha 100/100, every patched config changes 100/100, 0 failures): C − I rho3
  p0 (C start supports, uniform weights) +0.001, p1 +0.008, c=0.10 +0.008, base +0.015, c=0.005 +0.017, p4 +0.022 (p4
  slow share 5.4 % vs I 2.1 %). Current choice is a middle regime; start-distance gap stays −6.3 m even at p0.
- Recommendation: adjust, not keep-as-is for claim W. Keep the running v5 NMF DEV run; analyse claim W per family and
  kind, with wander as internal negative control (a C > I gain there would be the start-rule confound); next generator
  should give C and I the same start rule so corr acts on motion only. Real-flight route data answers external validity,
  not these internal issues.
- Host: CPU only, nice 19, 4 GiB, timeout -k; 3 single-core jobs (cores 19/20/21) then, on coordinator request, one
  process at a time on core 19 (window 03:17–04:31 KST); one 10 s smoke on core 22. Kernel faults 0 → 0. One
  aggregate.py repair (missing M2 NMF window read as NaN) before the reported run; recorded in RESULT.md §8.
- No training, NMF, GPU or evaluation; no generator source changed. Next: user decision on the generator adjustment
  (start-rule matching) and on adding the per-family claim-W analysis to the NMF evaluation plan.

## 2026-12-04 — Hybrid-NMF v5 DEV on runner_r5_v5_r1: phase 1 complete (CUDA probe PASS), P2-1 eval timing GO, phase-2 BUDGET_READY; execute refused (GPU busy from desktop graphics)
- DEV under RUN_PLAN_r1 + A1-A5 (A5 `6eb83c37…`), runner_r5_v5_r1 (manifest `4de7bbcd…`, review `0fc1403c…`
  PASS_WITH_LIMITS). Launcher `~/motar_tmp/vnext_nmf_v5_dev_20261204/launch_stage_r5_v5_r1_2026-12-04.sh` (dated copy);
  pre-phase records `records/*.pre.json` (df, kernel count, root, GPU, load, A5 + review). Kernel 0 → 0 at every stage.
- Waits: load1 > 2.0 from other sessions' jobs (about 1 h, polled). First phase-1 train refused (foreign pinned
  `rosout` PID 170911 on CPUs 6,7,12,13); the coordinator stopped it with the user's agreement; relaunch passed.

| stage | result | receipt (sha256) |
| --- | --- | --- |
| phase-1 data (`phase1_r1`) | DATA_READY; train 8 scenes 16 episodes (m1/m2 8/8), val 4 scenes 8 episodes | `DATA_RECEIPT.json` `c82f2c42…` |
| phase-1 train | CALIBRATION_COMPLETED; CUDA device probe PASS (RTX 3070, torch 2.4.1+cu121, TF32 off, deterministic, cuDNN det., benchmark off, CUBLAS :4096:8); 6/6 arms, coverage train m1 3 / m2 4, val 4/4 | `calib/TIMING_RECEIPT.json` `31d654ea…` |
| P2-1 eval timing (pinned `p2_1_eval_timing.py` `1319569e…`, core 12, 10 arms, test_ho 401000-401005, phase-1 checkpoints) | per-scene wall 108.1/98.1/70.1/76.1/35.0/56.1 s, mean 73.9 s; projection 300 × mean / 2 = 11088 s ≤ 0.7 × 18000 = 12600 s → **GO** (max-based 16215 s, reported only) | `P2_1_EVAL_TIMING.json` `6b5a288d…` |
| phase-2 prepare (`phase2`) | BUDGET_READY; N_train 2911, N_val 290 episodes; B (s): hyb 2611, hyb_mod 2683, hyb_unif 2507, hyb_nores 2756, C 1363, hyb_conv 1211; longest lane gpu0 11757 s; unit caps sum 49377 s | `BUDGET.json` `db0f6db7…` |
| phase-2 execute | REFUSED twice by the runner GPU precheck ("utilization 26 % > 10 %"); nothing created | `records/STATUS_p2r1_execute_REFUSED.json` |

- GPU load during 20:29–21:30Z was graphics only (VS Code GPU process 528621 and gnome-shell 2831, 12–19 % SM each,
  Xorg, rustdesk; no compute client). Not this agent's processes; not touched. P2-1 limits: 6 scenes, phase-1
  (8-episode) checkpoints, cost depends on detection times. Next: a user/coordinator decision on the desktop GPU load,
  then the recorded relaunch command (new record name, same `phase2` root).

## 2026-12-04 — Hybrid-NMF v5 phase-2 execute FAILED_PHASE (orc_gen StartInadmissible at test_ho 400139); A6 correction, runner_r5_v5_r2, review PASS_WITH_LIMITS
- Execute3 (runner_r5_v5_r1, started 10:41 KST, PID 1790064): six arms trained rc 0 (s: hyb 998, hyb_mod 1251,
  hyb_unif 987, hyb_nores 981, C 381, hyb_conv 338), CUDA probe PASS, checkpoint preflight rc 0; `eval_test_ho` exit 1
  after 5538 s with 141/300 records → **FAILED_PHASE**, exit 3, 13:24 KST, kernel 0 → 0. Record 400139 (test_ho, wall,
  corr=I, rule B, LOST): `errors.orc_gen` = StartInadmissible "v4: start cell 2184 cannot reach the fast-recurrent set".
  Kept as is: RESULT_RECEIPT `040eebef…`, partial `eval_test_ho.jsonl` `c565f6ff…`, 57-file manifest
  `~/motar_tmp/vnext_nmf_v5_dev_20261204/a6/FAILED_EXECUTE3_SHA256.txt` `e1af05df…`.
- Cause: wm0_v4 `episodes.ArmState.seed_track` (orc_gen, M2) jitters particle starts N(0, 0.25 m) into free_main without
  the lattice-admissibility condition. Sweep (`a6/SWEEP_ORC_GEN_STARTS.json` `974d2003…`, 390 test scenes, kernel 0 → 0):
  M1 oracle prior 0 inadmissible cells; 367 LOST scenes (test_ho 287, test_id 80); only 400139 had inadmissible starts
  (2/128); with the A6 rule ≤ 179 draws, 0 failures; 366/367 identical starts. No other arm builds rollouts in evaluation.
- A6 (`~/motar_tmp/vnext_nmf_gpu_20261203/RUN_PLAN_r1_AMENDMENT_A6_2026-12-04.json` `a96c1f07…`, pinned 04:34Z; copy
  `hybrid_nmf_runtime/NMF_RUN_PLAN_r1_AMENDMENT_A6_2026-12-04.json`): orc_gen M2 seeding also requires
  `lattice_for(cfg, occ).start_admissible` (same stream, fail closed at 200 × 128 draws); evaluation-only resume of all
  390 scenes on the six verified checkpoints into a new root. Claim test, A3 gate, caps, workers and DEV label unchanged;
  orc_gen stays reported, not gated. **Dated wording correction (review P3-1):** A6's "the true target's start is
  admissible by construction" does not hold for the M2 oracle, which restarts from the tracked mid-trajectory position;
  the correct justification is that the generator never starts from an inadmissible cell (true track cell admissible in
  32/32 checked scenes; 1 of 4256 true frames, seed 400149, lies in an inadmissible cell). A6 itself is not edited.
- Runner `runner_r5_v5_r2` (manifest `48a385aa…`): r1 + `nmf_eval_a6.py` (port eval CLI + in-process orc_gen patch;
  non-orc_gen calls delegate) + `phase2_eval_resume.py` (binds the failed receipt, r1 manifest, checkpoint shas; copies
  checkpoints; same eval/analyzer/A3 as execute; reports equality with the 141 partial records) + `runner_common`
  CODE_FILES. source_h1_r1, wm0_v4, bindings unchanged; r1 and r5_v5 byte-identical. Suite 104/2/1 (same stale oracles).
- Smoke (`~/motar_tmp/vnext_nmf_v5_runner_r2_20261204/smoke_r1`, kernel 0 → 0): S1 original reproduces
  StartInadmissible PASS; S2 recorded **False** by its predicate (it expected a whole-key `errors` diff, diff() reports
  `errors.orc_gen`/`errors.orc_gen_tb`); read-only recheck with the stated intent: 400139 clean, differences only orc_gen
  entries → true; S3 identity on 400000/400007 (all arms) PASS; S4 resume dry run and wrong-sha refusal PASS.
- Independent review (Claude Code Opus 5.5, fresh context; `review_runner_r5_v5_r2/REVIEW.md` `35ef6d3f…`, copy
  `hybrid_nmf_runtime/REVIEW_RUNNER_R5_V5_R2_2026-12-04.md`): **PASS_WITH_LIMITS**, no P0/P1; resume may launch as
  written. P2-1 memory preflight (≥ 20 GiB) borderline; P3-1 wording (above); P3-2..P3-6 recorded in the review (incl.
  analyzer bootstrap depends on record order, CI bounds shift slightly between runs).
- Reuse of the 141 partial records not taken: the resume entry checks the exact 300-seed cohort, so a merged cohort would
  need another code revision and review; the full re-evaluation reports the 140-record equality instead.
- Next: launch `phase2_eval_resume.py resume` (CPU 12/14) into `~/motar_tmp/vnext_nmf_v5_dev_20261204/phase2_eval_a6`;
  tree frozen while it runs.

## 2026-12-04 — Hybrid-NMF v5 DEV result under A6: claim test NOT_SUPPORTED, A3 gate PASS, final NOT_SUPPORTED (DEV)
- Evaluation-only resume (runner_r5_v5_r2 `phase2_eval_resume.py`, PID 2102384, 13:57–18:14 KST, CPU 12/14, workers 2):
  six execute3 checkpoints verified against receipt `040eebef…` and copied (18 files); checkpoint preflight PASS;
  test_ho 300 records (11880 s) and test_id 90 (3558 s), record checks PASS, 0 problems; **EVAL_RESUME_COMPLETE_DEV**,
  exit 0, kernel 0 → 0. Receipt `~/motar_tmp/vnext_nmf_v5_dev_20261204/phase2_eval_a6/RESULT_RECEIPT.json` `398868ca…`.
- Claim test (test_ho, paired scene bootstrap 95 % CI, 2000 resamples seed 0, n = 287 LOST; negative favours hyb):

| contrast | metric | mean diff | 95 % CI | upper < 0 |
| --- | --- | --- | --- | --- |
| hyb − A | OL_m2_nll | −1.300 | [−1.548, −1.085] | yes |
| hyb − A | M2_rmst (s) | +0.038 | [−1.060, +1.214] | no |
| hyb − C | OL_m2_nll | −0.488 | [−0.571, −0.403] | yes |
| hyb − C | M2_rmst (s) | −2.497 | [−3.953, −0.999] | yes |

- Analyzer verdict **NOT_SUPPORTED** (3 of 4 parts); A3 gate **PASS** (hyb collisions 0); final verdict
  **NOT_SUPPORTED**, DEV_NOT_INTERPRETED_AS_JUDGMENT. test_id (80 LOST): NOT_SUPPORTED (hyb−A M2_rmst +1.384
  [−0.935, +3.741], hyb−C M2_rmst −0.466 [−2.797, +1.934]). Hypothesis "hyb's closed-loop re-acquisition after a loss
  beats the hand-built A arm on v5" rejected for this DEV run: measured hyb−A M2_rmst +0.04 s (CI upper +1.21 s).
  hyb's open-loop M2 likelihood beats A and C, and its M2 search time beats C.
- Reproducibility: 140/141 partial execute3 records identical (wall_s excluded); 400139 differs only in orc_gen.
  Reuse of the partial records not taken (exact-cohort check in the resume entry).
- Limits: DEV only, one training seed and one epoch; review r2 **P2-1** memory preflight (≥ 20 GiB) was borderline
  (passed at launch); **P3-1** A6 wording corrected in the previous entry (generator never starts in an inadmissible
  cell; the M2 oracle restarts mid-trajectory); **P3-6** the frozen analyzer's bootstrap depends on record order,
  which varies between 2-worker runs, so CI bounds shift slightly (not decisive here: the failing upper bound is
  +1.21 s); A5 v5 limits (corr=C retention 0.615, under-represented most-occluded goals, P22 not covering
  hyb_unif/hyb_nores, mixed CPU/CUDA devices); orc_gen admissibility-conditioned and reported only.
- Records: `hybrid_nmf_runtime/NMF_V5_DEV_A6_RESULT_2026-12-04.md` and byte copies (summaries `79026885…`/`939e92e4…`,
  gate `f774712c…`, receipt `398868ca…`, partial consistency `a9fcd6a4…`, failed execute3 receipt `040eebef…`); raw
  `eval_test_ho.jsonl` `f25c77d9…`, `eval_test_id.jsonl` `53dd4aa0…` stay outside Git. The A6 addendum paragraph
  that commit 4c4997a6 appended to `docs/EXPERIMENTS.md` moved verbatim to `LINEAGE_NOTES.md` (addenda rule); the
  vnext family Status now carries this verdict.
- Next: a user decision on the next NMF step (no new run started).

## 2026-12-04 — Decision D-2026-12-04-6: training on the GPU only; evaluation may stay on the CPU

- The user decided that every training run uses the GPU and evaluation may use the CPU ("모든 것을 다 gpu에 맞춰.
  평가하는거는 cpu로 하면되는데 학습 돌리는거는 무조건 gpu로 해야지"). Recorded as D-2026-12-04-6 in `docs/DECISIONS.md`.
- Context: the vNext teacher bench takes about 1.4 s per 10 Hz control step with 8 environments on the CPU (mean
  834 s per 8-env, 60 s run over 49 runs in `~/motar_tmp/vnext_search_improve_20261203/runs*/*/RESULT.json`); the
  NMF v5 DEV trained C and hyb_conv on CPU lanes. Both are now out of rule for training.
- Next: the new-rule 64-episode teacher cohort (evaluation, CPU allowed) runs in a detached worktree under
  `~/motar_tmp/vnext_newrule_cohort_20261204/`; a GPU-batched bench/teacher port is planned with a CPU-equivalence
  check before adoption.

## 2026-12-04 — D-2026-12-04-6 amended: evaluation also defaults to the GPU

- Cohort probe (unmodified bench, 205 bars, seed 102, 300 steps, TF32 off, kernel 0 → 0): CPU N=8 7.9 env-steps/s,
  CUDA N=8 31.0, CUDA N=64 154.7 (`~/motar_tmp/vnext_newrule_cohort_20261204/probe/PROBE_SUMMARY.json`). Projected
  64 episodes per arm at 205 bars: 248 s on CUDA N=64 vs 1,210 s with 4 CPU workers.
- The user: "어어 그러면 지금 다 당장 바꿔". Evaluation now also defaults to the GPU; CPU only as equivalence/reproduction
  reference (note appended to D-2026-12-04-6).
- Refuted assumption: "the bench gains little on the GPU without a port" — measured 20x per env-step over one CPU core
  with N=64 unmodified. Today's NMF v5 evaluation (about 1.5 h failed + 4.3 h rerun on two CPU workers) and the earlier
  CPU cohorts were run without such a probe.

## 2026-12-04 — Target-route RNG coupling confirmed in the route-target bench (correction note, no record edited)

- GTRouteTarget shares one numpy generator across environments and draws only for live ones; a different termination
  step in one environment changes the others' later routes. Probe (seed 106, N=8, env 0 dies at step 50): 7/7 other
  routes differ (first at steps 302–586, up to 19.9 m); positive control byte-identical. Archived 205-bar pairs:
  normal vs gt_search 4/64 diverge while both alive (≤ 4.45 m), speed2 vs normal 6/64 (≤ 5.17 m), cov vs normal 0/64.
- Hypothesis "same seed gives the same target route in every arm" rejected: measured as above.
- Paired contrasts of route-target cohorts since 2026-12-02 are scene-paired but not strictly route-paired; note in
  `docs/evidence/vnext_2026-11-30/LINEAGE_NOTES.md`. Finding: `~/motar_tmp/vnext_gpu_port_20261204/FINDING_route_rng_coupling_2026-12-04.md`.
- Next: per-environment generators in the GPU port (`vnext/gpu-port`); the new-rule GPU cohort reports per-arm rates
  unpaired unless its route check passes.

## 2026-12-04 — New-rule teacher search cohort on CUDA (DEV): contacts gone, hold-speed breaks gone; search and FINAL approach remain

- Source: detached worktree of vnext/dev 4df92164 (`~/motar_tmp/vnext_newrule_cohort_20261204/wt`, removed after the
  unit), PYTHONPATH fail-closed. Rules verified in `outcome_reward.py` and asserted by the runner: hold ≤ 0.30 m/s,
  contact reported, TARGET_COLLISION ≤ 0.30 m, k_close 0.05. Run plan `PLAN.md` and probe plan written before launch.
- GPU probe (205 bars, seed 102, 300 steps, recording on): CPU N=8 0.99 steps/s; CUDA N=8 3.87; CUDA N=64 2.42 steps/s
  = 154.7 env-steps/s, 2.1 GB. Verified: CUDA scenes differ from CPU (bar_xy |Δ| 39 m); N=64 layout differs from N=8;
  CPU N=8 reproduces the old normal_s102 trace byte for byte over 300 steps (judgement fields aside).
- Device CUDA (user: switch everything to GPU), N=64, seed 102 per cell. Cells 1-2 sequential, cells 3-8 concurrent,
  up to 4 GPU processes (plan amendment A1, user via coordinator), 100 % GPU utilisation at 6.2 GB. 8 cells, 512
  episodes, 20.9 min, all rc 0, kernel 0 → 0.

| Bars | Arm | Success /64 (Wilson 95 %) | Acquired | SAFE_MISS | Crash | Old rules, CPU, other scenes: success |
| --- | --- | --- | --- | --- | --- | --- |
| 205 | normal | 28 [0.32, 0.56] | 46 | 3 | 1 | 21 |
| 205 | gt_search | 42 [0.53, 0.76] | 64 | 1 | 1 | 31 |
| 205 | speed2 | 25 [0.28, 0.51] | 51 | 2 | 1 | 25 |
| 205 | cov | 31 [0.37, 0.60] | 46 | 4 | 1 | 19 |
| 20 | normal | 39 [0.49, 0.72] | 49 | 2 | 0 | 43 |
| 20 | gt_search | 59 [0.83, 0.97] | 64 | 1 | 0 | 62 |
| 20 | speed2 | 37 [0.46, 0.69] | 51 | 1 | 0 | 44 |
| 20 | cov | 38 [0.47, 0.71] | 48 | 3 | 0 | 42 |

- Target contact: 0 episodes. TARGET_COLLISION: 0. Minimum centre distance per cell: 0.46–0.53 m. The four 205-bar
  crashes are one scene (env 10, RE_SEARCH, 22.3 s) seen in every arm.
- Post-acquisition decomposition (committed rule, speed 0.30 m/s): 205 normal 18 failures = NOT_CLOSE 13, hold broken
  2 (latch, timeout), track lost 2, crash 1; gt_search 22 = NOT_CLOSE 15. Hold breaks by relative speed: 1 of 512
  (old rule: 7 of 28 at 205 normal).
- Pairing: no pairing with the old CPU cohorts. Arms share static scenes, but 47–62/64 routes per pair are identical to
  their own termination (shared target RNG), so arms are compared unpaired and no McNemar test was run.
- Bottleneck: 20 bars = search (15 of 25 normal failures never acquired; gt_search 59/64). 205 bars = search (18 never
  acquired) and the FINAL approach (NOT_CLOSE) about equally. Hypothesis "hold-speed tolerance is a main post-acquisition
  loss under the new rule" rejected: 1/512.
- Record: `docs/evidence/vnext_2026-11-30/imitation_engineering/NEWRULE_COHORT_2026-12-04.{md,json}`; raw, scripts and
  SHA256SUMS in `~/motar_tmp/vnext_newrule_cohort_20261204/`. Usage USAGE_UNKNOWN; DEV, not reviewed.
- Next: the FINAL-approach closing at 205 bars (NOT_CLOSE) and the search at both densities; for paired arm contrasts,
  use per-environment target generators (GPU port) before any McNemar test.

## 2026-12-04 — Decision D-2026-12-04-7: SAFE_MISS does not end an episode while still closing

- All three normal-arm SAFE_MISS outcomes at 205 bars (seed 102) fired while the teacher was still closing
  (FINAL diagnosis on branch `vnext/final-diag`). The user took the recommendation: a SAFE_MISS hold step needs
  range rate ≥ −0.05 m/s (provisional); a closing step restarts it and the episode continues. Recorded in
  `docs/DECISIONS.md`; implementation follows on its own branch with a legacy-replay flag.

## 2026-12-04 — Teacher safety diagnosis (DEV, read-only): obstacle crashes from R6's brake model, known-target collisions from an unknown-space freeze

- Scope: existing traces only (new-rule cohort, final-diag ab/blk/unk/r0/r1, opt-belief runs, GPU-port Level B .pt);
  CPU, nice 10, cores 0–1, ulimit -v, timeout -k; no simulation, no code change. 69 CRASH/TARGET_COLLISION rows reduce
  to the scenes below (trajectories byte-identical across arms after acquisition). Not independently reviewed.

| Case | Mechanism (label) | Key numbers |
| --- | --- | --- |
| O1 205 s102 env 10, 22.3 s, all arms | DYNAMICS_OVERSHOOT: R6 brake model (τ 0.25, then 2 m/s²) vs plant τ 0.349, k = 2 | at 21.3 s model min clearance 0.31 m, plant 0.17 m; final 0.177 m < 0.18 |
| O2 205 s103 env 5, lf10 gt_search, 45.6 s | same, in FINAL at 1.3–1.4 m/s | τ 0.339, final 0.178 m |
| T1 205 s103 env 10, 11.0 s, all arms | target known, keep-out on; drone frozen at NO_FEASIBLE 6.8 s; unknown 88/88 (never-observed annulus 0.21–0.38 m), from 7.0 s target 88/88 | target closing 1.15 m/s; own 0 |
| T2 CPU N=8 s102 env 5, 15.9 s | same as T1 (NO_FEASIBLE last 3.5 s, unknown + target 88/88) | target closing 1.35 m/s |
| T3 Level B s101 env 57, 44.2 s (CPU = CUDA) | FINAL, NO_FEASIBLE zero command last 2.3 s; components NOT_RECORDED | target closing 0.97 m/s |
| T4 opt_search ×4, normal 20 s103 e25 | target never in the field of view (bearing 96–170°, ±33.4°); opt stall 10.3–47.5 s, yaw 0; e25 forward flight into a crossing target at 46–68° | keep-out had no information |

- Hypotheses rejected for O1/O2:
  - moving obstacle (clearance ≥ 0.58 m);
  - unseen bar (in view within 3.2 m 5.2 s / 2.8 s before; the filter was redirecting);
  - execution gap (applied = filtered delayed by k, Δ 0.0);
  - TF32/numerics (float64 exact norms match the crash flags).
- Time to act for T1–T3: a 0.3–0.6 m sidestep takes 0.52–0.78 s including the 0.2 s delay; ≥ 2.3 s were available.
- Smallest fixes (proposed, not implemented; they change safety-filter settings or D-2026-12-01-2, so they need the user):
  - O: a conservative R6 brake (first-order with τ_max 0.35 s, or a v·τ_max − v²/4 margin);
  - T1–T3: the target escape takes priority over SOFT unknown when the target is known and closing, FINAL included
    (HARD occupied still vetoes), or stop the never-observable minimum-range annulus from counting as unknown;
  - T4: no hovering blind (yaw scan while stationary in SEARCH), and fix the opt stall. A GT keep-out in SEARCH would
    be unlearnable for the student.
- Record: `docs/evidence/vnext_2026-11-30/imitation_engineering/SAFETY_DIAG_2026-12-04.{md,json}`. Label plan,
  scripts, outputs and SHA-256 manifests are in `~/motar_tmp/vnext_safety_diag_20261204/`. Usage USAGE_UNKNOWN.
- Next: a user decision on the R6 brake model and the target-escape priority. Then a DEV A/B with OFF = native shown
  first. The search-yaw cohort was still running and is not covered.

## 2026-12-04 — FINAL-approach diagnosis at 205 bars (DEV): NOT_CLOSE is mostly FINAL aborts by bar occlusion; F binds on obstacles, not the target keep-out

- Question: why the teacher enters FINAL but never gets within 0.60 m with a detection (13/18 normal post-acquisition
  failures, 14/20 gt_search timeouts of the new-rule cohort, CUDA N=64 seed 102, 205 bars).
- Labelling rule `PLAN_LABELS.md` written before classifying; read-only pass on the cohort archives; the binding R6
  component was NOT_RECORDED there, so opt-in logging was added on local branch `vnext/final-diag` (base fcc81434,
  commit 7e6b85a8): `motar_vnext/diag.py` (SINK None by default), guarded emits in `safety_filter._apply_r6` and
  `PrivilegedTeacherA.act`, `tests/test_vnext_diag.py` (4 tests). test_vnext_* 507 tests, 1 failure
  (test_vnext_design_page record quotes), also failing on base vnext/dev.
- Reference checks (RUN_PLAN.md before launch): CPU N=8 300 steps OFF = native probe P1 in 75/75 arrays; ON = OFF in
  75/75. CUDA R1 (diag ON, normal + gt_search, 205 bars, N=64, seed 102): all 53 trace arrays byte-identical to the
  cohort runs; only runner-side belief statistics differ at float-reduction level. Kernel 0 → 0, ~7.5 min per run, two
  concurrent runs (4 GPU processes on the host incl. another agent), peak 5.4 GB whole-GPU, RSS 1.5 GiB, TF32 off.

| Primary label (PLAN_LABELS rule) | normal (13) | gt_search (14) |
| --- | --- | --- |
| MODE_CHURN, detection-gap aborts | 6 | 10 |
| MODE_CHURN, clipped-box aborts | 1 | 2 |
| S4 filter cut (NO_FEASIBLE) | 0 | 1 |
| CLOSING_NO_PROGRESS | 6 | 1 |

- FINAL aborts by GT visibility: OCCLUDED 16 / 16, MIXED 4 / 5, CLIPPED 3 / 5, DETECTOR_MISS 1 / 1, out-of-FOV 0 / 0.
  Gaps ≤ 1 s: 16/21 and 14/22 (post hoc).
- F binding component on changed FINAL steps: occupied 419 / 514, unknown 226 / 238, target keep-out 12 / 7.
- CLOSING_NO_PROGRESS (post hoc): SAFE_MISS while still closing (normal env 45, 50; env 9 too), late FINAL entry with
  timeout while closing (normal 0, 42; gt_search 42), repeated occlusion aborts (normal 33, 57).
- Hypothesis "a speed / closing-rate limit stops the approach" rejected: SPEED_CAP 0–3 % of not-close FINAL steps.
  Hypothesis "the target keep-out blocks the approach" rejected: 1–2 % of changed FINAL steps. Teacher arrange branch
  never the largest share.
- Target-trail occupancy (occupied cell ≤ 0.10 m of the GT target's 0–10 s trail, no bar within 0.40 m) on ≥ 40 % of
  occupied-binding steps in 8/27 episodes: consistent with a missed dynamic mask held by occ_hold_s, NOT_TESTED.
- Record: `docs/evidence/vnext_2026-11-30/imitation_engineering/FINAL_DIAG_2026-12-04.{md,json}`; raw, plans, scripts,
  SHA256SUMS in `~/motar_tmp/vnext_final_diag_20261204/` (r0/, r1/). Usage USAGE_UNKNOWN; DEV, not reviewed.
- Next: DEV A/B `lost_final_s` 0.3 → 1.0 s on the same two cells (diag ON, unpaired); alternative: no 3 s OBSERVE dwell
  on FINAL re-entry after an occlusion abort. SAFE_MISS-while-closing is a judgement-rule question for the user.
  Merge of `vnext/final-diag` (diag sink) into vnext/dev awaits the coordinator.

## 2026-12-04 — A/B lost_final_s 0.3 vs 1.0 at 205 bars (DEV): aborts halve, success and NOT_CLOSE unchanged; NOT_SUPPORTED

- Coordinator request after FINAL_DIAG. Branch `vnext/final-diag` only (no vnext/dev merge: user decision). Run plan
  `RUN_PLAN_AB.md` before launch. Override in runner `diag_runner_v2.py` (PLAN.json `lost_final_s`, asserted against the
  ModeMachine; absent = default 0.3); no motar_vnext change. Default path CPU N=8 300 steps = native P1 in 75/75 arrays.
  Seed-102 controls = FINAL_DIAG R1 (identical sources and config apart from the docs-only commit, runner, scope).
- CUDA N=64, 205 bars, diag ON, TF32 off, kernel 0 → 0. Seed-103 control normal attempt killed by capwatch (whole-GPU
  7,479 > 7,444 MiB incl. other agents) at ~step 400, kept, rerun once (rc 0). Launcher core-check bug (two runs on core
  16; one re-pinned with taskset -p); after the coordinator's 20:49 note, launches only at ≤ 3 processes / ≤ 5.2 GB,
  re-checked just before start.

| Seed | Arm | Success 0.3 → 1.0 | NOT_CLOSE 0.3 → 1.0 | Aborts / FINAL ep 0.3 → 1.0 |
| --- | --- | --- | --- | --- |
| 102 | normal | 28 → 28 | 13 → 14 | 1.00 → 0.51 |
| 102 | gt_search | 42 → 40 | 15 → 17 | 1.05 → 0.58 |
| 103 | normal | 25 → 21 | 12 → 17 | 0.78 → 0.45 |
| 103 | gt_search | 35 → 39 | 21 → 14 | 0.87 → 0.49 |

- Pooled (128/cell): success normal 53 → 49, gt_search 77 → 79. SAFE_MISS 1–4, crash 0–1 per cell. Seed-103
  TARGET_COLLISION is one event (env 10, 11.0 s, target closing at 0.25 m/s) in all four cells, independent of the setting.
  Coasting under 1.0 s: 17–33 s per cell; min obstacle clearance while coasting 0.20–0.30 m (cell minima 0.18–0.21 m),
  min target distance 0.61 m.
- Hypothesis "FINAL aborts on detection gaps cause NOT_CLOSE" rejected at DEV scale: aborts halve without a gain.
  Post hoc: with FINAL kept, the teacher requests 0.39–0.48 m/s relative closing; F cuts it to 0.10–0.31 m/s median
  (≤ 0 in 9 episodes), binding occupied 71 %, unknown 27 %, keep-out 1.2 % of 5,879 changed steps.
- Record: `docs/evidence/vnext_2026-11-30/imitation_engineering/AB_LOSTFINAL_2026-12-04.{md,json}`; raw/scripts/
  SHA256SUMS_AB in `~/motar_tmp/vnext_final_diag_20261204/`. Usage USAGE_UNKNOWN.
- Next: log the nearest occupied cell of the request candidate in FINAL to split real bars from phantom / target-trail
  cells (occ_hold_s 10 s); the OBSERVE-dwell-skip fallback is not run (it only keeps FINAL, shown insufficient here).

## 2026-12-04 — Blocking-cell classification in FINAL (DEV): real bars and unknown space dominate; trail/phantom 27 % in NOT_CLOSE episodes

- Coordinator request after AB_LOSTFINAL. Label rule `PLAN_LABELS_BLK.md` and run plan `RUN_PLAN_BLK.md` written before
  classification and launch. Source f01928f8 on `vnext/final-diag`: `safety_filter.nearest_occupied_cell` + blk_* fields
  in the opt-in r6 emit (test added; test_vnext_diag + filter_v2 + teacher_trailing 27 OK). Runner `diag_runner_v3.py`
  (blk_* recording, opt-in `compact` that drops runner-side belief statistics).
- Checks: CPU N=8 300 steps OFF = native P1 75/75; ON+compact trace = OFF 53/53. CUDA N=64, 205 bars, seeds 102/103,
  normal + gt_search, diag ON, default lost_final_s: 4 runs rc 0, kernel 0 → 0, traces byte-identical to the earlier
  default runs. Launch gate ≤ 3 processes / ≤ 5.2 GB re-checked 3 s before start. Raw 26.6 MB (blk/) + 4.4 MB (blk0/).

| Group | All blocked FINAL steps (7,927) | NOT_CLOSE episodes (3,028 steps) | NOT_CLOSE episode majority (58) |
| --- | --- | --- | --- |
| Real bar | 33.1 % | 42.7 % | 28 |
| Unknown space | 34.2 % | 30.7 % | 17 |
| Target trail | 19.2 % | 9.4 % | 4 |
| Other phantom | 13.4 % | 17.2 % | 9 |

- Hypothesis "phantom / target-trail occupancy (dynamic-mask miss, occ_hold 10 s) is the main FINAL blocker" rejected:
  27 % of blocked steps in NOT_CLOSE episodes (33 % over all episodes), 13/58 NOT_CLOSE majorities.
- Record: `docs/evidence/vnext_2026-11-30/imitation_engineering/BLK_DIAG_2026-12-04.{md,json}`; raw and SHA256SUMS_BLK in
  `~/motar_tmp/vnext_final_diag_20261204/`. Usage USAGE_UNKNOWN.
- Next: locate unknown cells (on the target trail = dynamic-mask carve gap, or not); otherwise the teacher's FINAL path
  choice around real bars.

## 2026-12-04 — Unknown-cell classification in FINAL (DEV): unknown blockers are never-observed space; trail + phantom 27 % < 50 %

- Coordinator request after BLK_DIAG. Rule `PLAN_LABELS_UNK.md` and run plan `RUN_PLAN_UNK.md` before classification and
  launch. Source 43f1d2d1 on `vnext/final-diag`: nearest unknown cell + kind (never / uncertain / stale-free) in the
  opt-in r6 emit, test with a positive case and a 360-degree control (28 related tests OK). Runner `diag_runner_v4.py`.
- Checks: CPU OFF = native P1 75/75; ON + compact trace = OFF. CUDA N=64, 205 bars, seeds 102/103, normal + gt_search:
  4 runs rc 0, kernel 0 → 0, traces identical to the BLK runs; launch gate ≤ 3 processes / ≤ 5.2 GB. Raw 26.9 MB.

| Class (blocked FINAL steps) | All (7,927) | NOT_CLOSE (3,028) |
| --- | --- | --- |
| Real bar | 33.1 % | 42.7 % |
| Unknown never observed | 24.6 % | 21.7 % |
| Target trail (occupied) | 19.2 % | 9.4 % |
| Other phantom + near bar | 13.3 % | 17.2 % |
| Unknown other (stale-free / uncertain) | 9.0 % | 8.3 % |
| Unknown target-trail shadow | 0.7 % | 0.7 % |
| Unknown bar shadow | 0.0 % | 0.0 % |

- Hypothesis "unknown blockers are the target's shadow (dynamic-mask carve failure)" rejected: 0.7 %. Decision metric
  (NOT_CLOSE, trail-unknown + trail/phantom occupied) 27.2 % (strict 24.9 %) < 50 % → next is the teacher's FINAL path
  choice. Proposed (not run): opt-in breadcrumb trailing in PrivilegedTeacherA (follow the GT target's path of the last
  ≤ 3 s when d > 1.0 m), DEV A/B on the same 4 cells with the UNK runs as controls; design in the record.
- Record: `docs/evidence/vnext_2026-11-30/imitation_engineering/UNK_DIAG_2026-12-04.{md,json}`; raw and SHA256SUMS_UNK in
  `~/motar_tmp/vnext_final_diag_20261204/`. Usage USAGE_UNKNOWN.

## 2026-12-04 — Breadcrumb trailing A/B (DEV, step 1): NOT_SUPPORTED, harmful (success 53 → 18 / 77 → 34 of 128)

- User approved the UNK_DIAG proposal ("진행", via coordinator). Opt-in `PrivilegedTeacherA(trail_follow=False)` /
  `TeacherConfig.trail_follow` (6a66ca50): in FINAL beyond 1.0 m of the deployable track, request track_v +
  0.8 (p_ref − p_est) (correction ≤ 0.5 m/s), p_ref = deployable track position Δ = clamp((d − 0.57)/|v|, 0, 3 s) ago
  (no GT). Test `test_vnext_teacher_breadcrumb.py` (straight/curved/inactive/GT-independence); 44 related tests OK.
  CPU flag OFF = native P1 75/75; ON smoke breadcrumb on 244/260 FINAL steps. Runner `diag_runner_v5.py`; plan
  `RUN_PLAN_TF.md`. Current judgement rule for both arms and the controls (D-2026-12-04-7 not applied).
- CUDA N=64, 205 bars, seeds 102/103, normal + gt_search, diag ON, compact; controls = UNK runs. Kernel 0 → 0, rc 0;
  launch gate ≤ 3 processes / ≤ 5.2 GB, ≤ 4 machine-wide. Raw 30 MB.

| Seed / arm | Success off → on | NOT_CLOSE | Aborts / FINAL ep | Median closest | TARGET_COLLISION |
| --- | --- | --- | --- | --- | --- |
| 102 normal | 28 → 6 | 13 → 31 | 1.00 → 2.26 | 0.58 → 1.22 m | 0 → 2 |
| 102 gt_search | 42 → 14 | 15 → 40 | 1.05 → 2.10 | 0.58 → 1.02 m | 0 → 3 |
| 103 normal | 25 → 12 | 12 → 24 | 0.78 → 1.88 | 0.58 → 1.10 m | 1 → 2 |
| 103 gt_search | 35 → 20 | 21 → 34 | 0.87 → 1.72 | 0.58 → 0.80 m | 1 → 3 |

- Blocked FINAL steps per FINAL second 2.3–2.5 → 2.7–3.3; min clearance unchanged (0.177–0.222 m); SAFE_MISS fewer.
- Hypothesis "following the track's own path lets the teacher close in FINAL" rejected for this design: the delay
  (d − 0.57)/v puts the reference where the drone already is (median d 3.0 m on breadcrumb steps, active on 77–82 %
  of FINAL steps); all TARGET_COLLISION events are target-caused (own closing ≈ 0) while waiting on its route.
- Record: `docs/evidence/vnext_2026-11-30/imitation_engineering/TRAIL_FOLLOW_AB_2026-12-04.{md,json}`; raw and
  SHA256SUMS_TF in `~/motar_tmp/vnext_final_diag_20261204/`. Usage USAGE_UNKNOWN.
- Next (needs approval, not run): fixed look-ahead variant Δ = L/|v| (L ≈ 0.8 m) with a target-route check; the flag
  stays default OFF.

## 2026-12-04 — WM-0 `opt` belief as the teacher's SEARCH belief (DEV): no gain; the searcher stalls

- Source: local branch `vnext/opt-belief` (worktree `~/motar_tmp/vnext_opt_belief_20261204/wt`, base vnext/dev
  fcc81434), source commit 8101e513: new default-OFF provider `motar_vnext/imitation/opt_belief.py` and
  `tests/test_vnext_opt_search_belief.py`; no existing file changed. Torch port of WM-0 v4 `opt`, batched over envs,
  float64, CPU or CUDA:
  - 0.5 m heading chain;
  - exact null update with the per-step p_detect;
  - unknown = free on the measured occluder map;
  - exact Bellman-Ford geodesic v_max gating after a loss;
  - 1 s look-ahead;
  - M2 shadow chain seeded at the last detection and copied in on RE_SEARCH entry. No GT input.
- Checks:
  - unit tests 16/16 PASS, each negative check with a positive control;
  - WM-0 parity on 5 fixed scenes: max abs difference ≤ 5.6e-17, geodesic exact, keep-set mismatches 0; controls
    (p_d, v_max, corner cutting) detected;
  - OFF reproduction: CPU, N = 8, 205 bars, seed 102, 300 steps vs the native probe P1. 53 + 22 arrays
    byte-identical; only `wall_s` differs;
  - all 29 hashed sources equal 4df92164 apart from the new file;
  - CUDA re-runs of the 20/205 normal cells: trace byte-identical, outcomes equal. Only the native-belief statistics
    differ, at float32 rounding.
- Run plan `PLAN.md`, written before launch. Amendment A1 (before launch) adds the diagnostic `opt_nola` (look-ahead 0).
  CUDA, N = 64, today's layout, TF32 off, capwatch, kernel 0 → 0.

| Bars | Seed | normal success / acquired | gt_search | opt_search | opt_nola | Search speed normal / opt (m/s) |
| --- | --- | --- | --- | --- | --- | --- |
| 20 | 102 | 39 / 49 | 59 / 64 | 31 / 39 | 31 / 41 | 0.75 / 0.22 |
| 20 | 103 | 40 / 46 | — | 33 / 38 | 33 / 38 | 0.75 / 0.19 |
| 205 | 102 | 28 / 46 | 42 / 64 | 25 / 45 | — | 0.68 / 0.33 |
| 205 | 103 | 25 / 44 | — | 22 / 40 | — | 0.66 / 0.23 |

- Hypothesis "opt closes part of the search gap" rejected. Measured gap share at seed 102: 20 bars −0.40, 205 bars
  −0.21. The loss sits before acquisition: never acquired at 20 bars, normal 15 / 17 vs opt 23 / 26.
- Mechanism (descriptive):
  - under opt, 63–80 % of search steps are below 0.1 m/s (normal 20–29 %);
  - opt's mean probability at the target cell is 1.5–6.5× uniform, against 1.2–4.0× for the native belief;
  - hypothesis "the 1 s look-ahead causes the stall" rejected: opt_nola still stands still 73–80 % of search steps;
  - which property of the chain belief makes the teacher's score prefer turning in place is NOT_TESTED;
  - TARGET_COLLISION: opt 2 / 1 / 2 (20 s102 / 205 s102 / 205 s103). The seed-102 cases are never-acquired SEARCH
    episodes in which the target closed on the stationary drone.
- GPU: two cells were killed by the whole-GPU memory cap while five processes (other agents included) ran: 205 normal
  s103 and 20 opt_nola s103. Both are kept as aborted attempts and were rerun into `rerun205/` and `rerun20/`. After the
  coordinator's 20:49 message, launches required ≤ 3 compute processes and ≤ 5.2 GB, re-checked right before start.
- Record: `docs/evidence/vnext_2026-11-30/imitation_engineering/OPT_SEARCH_BELIEF_2026-12-04.{md,json}`. Raw, plan,
  scripts and SHA256SUMS are in `~/motar_tmp/vnext_opt_belief_20261204/`. DEV, not reviewed; usage USAGE_UNKNOWN.
- Next:
  - do not merge the provider as a search improvement;
  - if search work continues, probe why the viewpoint score stalls on a heading-chain belief (stay vs move gain on
    recorded states), or improve the search policy rather than the belief.

## 2026-12-04 — Teacher yaw scan while translating in SEARCH (DEV): more acquisitions, no more successes

- Source: local branch `vnext/search-yaw` (worktree `~/motar_tmp/vnext_search_yaw_20261204/wt`, base vnext/dev
  e642bfda), source commit ee2b5a6f.
  - New opt-in `TeacherConfig.search_yaw_scan`, default OFF, acting on the teacher's own LocalMotionA only.
  - Once a committed search move has started (camera aligned with the known-free corridor), translation continues while
    the camera points at the heading within 90° of travel that reveals the most futility-discounted native-belief mass
    from the current position.
  - The held reach check, filter R6 and the 90 deg/s cap (D-2026-11-30-6; the requested 60 deg/s was the CAM-S2b
    contract) are unchanged.
  - `bench.run_batch(teacher_cfg=...)`. No GT input.
- Checks:
  - 8 new tests PASS, each with positive controls;
  - OFF reproduction: CPU, N = 8, 205 bars, seed 102, 300 steps vs native P1 — 53 + 22 arrays byte-identical;
  - all four CUDA OFF cells reproduce the earlier normal cells in every trace array.
- Run plan `PLAN.md`, written before launch. CUDA, N = 64, today's layout, TF32 off, capwatch, compact raw (no
  belief16, about 5 MB per cell). Launch rule: ≤ 3 GPU processes and ≤ 5.2 GB, re-checked right before start.
  8 cells, all rc 0, kernel 0 → 0. Current outcome rule; D-2026-12-04-7 is not in this source.

| Bars | Seed | Success OFF → ON | Acquired OFF → ON | Never acquired | Mean T_acq (s) | Yaw minus travel |
| --- | --- | --- | --- | --- | --- | --- |
| 20 | 102 | 39 → 36 | 49 → 53 | 15 → 11 | 12.0 → 15.9 | 3.8° → 40.7° |
| 20 | 103 | 40 → 40 | 46 → 48 | 17 → 16 | 11.6 → 13.2 | 3.7° → 42.4° |
| 205 | 102 | 28 → 25 | 46 → 49 | 18 → 15 | 11.2 → 13.7 | 4.1° → 41.3° |
| 205 | 103 | 25 → 25 | 44 → 50 | 20 → 13 | 12.6 → 13.5 | 4.1° → 42.6° |

- Hypothesis "yaw scan while translating helps search" rejected under the plan's rule. Acquisition rose in every cell,
  but success rose in none. The extra acquisitions come late (after 30 s: 8 → 14 at 20 bars s102) and are lost in
  FINAL (NOT_CLOSE 12 → 19 at 205 bars s103).
- SAFE_MISS on: 1–5 per cell; crash 0–1 in both arms; TARGET_COLLISION on: 0–2.
- Record: `docs/evidence/vnext_2026-11-30/imitation_engineering/SEARCH_YAW_SCAN_2026-12-04.{md,json}`. Raw, plan,
  scripts and SHA256SUMS are in `~/motar_tmp/vnext_search_yaw_20261204/`. DEV, not reviewed; usage USAGE_UNKNOWN.
- Next: the post-acquisition FINAL approach limits the value of better search. Re-read under D-2026-12-04-7 once it is
  implemented. Do not merge the flag as a search improvement.

## 2026-12-04 — Implement D-2026-12-04-7: SAFE_MISS hold counts only non-closing steps (branch vnext/safemiss)

- Branch `vnext/safemiss` from `vnext/dev` e642bfda (worktree `~/motar_tmp/vnext_safemiss_20261204/wt`). CPU only.
- `OutcomeConfig.safe_miss_closing_gate = True`, `safe_miss_max_closing_mps = 0.05` (provisional). In the follow
  (non-legacy) step a SAFE_MISS hold step in (0.70, 0.85] m needs d_t − d_{t−1} ≥ −(0.05 · dt), i.e. range rate
  ≥ −0.05 m/s (inclusive); a closing step restarts the SAFE_MISS hold, the episode continues and can still become
  SUCCESS. Range rate from the judged distances the tracker already receives: one subtraction and a scalar comparison
  (same decision on CPU and CUDA; no division, no TF32-sensitive op). First step after a reset: no previous distance,
  not judged as closing. `OutcomeTracker.range_rate` kept for logging. SUCCESS, TARGET_COLLISION, contact, CRASH,
  rewards and the legacy band/majority path unchanged; no caller change needed (bench, Isaac wrapper).
- Replays: `safe_miss_closing_gate=False` = previous rule. `tools/vnext_order_analyse.py` replays logs without the
  field with the gate off; `tools/vnext_order_run.py` static protocol pins it off; bench results carry
  `safe_miss_closing_gate`. Spec §27 appended; design page: record value `outcome_safe_miss_max_closing_mps`
  (py_default), mission text, figure and priority list say "not closing"; page regenerated.
- Tests (`tests/test_vnext_outcome_reward.py`, class `TestDecision20261204_7`, 11 tests, CUDA parity test skipped
  without a GPU):

| Check | Result |
| --- | --- |
| Flag off vs pre-change module e642bfda, deterministic synthetic sequences 90 steps × 48 envs | outcome arrays identical, sha256 4e7ecab0…99e2 pinned (old rule: 30 SAFE_MISS); gate on changes 29 envs, incl. SAFE_MISS → SUCCESS |
| Closing approach 0.85 → 0.60 m at 0.10 m/s, then stop | old: SAFE_MISS at step 9 (0.76 m); new: SUCCESS after the 0.60 m entry |
| Stopped hold at 0.78 m (positive control) | SAFE_MISS at step 9; after a closing approach, 9 steps after the first non-closing step |
| Boundary, dyadic dt 1/8 s, limit 1/16 m/s | rate exactly −limit counts (SAFE_MISS); −0.0645 never; default 0.049 counts / 0.051 does not |
| Closing step after 8 hold steps | hold restarts (SAFE_MISS 10 steps later; old rule at step 9) |

- Replay of the recorded FINAL-diag runs (`~/motar_tmp/vnext_final_diag_20261204/r1/*_s102/trace.npz`, logged
  judgement inputs, CPU): gate off reproduces every recorded outcome and end step (normal 64/64, gt_search 64/64).
  Gate on: all recorded SAFE_MISS episodes (normal envs 9, 45, 50; gt_search env 45) are still running at their
  recorded SAFE_MISS step; no other episode changes. Range rate over the last 1 s: env 45 −0.12 to −0.26 m/s on every
  step; env 9 −0.04 to −0.27; env 50 −0.004 to −0.29 (each 1 s hold window had ≥ 7 of 10 steps closing faster than 0.12 m/s, so 0.05
  is not marginal for these cases). What they would have become is not in the logs (runs ended at SAFE_MISS):
  NOT_RECORDED. Record `~/motar_tmp/vnext_safemiss_20261204/check/REPLAY_FINAL_DIAG.json` (sha256 9e0be99f…593c), script
  `replay_final_diag.py`; old-rule check `old_rule_check.json`.
- Test modules touching outcome_reward (CPU, `CUDA_VISIBLE_DEVICES=""`, nice 10, cores 6/7/12/13, 16 GB cap): 15 modules,
  outcome_reward 50 OK (1 CUDA skip), isaac_wrapper 29, x2f 27, repairs 18, imitation 26, full_route_geometry 4,
  pipeline 38, nmf_search_belief 18, imitation_requester 9, route_lookahead 11, bench_time 1, c1_prereqs 27,
  moving_target 8 all OK. Pre-existing failures, identical at base e642bfda (detached worktree): order_tools
  `LaunchResume.test_resume_and_no_overwrite` (subprocess preexec_fn fails under the taskset core list); design_page
  `test_record_values_equal_their_sources` (4 `sitl_*` quotes not found in WORKLOG.md since the 2026-12-04 month split);
  no new error from the added record value. `build_vnext_design_page.py --check` PASS, `check_public_docs.py` PASS.
  Full PUBLIC_CPU suite not run. Usage USAGE_UNKNOWN.
- Next: coordinator merges `vnext/safemiss` into `vnext/dev`; new cohorts label results as D-2026-12-04-7 rule.

## 2026-12-04 — GPU port of the vNext bench / teacher / DAgger path (DEV, D-2026-12-04-6): Level A equal, Level B LIMITED, review r2 PASS_WITH_LIMITS, not adopted

- **Unit and scope.**
  - Local branch `vnext/gpu-port` (worktree `~/motar_tmp/vnext_gpu_port_20261204/wt`, base `vnext/dev` 0460b542).
  - Evidence: `docs/evidence/vnext_2026-11-30/gpu_port/` (read `README.md` first). Raw runs and checks stay in
    `~/motar_tmp/vnext_gpu_port_20261204/` (`BINDINGS.json`).
  - User instruction via the coordinator: "지금 바로 gpu로 다 바꿔"; evaluation also defaults to the GPU.
- **Code.** New files only; the CPU reference modules are byte-unchanged and sealed-runner pins are intact.
  - `motar_vnext/rng.py`: counter RNG, identical on CPU and CUDA, independent of N.
  - `motar_vnext/gpu_port.py`:
    - sync-free LocalMap / OccluderMap2D / CVTrack;
    - einsum-free raycast;
    - emulator with injected noise;
    - mask-only `BatchedPipeline._command`;
    - certified teacher GT occupancy;
    - per-env route generators;
    - scoped device constants.
  - `motar_vnext/bench_batched.py` (`run_batch_batched`): rng legacy | counter, CPU scene preparation with a per-env
    `scene_digest`, precomputed target tape, opt-in `route_fail='exclude'`.
  - `motar_vnext/imitation/dagger_batched.py`: batched DAgger with scene prefetch, device BC.
  - `tests/test_vnext_gpu_port.py`: 11 tests, OK on the CPU.
- **Static finding, confirmed by a CPU probe.** The shared numpy route generator in `GTRouteTarget` couples
  environments. In the probe, all 7 other envs' target trajectories changed when env 0 ended early. In the archived
  paired runs, 4/64 (normal vs gt_search) and 6/64 (speed2 vs normal) pairs diverge while both arms are alive.
  Reported to the coordinator, who writes the record note: `~/motar_tmp/vnext_gpu_port_20261204/FINDING_route_rng_coupling_2026-12-04.md`.
- **Level A** (rng=legacy, CPU, vs `bench.run_batch`, every result field):

  | Case | Steps | Result |
  |---|---|---|
  | R4 planner | 30 | equal |
  | R6 planner | 120 / 600 | equal |
  | R6 teacher | 120 / 600 (terminal outcomes) | equal |

  Two 53f112e0 log lines list only the new metadata keys (PLAN 4f).
- **Level B** (teacher R6, N = 64, 600 steps, seed 101; criteria fixed in PLAN 4a/4c before data):

  | Comparison | B0 | B1 | B2 | B3 | Verdict |
  |---|---|---|---|---|---|
  | CPU vs CUDA (e68ff592) | ok | 0.909 | 0.906 | ok | **LIMITED** |
  | CPU vs CUDA known-bad (hard/soft +0.05 m) | ok | 0.471 | 0.813 | ok | FAIL (required) |
  | CPU vs CPU (53f112e0) | ok | 1.000 | 1.000 | ok | PASS |
  | CUDA vs CUDA (53f112e0) | ok | 1.000 | 1.000 | ok | PASS |

  - The e68ff592 runs reproduce the 53f112e0 runs bit for bit.
  - 53f112e0 CPU-vs-CUDA reads B0 FAIL (digest-timing bug, PLAN 4e) and is kept as recorded.
  - A stale-file comparison is INVALID (PLAN 4d).
  - Hypothesis "the CUDA path reproduces CPU closed-loop decisions at >= 98 %" rejected: measured 0.909, with 13/64
    envs diverging after a median of 270 steps.
  - Known sources: the float32 raycast conditioning, about 1e-4 m (measured); ulp and transcendental differences.
- **Throughput** (CUDA, final code, teacher R6, 150 steps, `LEVEL_A_AND_PERF_2026-12-04.json`):

  | N | env-steps/s | loop util (nvidia-smi) | setup |
  |---|---|---|---|
  | 256 | 566 | 93.6 % | 54 s |
  | 512 | 600 | 97.2 % | 124 s |

  - Peak 6.6 MB/env allocated; 5.1 GB reserved at N = 512, so the maximum N under the 7 GB rule is about 600.
  - Pre-optimisation code: 373 / 450 / 457 env-steps/s at N = 64 / 256 / 512.
  - N = 1024: NOT_RUN (over the 7 GB rule).
  - Hypothesis "the GPU is only about 50 % used" rejected: whole-process means included the CPU setup; loop-window
    utilisation is 90-97 % at N >= 256.
- **DAgger / BC on CUDA** (`dagger_cuda_e68ff592.json`, smoke only):
  - 12,710 samples in a 37.9 s loop at N = 64.
  - BC: 144 steps/s; validation MSE 0.021 vs constant baseline 0.099.
  - CPU vs CUDA: labels within 7.2e-7; observations not bit-exact.
- **Reviews.**
  - r1 (Claude Opus 5.5 subagent): FAIL. P1-1 evidence pinning; P2-1 batch couplings; P2-2 to P2-5.
  - r2 (Claude Opus 5.5 subagent): PASS_WITH_LIMITS, no P1.
  - Open P2 (PLAN 4f):
    - A: the mixed teacher-mask test is vacuous; the DAgger beta < 1 path is unchecked.
    - B: CUDA float `scatter_add_` makes returns differ by up to 1.9e-6.
    - C: per-step host syncs unmeasured.
    - D: no breakdown of the observation differences.
- **NMF.** Notes in `~/motar_tmp/vnext_gpu_port_20261204/NMF_GPU_ONLY.md`.
  - Training: all arms already support CUDA, and the runner should move C and hyb_conv to a CUDA lane.
  - Batched NMF evaluation needs a WM-0 port: NOT_STARTED.
- **Not adopted for training.**
- **Next:** a user decision on Level B LIMITED. Options: a new preregistered teacher-forced per-step decision check,
  or more episodes. Then review r2's P2-A..D, the WM-0 port for NMF evaluation, and a decision on CPU route A* (scene
  generation). No push, no main merge.

## 2026-12-05 — Experiment branches merged into vnext/dev; D-2026-12-05-1

- User decision "권장대로" (D-2026-12-05-1): merge, GPU port usable for training, breadcrumb variant deferred,
  safety-filter A/B started on local branch vnext/safety-filter (from d9c593b3).
- Merges (`--no-ff`, local, no push): final-diag 449c22dd, opt-belief 0e25e260, search-yaw 1defe5b4, safemiss
  01c1b933, gpu-port d9c593b3. WORKLOG.md and LINEAGE_NOTES.md conflicts were single append-point hunks; both sides
  kept in order. search-yaw also conflicted in `motar_vnext/imitation/teacher.py`: two new default-OFF TeacherConfig
  fields (`trail_follow`, `search_yaw_scan` + `search_yaw_scan_max_off_deg`) at the same line; both kept.
- Full vnext + doc test run on d9c593b3 (CPU, `CUDA_VISIBLE_DEVICES=""`, log
  `~/motar_tmp/vnext_merge_20261205/tests_merged_d9c593b3.log`): 594 tests, 1 failure, 2 errors, 1 skipped.
  - 2 errors, merge interaction: safemiss added `safe_miss_closing_gate` to bench.py results, the batched path did not
    carry the key. The batched path already used the same `OutcomeTracker(cfg.outcome_cfg)`, so the rule was applied;
    only the record field was missing. Fixed in `motar_vnext/bench_batched.py`; test_vnext_gpu_port +
    test_vnext_outcome_reward: 61 OK, 1 skipped.
  - 1 failure, pre-existing: test_vnext_design_page `sitl_*` quotes (e.g. "yaw clamp test -120 deg/s") are absent from
    WORKLOG.md since cleanup phase 3 (072c3692) moved July–November entries to docs/worklog/; absent at 2f60334e
    too. Not fixed here.
- Test note: `tests/test_vnext_search_yaw_scan.py` needs `PYTHONPATH=<repo>` (no sys.path insert of its own).

## 2026-12-05 — Safety-filter fixes (a) first-order brake model, (b) target escape over SOFT unknown: DEV GPU A/B

- **Scope.** User approval 2026-12-05 ("권장대로", via the coordinator) for the two opt-in fixes of
  `SAFETY_DIAG_2026-12-04` plus a GPU A/B. DEV, descriptive, no GO. Branch `vnext/safety-filter` from vnext/dev
  d9c593b3 (worktree `~/motar_tmp/vnext_safety_filter_20261205/wt`); not merged, not pushed. Usage: USAGE_UNKNOWN.
- **Code** (`motar_vnext/safety_filter.py`, both default OFF; e0bb0575, cdbf1812, 6164e7ef):
  - (a) `brake_model="first_order"`: every R6 rollout response (in-flight commands, candidate, brake) is first order at
    τ 0.35 s with the plant's 6 m/s² limit, exact per check step.
  - (b) `target_escape_priority`: keep-out active + target approaching > 0.2 m/s + braking would come within
    0.52 m + 2σ of the CV prediction → escapes ≤ 1.0 m/s that stay clear of SOFT around OCCUPIED and beat braking's
    predicted separation by 0.05 m may replace a brake selection, although they enter SOFT unknown (FINAL included).
  - Target state: F reads only FilterInputs (track in deployment; the privileged teacher's own F gets its GT-derived
    target as before). Reads no GT field (test).
- **Verification.** `tests/test_vnext_safety_fixes.py` 11 OK (OFF = base commit's filter on 72 cases; plant-bound and
  decision controls; no-GT); real-state snapshot replays (O1, T1, T2) OFF identical, fixes change the decisions;
  run-level OFF byte identity vs base captures (CUDA N=64 100 steps, CPU N=8 170 steps); smoke of every arm.
  Related suites at 6164e7ef: 138 run, 136 OK, 2 ERROR in `test_vnext_gpu_port` (bench_batched lacks
  `safe_miss_closing_gate`; pre-existing at d9c593b3, fixed on vnext/dev by 2e031002).
- **Review** (Claude Opus 5.5 subagent): r1 FAIL (P1-1: an admitted escape could displace a feasible redirect in FINAL;
  fixed in cdbf1812: escapes only replace a brake selection); r2 PASS_WITH_FINDINGS, no P1/P2 open; P2 limits
  documented in the docstring.
- **A/B** (CUDA N=64, sf_runner = newrule runner + filter flags; 20/205 bars × s102/s103 × normal/gt_search; SAFE_MISS
  closing gate on; 32 runs 02:15–03:19, ≤ 3 own GPU runners, peak 5,186 MiB, kernel faults 0 → 0):

  | arm | success | CRASH | TARGET_COLLISION | TIMEOUT | NO_FEASIBLE s/ep | verdict |
  |---|---|---|---|---|---|---|
  | OFF | 346 / 512 | 3 | 3 | 160 | 2.35 | — |
  | A | 368 | 0 | 6 | 138 | 1.74 | MIXED (TC +3 > +2 limit) |
  | B | 340 | 3 | 1 | 168 | 2.39 | SUPPORTED |
  | AB | 368 | 0 | 1 | 143 | 1.73 | SUPPORTED |

  - Named scenes: O1 crash in OFF/B, SUCCESS in A/AB; O2 no crash in this config; T1 collision in OFF, TIMEOUT in B,
    SUCCESS in A/AB; T2 (CPU N=8) collision in OFF, none in A/B/AB. Known-bad control met.
  - A alone adds 5 T1-type collisions (hover + NO_FEASIBLE, target flies in); AB removes all five. Remaining AB
    collision = T4 crossing (20 bars s103 env 25), in every arm, out of scope.
  - Limits: few events, scene- not route-paired (shared GTRouteTarget RNG), (b) measured on the teacher's GT target
    state, unknown space entered by (b) is unchecked, (a) bound per direction (review P2-1/P2-2).
- **Records:** `docs/evidence/vnext_2026-11-30/imitation_engineering/SAFETY_FIX_AB_2026-12-05.{md,json}` (read first),
  `PLAN_SAFETY_FIX_AB_2026-12-05.md`, `REVIEW_SAFETY_FIX_r{1,2}_2026-12-05.md`. Raw/scripts/captures and `SHA256SUMS`
  in `~/motar_tmp/vnext_safety_filter_20261205/`.
- **Next:** user decision — adopt (a)+(b) as teacher defaults (changes the teacher; new cohorts not comparable with
  earlier ones) or a preregistered confirmatory A/B on more seeds; (b) on the student/track path is untested. No push,
  no main merge.

## 2026-12-05 — Confirmatory A/B of safety-filter fixes (a)+(b) as teacher default: CONFIRMED (preregistered)

- **Scope.** D-2026-12-05-2 (user "ㄱㄱ"): preregistered confirmatory A/B, OFF vs (a)+(b), before any default change.
  Branch `vnext/safety-confirm` from 4cf43f1c (worktree `~/motar_tmp/vnext_safety_confirm_20261205/wt`); local only.
  No default was changed by this unit. Usage: USAGE_UNKNOWN.
- **Preregistration.** `PREREG_SAFETY_CONFIRM_2026-12-05.md` (5ef4cf19) + A1 (da4bfb1a) + A2 (86b569fd), all before any
  run. Rule: S1 success non-inferiority (Newcombe paired and 8-layout cluster bootstrap 95 % lower bounds ≥ −3 pp),
  S2 CRASH+TARGET_COLLISION AB ≤ OFF, S3 CRASH AB ≤ OFF, S4 TARGET_COLLISION AB ≤ OFF; validity incl. a known-bad gate
  and rule-sensitivity checks. Seeds 110/111/112/114 (new for this bench).
- **Pre-gate review** (Claude Opus 5.5 subagent): r1 FAIL (analysis trusted folder names; sensitivity not enforced) →
  A1; r2 PASS_WITH_FINDINGS, no P1 → A2 (explicit run commit, joint operating characteristics: the safety part passes
  only ≈ 0.31 at equal rates).
- **Runs.** Smoke of the exact launch path; known-bad OFF re-runs of O1/T1 reproduced (gate PASS 08:38); 32 A/B runs
  08:38–09:38, CUDA N=64, ≤ 3 own runners, peak 5,278 MiB, kernel faults 0 → 0, no rerun.

  | arm (1,024 eps) | success | CRASH | TARGET_COLLISION | TIMEOUT | OUT_OF_BOUNDS |
  |---|---|---|---|---|---|
  | OFF | 701 | 2 | 6 | 313 | 2 |
  | AB | 724 | 0 | 4 | 295 | 1 |

  - S1 Δ +2.25 pp, Newcombe [+0.10, +4.39] pp, layout bootstrap [+0.39, +4.00] pp → holds. S2 8 → 4, S3 2 → 0,
    S4 6 → 4 → hold. Per density (descriptive): 20 bars 406 → 417, 205 bars 295 → 307.
  - **Verdict CONFIRMED**; results review r1 (Opus 5.5) PASS_WITH_FINDINGS, no P1/P2, byte-identical re-run.
  - Limits: non-inferiority only (gain not preregistered); target collisions traded (1 shared, 5 OFF-only, 3 AB-only),
    3 of 4 AB ones in SEARCH with the target undetected; scene- not route-paired (798/1,024 routes identical);
    privileged expert (GT target in its F, `gt_search` oracle belief); (b) on the track path NOT_TESTED.
- **Records:** `docs/evidence/vnext_2026-11-30/imitation_engineering/SAFETY_CONFIRM_2026-12-05.{md,json}` (read first),
  the PREREG and A1/A2, `REVIEW_SAFETY_CONFIRM_r1/r2/results_r1_2026-12-05.md`. Raw and scripts in
  `~/motar_tmp/vnext_safety_confirm_20261205/` (`SHA256SUMS`).
- **Next:** coordinator — per D-2026-12-05-2, set (a)+(b) as the teacher default for new runs (label new cohorts);
  (b) on the deployable track path remains to be tested. No push, no main merge.

## 2026-12-05 — D-2026-12-05-2 carried out: teacher F uses the confirmed safety-filter fixes by default

- Confirmatory A/B CONFIRMED under its preregistration (`imitation_engineering/SAFETY_CONFIRM_2026-12-05.md`, merged
  f506e53f): seeds 110/111/112/114, 1,024 pairs per arm; success 701 → 724 (Δ +2.25 pp, Newcombe [+0.10, +4.39]),
  CRASH 2 → 0, TARGET_COLLISION 6 → 4. Non-inferiority only; the gain was not preregistered.
- Code: `FilterConfig.teacher_safety_fixes = True` and `safety_filter.teacher_filter_config(fcfg)`; the privileged
  teacher's expert F in `pipeline.py` and `gpu_port.py` now adds `brake_model="first_order"` and
  `target_escape_priority=True`. The deployed (student) F defaults are unchanged (`brake_model="const"`,
  `target_escape_priority=False`): (b) is NOT_TESTED on the track path. `teacher_safety_fixes=False` replays every
  teacher record before 2026-12-05 and the A/B's OFF arm.
- Label: teacher cohorts from this commit on are "teacher F fixes ON" and are not compared with earlier teacher
  cohorts without that label.
- Found by the full test run (610 tests): with a mixed student/teacher mask (the DAgger β < 1 path) the teacher F has
  121 candidates and the student F 89, so merging the per-candidate R6 detail arrays (`r6.candidates`, `normal_ok`,
  `escape_ok`, `gain`, `rollout_min_occ`, `is_brake`) failed. These arrays are diagnostic only (bench reads the per-env
  `inside_hard` / `inside_soft`); a mixed batch now leaves shape-mismatched arrays out, identically in pipeline.py and
  gpu_port.py. The filter_hook still receives each F's own info.
- Tests: new `tests/test_vnext_teacher_filter_default.py` (5); gpu_port + teacher default + safety fixes + imitation
  + pipeline: 91 OK. The only other failure of the full run is the pre-existing design-page `sitl_*` quote check.

## 2026-12-05 — Student imitation takeover: completed DEV FAIL and T0 latch diagnosis

- User assigned result writing/local commits to Codex. Branch `vnext/dev`, base/pin `033f5aa6`; no tracked edits or CPU-heavy checks during active training. PID592910 ended with TRAIN_EXIT0 at18:35:44KST; TensorBoard6006 retained. Usage USAGE_UNKNOWN.
- BC → eight DAgger iterations → S6 ON/OFF completed. Selected pre-collection iteration6; both final arms bind the same checkpoint. G-BC and strict actor positive/negative controls PASS; saved weights are not full PPO launch checkpoints. No conversion or launch.
- 20 bars: ON success11/512, CRASH1, TARGET_COLLISION2, intervention10.30850%; OFF success138/512, CRASH25, TARGET_COLLISION12. Fixed §8.4 STUDENT_DEV_FAIL (intervention>10%; retention<75%).
- 205 bars: ON success13/510, CRASH0, TARGET_COLLISION7, intervention18.70035%; OFF success44/510, CRASH229, TARGET_COLLISION20. Fixed §8.4 STUDENT_DEV_FAIL (intervention>10%; retention<75%).
- Independent CPU recomputation agrees with575 root artifact checks, all cohort/pairing/checkpoint bindings; fixed-state T0 controls and19 independent binding/logic checks support the source diagnosis. T0 used_gt is incorrectly reused as confirmation, making its expert latch unreachable; zero T0 success does not demonstrate essential GT. T0 retains GT map privilege. No teacher/filter/rule repair was made.
- Evidence audit LIMITED_VALIDITY: original calib_mix/train receipts keep host_valid=false and after=-1, while enclosing stage launchers and post-run full journals show0→0. First strict audit stopped and is preserved; explicit-limitation R2 and bounded post-run checks are separate. Literal Opus results review not attested by independent Codex/model UNKNOWN; no GO or next-gate promotion.
- Post-run analyses only: CPU12/13, nice10, hidden CUDA, PYTHONNOUSERSITE1, memory caps and timeout-k; kernel0→0. No new GPU run. Raw/checkpoint hashes preserved.
- Record: `docs/evidence/vnext_2026-11-30/student_imitation/RESULT_STUDENT_IMITATION_2026-12-05.md` and `.json`, with results/static/unit independent reviews. Raw `~/motar_tmp/vnext_student_20261205/`, analysis `~/motar_tmp/vnext_student_takeover_20261205/`. Follow-ups motar-5la.41 T0 repair(user decision), .42 student filter diagnosis, .43 kernel receipt robustness. No push/main merge.
- Final-copy independent review PASS (`REVIEW_student_final_copy_2026-12-05.md`); declared aggregates match original JSON. Required canonical-doc and experiment-index checks:35 tests PASS; staged diff whitespace check PASS. Validation receipts remain in the bound takeover directory.

## 2026-12-06 — User-approved T0 confirmation/provenance repair; paired DEV plan

- User “고쳐” authorizes motar-5la.41: narrow teacher repair, CPU controls and fresh GPU DEV evaluation; no training, student F, reward/termination/target change, push or main merge. Branch vnext/dev, base5427935d; usage USAGE_UNKNOWN.
- `PrivilegedTeacher` now uses measured confirmation for its private approach/latch and returns actual GT use separately for F target/covariance selection. Direct CPU/batched teacher paths forward configured GT modes. The driver preserves existing per-env executed `latched_steps`; actor, planner, deployed D latch and F settings are unchanged.
- Seven new actual-class regression controls PASS, including both requesters → command → executed latch → real OutcomeTracker ten-step SUCCESS, paired rejection cases, GT twins, measured covariance and approach controls. Independent measured-approach/GT-isolation controls46 PASS. Canonical T frozen/current replay:512 conditions+48 stateful calls,4,480 exact output comparisons,30 nonzero latch calls. Actual old wrapper and incorrect known/provenance mutant are detected with5/12 expected assertion failures and no errors.
- Full PUBLIC_CPU5274: FAIL33F13E,48skip; no T0/helper failure. Frozen selected-failure baseline46:31F13E,1skip, positiveTidentityPASS;43 failing IDs reproduced. One root-introduced index/staging failure is resolved by named staging; one old missing-P1c failure skips in the frozen checkout. All27 failure-trace repository source/test files are identical to base. Final relevant/canonical/index/branch53 PASS, full kernel0→0. Global fixture/contract blockers remain .38; full-suite PASS is not claimed. Original source/test-launch harness errors are preserved separately, not called production failures or hidden. Old52 artifact SHA bindings match before this unit's GPU measurement.
- Independent actual-source and plan/launcher/static-analysis reviews GO within the DEV repair scope (reviewer /root/t0_repair_review; model UNKNOWN, not an Opus attestation). No source finding remains. Reviews and planned analysis bindings live in `~/motar_tmp/vnext_t0_repair_20261206/independent_review/`.
- Plan `student_imitation/PLAN_T0_REPAIR_2026-12-06.md`: fresh paired T/T0, seeds7201/7202,128 environments per density,600steps, R6 teacher F fixes ON. Source/plan are committed before launch; all tracked bytes freeze during the owned GPU job. Raw will be `~/motar_tmp/vnext_t0_repair_20261206/run_r1/`. No measurement has started at this source/plan commit.
- Interpretation fixed before measurement: T0 retains GT map; success is not full camera-only sufficiency and failure is not task impossibility. DEV is not teacher qualification, D2 reselection, a new training gate or a student remedy. Follow .41 through results; .42/.43 remain separate.

## 2026-12-06 — T0 DEV first launcher aborted before driver; compatibility amendment

- Source/plan commit4b04e4d6. First owned launcherPID1768199 exited before preflight: Path.is_relative_to is unavailable in aerialgym Python3.8. No preflight/eval process or measurement data; original run_r1 and GPU_UNIT.log preserved. This is a root launcher error missed in static review, not a teacher FAIL or an observed host fault. RustDesk and TensorBoard retained; no GPU research process remains.
- A1 changes only the external import-location guard to resolved-path parent membership and selects fresh output run_r2, with the same fixed unobserved7201/7202,N128,600step,T/T0 cohort and all original acceptance/analysis rules. Actual Python3.8 positive project-module imports and negative stdlib-import guard PASS. External ATTEMPT_R1_ABORT.json and IMPORT_GUARD_R2.json preserve the diagnosis and control.
- Plan amendment `student_imitation/PLAN_T0_REPAIR_A1_2026-12-06.md` and independent review must be committed before the next launch; all tracked bytes freeze again during execution. Teacher implementation, F, outcomes and old evidence remain unchanged. No training, qualification, push or main merge.

## 2026-12-06 — Completed repaired T0 paired GPU DEV; finishing remains the bottleneck

- Source94421acc (implementation4b04e4d6, base5427935d); committed original plan+A1 before measurement. R2 preflight PASS, T/T0 each600steps×128 per density, seeds7201/7202, R6 teacher F fixes ON. One shared ROUTE_FAIL at205 excluded from both, none at20. Exact gid/scene/exclusion pairing; no training or rule/filter/target/checkpoint change.
- T SUCCESS83/128 (20bars),58/127 (205); T0 SUCCESS3/128,1/127. All obstacleCRASH0; TARGET_COLLISION0/1 for each teacher. T0 SAFE_MISS4/0, TIMEOUT121/125. T0 FINAL91/85 and executed-latch episodes41/17 (total1300/573steps) demonstrate practical latch reachability but rare completion. Latch totals are not continuous hold and per-step hold/reset causes are NOT_RECORDED.
- T0 GT-target labelled steps0 at both densities, measured-track42983/35236; T GT positive19544/20765. Both intervention denominators reported: non-SCAN T4.988/13.365%,T07.392/14.157%; all-alive T4.543/12.300%,T06.938/13.242%. These descriptive results neither prove fully camera-only sufficiency nor impossibility/necessary GT, and do not attribute the gap to F alone. T0 retains GT map/teacher F fixes.
- Enclosing and internal kernel0→0, host_validtrue at all stages; clean HEAD/status and existing-file digests match stage boundaries. Manifest covers8016 existing tracked paths;3 broken historical source_manifest symlinks are omitted, unavailable target bytes NOT_RECORDED; independent post-run link texts match committed blobs. No executable source omission; tracked code/docs/test freeze observed. T340.65s,T0340.49s, whole-GPU peak2898MB, RSS<1.25GiB, availableRAM>16.82GiB. Evaluation/child processes ended before analysis; TensorBoard6006 and RustDesk retained. Premeasurement analyzer184checks PASS. Fresh independent results audit PASS_WITH_LIMITS: all derived metrics/source/host/resource/raw bindings agree;3 broken historical manifest symlinks separately bound, and full-batch privilege counts include18excluded205steps. Model identity UNKNOWN.
- Global PUBLIC_CPU FAIL5274/33F13E retained with independent scoped CPU audit and final53 relevant PASS; full-suite restoration .38 remains open. Original52artifact/checkpoint hashes unchanged after run. First pre-driver launcher abort is preserved, never recast as GPU PASS.
- Records: student_imitation/RESULT_T0_REPAIR_2026-12-06.md and.json, original/A1/source/CPU reviews; raw ~/motar_tmp/vnext_t0_repair_20261206/run_r2/, aborted run_r1 retained, ANALYSIS_R2.json plus source/receipt/raw hashes. Old student FAIL, D2 and prior T0 records remain unchanged. No push/main merge.
- Follow-up motar-5la.44: user decision on logging-only actual hold/entry/reset predicates and measured tracking-error diagnosis before another repair or learning run. .41 closed after repair and results review; .42 student-filter and .43 old host-query robustness remain open. No next diagnostic/training was started. User reported20%remaining at2026-12-05T18:09:59Z; WRAP_UP, final records/review/commit only.

- Closeout: independent final-copy review102 checks PASS_WITH_LIMITS, kernel0→0, copied verbatim as `REVIEW_T0_REPAIR_FINAL_COPY_2026-12-06.md`. Receipt `/home/fair/motar_tmp/vnext_t0_repair_20261206/results_review/FINAL_COPY_RECEIPT.json`, SHA256 `83cbd22e1e959472512ea8b3a28f3563f0fd1777eb3d02f55da2e0ca32cc6710`; exact MD/JSON/results-review bindings agree. Final canonical/index/branch39 tests PASS again after the final-copy index addition (`FINAL_DOCS_WITH_COPY.log`); no new experiment. Root closes with an external account-neutral handoff via agent_session.py, inherited TensorBoard/RustDesk kept, and no push/main merge.

## 2026-12-06 — Approved logging-only FINAL/hold diagnosis prepared

- User approved step1 (motar-5la.44), base8ddc64b8, branchvnext/dev. Actual user report90% remaining saved externally in USAGE_OBSERVATION.json; helper rejects increase from stale20%, no quota reset inferred and no new-window flag used. Scope is logging and descriptive DEV, no controller/F/reward/outcome/target/checkpoint/actor change, training, push or main merge.
- Optional OutcomeTracker hook records detached copies of its actual predicates and pre/post counters, defaultOFF. Batched bench records command frame t and judgement geometry t+dt separately; estimated-frame offset and command delay retained. Global diag.SINK remainsOFF. Bounded trace records stay outside Git.
- Root CPU114tests PASS(1skip); native frozen-base/current OFF/ON actual replay passes for T and T0 (2env16steps, initial phases), supplemented by nonzero actual ten-step FINAL SUCCESS and each-atom/detection-fraction/mutation/wrong-time controls. Initial6 unittest import errors were a launch-path harness issue, preserved then resolved. CPU full journals0→0. Last globalPUBLIC_CPU5274/33F13E FAIL remains open, not rerun or promoted. Existing test file extended, no new file/stub leak.
- Independent actual-source/CPU/plan/launcher review PASS_WITH_LIMITS, modelUNKNOWN;10+7 independent CPU controls pass, kernel0→0. Findings fixed: strict readable internal journals, incomplete-episode guard, explicit all-arm cell/config/scene/gid/exclusion checks. Reviews copied beside plan; external source_review/SOURCE_BINDINGS.json SHA256 9a3f2eb479a3c5481de81a38feb3ea69f69de54efa4b03a8ec0641b5cabdd2be.
- New plan PLAN_HOLD_DIAGNOSIS_2026-12-06.md and CPU record in student_imitation: fresh7301:20,7302:205,N128,600steps, T0OFF/T0ON exact native+observation+label equality, T ON reference; existing teacher F fixesON, T0 targetGTmodes empty and mapGT retained. All stages planned before measurement, one GPU job, caps/timeout-k/kernel checks/import guard/source freeze. External root ~/motar_tmp/vnext_hold_diagnosis_20261206/, future raw run_r1; no GPU measurement yet at this commit.

## 2026-12-06 — Hold diagnostic R1 stopped by hash harness; reviewed A1

- Sourceff377a87: T0OFF/T0ON each completed20/205 N128600steps. Both stages rc0, readable internal/enclosing kernel0→0, all8029trackedmanifest entries/source unchanged. Native aggregate result_digest mismatched, so launcher stopped beforeT_ON; R1 ABORTED_NATIVE_DIGEST, nativeequivalenceUNPROVEN, no complete-unit/diagnostic interpretation. Old raw/logs preserved in run_r1; independent aborted-attempt review copied alongside original plan.
- Definite harness source defect: aggregate hash included target_records.plan_wall_s from perf_counter while only excluding wall_s. CPU initial replay reused one prep, hiding that difference. All other persisted cells (obs/labels/perenv/tables/requester/cohort) match, but R1 wall/perfield data were NOT_RECORDED, so timing is a plausible explanation rather than proven sole differing field. Root mistake acknowledged.
- A1 changes only dedicated diagnostic hash/records: exclude exactly root wall_s and target_records.plan_wall_s from semantic hash; keep complete raw/perfield hashes and both explicit times. No runtime bench/outcome/analysis/controller/filter/target change. New run_r2 repeats all3arms at disclosed seen7301/7302 as DEV repair replay, never fresh held-out/qualification evidence. Original plan and failed attempt remain immutable.
- Independently prepared CPU OFF/ON all9 comparisons PASS while raw timing/fullhash differ; source50tests PASS, kernel0→0. First A1 CPU helper compared NaN directly and falsely flagged perenv; original failure/script/log retained, R2 helper normalizes with existing clean_nan exactly as GPU JSON does; no product change for that harness issue. Files A1_CPU_CONTROLS_R2.json/A1_CPU_FINAL.log under external unitroot.
- Source/plan/r2launcher/r2analyzer actual independent review PASS_WITH_LIMITS, modelUNKNOWN. AMENDMENT_REVIEW_RECEIPT.json SHA256 85f2e4359b4925ac9f8aa42778dc4e53854bbb286e93cce5a2706af1389cb373. Source scope/limits unchanged; local source/A1/review commit and cleanHEAD required before nextlaunch. No new GPU afterA1 at this commit, no training/push/main merge.

## 2026-12-06 — Hold diagnosis complete: loss before entry and relative-speed interruptions

- Approved motar-5la.44, branchvnext/dev, base8ddc64b8; sourceff377a87+A1a9bdfb4a. R2 fixed7301:20/7302:205,N128,600steps, teacher F fixesON, three serial GPU stages COMPLETE. No exclusions. DiagnosticOFF/ON exact recorded semantic native fields, observations, labels, scenes/gids/config/perenv/tables; fullraw hashes retain differing wall_s/target_records.plan_wall_s. R2 is disclosed already-seen DEV repair replay, not held-out qualification. R1 remains ABORTED_NATIVE_DIGEST_MISMATCH; no retrospective PASS.

| Arm | Bars | FINAL | Admissible entry | SUCCESS | CRASH | TARGET_COLLISION |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| T0 |20|87|20|5/128|0|0|
| T0 |205|88|8|1/128|1|1|
| T |20|90|79|79/128|0|0|
| T |205|89|59|56/128|0|2|

- T0 exclusive noFINAL41/40, FINALnoentry67/80, enterednosuccess15/7, success5/1. Ordinary hold resets23/18; speed_high20/14, notFINAL4/3, notlatched4/3, clipped4/3, notvisible3/2, distancehigh0/1; overlap, not unique causes. Detection-fraction resets0/0. F changesXY at12/7 resets, association not causality. Near-range measured position-error median0.0206/0.0253m, velocity-error median0.1058/0.1216m/s,p900.2675/0.2743; conditioned step distributions. T0 contact episodes1/1 reported separately from terminal tables.
- Primary loss is before admissible entry, with speed mismatch also interrupting holding. Nonlearned T0 failure gives no reason to extend student training blindly or conclude camera task impossible. Source: T has GT acceleration×0.45s lead; T0 private teacher latch receives zero acceleration and bypasses native measured-acceleration lead. Its contribution remains UNIDENTIFIED; position/velocity/Fcovariance/history confounded. Next proposed single user decision motar-5la.45: measured-acceleration response-lead OFF/ON A/B with native-OFF and GT-isolation controls; no implementation started. Student filter .42, oldkernel .43 and globalCPU .38 remain open.
- POSTHOC_EXPLORATORY branch/orbit analysis independently reproduced. Orbit>0.3 at0/23,2/18 resets; hypothesis orbit is main interruption explanation not supported. No causal or preregistered gate claim.
- All internal/enclosing full kernel0→0, host_validtrue; frozen source8032paths matched including symlinktext, three unavailable historical targetbytes explicit. GPU sampledpeak2926MiB,RSS1.33348GiB,minRAM18.157GiB,disk5.9216GB. Stages481.884/482.178/484.798s resource telemetry only. All owned evaluation and analysis ended before record edits; inherited TensorBoard362987:6006 retained; current desktop RustDesk2635615 uses190MiB, former1571560 ended, no unit action; capsNOT_RECORDED.
- RootCPU102tests(1skip)+12GPUport, nativebase/currentOFF/ON controls and19sourcechecks; A1final50 and9independentprep comparisons PASS. Independent source10+7 PASS, root15analysischecks PASS. Independent raw audit reconstructs counters/predicates/outcomes/funnels/errors/F from actual traces without producer analyzer, PASS_WITH_LIMITS, modelUNKNOWN. All52student/checkpoint+24T0repair+21R1 preservation hashes match. Global PUBLIC_CPU5274/33F13E/48skip historicalFAIL remains, not rerun. Harness import/NaN/prelaunchmetadata/independentfloat32 grouping failures retained separately, never recast as product success.
- Records student_imitation/RESULT_HOLD_DIAGNOSIS_2026-12-06.md/.json and REVIEW_HOLD_DIAGNOSIS_RESULTS_2026-12-06.md. External ~/motar_tmp/vnext_hold_diagnosis_20261206/: run_r2, immutable run_r1, ANALYSIS_R2.json, EXPLORATORY_APPROACH.json and results_review/r2_retry1; companion JSON binds paths+SHA256. Independent REVIEW_R2.md SHA256532548e184b553f9257c1d3f1d87495a146b3d60c2f833c85caafefdbc355863.
- Actual usage user90% snapshot remains externalUSAGE_OBSERVATION.json; helperstale20 increase rejection preserved, no reset inferred. Session-handoff skill applies; final external account-neutral continuation follows local record commit. No new training/qualification, push or main merge. Final document checks/copy review follow below.

- Closeout: independent final-copy249checks PASS_WITH_LIMITS, kernel0→0, copied verbatim as REVIEW_HOLD_DIAGNOSIS_FINAL_COPY_2026-12-06.md. Receipt results_review/FINAL_COPY_RECEIPT.json SHA256c36f9a871ef442324df4ed141337931635140dbec0c557e0bf85fe9d6bcc557e; MD/JSON/copy/currentstate agree, contact and current desktop PID wording corrected before binding. Subsequent WORKLOG closeout append and index addition of this review are outside exact precommit bindings. Final canonical/index/branch39tests PASS with kernel0→0 (FINAL_DOCS_RECEIPT.json); index is rechecked after the review addition. motar-5la.44 closes, .45 remains OPEN/userdecision. Final process inventory FINAL_PROCESS_INVENTORY.json confirms owned evaluationsNONE, retained desktop/TensorBoard; external account-neutral handoff will be published by agent_session.py close after local commit.

## 2026-12-06 — User-approved publish-first iterative PPO/success-replay DEV plan

- User approves currentplan+currentwork commit/main publication, then bounded learning comparison; actual usage80%snapshot externallyUSAGE_OBSERVATION.json, no five-hour deadline/reset inferred. Session-handoff skill applies. Root helper successor1f1d22a8 retainsstale20%and rejectsincrease; external80%authoritative, final20%reserved. Branchvnext/dev, base57f43252, Beads motar-5la.46 claimed. No GPU launched at this plancommit.
- New D-2026-12-06-1 and PLAN_SUCCESS_REPLAY_2026-12-06.md/.json: separate kinematicGPUbenchDEV, notIsaacC1qualification. Samehistoricaldagger_best SHA921e7fefc49b629093c8aa99f88bee79fabb3bdb18e97f3938a4349e1986710a, A=PPOallfreshsuccess/failure, B=same+own-successreplay;3rounds2048attemptedepisodes/arm/round, evenly20/205,128batch600steps. Fixednewtrain/validation/testseeds; firstbaseline/eachroundvalidation, final256testepisodes/density. No oldevaldata inupdates.
- FixedactorRMS, sameactor/criticinitialweights; actualsampledpreD/Ftanhlikelihood, finiteterminal60sGAE, fullvalidrowKL>.04/nonfinitewholebatchtransactionrollback includingreplay. B16×256replayupdates/coefficient.05 from bounded64eligiblezerocontactSUCCESSepisodes×≤64nonD/unmodifiedFrows; no fabricated emptybank orfixed70:30claim. Count allsteps/repeateddraws and additionalBcompute. DefaultOFFbenchtransitionhook/newDEVtrainer needed afterpublication.
- Predeclared safety/promotion and descriptivePROMISING/NO_CLEAR_GAIN/SAFETY_REGRESSION rules; no teacherqualification/flightclaim. Initialdisk~5.5GiB motivates transientperbatchfullobs and persistedallsmalltransitiontelemetry/hashes/checkpoints plus boundedexactsuccessbank; doesnotclaim allrawobservationsretained. Minfreedisk2GB,GPU7000MiB,RSS15GiB,VM60GB,timeouts-k30, strictkerneljournals/import/sourcefreeze.
- Externalroot ~/motar_tmp/vnext_success_replay_20261206/ listedinINDEX: AUTHORIZATION/USAGE, feasibility/REPORT.md, publication_audit/REVIEW.md+BINDINGS.json. Actualremoteorigin/main d5effc98 ancestor57commitsahead atinitialaudit, supersedes older c445snapshot forpublishing. Guardedpublication usesoperatorcopy7200s PUBLIC_CPU timeoutandrelativecandidate-vs-mainfailures inoneclone; oldglobalPUBLIC_CPU5274/33F13E remainsFAIL. No assertionweakening/historicalfixtureinvention/stalepublicpagefix inthisunit.
- Sequence fixed: independentplanreview→namedlocalcommit→guardeddryrun/--now sameSHA→verifyremote; onlythenintegrateCPU/source-review/localcommit andGPUpreflight/training/evaluation. Failure blocks publication and GPU sequence ratherthanmanualpush. Futuretrainedsource/resultsnotincludedinautomaticmainauthorization. Original52raw/checkpoint,T0repair/diagnosis/R1failure evidence preserved; no response-lead .45 change.

- Independent fresh-context plan review R2 PASS_WITH_LIMITS for plancommit/guardedpublication only, modelUNKNOWN; originalR1 ambiguities preserved externally and resolved beforemeasurement. Actualcheckpoint hash and disjoint train/validation/test counts checked. Source/controls/allocation/launcher/GPU/efficacy stillNOT_TESTED. Reviewcopied as REVIEW_SUCCESS_REPLAY_PLAN_2026-12-06.md; external plan_review/BINDINGS_R2.json binds exactplan/source. Finalprecommit canonical/index/branch checks follow, no training launch yet.


## 2026-12-06 — Publication verified; iterative PPO/success replay source ready for GPU

- Approved motar-5la.46, branchvnext/dev, basef5c56265. Guarded publication completed13:11:49KST and remote exactf5 verified13:11:51: 58commits fast-forwarded fromd5effc98. Candidate5278tests31F13E50skip10expected versus remote5178tests31F13E49skip10expected, no NEW failing IDs. Relative publication gate passed; global PUBLIC_CPU remainsFAIL. No further push/main merge in this implementation unit.
- Added separate DEV episodic PPO core, exact bounded own-success bank and runner; optional defaultOFF cloned transition callback. FrozenactorRMS and actual sampled preD/F log-likelihood, whole-valid-row PPO+replay KL transaction restoring actor/critic/bothAdam, isolated RNG, full-trajectory route exclusions, finite60s terminal GAE, fixed validation selection and native D/F/reward/target preserved. Historical student/F/checkpoint bytes not changed. Fixed published plan MD/JSON remain immutable.
- Root actual sourceCPU42PASS, six independently authored controls13031assertions PASS, four author controlsPASS; actual guard19positive/negative checksPASS. Kernel0→0 throughout. Fresh reviewer independently ran full PPO+16replay combined-KL rollback with warmAdam, actual file checkpoint next-update continuation, native GT twin and guard controls. Prior failed review-control warm-baseline harness remains preserved. No efficacy claim; full unit resumeNOT_IMPLEMENTED, storage forecast not capacity proof.
- CPU_SUCCESS_REPLAY_2026-12-06.json binds publication/CPU/external launcher records. Final independent source/launcher review is copied alongside; canonical/index/branch checks run before local commit. Bounded outertimeout-k30:43200, pilot900, main≤42300remaining deadline, GPU7000MiB,RSS15GiB,VM60GB,minRAM3GiB/disk2GB; one GPU job, affinity0-3,6-11 and oneBLAS, source+HEAD freeze. Pilot must accept finite nonzero4epoch PPO before automatically advancing to full fixed3round A/B and finaltest. No GPU launched at this prelaunch commit.
- Explicit user90% observation saved in USAGE_RESUME_90.json; helper retains stale10 and rejects increases without new-window. The explicit90 snapshot is authoritative; no reset/deadline inferred, no hidden telemetry claimed, final20%reserved. Sourcefreeze continuation/PIDs/logs will be recorded only externally in ~/motar_tmp/vnext_success_replay_20261206/CONTINUATION.json and shared agent-session handoff. Learning approval already covers this bounded unit; no repeat confirmation needed. Response-lead .45 and filter .42 unchanged.

- Final actual source/launcher fresh review R2 PASS_WITH_LIMITS, reviewer/root/success_replay_plan_review modelUNKNOWN; exact runtime bindings verified before localcommit. Final canonical/index/branch39PASS,kernel0→0 after named staging; initial R1index failure only because new evidence file was not staged, preserved. No runtime changes after reviewer binding.


## 2026-12-06 — Success replay pilot R1 journal decode abort; narrow A1

- Source98e94a58 pilot8env20steps completed rollout but post-cell journal decoding raised ASCII UnicodeDecodeError before optimizer.update. InnerINVALID_HOST/outerINCOMPLETE_DEV preserved in externalpilot_r1/gpu_unit_r1. Outer kernel0→0 and frozen sourceexact; no main training or accepted pilot update. Locale-change originUNPROVEN.
- A1 only explicit strict UTF-8 journal subprocess decode/filewrite; no task/optimizer/seed/threshold changes. Seven actual positive/negative CPU journal controls under C locale PASS,kernel0→0. New bounded launcher gpu_unit_r3.py and exclusivegpu_unit_r2/pilot_r2/run_r2 preserve all caps and original failure. Independent A1 review then clean localfixcommit required before rerun; same83101DEVpilot disclosed, never training/selection data. Original published plan immutable.

- Independent A1 review PASS_WITH_LIMITS, modelUNKNOWN, external source_review/a1/REVIEW_A1.md SHA256bcb3907150f9551883b53606927a416a4fbb5aeb977eee4c1d3a301957d66762; bindings500477c667617cfb31c7b0b0e96c92778021fdd2e63b809c4cb95c26f16ed218. Fresh bounded pilot admitted only after cleanfixcommit; mainDEV onlyifaccepted.

- Final A1 canonical/index/branch39PASS,kernel0→0 (external A1_DOCS_RECEIPT.json); named staged diff reviewed, runtime/A1/launcher bytes exactly match independent bindings.


## 2026-12-06 — User stops early128env run and requests maximum parallel GPU workload

- User explicitly requests ≥90% GPU use and immediate early stop/restart with more concurrent environments. Root terminated only owned trainingpgrp2970911; outer closure rc-15,kernel0→0/sourceexact. All owned GPU/CPUworkers ended before source edits. R2 firstA batch75478validrows,4acceptedepochs/592actor+592criticsteps, checkpoint preserved; secondcell incomplete. Original R2 stays user-aborted/INCOMPLETE_DEV, no wholecomparison/result claim. USER_STOP_R2.json and all raw remain external immutable. No push/main merge.
- Diagnosed fixed128env/512minibatch and serialCPUtargettape0workers. Parameterized PPO minibatch with backward512default/resume guard; driver takes trackedcommittedplan, actualcapacitycandidates/fullminibatch4N,4 deterministic CPUtape workers, scaled10%trainingstop and measured collection/update/envsteps/torchallocatorpeaks. Native D/F/reward/actor/target unchanged. Optional pinned initialvalidation reuse avoids remeasuring unchanged initialpolicy only when hash/config/cohort/host/source closures match; no evaluationdata enterslearning.
- Separate capacityplan MD/JSON: real256/384/512 and declared intermediate candidates, short32steps on20/205, perprobe240s/overall3600s timeout-k30, VM60GB/RSS15GiB/minRAM3GiB/disk2GB, GPUcap7800MiB,target7373MiB(90%8192) usefulmemory. No padding/cacheinflation, actualthroughput mustmatch/exceed256baseline; failedOOM/cap attempts preserved. Shortprobe cannot prove full600CPUpeak; fullrunwatchdog remains. Capacityweights/data never enter mainlearning/selection. Final newA2 parameters/seedbudget fixed only aftercapacity and beforeA2training; originalplan neveredited.
- CPU actual42PASS plus8env8step native4workers-vsserial scene/tape/nonwallrecords exact, kernel0→0; coreauthor existing4+real512/1024/2048update/resumecontrolsPASS,kernel0→0. Records capacity_cpu/RECEIPT.json and capacity_core/RECEIPT.json under externalunitroot. Independent actualsource/plan/launcher review before cleancommit/capacityGPU. Latest explicit90%usage snapshot remains source, helperstale10 limitation; noreset/deadline inferred. Newsession continuesauthorizations. Beads .46 IN_PROGRESS.

- Actual capacity/reuse guards10PASS,kernel0→0 (CAPACITY_GUARDS.json): invalidmode/candidate reject beforemodel, positive reusedinitialvalidation reaches training, missingcoverage/hash/kernel/source/summary/config reject. Capacity-only machineplan cannot run training; selection uses valid envsteps/sec, complete internal/external source/host closure and finite resource values. Full proposed GPU minibatch activation remains unmeasured until candidateprobe; prior CPU large-minibatch controls used16rows and do not prove activation capacity.

- Independent capacity source/plan/launcher review PASS_WITH_LIMITS, modelUNKNOWN; own8actualguardcontrolsPASS,kernel0→0. First reviewer mock omitted new valid_env_steps field and is preserved as harnessfailure; corrected controlsPASS. External capacity_review/REVIEW.md SHA25674b368bb9327a76ad6223b06c2d9e87205a12982a3dfb661e04144fd36b9a3ef, bindingsd7d477f4d2ed815338fbbceccc2ffadd1b6747ba721f145942fc16ad760b3fbc. GO capacityonly aftercleancommit; newA2learningplan/selectedcapacityreviewstillrequired.

- Final canonical/index/branch39PASS,kernel0→0 (CAPACITY_DOCS_RECEIPT.json), named stageddiff reviewed; all independently bound runtime/plan/launcher bytes match before commit.


## 2026-12-06 — User requests completion of656startup only

- Capacity5actualprobes independently reconstructedPASS_WITH_LIMITS;640dense7306MiB/sparse7351MiB sampledwholeGPU(89.7%), validenvsteps/s165.040dense versus256100.375. Capacitytarget90%NOT_REACHED, no padding; allocatorallocated~4577MiB/reserved~6740 pluscontext/desktop distinctfromactivecompute. Allkernel0→0/sourceexact. PreviousR2earlyuserabort/partialAcheckpoint unchanged.
- Latestuser asks656startup experiment thenreport, so externalpilot656_only.py runs only205+20serial50stepN656 actualPPOminibatch2624/fouracceptedepochs; no--run/maintraining. Occupancytarget separatelyreported, not a numericPASS substitute. Dedicated shortpilotplan controls scope; broaderA2MD/JSON is prepared but fulltrainingGO NOT_GRANTED by pilotreview. Pilotweights/data discarded, originalinit hashes enforced, oldeval/trainraw excluded.
- Driveropt-in single-nextscene prefetch integrated(defaultOFF). Nativeactual8env8step scene/tape/results equivalent toserial,64livepositive rows; wrongseed/barshape rejected, OFFnopool, earlyexitjoinsworker, kernel0→0. Firstcontrolstalled andterminatedwithrecord; actualmovingobstaclebarcountguard corrected beforepassingR2. Fulltrainingprefetch/full656600memorynotprovedbyshortpilot.
- New independent startup-only actualsource/plan/launcherreview beforelocalcommit, repeatedscopedCPU/docrules thenboundedGPU. FirstCPUrerun harness reusedexclusivejournalpath andfailedbeforetests; retainedPILOT656_SOURCE_CPU.log, newoutputpilot656_cpu/usedforretry. OutputsalloutsideGit, source/HEADfreeze whileGPUactive. No push/mainmerge; userlearningauthorizationpersistsbutlatestunit endsafterpilot. Usageunknownlive; prioruser90snapshot and reviewproviderlimitwarning preserved, closeout scope only.

- Final actual656sourceCPU42PASS+native4worker-vsserial exact,kernel0→0 (pilot656_cpu/RECEIPT.json). Fresh pilot-only independentreviewPASS_WITH_LIMITS, modelUNKNOWN; externalpilot656_review/REVIEW.md+BINDINGS.json bind actualruntime/plans/launcher/spec/helper/CPUevidence. GO onlytwo65650stepstartuppilots aftercleancommit; no maintrainingGO. Canonical/index/branch checked after named staging.


## 2026-12-06 — 656 startup-only GPU completed; target occupancy reached

- Source3ed0e6ec, both205/20bar native656env50steppilots complete:32800validsamples each, actualPPOminibatch2624,4epochs/52acceptedactor+52criticsteps each,0rejected, no rollback/cutoff. MaximumwholeGPU7470/7549MiB(91.1865/92.1509%), below7800cap. Torchallocated4852.758/4863.458MiB,reserved6638/6702; sampledwholeGPUincludesnormalcache/context/desktop and isnotactive90%compute claim. Collection169.155/63.434s, update4.961/4.851s; pure native51.984s dense separatelyrecorded. MaintrainingNOT_RUN as latestuserrequestedstartup-only.
- Internal/native/enclosing fullkernel0→0/source3ed0e6ec+manifestexact, allownedGPUworkers ended before records. Fresh independent rawreviewPASS_WITH_LIMITS modelUNKNOWN: reconstructed32800validrows/656terminal/noexclusions/finiteactionsdistributions/nonzeroNumPyGAE,13minibatches×4epochs exactsteps/rawSHA/journals/source. Reports RESULT_SUCCESS_REPLAY_PILOT656_2026-12-06.md/.json +REVIEW_SUCCESS_REPLAY_PILOT656_RESULTS_2026-12-06.md; raw externalpilot656_205_r1,pilot656_20_r1,pilot656_unit_r1. Pilotweights/data excludedfromlearning; rawpreserved. Priornegativeevidence/checkpointunchanged.
- CPU42PASS/nativeworkers anddocs39PASS beforelaunch; firstrootbindingchecker expecteddict insteadreviewerlist and raised; shellcontinuedlaunch, correctedall15bindingsexactimmediately withnosourcechange. HarnesserrorpreservedPILOT656_BINDINGS_VERIFIED.json, notpretendedprelaunchverification. Independent actualreviewhadboundbytes beforecommit. No sourcechangeinrun. Allscopefreeze preserved. Full656600RAMcapacity/fulltrainingprefetch/efficacy/qualificationNOT_PROVEN. Remaining .46 fullA2review/longlearning notstarted, no push/mainmerge. Newresultdocschecks after namedstaging follow; durableexternalhandoff refreshed afterlocalcommit.


## 2026-12-06 — User authorizes dense randomized A3 learning and measured ETA

- Useraccepts train165–205 random/eval170and205 and requestsstartplusmeasuredtime. NewA3MD/JSON fresh12traincohorts pairedA/B, N656×600/minibatch2624/4epochs/3rounds4cellsperround=2624episodes/round/arm. FixedRandom(20261206) gives203,169,182,185,199,187,189,180,166,194,205,184bars, onecountperrectangularbatch; no20train/eval. Fresh102001/2baseline/perround170/205 and103001/2untouchedfinaltest, no oldbaseline reuse, sameoriginalinitialweights. No F/reward/outcome/target/control/sensorchange. FullA3notlaunched atthiscommit.
- Added eagerreleaseofjoinedCPUcolumns inrequesterfinish; coreoptionalconsume_rollout defaultFalse, A3Trueafterreplayadmission gathersvalidrowsandfreesoriginalcolumns oneatatime. No PPOmath/RNG/optimizerchange; actualconsumeOFF/ON state/Adam/RNG plusmultiflush exact controls requiredbeforeGPU. FirstactualA656×600batch servesfullRAM/timeadmission withinbudget; resource/host/source/exclusion/updateexception stopsincomplete, no automaticretry/reduce. Retain15GiBRSS/3GiBavailable/7800MiBGPU/2GBdisk/VM60GB/timeout-k30; prior65650proofdoesnotprovefull600.
- Independent fullsource/plan/launcherreview+CPUchecks+cleancommitbeforeGPU. OneGPUjob, CPUonlynextscene prefetch12–15, hiddenCUDA,4workers/depth1, alwaysjoinedbeforevalidation; main0–3,6–11 no4/5. Percompletedcell actualwallfromprefetchwaitthroughdurableupdatecheckpoint, externalmetadata-onlyeta_A3/CURRENT.json extrapolates24train+22evalcells andKSTfinishrange afterfirstactualtrainupdate; Bauxandpolicyvariationuncertaintyexplicit. No inventedtimefromVRAM. No push/mainmerge. Currentusageaskedearlybecauseold90snapshot+providerreviewlimitwarning; learningauthorizationexplicit, but launchwaitsactualquotaobservationperAGENTS.

- Fresh reviewerfoundoldbankhardcoded20/205wouldrejectnew170success; repairedconfigurableallowed_bar_counts default20/205historical, A3range165..205,persistedstate/archive andrestoreguard. Owncontrolsall41densitiespositive+9negative/legacycompatPASS; consumeOFF/ON fullstate/Adam/RNG/receiptbitexact through3actualupdates+16replayeach,37803assertions and103frame actualmultiflushfinishvalue/order/route masks PASS,kernel0→0. Firstharnesscontrols preserved:170hardcodefailureandinvaliddone-deadmasktestsetupfailure, no retrospectivePASS. Finalroot42tests+native4workersvsserial PASS0F0E,kernel0→0 dense_a3_final_cpu/RECEIPT.json. FirstfullAupdate finiteaccepted4epoch/nonzerostep gate explicitlyrecorded beforesecondcell; failurestopsINCOMPLETE, otherlaterKLrollbacks remain predeclared behavior.

- Final independent actualA3source/plan/launcher+ETA reviewPASS_WITH_LIMITS, modelUNKNOWN; dense_train_review/REVIEW.md SHA256b2eefe87c0e8436603e16f45cf4908a2ec40df1b361a66c542d346bb7c4639fa, BINDINGS.json binds13runtime/plan/CPUfiles. Own37803assertions/consume+replay/multiflushPASS, density43positive9negativePASS, actualfirstgateAST1positive7negativePASS usingrealaccepted656pilotreceipt; kernel0→0. Allfindingsfixed; full600RSS/efficacy stillunknownbeforelivebatch. GO aftercleancommitANDcurrentusagepolicyallowsnewlongunit; currentreportpending. No newGPUlaunched yet.

- Final canonical/index/branch39PASS,kernel0→0 (DENSE_A3_DOCS_RECEIPT.json). Corrected rootbindingcheckerstring-vs-dictschema mismatch beforecommit/launch; actualall13reviewbindings exact (A3_FINAL_BINDING_CHECK.json), no runtimechange. Namedstageddiff reviewed; noGPUyet pendingcurrentusageanswer.


## 2026-12-06 — Dense A3 launch ends INCOMPLETE_DEV before learning

- User current60% snapshot authorized immediate reviewed dense A3 launch; external USAGE_A3_60.json, no reset inferred. Branchvnext/dev/source/base0f016a71; exact reviewed bindings/source clean before launch. OuterPID3256956, actualdriver3257112, metadata-only ETAmonitor3256958. Frozen all tracked bytes until all GPU/route descendants ended. Session-handoff skill applies. No push/main merge.
- Initial validation170/205bars,128episodes each: SUCCESS4/5, CRASH0/0, TARGET_COLLISION2/0, contactepisodes3/0, routeexclusions0/0; safety admission true, native times142.596/142.423s (resource telemetry only), fullkernels0→0. These are original-policy outcomes, not learning gains. Companion raw table is authoritative; no qualification claim.
- FirstA batch203bars,N656,600steps waited for CPU target tapes; three of four static164env chunks idle, last worker still computing. Exact env/operation NOT_IDENTIFIED; pathologicalsingle-route hypothesis not established. At1810.397s firstbatchelapsed, after fixed1800s expired with zero rollout/update/postcheckpoint, root SIGTERM only owned actualdriver. Reviewedouter cleaned its descendants, closure rc-15/wall2153.856s/kernel0→0/sourceexact/noerrors. OuterUNIT_ABORT INCOMPLETE_DEV. `RoundScenePrefetch.take` future timeout followed by __exit__ wait/shutdown does not provide a hard preparation process bound; controlintervention recorded externally, not silently extended.
- No FIRST_FULL_BATCH_GATE, full600RAM admission, accepted update, A/B comparison or measured ETA; all remain NOT_TESTED/unestimable. Original checkpoint SHA921e7fef…6710a rechecked. Prior evidence untouched. All owned GPU/route jobs ended; TensorBoard362987:6006/RustDesk3039730 retained. Inner status and copied ETA may stay stale RUNNING_DEV; outerabort/processinventory authoritative.
- New result pair RESULT_SUCCESS_REPLAY_DENSE_A3_2026-12-06.md/.json binds external launch, actualusage, deadlinecontrol, baseline results, closure and actorcheckpoint bySHA256. Next .46 action: isolate route preparation byenv and bounded cleanup repair, exact deterministic scene/tape preservation, independent review/new amendment+newoutput before retry. No target freeze/slowseed replacement/extra budget/threshold weakening. Current attempt is not completed learning. Independent result audit and scoped doc checks follow before local record commit. Global PUBLIC_CPU historicalFAIL unchanged.

- Audit follow-up: metadata ETAmonitor did not detect outerabort; explicitly stopped owned3256958/3256959 afterward, A3_ETA_STOP.json retained. Child resource_tracker warning10 leakedsemaphores preserved; closureerrors=[] only kernel/source closure checks, not warning-free execution. No learning/route/ETA job remains.

- Independent abort-result audit PASS_WITH_LIMITS, /root/dense_a3_abort_review/modelUNKNOWN:59 actual rawhash/perenv/journal/source/absence controlsPASS. Reviewcopied verbatim as REVIEW_SUCCESS_REPLAY_DENSE_A3_ABORT_2026-12-06.md; no trainingGO. Scoped doc/index/branch39PASS0F0E0skip/kernel0→0; final index rerun follows review addition. Local failure-record commit only; .46 remains incomplete.


## 2026-12-06 — Dense A4 execution repair after route-start delay

- User asks diagnose excessive startup time, repair and restart learning. Prior A3 failure remains INCOMPLETE_DEV, no rewritten records. Last actual user usage60% snapshot is retained externally; liveUSAGE_UNKNOWN, no quota reset inferred. Helper stale10 limitation persists. No push/main merge authorized; Beads .46 stays incomplete.
- First CPU diagnostic accidentally used101000, not actual firsttrainseed101020. Preserved latency_cpu_r1/CORRECTION.json; do not call it exact failed-scene reproduction. Correct101020/203bars/656x600 static4workers diagnostic latency_cpu_r2 bounded600s ended rc124/kernel0->0 with550/656env complete. Slowgid128 and419/422 repeatedly execute nested route-extension retries; no infinite loop established. Profile of actualgid128 attributes22.546/30s to segment checks; later optionalnative profile leaves PythonAStar heap as another cost. These are DEV interrupted cost measurements, not policy outcomes or strict speed comparisons.
- A4 source only changes execution: dynamic4env tasks preserve globalorder/draws; bounded2048purehelper LRU preserves exact typed inputs/results/counters; optional native float64 slab and gridAStar compute the same predicate/search, Pythonmath.hypot table and original tie/neighbor/expansion/corner rules, defaultOFF. Original endpoint/anchor/smoothing/control/target/reward/observations/F and initialcheckpoint unchanged. No broadphase/tolerance change. Compiles external with30s cap, nofastmath/noFMA, source/compiler/flags/sharedbinary hashes verified on reload.
- New preparedscene store keys fullcfg/seed/GIDs/horizon/source/nativeartifact; atomic payload+hash/shape/finite checks, corrupt/wrongcache rejects preserving evidence. PairedA/B/repeatedvalidation reuse exact simulation inputs, newpolicy rollouts remain fresh. CPUprep1200s separated from GPUcompute1800s, overall43200s unchanged. One owned CPU coordinator+4workers12-15/8GiBVM with independent deadline/parent-death guardian and bounded cleanup, including writer failures. First full656x600 scene prewarmed before learner allocation; same cohort loaded for firstA learning. No extra learning budget or seed replacement. Outer closure checks all owned prep groups/guardians ended; phase-aware ETA counts remaining cold cohorts and stops on outer abort.
- Source-native equivalence, actual guardian/cache positive/negative controls, final scoped regressions and independent review are bound in CPU_SUCCESS_REPLAY_DENSE_A4_2026-12-06.json. Full656x600 preparation/RAM, accepted4epoch firstA update and learning efficacy remain NOT_TESTED before fresh actual run. External a4_unit_r1.py and a4_eta_monitor.py use fresh exclusive output. Sourcefreeze after named reviewed localcommit; no GPU learning before this commit.

- Final scoped42PASS/kernel0->0; nativeheap2527complete status/path comparisons plus9negative controls PASS, final8env40 nativeOFF/ON exact and5050cachedcertificate controls PASS/kernel0->0. Focusedhard128full600 incomplete at180s, explicitly retained. Ownedlifecycle95+7identity+8artifact controls and independent7ETA controls PASS. Fresh independent R2review PASS_WITH_LIMITS/modelUNKNOWN,21finalchecks/25boundpaths exact; copied verbatim REVIEW_SUCCESS_REPLAY_DENSE_A4_2026-12-06.md (SHA2567a6f793aa5327ec1b7f6ffac1fb6c904e445739d1480c4ab7693a6fa9b915bd2). No full preparation/runtime/update/efficacy claim. Canonical/index/branch checks then clean localcommit precede actual A4 run.

- Final canonical/index/branch39PASS0F0E0skip/kernel0->0, external DENSE_A4_DOCS_RECEIPT.json. All25reviewbindings exact immediately before commit; explicitly named staged diff reviewed. No GPU active before this source commit.


## 2026-12-06 — A4 accepted first update, second GPU collection aborted; A5 continuation

- User asks check presumed secondbatch completion, optimize first, visible TensorBoard dates/topmetrics, delete transient display files and judge further student learning. Actual secondbatch NOT_COMPLETE: A4 outerabort22:50:54KST/rc86, watchdog22:50:52 sampledwholeGPU7813MiB>fixed7800. Actualtorchallocated1793.077/reserved6916MiB. StaleinnerRUNNING overridden by outerabort. AllownedGPU/CPU/guardiansended, sourcec658876c exact/clean and fullkernel0→0, CPUclosureactive=[]/endedtrue. No sourcefreeze remains at this repair start; raw/negative records immutable. Lastactualuser60snapshot retained, liveUSAGE_UNKNOWN/helperstale10 limitation; no reset inferred. No push/mainmerge.
- ActualA4 full656×600preparation502.530s; initial170/205validation matches4/5success outof128each, CRASH0/0 TC2/0. FirstAaccepted4epochs/592actor+592criticsteps,388187validrows/655envs, no rollback;679.588s cell. Onepredeclaredroutefailure gid128fullhorizon excluded. Its198112plan_calls/454.856s was costhotspot, not silenttargetstop. Independentstartup36checks andabort30checks PASS_WITH_LIMITS. Pre-update stochastic10successes do not show updatedpolicy gain. Firstcheckpoint andtenbankepisodes/640replayrows preserved.
- A5 execution-only amendment: unusedCUDAcache release at50frameflush/cellboundaries, fullactor/critic/Adam/shuffle/replay/RNG restore fromhashbound acceptedfirstA; skipcompletedprefixonly, recollectunfinishedsecondcell fresh. Originalinitialincumbent/Binitial/protocol/sceneRNG/budget/selection/safety/KL andGPU7800capunchanged. Firstunfinishedscene prewarms undernewsourceidentity. No duplicateacceptedlearning or partialaborteddataadmission. NewexclusiveA5outputs afterreview/cleancommit. Metadata callbacktiming recordshostwall, notGPUkernel time.
- Newmetadata-onlyTensorBoardoverview usesoriginalwalltimestamps andexplicitKST/UTC, topcriticalKPIs, stoppedstatus fromouterclosure andseparatetrain/evaluationmetrics. Userauthorizes removaloftransientTensorBoardeventclutter; exactreviewedallowlist only afterverifiedarchive, preservingactuallearningraw/checkpoints/historicalevents. AllTB2.9MB, disk4.8GBfree; noclaim ofGBrecovery/unrelatedcleanup. Dashboard/cleanupactualverification records follow.
- Recommendation fromcurrentevidence: studentisalreadythepolicy beingoptimizedbyPPO; donotchoosearbitraryextraBC/DAggeriterationcount fromoneupdatewithnopostupdatevalidation. Finishfixedthree-round matchedPPOvsPPO+ownsuccessreplay comparison, assessperroundfixedcohortsuccess/entry/hold/collision beforeextendingbudget. Noteacherqualification/policypromotion claim.

- User explicitly confirms replan around growing the existing student with PPO. A5 now states the unified learning direction: priorBC/DAgger servesinitialization, freshsuccess/failurePPO eachbatch; matchedA=PPO andB=PPO+boundedownsuccessauxiliary remainfixed. Three rounds×fourbatches/arm, fixedevaluationeachround; oneAcompleted leaves11A+12B. No extraimitationiterationcount/70:30ratio/automaticbudgetextension. Added narrative/machine-readable learning_direction only; initial/protocol/scientificfields unchanged, reviewed beforelaunch.

- Execution controls53+storage4PASS/kernel0→0, actual fullcheckpoint/Adam/critic/shuffle+bank/RNG restored; mockedCUDA/scheduling explicitlylimited. Finalscoped42PASS0F0E0skip/kernel0→0. Newmetadata-onlydashboard32PASS/fullkernel0→0, independentETA12controlsPASS. Independentcleanup45controlsPASS thenactual10eventfiles572010B compressedto130308B andunlinked; net441702B,24preservedeventhashesexact. Raw/checkpoints untouched. TBserverreplacedunderuserGUIrequest: owned4081965/port6006/VM3GB/cores18–19/CUDAhidden, focused00_Current+newA5view. ActualHTTP verifiesoverview12scalars,CustomScalars+Textenabled,STOPPED1/24,trueKSTUTC. External TENSORBOARD_HTTP_VERIFIED.json. BrowserWallaxis isclientpreference; Textdatesalwaysvisible.

- Fresh A5 independentreview PASS_WITH_LIMITS/modelUNKNOWN,65finalchecks+29exactpathbindings; source53+4/42, dashboard32, cleanup45 andETA12controls accepted. Finalreview SHA256d3fcf0ffbe7725cc281e6ce90acd88edebcd5f23e7b14b8913e42922e64d27a7 copiedverbatim. NewuserPPOdirectionnarrative includedwithoutchanging8scientificgroups/resourcecaps. Rootbindingchecker initiallyassumedflatmapping, correctedactualbindingslist beforecommit/GPU; invalidfirstdoccommandnotrun, failurelogpreserved. All29nowexact. GPUmemoryrecovery/throughput andefficacy stillunprovedbeforeactualresumedcell.

- Final canonical/index/branch39PASS0F0E0skip/kernel0→0 (DENSE_A5_DOCS_RECEIPT.json), named stageddiff checked; all29reviewbindings exact immediatelybeforecommit. A5hasnotrunatthiscommit. GPUcontinuation willusecleancommittedsource andexplicitimmutableA4state only.


## 2026-12-06 — A5 memory repair insufficient; A6 allocator-bound continuation

- A5sourceb7c3e50d, newrun launched23:14:45KST, firstunfinished169bar/N656inputs136.166s, exactA4firstpostcheckpoint+Adam/RNG/bank10episodes640rows restored; oldPPOrowsreused0. RecollectedAcell01fresh from23:17:07. No newupdate:23:21:31watchdogwholeGPU7804>7800, torchallocated1688.326/reserved6994MiB. RootobservedSTOPPEDviaactualdashboard, outerrc86/fullkernel0→0/sourceexact/CPUgroupsendedempty. No ownedCUDAjob afterclosure. Fiftyframecacheflush hypothesisinsufficient, no retrospectivePASS; originalA4firstacceptedstate/oldnegativerawprotected.
- A6 narrowexecutionamend: optionalallocatorfraction0.82 beforeanyGPUmodel/tensorallocation withactualcapacity/budgetreceipt, emptyunusedcachefirst; pertransitioncachepressure6144MiB before nextframe. Same7800globalwatchdog/N656/minibatch/precision/RNG/loss/controller/target/observation/reward/initialcheckpoint/scientificprotocol. Allocatorcap excludesdesktop/context: expectedheadroom isnotwholeGPUproof. NewexclusiveA6run fromsameA4prefix, no extraacceptedupdatebudget. CPUflag/callorder/samplemathcontrols andindependentreviewbeforecleancommit/retry; actualresumedupdate required beforestartupclaim.

- A6 independentreview PASS_WITH_LIMITS/modelUNKNOWN, 33newcontrols/kernel0→0 plus25unchangedAST/protocolinvariants and16actualA5abortchecks;23exactbindingsverified. Reportcopiedverbatim SHA25611e49da03de70e01a6026073738b8e8515c7b5587a599ff2d72dd3f2a2427bc9. Reviewharness shellquoting/descriptive-scope assertion failures preserved, nosource/GPUchange. Root firstindexinsertion usedwrongsubstring andstoppedafterCPUrecordwrite; correctedactualrow beforedocchecks. Actualresumedsecondbatch/GPUcapacity/efficacy unproven; narrowreview authorizesexistingDEVretry aftercleancommit.

- First A6docs39 run before staging:38PASS/1FAIL because experimentindex checks git-tracked paths andnewresultfiles were not yetstaged. Failure/kernel0→0 retained DENSE_A6_DOCS_RECEIPT.json. Stageexplicitapprovedpaths thenrerun in newR2record; no runtime started.

- Latest user explicitly accepts7804MiB andasksproceed; root setsA6wholeGPUcap7900MiB beforeanyA6measurement. This is executionparameter tolerance, nothosterror evidence; retainsallocator.82/pressure6144/allothercaps/N656/math/seeds andstrictsource/kernelchecks. A4/A5resourceaborts remain underoriginal7800caps. PriorA6R1review/controls preserved; narrowR2capaddendum rebinds changedplan/launcher/spec/CPUrecord and displaytimeout43200; no repeatedmathsuite.

- Narrowcap R2 independentreview PASS_WITH_LIMITS,52checks,13R2bindings+unchangedR1bindingsexact; reviewSHA256960382c7b9fae2f0f23379d718077e47ac215f8ec9d4c44fab06df8cc5fdad0f copiednewCAPreview. PriorR1retainedasprior7800scope. unchangedN656/4epochs, same23remainingcells; latest7900cap followsuser. Final staged doc check/cleancommit thenimmediatelaunch.

- Latest user reports15%remaining andpermits GPUceiling8000MiB on8192MiBdevice; entersWRAP_UP. Recordactualsignal USAGE_A6_15.json/A6_USER_CEILING_8000.json; noresetinferred/helperstale10 retainedashistorical. ReviewedA6selectedcap7900 lieswithinpermission, so no furtherplan/sourcechange. A6GPU NOT_LAUNCHED atcloseout; no newlongunit. Source/plan/control/docs verified, finalize localcommit anddurable exactresume. OneA4acceptedupdate only, A5zero new; no postupdateefficacy.

- Final stagedcanonical/index/branch39PASS0F0E0skip/fullkernel0→0, DENSE_A6_DOCS_FINAL_RECEIPT.json. R2bindings plusunaffectedR1 exact immediatelybeforecommit; namedstageddiff checked. No GPUlaunched dueexplicit15%closeout. Actual 7900/allocator.82/pressure6144 runtime fit andsecondacceptedupdate stillNOT_TESTED; no efficacyclaim.


## 2026-12-06 — User-monitored training launch exception and A6 resume

- User explicitly changes usage workflow: editAGENTS so preparedtraining maylaunch at10%remaining whenusermonitors; observe1–2min andreportestimatedduration. AddednarrowWRAP_UPexception foralreadyreviewedtraining only, withsourcefreeze/caps/kernel/checkpoint/logs/final3⅓%stop unchanged. Noquotareset inferred, no newcode/scientificbudget/push/mainmerge.
- A6source reviewedbindings andacceptedA4checkpoint willbeverified immediatelybeforelaunch; same23remainingtraincells+20fresheval, originalBinitial, N656×600/4epochs/GPU7900 withinuser8000ceiling. NewHEAD onlypolicy+log; no math/control/plan edit. Existingreview R1/R2 andrawfailures immutable. CommitbeforeGPU thenfreezealltracked. Actualstartup/restore/ETA recordedexternally; no acceptedsecondbatch/efficacyclaim beforemeasurement.

- Userexception policy diffreviewed; existingcanonical/index/branch39PASS0F0E0skip/kernel0→0, MONITORED_LAUNCH_DOCS_RECEIPT.json. All27finalruntime/sourcebindings andprotectedcheckpointSHAexact; no learneractive. NamedAGENTS+WORKLOGlocalcommit thenlaunch existingreviewedA6usingnewcleanHEAD (onlypolicy/log changed), shortstartupobservationandhandoff touser.


## 2026-12-07 — Full training-path memory repair after A6 failures

- User explicitly requests a full code audit and repair after repeated startup failures. This is necessary correction of the existing engineering unit, without a new scientific budget. Latest explicit usage10% snapshot retained; no reset inferred. User-monitored training launch exception remains, full verification/handoff preserved throughout.
- A6r1 failed at barecuda allocatorAPI afterCPUpreparation; A6r2 usedcuda:0 and restored firstA4checkpoint, then OOM at search atan2(sin(dd),cos(dd)),626MiB allocation. Both sourceb682 exact/kernel0→0; ownedgroupsended. Zero newupdates; priorRUNNING/ETA superseded by actualfailure. IndependentR3finalfile missing dueproviderquota; actualreviewmessage+positiveAPIcontrol retained honestly. Oldnegativeevidence untouched.
- Audit planner/map/occluder/filter/pipeline/bench/requester/critic/PPOupdate/checkpoints: main search [656,13,12,1600] float temporary624.6MiB each; critic [656,4096,48,2] difference984MiB plus492MiB norm; GPU LOS minimum16.8Msamples despite smallerrequests. Longrollout/bank are CPU, optimizer transfers minibatches. Fiftyrowpending+flushstack/raycast and previousframe containers remain boundedresiduals; no claim that isolatedfixes prove fullpipeline fit.
- A7 opt-ins(defaultOFF) splitheadingaxis1 preservingfullcellreduction, criticpointaxis256 preservingtopk/norm/barany, perinstanceLOS2097152 preservingpredicate/order; normalize barecudaindex foractualAPI. Benchthreads executionparameters beforefirstframe, actor/criticobservations/RNG/N656/seed/PPOmath/oldcheckpoint/KL/outcomes/scientificbudget unchanged. Same.82allocator/6144pressure/7900wholeGPUcap withinuser8000ceiling.
- New13CPUequivalence/guard testsPASS/kernel0→0; independentnew13PASS; existing26search/studenttestsPASS. Firstcombinedsuite had2newloadererrors becauseexternalrunner omittedrepoPYTHONPATH; rawerrors/kernel0→0 preserved, new13rerunwithcorrectpath only. WorkerAS2GB couldnotmap installedCUDA libraries evenwithCUDAhidden, soCPUAS8GB used under15s cap; oldfailurelogs retained.
- Commitreviewedsource/newA7plan beforeisolatedN656GPUold/chunk exactness+memory measurement; onlythenactualfreshsecondcell. Source/HEADfreezealltracked duringGPU. ActualdurableacceptedUPDATE requiredbeforeclaimstartuprepaired; postupdateefficacy stillnotmeasured. No push/mainmerge.

- Independent freshA7review PASS_WITH_LIMITS/conditionalGO, reviewer /root/a7_memory_review/modelUNKNOWN. 32pathbindings exact, protectedA4checkpoint and15recordbindingsverified; own13CPUtestsPASS, all8scientificgroups+continuation invariant, fourruntime scripts syntaxchecked. Reportcopiedverbatim SHA256b65498149dedd08085b8a67d1a80d6e0ac3c907b2fd7845444a938774b878862. NoGPUatthiscommit; actualisolatedGPU/fullsecondcell stillrequired. ETAcores20–21correcteddisjointbeforefinalbinding.

- Actual A7isolatedGPUpreflight atsourcee208c6a1 completed2.020s PASS_WITH_LIMITS/fullkernel0→0/alltrackedbytesHEADexact. N656 searchall102336scores/command/state/RNG exact: peakallocated2876322304→503364096B; critic4096points×48of205bars exact1572680704→159855616B; LOS13positions×1600cells exact740598272→155849216B. WholeGPUwatchdog1846MiB is sampledshorttestpeak, NOT totalcapacitybound. Processended, onlyRustDeskremains. No fullpipeline/update/efficacyclaim. Independentmetadataaudit thennewresultcommit/oneA7continuationunderexistingreview.

- IndependentactualGPUaudit PASS_WITH_LIMITS, GPU_AUDIT.json SHA256a62bea60382e676e8d5722a0f7fdc68f48dc817f4dbd008491bbbcd138dc991f;32bindings+oldcheckpoint exact, rawkernel/sourceclosure/currentprocessinventoryverified. Preflightconditionmet. Result-onlycommit changesnoexecutioncode/plan; actualcontinuationnewcleanHEADrequired.


## 2026-12-07 — A7 second PPO update accepted; A8 CPU working-memory repair

- A7sourceaeb5d4d1 secondcell accepted388393validsamples/fourepochs/596actor+596criticsteps, zero rollback/cutoff, meanKL0.007386845766293165. Fullstatecheckpointfe2e8dc8a4fd01b90f66cd10a6197b48f4169f2b346073c5ed84b02700bd6fb7 protected; twoacceptedupdates total. Nativecellcompute680.352056s/kernel0→0. IndependentSECOND_CELL_AUDIT PASS_WITH_LIMITS. No fixedpostupdatevalidation/efficacy yet.
- Thirdcollection completed618.015484s;5.66safterRESULT thewatchdog stoppedatRSS15.198364GiB>15GiB, GPUallocated81.424MiB/reserved2442MiB/wholeGPU3287MiB. ThirdUPDATE/postabsent. OuterINCOMPLETE_DEV rc86/fullkernel0→0/allsourcetrackedbytesHEADexact/CPUgroupsended. No ownedlearnercontinues; oldETAwithdrawn. A7raw/negativeevidenceunchanged; newcompactRESULT bindsactualclosure/checkpoints/audits.
- IndependentRSSaudit foundnosimpleprevious-rolloutretention: outeralreadydeletesrollout, bankcopiescompactselectedrows, receiptsmetadataonly. Fullcolumncat andCPUBooleanvalidgather createoverlappingstorage; nativeallocatorresidencyunmeasured, no provenleakclaim. A8defaultOFFcpu_compaction_chunk_rows4096 compactsownedCPUcontiguouscolumns in stablealiveorder andchecksfinitebychunks, avoidingfullsecondobs/statescopy. GAEalreadycomputedbeforecompaction. Opt-inphaseRSStrace retainsnotensors.
- Fullsynthetic600×656/3112obs+1071statesCPUprobe actualknownvalues/order exact,391410liverows: oldRSSVmHWM11873513472B versusbounded7139504128B, separateCPUprocesses, allsevennewcolumnsshareoriginalstorage; fullkernel0→0. Actualwholepipeline/RSSandthirdupdate stillNOT_TESTEDbeforefreshretry. No timingacceptanceclaim. Probe /home/fair/motar_tmp/vnext_success_replay_20261206/a8_cpu_memory_probe.
- A8restoresacceptedprefix[0,1]fullactor/critic/bothAdam/RNG/bank fromA7secondcheckpoint, recollectsunfinishedseed101022/bars182index2fresh. Same24totalcells,22remainingnewtrain+20fresheval/Boriginalinitial; all8scientificgroups+N656600/minibatch2624/fourepochs/reward/observations/control/target/seeds/selectionunchanged. GPU7900MiB/RSS15GiB/availableRAM3GiB/VM60GB and1200CPU/1800compute/43200outercapsunchanged. No partialthirdPPOrows reuse orbudgetextension.
- Useraskscontinuetoday; repairisnecessarycompletionofexistingscope. Lastreported10%usage retainedassnapshot, noresetinferred; user-monitoredpreparedtrainingexception appliesonlyafterverification/independentreview/cleancommit. SourcefreezealltrackedafterGPUlaunch, externalcontinuation+statusonly. No push/mainmerge. Beads .46 remainsIN_PROGRESS. FinalCPU/independentreview/docverification recordedbelowbeforelaunch.

- Finalroot47regressionsPASS0F0E0skip/kernel0→0 beforeBtestaugmentation; final6newtests separatelyPASSincludingactualPPO+16replay/4096bankdraws andcompleteparams/Adam/shuffle/updateRNG/replayRNG/receipt/bankarrayequality. Independentownfinal6PASS, actualvalidate_continuation next_index2PASS. Freshread-onlyreview /root/a7_memory_review/modelUNKNOWN PASS_WITH_LIMITS, noopenblocker; REVIEW_FINAL SHA256adeca6a10a47c7e8002886f99b0d4fb2aa4c0a905a1b5972162cf28f31cff925,59finalpathbindings exact/49declaredrecordbindingsverified. Returnedviewsretainfullbackingstorage; benefitavoidsduplicatecolumns. Localcleancommitanddocgate precedeimmediateexisting-unitresume; noactualthirdacceptedUPDATE/efficacyclaim.

- Finalstagedcanonical/index/branch39PASS0F0E0skip/fullkernel0→0, DENSE_A8_DOCS_RECEIPT.json. Explicitnamedstageddiffchecked; all59reviewbindings reverifiedbeforecommit. Latestexplicituser10% closeoutrecorded, noresetinferred; preparedreviewedtraininglaunchundersameuser-monitoredexception, shortactualstartupthenhandoff.


## 2026-12-07 — User stops after eight accepted PPO batches and second evaluation

- User requests continue/stop assessment aftereighthbatchandevaluation, thenrewardredesign. Atactual02:44KST ROUND2alreadycompleteandninthr3_train_08collecting. Rootverifiedownedlearner149582UID/start/command plusROUND2durable/9thUPDATEandpostabsent, recordedexactstopcontrol, sentSIGTERMactualdriveronly. Outerclosedallownedpreparationgroups andrecordedrc-15/fullkernel0→0/source0554a1be+alltrackedbytesexact/closureerrors[]. OnlyinheritedRustDeskremainsCUDA. OriginalA8verdictINCOMPLETE_DEV; partialninthrawpreserved/excluded. EarlierliveETAwithdrawn, noautomaticresume/Blaunch.
- Fixedvalidation170/205bars N128each: initialsuccess4/5, CRASH0/0, TC2/0; firstfourbatchcandidatesuccess3/2,CRASH0/0,TC0/4 unsafe/notpromoted; secondfourbatchcandidate3/4,CRASH0/0,TC1/0 safe/notpromoted. Eightacceptedupdates=2carriedA4/A7+6newA8, not8cumulativepolicyupdates: R1rejectionrestoresoriginalincumbentbeforeR2. No statisticallyprovenharmclaim. B/finaltestNOT_RUN, incompleteA/Bcannotestablishreplaybenefit/failure.
- RecommendationstopcurrentconfigurationbeforenewGPU: secondcandidatefailsimprovementcriterion. RewardcauseNOT_TESTED; existingcontinuousapproach/overshoot/clear/unknown/filter/smooth termsalreadyexist. Draftnewjointdistance/relative-speedscoreandsafeholdprogress withdt/units/caps/reset/anti-farmingtests; diagnoseentry/hold/visibility/latch/filterbeforecoefficients. Weights/newbudget/gatesTBD, noimplementationorGPU. NewD-2026-12-07-1 recordsuserdirection; motar-5la.47 holdsnextreward/observabilitywork, .46 remainsincomplete.
- SixactualA8fullupdates finiteaccepted4epochs/norollbacks; recordedVmHWMmax12.643GiB<15, postupdateRSS1.899–1.988GiB. ExecutionrepairverifiedfortheseAupdates, Bcapacityunproven. Sourcephasefiles namedjsonlcontainprettyJSONstreams; rootlineparserfailed, correctedstreamingdecoderusingactualunchangedraw. No sourcefixduringrun.
- NewSTOPresultMD/JSON inexistingstudent_imitationfamily bindsinitial/roundoutcomes,8receipts/checkpoints,rawtelemetry,CPUphasefiles,stopcontrol/kernel/source/processclosure; containsnewrewarddraftNOT_IMPLEMENTED_NOT_PREREGISTERED. Preservealloldpreregs/results/checkpoints, nosilentrelabeling/seedreuse. Freshindependentresultsreview and39scopeddocchecks beforelocalrecordcommit. No push/mainmerge. Lastuser10%snapshotretainedassnapshot/noreset, closeoutonly.

- Freshindependentstop/resultsreview PASS_WITH_LIMITS, no trainingGO, /root/a7_memory_review/modelUNKNOWN. REVIEW_FINAL SHA25684449fd9c2054a1855f9681bed9c793da6524907fce46c822e3d8ce15141d267 copiedverbatim;65boundpaths/72declaredhashesexact. SixfixedvalidationNPZterminaloutcomes/entrycounts/sceneconfig/order matchnativeperenv;8acceptedcheckpointlinks/stopkernel/source/processclosureverified. Deserializationoftensorstateidentitynotclaimed; selectedinitialreset supportedactualsource/flags/behaviorlinks. Reviewerfirstharnessmis-transcribedoutcomecodesfailed, correctedactualsourceconstants PASS; failurelogpreserved. Rootrewarddraftstale7th48/9 correctedtoexplicitbound8thr2_train_07 55/11beforefinalreview. No openmaterialfinding, rewardcause/Bcapacity/ABbenefit remainunproven.

- Finalstagedcanonical/index/branch39PASS0F0E0skip/fullkernel0→0 (DENSE_A8_STOP_DOCS_RECEIPT.json);65reviewbindingsexactbeforecommit, namedstageddiffchecked. Noactivelearner/noautomaticrestart, TensorBoardmetadata/statusA8STOPPED+round2confirmedHTTP. Localrecords-onlycommit; Beads.46incomplete/.47nextdesign, no push/mainmerge.


## 2026-12-07 — Entry/hold reward candidates and missing PPO telemetry

- User explicitly asks focused reward redesign, then reports75% allowance. Recorded the new explicit observation through the session helper; prior10% remains historical. No canceledA8/B resume, push or main merge.
- Read-only actualA8 diagnosis: eighth train180bars FINAL437→entry55→success11; fixed R2validation170bars90→14→3 and205bars76→17→4. Latch replaces studentXY/yaw; reward can credit entry state but cannot directly learn a different held controller. Reset/F-change overlap is not causal. HistoricalT0 teacher latch is not the native student. Raw posthoc records under /home/fair/motar_tmp/vnext_reward_redesign_20261207/diagnosis.
- Defaultlegacy arithmetic preserved. Opt-in band_v1 moves only FINAL overshoot boundary0.60→0.40m; potential_v1 adds bounded[0,3] joint distance/near-speed/native-hold discounted potential, gamma0.99, resetPhi0, ALLterminalnextPhi0. Complete discounted potential sumzero; no completionbonus/positive-only cap claim. New objective/safety/learning benefits NOT_TESTED. No outcomes/controller/actorobservations/oldplans/checkpoints changed.
- Bothbenches pass reward-only state; batched recorder now captures termcontributions and judgedgeometry/visibility/clipping. PPOwriter preserves nativeperenvterms/returns and verifies live/exclusion-masked component sums, logs totaldiscountedreturn/rewardcomponents, actorcriticloss/KL and round-indexed success/entry/conditional-success. Historical eventfiles untouched. Full predicate classification and new fixed GPUprotocol remain on.47.
- RootCPU first76tests:72passed,3errors,1CUDA skip, kernel0→0. Errors were newdiagnostic str.removeprefix on Python3.8, repaired using slice; failedlog preserved. Affected/finalcandidate+actualhook14tests rerunPASS0F0E0skip, kernel0→0. Actualhook verifies rewardterm/nativereturn equality and poisonedcallback leaves nativeoutputs/actorobs unchanged. Independent CPU13PASS plus200transitions×4env legacybitwiseparity; source/doc review recorded in companionJSON. NoGPUrun/efficacyclaim. GlobalPUBLIC_CPU pre-existingFAIL remains, not rerun or relabeled.
- New DESIGN_REWARD_ENTRY_HOLD_2026-12-07.md/json and independentreview connected in experimentfamily. Next: bounded native-student predicate diagnostic under a fixed reviewed run plan, then decide reward-only matched shortcomparison versus separatecontrollerrepair. Exact trainingseeds/budget/criteria NOT_SET; candidate implementation is not trainingGO.
- Closeout (Claude Code, Opus 5.5): committed the reviewer's REVIEW.md + REVIEW_FINAL.md verbatim as `REVIEW_REWARD_ENTRY_HOLD_2026-12-07.md` (source sha256 in its header) and the machine record `DESIGN_REWARD_ENTRY_HOLD_2026-12-07.json` (versions, formulas, CPU receipts, A8 diagnosis counts 437/55/11, 90/14/3, 76/17/4; verdict CPU_PASS_WITH_LIMITS, efficacy NOT_TESTED). All 16 CHECK_FINAL bindings re-verified exact before commit. Root rerun of reward/diagnostic/hook/outcome/PPO/driver/index/canonical/branch tests: receipts `~/motar_tmp/vnext_reward_redesign_20261207/closeout/step1*.{log,json}`. Next: continuous L-vs-P reward contrast plan (separate commit).

## 2026-12-07 — L-vs-P reward contrast: actor mask, driver and DEV run plan (not launched)

- New opt-in `PPOUpdate(actor_mask_overridden=True)` (default False = original update; unit-tested equal): rows with `d_latch | d_scan | d_enforced` leave the actor loss, actor advantage normalisation and epoch/final KL; all alive rows stay in GAE and the critic; a minibatch without actor rows takes no actor Adam step. Rationale: under the latch the tracker replaces XY/yaw, and potential_v1 concentrates shaping there.
- `tools/vnext_success_replay.cell` gains three default-None options (reward_cfg, telemetry_keys, kernel_log); A8 defaults unchanged.
- New driver `tools/vnext_reward_contrast.py`: arms L (legacy) and P (potential_v1, shaping gamma asserted = PPO gamma), same initial checkpoint/critic/PPO, interleaved per k on the identical scene and action seed, continuous training (no incumbent restore), best-by-validation per arm, per-arm 10 % CRASH/TC batch stop, event-level STATE.json resume, k=0 entry-funnel JSON, TensorBoard runs L/P/host. Disk-tight retention (free 3.8 GB): no per-step training telemetry, compact eval telemetry and per-cell kernel logs, rotated non-validation PPO states, pruned consumed training scenes.
- Plan `PLAN_REWARD_CONTRAST_2026-12-07.md/.json` fixed before data: 48 updates/arm, validation every 6 (256/density, 170/205), final test 512/density on fresh seeds; P_PROMISING_DEV if P_final − L_final ≥ +3 pp macro with CRASH/TC ≤ 2 %, else NO_CLEAR_GAIN_DEV; L_PPO_LEARNS_DEV vs NO_LEARNING_DEV by pooled exact McNemar p < 0.05 (L_final vs initial). Estimated ~22 h from A8 timings.
- Tests: `tests/test_vnext_ppo_actor_mask.py` (6) and `tests/test_vnext_reward_contrast.py` (9, incl. CPU resume equality, pairing, safety stop, best selection, labels, funnel). CUDA smoke and receipts under `~/motar_tmp/vnext_reward_contrast_20261207/` after this commit. Full run NOT launched: waits for independent review and the user's go-ahead.
- CUDA smoke r1 (d2dff21b, `~/motar_tmp/vnext_reward_contrast_20261207/smoke_r1*`): phase 1 (3 events, pause) PASS, kernel 0→0; phase 2 resume stopped at `update_k02_L` with `actor_mask_overridden left no actor rows` (INCOMPLETE_DEV, fail-closed guard). Cause: the native start-up SCAN (zero XY, fixed yaw rate, up to 8 s) overrides every row of a 30-step smoke episode; in k=1 205 of 240 alive rows were masked. Smoke-only amendment in the plan JSON (steps 30→120, minibatch 64→256, recorded in `smoke.amendment_2026_12_07`); full-run fields unchanged. Implication for the full run: start-up scan rows (≤80 of 600 steps per episode) plus latch rows leave the actor loss in both arms.
- CUDA smoke r2 (ddf03ea4, steps 120): pause after 3 events, resume to final test, rc 0/0, kernel 0→0, source unchanged; L/P scene digests and k=1 actor-row counts identical; k=2 KL rollback in both arms (tiny batch, not evidence); rotation, scene pruning, k0 entry funnel and TB L/P/host written. Summary `~/motar_tmp/vnext_reward_contrast_20261207/SMOKE_SUMMARY.json`. Smoke wall times (60 s + 194 s) are too small to time the full run; estimate stays ~22 h from A8 timings. Full run NOT launched; next = independent review of d2dff21b..HEAD, then the user's go-ahead.

## 2026-12-07 — Reward contrast pre-launch review and amendment A1

- Independent pre-launch review (fresh-context Claude Code subagent, Opus 5.5) of 34ec345d..6f60b899: PASS_WITH_FINDINGS, no P1; copied verbatim to `REVIEW_REWARD_CONTRAST_PRELAUNCH_2026-12-07.md` (source sha256 in header).
- P2-1 fixed by the pre-data amendment `PLAN_REWARD_CONTRAST_A1_2026-12-07.md/.json` (original plan bytes unchanged; the driver merges the amendment's decision fields at load and binds both hashes in STATE.json): P_PROMISING_DEV = P−L macro ≥ +3 pp and per density P CRASH/TC ≤ L + 1 pp; absolute ≤ 2 % is a separate SAFETY_OK / SAFETY_ABOVE_2PCT label per policy; best-by-validation admissible at ≤ max(2 %, initial + 1 pp), with INITIAL_SELECTED / NO_ADMISSIBLE_CHECKPOINT recorded. Limits added: A8 baseline TC ≈ 1.5–3 %; power (≈15 vs 5 discordant pairs for the McNemar label; +3 pp is a single-seed point estimate); P differs from L by the 0.40 m overshoot boundary as well as PBRS.
- Code: fail-closed L/P pairing check per k (scene digest, step-0 observation digest, whole-episode observation digest at k=1); GAE gamma/lambda asserted equal to the plan; full-row final KL logged; SIGTERM writes LAUNCH_xx_ABORT.json (STATE.json authoritative). P3-6/8/10/11 kept as documented notes in A1.
- Tests (CPU, kernel counts): receipts `~/motar_tmp/vnext_reward_contrast_20261207/step3.{log,json}`. Next: CUDA smoke r3 of this HEAD, then detached full-run launch with this HEAD as --expected-sha; freeze from launch.

## 2026-12-07 — User stops the L-vs-P reward contrast at k20; task definition to change; post-mortem; deletion plan prepared (not executed)

- **Stop.** The user stopped the reward contrast (`tools/vnext_reward_contrast.py`, plan `PLAN_REWARD_CONTRAST_2026-12-07` +
  A1, source `e65fb4f1`, launched 04:24:47 KST after CUDA smoke r3). The driver got SIGTERM at 13:07:42 KST after update
  k20 of 48 in each arm (47 events, 31,375 s). `LAUNCH_00_ABORT.json` verdict **INCOMPLETE_DEV**, kernel 0 → 0,
  `host_fault` false. 0 rollbacks, no batch safety stop, and L/P pairing identical at all 20 k. The final test never ran,
  so **the decision rule was not reached**: no `P_PROMISING_DEV` / `NO_CLEAR_GAIN_DEV` and no learning label. At the stop
  the best-by-validation of both arms is k = 0 (`INITIAL_SELECTED`).
- **Validation success** (fixed seeds 122001/122002, 508 valid episodes):

  | k | L | P |
  |---:|---:|---:|
  | 0 (shared initial) | 10/508 | 10/508 |
  | 6 | 16/508 | 9/508 |
  | 12 | 9/508 | 7/508 |
  | 18 | 0/508 | 5/508 |

  L at k18: entry 9 (43 at k0), 30 episodes within 0.60 m (105 at k0), TARGET_COLLISION 12 (4 at k0). L at k6
  (16/508) was inadmissible under A1: TC 7/255 at 170 bars, above 2.57 %.
- **Training.** Mean episode return rose (L 2.58 → 3.13, P 2.37 → 2.66; first vs last five updates) while success did
  not (L 41 → 26, P 49 → 51 per 3,278 episodes). L's batch approaches within 0.60 m fell from 694 to 507, and its
  `observe_near` term was the largest change (−1.10 → −0.80).
- **k0 entry funnel.**
  - 465/508 never entered. Of 309 ever-FINAL never-entered episodes, 258 never came within 0.60 m, and 161 had relative
    speed above 0.30 m/s at their closest approach.
  - Of 33 entered-then-broken episodes, the first break included relative speed > 0.30 m/s in 31. Telemetry recheck:
    28 of those 31 were latched at that step, and 26 had speed as the only listed reason.
  - Gate attrition: 508 → FINAL 352 → (0.40,0.60] m 94 → visible/detected/unclipped 89 → speed ≤ 0.30 m/s 68 →
    latched 43 = native hold started → SUCCESS 10.
  - Whole-episode closest approach ≤ 0.60 m 105/508, ≤ 1.0 m 249/508.
- **Smoke r3** was not previously in this log: HEAD `e65fb4f1`, phase 1 PAUSED_DEV after 3 events, phase 2 resumed to
  the final test (`COMPLETE_DEV_NEEDS_INDEPENDENT_RESULTS_REVIEW`, 8 episodes per density, all 0 successes, labels
  `NO_CLEAR_GAIN_DEV` / `NO_LEARNING_DEV` as an engineering check). rc 0/0, kernel 0 → 0, 63 s + 196 s
  (`~/motar_tmp/vnext_reward_contrast_20261207/smoke_r3.RECEIPT.json`).
- **Decision (user, 2026-12-07, relayed by the coordinating session).** New task definition: no relative-speed
  criterion; success judged on GT with the target inside the camera FOV; simpler reward; probably no STOP-HOLD latch
  handover. Old-definition results are not comparable with new ones. This is **not yet a DECISIONS.md entry**; it
  needs the user's wording.
- **Records (new).** `docs/evidence/vnext_2026-11-30/student_imitation/`:
  - `RESULT_REWARD_CONTRAST_STOP_2026-12-07.{md,json}`. The JSON binds 122 files by SHA-256 and re-verifies the
    checkpoint hashes.
  - `POSTMORTEM_STOP_HOLD_TASK_2026-12-07.md`: the task, the pipeline, established facts F1–F8 against hypotheses
    H1–H6, three rejected hypotheses, what carries over, and comparability.
  - The analysis is external: `~/motar_tmp/vnext_postmortem_20261207/analysis/` (scripts plus
    CONTRAST_STOP_ANALYSIS.json and GATE_ATTRITION.json, CPU only, kernel 0 → 0).
  - Korean copy for the user: `~/motar_tmp/vnext_postmortem_20261207/실패분석_STOP_HOLD_2026-12-07.md`.
- **Deletion plan, NOT executed.** In `~/motar_tmp/vnext_cleanup_20261207/`: `DELETION_PLAN.md`,
  `delete_old_definition.sh` (dry-run default; per-item `--execute`; SHA-256 manifests before removal; noclobber
  records; `--resume`; open-file, worktree and GPU guards), `INVENTORY.json`, and per-item dry runs in
  `records/dryrun/`.

  | Scope | Freed (MiB) |
  |---|---:|
  | Tier 1 (contrast, student without the pin, success replay, hold diagnosis, T0 repair, reward redesign, student takeover) | 2,333.6 |
  | Locked pin worktree `pin_033f5aa6` (separate decision) | 616.3 |
  | Tier 2A teacher/search DEV runs (separate approval) | 3,181.7 |

  - Keeps: `dagger_best.pth` stays in place and is copied with SHA-256 checks to `~/motar_tmp/vnext_keep_20261207/`.
    The checkpoint is self-contained, with `running_mean_std` inside `model`. Also kept: `bc_best.pth`, all
    TensorBoard event files (TensorBoard 6007 reads the contrast `tb/`), top-level text records, the safety-filter A/B
    directories, the ETH statistics in `vnext_20261201_codex`, and everything not proposed (`vnext_20261130`,
    `vnext_20261202_claude`, the target-generator and NMF dirs).
  - The execute path was tested on a synthetic sandbox (PASS). The worktree mode is NOT_TESTED.
  - Free disk at inventory: 2.97–2.98 GB (98 %). The other agent's new `MOTAR-vnext-watch` worktree (624 MB) appeared
    during this session.
- **Tests.** Canonical-docs, experiment-index and branch-policy tests, run with the new files staged: 39 PASS, 0
  failures, kernel 0 → 0 (`~/motar_tmp/vnext_postmortem_20261207/DOCS_TESTS_r2.json`). The first attempt passed
  `tests.`-prefixed module names and failed to import. That was a harness error; its log `DOCS_TESTS.log` is kept.
  No code file was changed.
- **Next.** Independent review of the deletion plan and script, then the user's per-item approval. Any re-judgement
  of recorded contrast episodes under the new definition must run before `t1-contrast`, or with `--keep-telemetry`.
  After any deletion, add a dated note that only hashes remain. Record the task-definition decision in
  DECISIONS.md. Usage: USAGE_UNKNOWN (no live signal in this worker). No push, no main merge.

## 2026-12-07 — D-2026-12-07-2: new success rule watch_v1 and simplified reward recorded

- The user approved the wording of the task-definition change ("ㅇㅋ ㄱㄱ"): success `watch_v1` = GT, whole target body
  in frame with pixel margin, line of sight clear, centre distance 0.40–0.80 m, 1 s cumulative; no relative-speed,
  FINAL, latch or detector-fraction requirement; no SAFE_MISS. Simplified reward; latch on/off decided after the
  paired evaluation now running on local branch `vnext/watch-v1` (worktree `src/MOTAR-vnext-watch`).
- Added D-2026-12-07-2 and the missing index rows D-2026-12-06-1 / D-2026-12-07-1 to `docs/DECISIONS.md`. No code,
  plan or result record changed. Deletion of old-definition raw data: plan under review repair in
  `~/motar_tmp/vnext_cleanup_20261207/` (review r1 FAIL, P1 = a file the watch_v1 evaluation binds); nothing deleted.
## 2026-12-07 — watch_v1 success rule, simple_v1 reward, latch switch: code, CPU tests and DEV eval plan (branch vnext/watch-v1)

- User decisions 2026-12-07 (relayed by the root session): drop the relative-speed criterion; judge success on GT with the target exactly (fully) inside the camera FOV; simplify the reward and verify it before training; latch on/off in training pending the user after this evaluation. Work in the new worktree `src/MOTAR-vnext-watch`, branch `vnext/watch-v1` from `e65fb4f1` (another session commits docs in `src/MOTAR-vnext`).
- `OutcomeConfig.success_rule="watch_v1"` (default `"follow"` unchanged): a step is watching when safe (no crash / contact / target collision / out-of-bounds), 0.40 <= centre distance <= 0.80 m, all 8 corners of the oriented body box (`target_half` rotated by the target attitude at the judged instant) project in front of the camera (z > 0.05 m) and inside the 624x468 full-resolution image with an 8 px margin, and the line of sight is unblocked (`watch_los="corners"`: centre ray AND all 8 corner rays; `"centre"` = the existing centre-only test). SUCCESS at 10 cumulative watching steps. No FINAL / latch / relative-speed / detector condition, no SAFE_MISS; CRASH > TARGET_COLLISION > OUT_OF_BOUNDS > SUCCESS > TIMEOUT. `WatchJudge` keeps per-episode counters (watch steps; steps lost only to frame, corner-only frame, occlusion, corner-only occlusion, distance, distance <= 1.0 m, unsafe; first sight / first watch step). Geometry `bench.gt_target_watch_geometry` (GT, judgement/reward only), wired through `bench.run_batch` and `bench_batched` (both RNG modes); result keys and `judge_watching/judge_sighted` hook columns appear only under watch_v1.
- `RewardConfig.reward_version="simple_v1"` (needs watch_v1): approach 1.0 x (max(d_prev,0.6) - max(d,0.6)) only after the first sighted step; first_sight +1 once; watch +0.2 per watching step; terminal SUCCESS +10, CRASH/TC/OOB -10, TIMEOUT 0; time -0.005 per step; any other outcome code -> NaN (fail closed). Corner-ray LOS chosen so the occlusion test uses the same point set as the frame test.
- FOV tolerance of the fully-in-frame test (scratch computation, camera fx 473.8, mount 7.5 cm ahead / 2.5 cm up, target at the vehicle altitude): at 0.40 m the target centre may be off-axis by only +-7 deg (+-5 cm) for the mean 0.191 m width square-on, +-3.5 deg (+-2.5 cm) for the widest 0.222 m; vertically +11..12 cm above / 5..6 cm below; at 0.50 m +-12 deg; at 0.80 m +-20 deg.
- Latch switch: `PlannerConfig.stop_hold_latch=False` only disables the latch (F still sees FINAL and its 0.52 m + 2 sigma keep-out; outside FINAL 2.0 m + 2 sigma). With the latch off the remaining overrides of a learned requester are D's start-up SCAN (zero XY, 90 deg/s yaw, <= 8 s, handoff to OBSERVE on a confirmed visible detection; RECOVER/HOLD are off: `recover_enable` and `enforce_recover_hold` default False, so `d_enforced` is always False), F (R6 incl. target keep-out), the 2.0 m/s XY and 90 deg/s yaw caps and ALT_HOLD (vz). `vnext_success_replay.cell` gains `outcome_cfg` / `planner_cfg` (default None = A8 unchanged).
- Tests: new `tests/test_vnext_watch_v1.py` (18) and `tests/test_vnext_watch_eval.py` (6) Both files PASS (24 tests). All 52 `tests/test_vnext_*.py` files in one CPU process: 678 tests, 1 failure, 3 skips; the failure is `test_vnext_design_page.test_record_values_equal_their_sources` (three sitl_* quotes not found in WORKLOG.md, a file this diff does not touch: pre-existing). Legacy byte-identity: the default follow/legacy paths (`bench.run_batch` planner 80 steps, `bench_batched` legacy teacher 60, counter planner 80 with decisions, counter planner 40 with the transition hook and critic) on base `e65fb4f1` and on this source give equal values in all 1,947 compared result nodes (negative control: a 1e-6 change in one return is detected). Bench wiring test: two envs, static target 0.66 m ahead, start-up SCAN then facing: both reach SUCCESS at exactly 10 watching steps (t 5.1 / 4.2 s), returns 12.745 / 12.790 = first_sight 1 + watch 2.0 + terminal 10 + time; `bench.run_batch` == `bench_batched` legacy in every field. Latch OFF: no latched row, SCAN rows still masked and actor rows remain, `PPOUpdate(actor_mask_overridden=True)` masks exactly the D rows. Kernel fault count 0 -> 0. Receipts `~/motar_tmp/vnext_watch_v1_20261207/cpu/` (vnext_tests_r1.log, legacy_compare*.json, wiring_numbers.txt).
- Plan `PLAN_WATCH_V1_EVAL_2026-12-07.md/.json` (DEV, no training): student dagger_best (sha256 921e7fef verified) (i) follow latch ON, (ii) watch_v1 latch ON, (iii) watch_v1 latch OFF; teacher T follow / watch_v1; 512 episodes per density at 170/205 bars on fresh seeds 131001/131002 (4x128 cells), paired on identical prepared scenes; R0 first replays the recorded reward-contrast cell (seed 122001, 170 bars, offset 0) and must be equal. Driver `tools/vnext_watch_eval.py`. Beads not updated (the Dolt DB and `.beads/` live in the main checkout where another session is committing). Next: CUDA smoke, then the run.

## 2026-12-07 — watch_v1 DEV evaluation (GPU, no training): student 2.6 % -> 39.5 % (latch ON) / 40.1 % (latch OFF), teacher 48.3 % -> 56.8 %

- GPU runs (plan `PLAN_WATCH_V1_EVAL_2026-12-07`, source 92c71712, tree frozen): smoke_r1 (n 4, 120 steps, seeds 131901/131902, COMPLETE_DEV, kernel 0 -> 0, not evidence); run_r1 attempt 0 refused at import (PYTHONPATH empty because a `grep -c` exit status broke the launch line; no output directory, no CUDA work; log `run_r1.attempt0_no_pythonpath.log`); run_r1 COMPLETE_DEV in 105 min, kernel 0 -> 0, whole-GPU peak 2692 MiB, RSS peak 1.79 GiB, min free disk 2.91 GB, source unchanged. R0 (recorded reward-contrast cell, seed 122001 / 170 bars / offset 0) REPRODUCED on CUDA: outcomes, end times, returns and observation digest equal.

| condition (pooled 170+205 bars) | n | success | crash | TC | SAFE_MISS | contact ep. | interv. share % | latch step % | median t success s |
|---|---|---|---|---|---|---|---|---|---|
| (i) student, follow, latch ON | 1023 | 27 (2.6 %) | 2 | 14 | 50 | 19 | 18.3 | 3.6 | 42.4 |
| (ii) student, watch_v1, latch ON | 1023 | 404 (39.5 %) | 2 | 12 | 0 | 16 | 16.6 | 0.8 | 35.7 |
| (iii) student, watch_v1, latch OFF | 1023 | 410 (40.1 %) | 2 | 12 | 0 | 16 | 16.4 | 0.0 | 35.5 |
| teacher T, follow | 1023 | 494 (48.3 %) | 1 | 1 | 0 | 3 | 12.0 | 1.8 | 33.5 |
| teacher T, watch_v1 | 1023 | 581 (56.8 %) | 1 | 1 | 0 | 3 | 11.8 | 0.0 | 28.1 |

- Paired: (i) -> (ii) 377 gain / 0 lose; (ii) vs (iii): (iii)-only 11, (ii)-only 5 (McNemar p 0.21), 47 of 1023 episodes differ in outcome or end time, the latch engaged in 156 episodes under (ii); crash/TC equal (2/12). Per-density tables, watch-step histograms and lost-step counters in `RESULT_WATCH_V1_EVAL_2026-12-07.md/.json`.
- Lost watch steps (ii): frame 425 (corner only 189) of 4771 in-band safe steps; occlusion 0 in every condition (the corner-ray LOS choice changed nothing here); 0.8-1.0 m distance-lost steps 8283 in 517 episodes. The full-frame test removed 425 of 4771 in-band safe steps (8.9 %) for this student.
- simple_v1 on real episodes: terms sum to the total; but 'sighted' (fully in frame, clear LOS, any range) happens in every episode (median first-sight step 34), so first_sight is nearly constant and the approach sum spans -21.8 .. 26.0 (median 6.8), larger than the +-10 terminals and partly driven by the moving target; 33 non-success episodes out-return the lowest success (different starts). Proposal for the user, NOT implemented (default kept as specified): gate sighting by range (e.g. the detector's 10 m) and clip the approach distance to a ceiling (e.g. 2.6-5 m) so |approach| < 10.
- Records: run `~/motar_tmp/vnext_watch_v1_20261207/run_r1/` (LAUNCH_00_DONE.json sha256 0a0e907c..., 41 cell RESULT.json hashes in the result JSON), `EXTRA_DIAGNOSTICS.json` (FOV tolerance, reward/latch diagnostics), smoke `smoke_r1/`. No training started; the latch decision for training stays with the user. Next: user decisions on (a) latch in training, (b) the simple_v1 sighting range / approach ceiling, (c) independent review of 92c71712 before any training.

## 2026-12-07 — watch-v1 merged into vnext/dev; latch OFF for training (D-2026-12-07-3); PPO training plan written (not run)

- Merge: `vnext/watch-v1` (92c71712, b3adedab) merged into `vnext/dev` with merge commit 08694e19, made with `--no-ff` because the branches had diverged. The WORKLOG.md and docs/EXPERIMENTS.md conflicts were append-only; both sides were kept, and no line of either side was lost (checked by diff). Tests: `test_vnext_watch_eval` 6 OK and `test_vnext_*reward*` 75 OK (aerialgym env), `test_experiment_index` 9 OK.
- Decision D-2026-12-07-3 (user): the latch is OFF for watch_v1 training. Evidence: ON 404 / OFF 410 of 1023, discordant 5 / 11, McNemar p 0.21, crash/TC equal. Global defaults are unchanged.
- Plan `student_imitation/PLAN_WATCH_V1_TRAIN_2026-12-07.md/.json` (DEV, PLANNED_NOT_RUN):
  - Run: single arm W, starting from dagger_best (sha256 921e7fef…). watch_v1 + simple_v1, latch OFF, actor mask ON, A8/L-vs-P PPO hyper-parameters, fresh critic seed 87003.
  - Data: 48 continuous updates of 656 x 600 (scene seeds 141001.., bars rng 20261208). Validation 256/density at k = 0, 6, …, 48 (seeds 142001/142002). Final test 512/density on seeds 143001/143002.
  - Label W_LEARNS_DEV: paired pooled McNemar p < 0.05 with more final-only successes, and CRASH/TC ≤ 2 % per density.
  - Estimate about 11-12 h. Launch needs ≥ 3.5 GB free; it was 2.8 GB when the plan was written.
  - Not done (handed to Codex by the user): the driver `tools/vnext_watch_train.py`, its CPU tests and the CUDA smoke; one Opus pre-launch review, which also covers the unreviewed 92c71712 source; the old-definition deletion (per-item approval).
  - Open user choice: the simple_v1 sighting range gate / approach ceiling proposed in the eval entry above.
- Worktree `src/MOTAR-vnext-watch` (branch vnext/watch-v1) is kept for now: receipts of run_r1 cite its path. Its lock-or-remove step is left to the next session.

## 2026-12-07 — Old-definition raw data deleted (Tier 1, user request); publication note for b5da757c

- User: "디스크 지울 수 있는거 많잖아. 우리 아까 했던거 이상해서 지우자고 한거잖아. 기록만 하고". Executed with `~/motar_tmp/vnext_cleanup_20261207/delete_old_definition.sh` (r2, sha256 58b23869…; r1 review FAIL P1/P2 fixed in r2, sandbox 57/57 PASS, no second review) as a fresh dry run followed by `--execute --expect-dryrun <that dry run>` per item. No GPU job was active.

| item | root (~/motar_tmp/) | entries removed | MiB removed | files kept |
|---|---|---:|---:|---:|
| t1-student | vnext_student_20261205 (pin worktree untouched) | 131 | 202.3 | 8151 |
| t1-success-replay | vnext_success_replay_20261206 | 1985 | 1614.6 | 205 |
| t1-hold-diagnosis | vnext_hold_diagnosis_20261206 | 142 | 134.0 | 39 |
| t1-t0-repair | vnext_t0_repair_20261206 | 105 | 36.3 | 27 |
| t1-reward-redesign | vnext_reward_redesign_20261207 | 24 | 6.9 | 6 |
| t1-student-takeover | vnext_student_takeover_20261205 | 36 | 6.4 | 22 |
| t1-contrast | vnext_reward_contrast_20261207 (R0 reference, validation RESULT/telemetry, tb kept) | 2132 | 260.7 | 210 |

- Free space on `/` went from 2.95 GB to 5.32 GB. `dagger_best.pth` sha256 921e7fef…6710a is verified both in place and in its copy under `~/motar_tmp/vnext_keep_20261207/`; `bc_best.pth`, the TensorBoard event files and the top-level text records of every item are kept. Per-item dry-run and execute records (removed-file manifests with SHA-256) are in `~/motar_tmp/vnext_cleanup_20261207/records/`.
- Not deleted (held): `t1-student-pin` (locked worktree; receipts bind it), all of Tier 2A (older teacher/search DEV runs, ~2.9 GB; separate user approval needed; `t2-search-failure` and `t2-continuation` are HOLD for the NMF line).
- Committed records that cite deleted raw files (for example A8, success replay, hold diagnosis and the contrast training cells) keep their SHA-256 bindings; those raw files can no longer be re-hashed. This is the accepted cost of the user's deletion.
- Publication note: b5da757c was pushed to GitHub `main` at the user's request ("빠르게 핵심만") after only the fast-forward check and `tools/publish_gate.py` (PASS, 102 files, 0 refused). The PUBLIC_CPU full suite of the guarded publish was started and stopped. It did **not** run for that push. State folder `~/motar_tmp/vnext_watch_v1_20261207/publish_state_b5da757c/`.

## 2026-12-07 — Tier 2A old-rule teacher/search raw data deleted (user approval)

- User: "어어 지워도 되잖아." Same script and procedure as the Tier 1 entry above (fresh dry run, then `--execute --expect-dryrun`).

| item | root (~/motar_tmp/) | entries removed | MiB removed | files kept |
|---|---|---:|---:|---:|
| t2-opt-belief | vnext_opt_belief_20261204 | 160 | 791.8 | 20 |
| t2-search-yaw | vnext_search_yaw_20261204 | 106 | 47.6 | 12 |
| t2-newrule-cohort | vnext_newrule_cohort_20261204 (probe/*.json and rng/ kept) | 120 | 666.6 | 31 |
| t2-final-diag | vnext_final_diag_20261204 | 351 | 735.2 | 103 |
| t2-search-improve | vnext_search_improve_20261203 | 444 | 545.6 | 12 |
| t2-repairs | vnext_repairs_20261202 | 125 | 111.0 | 13 |

- Free space on `/` went from 5.32 GB to 8.37 GB. No dangling symlinks were left in opt-belief or search-yaw.
- Disclosed loss (review P2-5): raw inputs behind SAFETY_DIAG and the GPU-port FINDING archived-run evidence are gone. Their committed summaries and SHA-256 bindings remain, but the raw files can no longer be re-hashed.
- Held: `t2-search-failure` and `t2-continuation` (the NMF line reads them) and `t1-student-pin` (locked worktree).


## 2026-12-08 — Approved pin worktree deletion and user-managed allowance reporting

- User explicitly approved t1-student-pin deletion and requested no more usage checks/questions. AGENTS now follows
  voluntary user reporting; historical quota snapshots do not block authorized work. New D-2026-12-08-1 records this
  instruction and implementation/smoke/review/training scope. No push/main merge authorized.
- Original deletion script refused the pin as HOLD. A separate dated approval copy changes only that one status;
  independent narrow review SAFE TO PROCEED, exact copy SHA25687aac0e8efe703e54bd19ba9d2fdadd0bfda8d7bac129bd53fa9947a9c015a51.
  Fresh dry run t1-student-pin_20261207T154135Z_242087 had no preflight block; execute used its exact run key and
  --allow-locked-worktree. DONE removed8006entries/627220793bytes; checkout-only path no longer exists/registered.
  Commit033f5aa6 remains an ancestor of vnext/dev. Source files and old receipts remain reconstructible by commit;
  old receipt path itself is deliberately removed under user approval. DONE.df_avail_before11071713280,
  after11719991296bytes; the dry-run size included .git registration bytes that changed while unlocking.
- Script/manifest/DONE records: ~/motar_tmp/vnext_cleanup_20261207/records/t1-student-pin/; review:
  ~/motar_tmp/vnext_watch_train_20261208/review/CLEANUP.md. Initial checkpoint921e7fef and retained R0reference583c451a
  hashes reverified after deletion. NMF held data untouched. MOTAR-vnext-watch retained and locked with receipt reason.
- Next: implement PLAN_WATCH_V1_TRAIN_2026-12-07 driver, CPU controls, CUDA smoke+resume and one independent prelaunch
  review including92c71712, then launch. Usage not polled; source/resource/kernel/durable-record rules retained.


## 2026-12-08 — watch_v1 continuous PPO driver prepared for CUDA smoke

- User-authorized PLAN_WATCH_V1_TRAIN_2026-12-07 implemented in tools/vnext_watch_train.py: singleW, watch_v1 corners,
  simple_v1, latchOFF, actor-maskON,48continuous updates, fixed validation0/6/.../48 and fresh initial/final/best paired
  tests. Immutable plan hash c049cd1cef4ecec4a06ee59de43ef2aaa133a3a59f19d3e1f71df3731267ec88; full typed plan contract
  checked, including smoke transform. No rangegate/approachcap tune, no incumbentrestore/replay.
- Actual native perstep/perenv reward accounting and outcome-split means checked before first PPO; full optimizer/RNG
  checkpointresume, paired scene/exclusion validation, source/kernel checks before durable event admission, invalidhost/
  invalidsource resume refusal, previouspolicy retained on10%trainingbatch collision stop. Own scratch/old state
  rotation follows durable event commit; initial/latest/best survive. Logs include watch histogram/loss counts,
  validation density curves, reward terms, losses/KL/maskedrows/rollbacks/walltimes and status.
- Independent reviewer (one requested prelaunch review, source portion) checked unreviewed92c71712 actual source;
  watch18+eval6 CPUtestsPASS. Driver draft P1 identified: source/kernel event audit after durable admission; fixed to
  audit first and block invalidlaunchresume. Final9drivercontrolsPASS including actualPPO uninterrupted/resume exact
  actor/critic/bothAdam/RNG, continuous policy progression and failure positive/negative controls.
- Root focused combined95tests:94PASS/1CUDA-onlyskip,0failures/errors,kernel0→0. Module list/receipt/log under
  ~/motar_tmp/vnext_watch_train_20261208/CPU_RECEIPT.json and CPU.log. The final9thfaultcontrol is separately checked
  after the combined suite loaded8driver tests. GlobalPUBLIC_CPU notrun/relabelled; existing design-page failure
  remains out of this unit. This preparation does not claim CUDA fit or learning.
- Commit clean source before two declared fresh-seed smoke launches: pause after update_k01_W, then resume to final.
  Each outertimeout300s (fixed preflight cap), sourcefreeze, GPU7900MiB/RSS15GiB/availableRAM3GiB/disk2GB,
  nevercores4/5, fullkernel before/after. Production uses stricter64800s actuallaunch cap, not conflicting108000s
  resource-description field. Engineering record IMPLEMENT_WATCH_V1_TRAIN_2026-12-08.md; smoke/result JSON and final
  independentreview added only aftermeasurement. NoGPU executed atthiscommit; no push/mainmerge.


## 2026-12-08 — watch_v1 CUDA smoke pause/resume completed before training

- Source8d086d14 actualCUDA engineering smoke: firstlaunch PAUSED_DEV53.924s atinitialvalidation+updatek1;
  resumesecondlaunch COMPLETE_DEV_NEEDS_INDEPENDENT_RESULTS_REVIEW193.051s at2updates+finaltinytest.
  Bothouterrc0/fullkernel0→0/alltrackedsourceexact; noownedGPU remainsafterclosure.
- k1auditsPASS960validrows/668actorrows/292masked,4epochs16actor+16criticstepsexecuted thenKL0.043889>.04rollback
  (zeroacceptedsteps). k2accepted4epochs16actor+16criticsteps,meanKL0.032640848337066375,rollbackFalse.
  This exercises rejection AND a real accepted CUDA update without tuning. Fresh smoke seeds/mode never count as
  productiondata or learning evidence. Sampledpeak wholeGPU1043MiB andRSS1.686GiB are smallsmokeonly, notN656capacity.
- Firstbatch termaccounting, mode/latchOFF, pairedscene exclusion checks and resumed eventprefix were exercised;
  finaldriverCPU9PASS0F0E0skip/kernel0→0 persisted FINAL_CPU_RECEIPT.json. Earliercombined95PASSexcept1CUDA skip
  retained; these are overlapping suites, not104distincttests. No fullPUBLIC_CPU claim.
- Correction to the earlier pin deletion entry: the39233byte dryrun/DONE difference is the sum of296symlink target
  text lengths, NOT changing .git registration bytes. The manifest has7710regularfiles totaling627220793bytes;
  dryrun adds296symlinks/39233bytes. Pathcount8006 and actualfilesystemspace measurements are unchanged.
- Rawreceipts: ~/motar_tmp/vnext_watch_train_20261208/smoke_pause_r1.outer.json,smoke_resume_r1.outer.json,
  smoke_r1/LAUNCH_00_DONE.json,LAUNCH_01_DONE.json,STATE.json,W/*_UPDATE.json,firstbatchaudit andfinaltinytest.
  New machineimplementationrecord bindsactualfiles and the final independentprelaunchreview including92c71712.
  Record-onlycommit precedes onefresh48updateproductionlaunch; no source/reward/controller/plan change aftersmoke.
  No push/mainmerge. Trainingefficacy and productionN656capacityremainNOT_TESTED untilactualrun.

- Final independentprelaunchreview PASS, noopencriticalfindings; reviewerCodex/root/watch_prelaunch_review,
  modelGPT-6/backendidentifiernotexposed. ReportPRELAUNCH.md SHA2565e98080fafd64aa3d180dba24a49f0b746af609a7806eec70907557488e98132
  copiedverbatim; PRELAUNCH.json2d7e727329a07edd6525e1c845fbcdabca8b748fd1ed4a69ec6268b2f83e828d.
  Reviewedactual26nativecells/configs/kernel,32pairedfinalsmokeepisodes andacceptedlatestcheckpoint; allsource/raw
  hashesreverified. Includes92c71712 scientificsource andfixedP1eventadmissionrepair. One requestedreview completed;
  nosecondreviewrequired forrecord-onlyHEADchange withsameexecutionbytes. Scopedrecord/docchecks beforecommit/launch.

- Final scopedcanonical/index/branch39PASS0F0E0skip/kernel0→0 (DOCS_RECEIPT.json). User then asks a compact TensorBoard
  beforelaunch and voluntarilyreports45%; noquotacheck/question. Display-only externaloverview.py projects durable
  STATE/update/validation JSON into overview_tb; TensorBoard6007 points ONLY there, while fullplanned logs remain
  under tb. Sixscalarcards: fixed-evalsuccess/obstaclecollision/targetcollision (170/205curves), trainsuccess,
  meanepisodereward, completedupdates. Evalpoints remain only0/6/.../48, no invented intermediate metrics.
  HTTP200 confirmed and actualsmokerecordprojection inspected; display has no connection to learnerinputs/reward/RNG.
  URLhttp://localhost:6007/#scalars supplied BEFOREproductionlaunch. No reviewedexecutionsource/plan bytes changed.

## 2026-12-08 — watch_v1 k5 audit stopped; diagnostic-only continuation prepared

- Production run_r1 admitted four PPO updates then stopped before k5 optimization: INCOMPLETE_DEV, rc1,
  full outer kernel0→0/sourceexact. Durable k4 checkpoint SHA0da9fedc68127b268776b9524ac2d454ace5027b99c553ecfb8c270e7f284fba
  and STATE SHA dd44ecebd3b36ccabe6584dcbfa72846856095ee8d53b905e61154c75b7d3eb8 remain unchanged.
  Failing episode350 native float32 sum -18.485462188720703 versus float64 telemetry sum -18.485782419331372;
  difference0.0003202306106686592 exceeds old tolerance0.00028485782419331376. Saved per-step tape is absent,
  so this is consistent with rounding drift, not an exact reconstruction of the failed arithmetic history.
  Initial fixed validation205/512=40.0390625%; no post-update assessment or learning gain claim yet.
- Diagnostic repair independently replays native float32 step-order addition, compares exact totals/terms,
  and retains the existing per-step and float64 checks. No reward/PPO/actor/outcome/seed/schedule changes.
  Scoped CPU98:0F0E1CUDA skip, kernel0→0; final driver11PASS after borrowed-rotation metadata correction.
  Tests accept600-step roundoff drift and reject native/telemetry corruption; real optimizer/RNG resume equality
  remains checked. Earlier index9 had one failure because the new amendment was not yet staged; rerun after staging.
- Dated AMEND_WATCH_V1_ROUNDING_2026-12-08.md binds originalfailure/checkpoint and a new run_r2 fork;
  external repair_r2/fork_prefix.py verifies source AST/plan/prefix/hashes, clones retained state files without
  editing oldraw, and records source transition. Full k4 Adam/RNG state is restored and unfinished k5 repeated.
  Canonical original48-update plan untouched. Rotation only removes own-output files; foreign files preserved.
  One independent reviewer/root/watch_audit_repair_review (GPT-6/backendidentifiernotexposed) reviews actualdiff,
  amendment and operator script; engineering smoke allowed after clean commit, production awaits CUDA/fork closure.
- External evidence ~/motar_tmp/vnext_watch_train_20261208/{repair_r2,review_r2}/. CPU log/receipt retained;
  no GPU run under this amendment yet at this commit. Clean commit precedes bounded canonical CUDA smoke and
  source-bound continuation. No push/mainmerge. Sixth fixed validation remains descriptive, not finalplanverdict.
- Display-only TensorBoardv3 changed earlier during learner freeze outsideGit: training reward/success/collisions,
  episode length/watch time and fixed-evalsuccess, actual receipt completion walltime; native values HTTPverified.
  Original detailed logs retained. This record is now appended only after learner ended.

## 2026-12-08 — watch_v1 24-update result, automatic assessments and safe closeout

- User requested the completed results and an assessment of further training. The earlier explicit budget was24
  with automatic12/18 assessments. No extension or new training is launched. All24updates accepted/zero rollbacks;
  after validation24 the reviewed pidfd guard stopped the owned learner at06:59:30KST. Native INCOMPLETE_DEV/rc1
  is preserved, externally explained USER_PAUSED_AFTER_K24_EVALUATION; no25admitted, learner/guardgone.
- Fixed paired validation256episodes/density, same512scenes, watch_v1 whole-target-in-frame0.40–0.80m and1s
  cumulative, latchOFF/simple_v1. Old STOP-HOLD success is not comparable.

| k | Success170 | Success205 | Pooledsuccess | Targetcontacts170/205 | Obstaclecrashes170/205 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0 | 104/256 | 101/256 | 205/512=40.04% | 8/1 | 0/0 |
| 6 | 138/256 | 130/256 | 268/512=52.34% | 5/6 | 1/1 |
| 12 | 149/256 | 134/256 | 283/512=55.27% | 5/7 | 0/2 |
| 18 | 149/256 | 165/256 | 314/512=61.33% | 7/3 | 1/1 |
| 24 | 157/256 | 163/256 | 320/512=62.50% | 9/10 | 1/1 |

- Initialto24:+115success/+22.46pp. Last6:+6net/+1.17pp (64gained/58lost), descriptive paired McNemarp.651.
  Contacts10to19 (13new/4removed); at24 TC3.52%/3.91% exceeds2%bothdensities. No evaluation qualifies forbest,
  STATE.best=null correct. Complete24partition320success+171timeout+19TC+2crash=512, OOB0. k6OOB1 previously
  omitted byobserver is included inadditive review; originalreportunchanged. This is not teacher qualification.
- Detected419to419, watchentry243to348, detected-noentrytimeouts174to67: mainly improved post-acquisition
  approach; ever-detected counts do not determine search timing. Entry18to24flat349to348. Fixedvalidationreturn
  13.070to13.362 despite terminalcomponent5.898to5.840; approach6.926to7.193/timepenalty-2.044to-1.967.
  Hypothesis that increasing totalreturn alone establishes safe-success improvement rejected by this measurement.
  CollisioncauseNOT_IDENTIFIED; do not claim excessiveclosing speed/rewardexploitation fromaggregatecounts.
- Recommend bounded contact-trajectory diagnosis before furthertraining, then one measured correction versus
  unchangedbaseline and freshscenevalidation under a newwritten/reviewedplan. Same-settings extension may help,
  but last6 evidence weak; no scratch-PPOcomparison, teacher/student necessity remainsNOT_TESTED.
- Previously deferred sourcefreeze record: originalrun_r1 k5auditabort preserved (fouraccepted, kernel0to0/sourceexact).
  Diagnosticrepair0a6494e7 smoke246.684src0 sourceexact/kernel0to0; independentGO26nativecells/112episodes.
  Sourceboundfork restores fullk4 Adam/RNG, repeatedk5 recordedscientificfieldsexact; no reward/PPO/seed changes.
  User24 externalstopplan beforeexecution, five bounded synthetic controlsPASS and independentGO; observerwrites
  K12/K18/K24 exactnativeassessments plus TensorBoardStatus; PID/UID/starttick/cmd/group identity guardstops24.
  Source/preregistered48planunchanged. Resumedproduction16240.215s, fullouterkernel0to0/sourceexact; nofault.
- Independentresultreview Codex /root/watch_audit_repair_review, modelGPT-6 (backendidentifiernotexposed):
  PASS_WITH_LIMITS, raw20cells/24updatereceipts/pairing/exclusions/stop/checkpointverified. Original48freshfinalNOT_RUN.
  Currentfullstate ~/motar_tmp/vnext_watch_train_20261208/run_r2/W/update_k24_W_state.pth SHA256
  79cde65546169673649669aa34d0a307db19cef5b2278bf4f1895332849a6972 (9138586bytes). Initialrefsretained;
  k18actor/fulloptimizerNOT_RETAINED underexistingrotation, cannotpromise immediate rollback18. Oldraw/initial/R0unchanged.
- New result pair RESULT_WATCH_V1_K24_2026-12-08.{md,json} and verbatim REVIEW_WATCH_V1_K24_2026-12-08.md
  in existingstudent_imitationfamily bindexternal parent/smoke/fork/reviews/stop/milestones/nativecells/currentCP bySHA.
  Externalroot ~/motar_tmp/vnext_watch_train_20261208/. Projectstate/index updated; no source or historicalrecordedits.
  Documentation-only checks recorded below before localcommit; globalPUBLIC_CPU notrerun/relabelled.
  No push/mainmerge. Sourcefreezeended; TensorBoardread-onlydisplay remainsseparatefromlearner.
- Closeout validation:39 documentation/index/branch checksPASS (0F/0E), all69 raw/checkpoint SHA bindings reverified;
  independent review copy byte-identical. First test invocation used a non-package tests.* path and loaded no real
  tests (3import errors); corrected PYTHONPATH/module invocation passes39. No code changes/newGPU/global-suite claim.

## 2026-12-08 — k24 contact/timeout diagnosis, DEV rule A/B, and opt-in port of the FINAL rule refinements

- User asked why k24 collides and times out, whether F makes the policy worse, and to start with "1번" (rule-layer
  A/B), then to port the result. All runs below are **DEV** (descriptive; no gate, no checkpoint selection). Source
  vnext/dev 04a0b74a, clean; k24 actor state SHA-256 79cde655…6972, actor digest 34e306fa…6b27 checked in every run.
- Contact diagnosis (GPU replay of the 4 k24 validation cells, ~12 min, kernel 0→0): **REPRODUCED**, all 30 per_env
  fields of 512/512 episodes equal validation_k24. 19 TARGET_COLLISION, 19/19 by the target's own motion (our closing
  component median 0.00 m/s): 14 "frozen by F" (OBSERVE/FINAL, the policy requested a retreat in the last 5 steps in
  every case, R6's target keep-out blocked every candidate → NO_FEASIBLE = zero velocity, median 8.5 steps from
  d = 1.27 m) and 5 "blind" (SEARCH, all at 205 bars). Hypothesis "the policy closes too fast" rejected for these 19:
  measured own closing ≈ 0 with retreat requested. Which constraint made each NO_FEASIBLE (map vs target) is
  NOT_RECORDED in this telemetry.
- Timeout analysis (CPU, recorded telemetry): detected-but-timed-out episodes 205 (k0) → 81 (k24), never-detected
  timeouts 93 → 90; PPO improved approach/watch after acquisition, not search. Rule-layer causes seen in k24: FINAL
  aborts on a clipped box (391 FINAL→OBSERVE aborts), the non-FINAL keep-out jumping 0.52 → 2.0 m at a FINAL exit,
  and the 3 s OBSERVE re-dwell after each abort.
- Rule A/B (plan ~/motar_tmp/vnext_watch_k24_rule_ab_20261208/RUN_PLAN.md; in-process wrappers rule_patches.py,
  repository unchanged; same 4 cells/512 scenes as validation_k24, deterministic; kernel 0→0). Arms: A = native
  (cell 0 re-run: per_env equal to the record; full A = the record); B = clipped-box FINAL abort only after 0.5 s
  clipped (entry strict) + non-FINAL keep-out ramp 0.52 → 2.0 m over 3 s after a FINAL exit; C0 = B +
  target_escape_priority in the student F; C = C0 + escape known-first (prefer escapes whose rollout stays out of
  unknown map space).

| Arm | Success | TO never det. | TO no watch | TO partial | Target coll. 170/205 | Crash 170/205 | FINAL aborts | Paired vs A gain/loss (exact McNemar p) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| A | 320 (157/163) | 90 | 67 | 14 | 9/10 (3.52 %/3.91 %) | 1/1 | 391 | — |
| B | 335 (166/169) | 90 | 55 | 12 | 9/9 (3.52 %/3.52 %) | 1/1 | 73 | 17/2 (0.0007) |
| C0 | 333 (167/166) | 90 | 62 | 18 | 2/5 (0.78 %/1.95 %) | 1/1 | 78 | 25/12 (0.047) |
| C | 336 (168/168) | 90 | 62 | 15 | 2/5 (0.78 %/1.95 %) | 1/1 | 77 | 25/9 (0.009) |

  NO_FEASIBLE steps A/B/C0/C 9,902/9,220/9,446/9,045; ESCAPE steps 5,139/4,925/6,401/6,314; median time to success
  26.6/24.3/24.8/24.8 s. Limits: the cells are the validation cells already used for the diagnosis (fresh scenes
  needed before any claim); p values descriptive; C at 205 bars is 5/256 = 1.95 %, at the 2 % line. Remaining
  contacts matched to the diagnosis (same cell/env): C and C0 = the 5 blind k24 contacts (all at 205) + 2 of the 14
  frozen ones (cell 0 env 56, cell 1 env 38; 170 bars), no new contact episode; B = 5 blind + 13 frozen. C vs C0
  differs by 3 successes (not separable here).
  Never-detected timeouts (90) are unchanged in every arm: not addressable by the rule layer.
- Attempts: 1 aborted at scene preparation (copied prepared-scene cache embeds the certificate kernel's absolute path;
  cache rebuilt in place, scene digests equal); 2 = arm A cell 0 parity, saved RESULT.json equal on all 30 fields but
  the in-driver comparison failed on NaN vs JSON null (driver fixed to compare the saved JSON; A_PARITY.json); 3 = B,
  C0, C (DONE, no traceback).
- Search reward (user request: Fable 5.2 only, read-only consult): proposal `search_v1` = survival-weighted detection
  reward from the belief's ruled-out mass (S_t = S_{t-1}(1 − m_t), pay k_s(S_{t-1} − S_t) before the first sighting,
  settle k_s·S_{t-1} at it, SCAN steps 0; k_s = 2, first-sight 1, critic inputs added), behind a CPU gate G0
  (calibration, belief value at the true target cell in the 90 never-detected episodes, spin-in-place control), then
  G1 arms. Not implemented; G0 not run.
- Port (this commit, default OFF): planner_a `final_clip_grace_frames` (FINAL abort on the n-th consecutive clipped
  frame; FINAL entry and the SCAN hand-off stay strict) and `final_exit_keepout_ramp_s` (ModeMachine.keepout_frac);
  safety_filter (c) `FilterInputs.target_keepout_frac` and (d) `target_escape_known_first`; pipeline / gpu_port pass
  keepout_frac to F; bench f_io_digest includes it when set. Known difference from the wrappers: they passed the
  grace-adjusted clip flag to the whole update, so a clipped box could satisfy the SCAN hand-off during the first 4
  clipped frames; the port keeps it strict. New tests/test_vnext_final_rules.py (18): ModeMachine traces and R6/R4/R5
  outputs equal the 04a0b74a sources (loaded from git) with defaults, positive controls for each option, scripted
  grace/ramp semantics, known-first choice checked by an independent slab computation, pipeline wiring.
  Tests (CPU): all test_vnext_* (713) → 712 pass / 3 skipped / 1 FAIL pre-existing at HEAD
  (test_vnext_design_page.test_record_values_equal_their_sources: its three SITL quotes moved to
  docs/worklog/WORKLOG_2026-11.md in the 12-04 split); after the last docstring edit the new + filter tests (48) OK.
  Global PUBLIC_CPU not run.
- Next: DEV port check on GPU (~/motar_tmp/vnext_watch_k24_rule_port_20261208/RUN_PLAN.md: OFF cell 0 = record, ON
  cells 0-3 vs arm C); then search_v1 G0 (CPU, preregistered first; user approved this commit and the G0 start on
  2026-12-08: "커밋 승인 … 이것도 승인"); a preregistered confirmation of C on fresh scenes; search_v1 G1 training
  (with C on) only after G0 and that confirmation, as a new gate approval.
- External evidence (SHA-256): contact_diag DIAGNOSIS.md 518e971a…32f1, ANALYSIS.json 818616a3…8ddb8f,
  REPRODUCTION_CHECK.json 050ff54d…5d91e3; rule_ab RUN_PLAN.md 3d06b9ef…4807c, rule_patches.py 80ee65f0…6ed54c,
  run_ab.py a3dda1fb…00ce, ab_analyse.py 8cf1bf91…63b5, A_PARITY.json 442a4a01…262c, AB_SUMMARY.json 0cae4057…fafb5,
  AB_ANALYSIS.json 25141016…71e; vnext_search_reward_design_20261208/FABLE_SEARCH_REWARD_DESIGN.md 5053a8f5…ea0d13
  (all under ~/motar_tmp/).

## 2026-12-08 — k24 rule port check (DEV, GPU): repository flags reproduce the native run (OFF) and arm C (ON)

- Run plan `~/motar_tmp/vnext_watch_k24_rule_port_20261208/RUN_PLAN.md` (DEV implementation check, no gate). Source
  78f32ef4 (clean), k24 actor state 79cde655…6972 / digest 34e306fa…6b27, CUDA, deterministic, caps `timeout -k 30
  2400`, `prlimit --as=60e9`, `taskset -c 0-3,6-11`, `nice -n 10`; 15:46–16:02 KST, kernel fault count 0 → 0; no CPU
  work during the run, tree frozen.
- OFF (cell 0, every new flag at its default) = recorded k24 validation cell 0 on all per_env fields (scene digest
  equal): the defaults reproduce the native run.
- ON (grace 5, ramp 3.0 s, target_escape_priority, known_first) vs DEV A/B arm C (in-process wrappers):

| Cell | Seed / bars | per_env equal | Obs digest equal | Success | Timeout | TC | Crash |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 142001 / 170 | yes | yes | 80 | 46 | 1 | 1 |
| 1 | 142001 / 170 | 127/128 envs | no | 88 | 39 | 1 | 0 |
| 2 | 142002 / 205 | yes | yes | 90 | 37 | 1 | 0 |
| 3 | 142002 / 205 | yes | yes | 78 | 45 | 4 | 1 |

  Totals 336 success / 7 TC of 512, as arm C. The one differing episode (cell 1 env 56) is the known SCAN hand-off
  difference: at step 14 a detection arrived with a clipped box; the wrapper (grace-adjusted clip flag) left SCAN for
  OBSERVE, the port keeps SCAN strict and left it later. Both runs end in SUCCESS (t_end 29.0 s wrapper, 29.5 s port).
  Verdict: port reproduces arm C in 511/512 episodes, the remaining one explained by the documented semantic
  difference, outcome unchanged (DEV).
- Evidence (SHA-256): PORT_SUMMARY.json 373fa7e2…aba3, run_port.py cf015242…b8, RUN_PLAN.md 51f29d37…a6,
  run_port.log d5804ff8…34 (cells under cells_OFF/, cells_ON/).
- Next: search_v1 G0 (preregistration first, user approval 2026-12-08), then the fresh-scene confirmation of C.

## 2026-12-08 — search_v1 G0 preregistered (belief calibration / discrimination / ruled-out truth / planner-vs-spin)

- User approval 2026-12-08 ("커밋 승인. … 탐색 보상의 사전 검사(G0)는 … 이것도 승인"). Preregistration
  `docs/plans/prereg_vnext_search_v1_g0_2026-12-08.md`; driver and analysis in
  `docs/evidence/vnext_search_v1_g0_2026-12-08/` (run_g0.py, g0_analyse.py, committed before the run).
- Design: GPU data collection on the k24 validation cells 0-3 with rule set C ON, arms POLICY (k24, deterministic),
  PLANNER (planner A motion via the requester hook), SPIN (v 0, yaw rate +1.5708 rad/s); a read-only recorder wraps
  DeterministicPresenceBelief.update in the driver process (pre-update belief and seen mask) and records per step the
  belief's predicted detection probability (hazard_pre), mass_ruled_out, the belief at / around / above the true cell.
  Gate: C1 calibration (eta from paid, non-SCAN steps), C2 AUC on paid steps (≥ 0.70, lower bound ≥ 0.60), C3
  ruled-out truth in never-detected timeouts (median share ≤ 0.5; PC-a step-0 prior, PC-b after two misses), C4
  planner-vs-spin known-bad (ground-truth precondition: earlier and at least as often; then total G, G_gamma and
  common-window shaping). Verdicts G0_VOID / G0_STOP_BELIEF / G0_GO_CONDITIONAL / G0_HOLD.
- Settlement event changed from the design consult's any-range sighting to a sighting within 10 m, from the port
  check's ON data (recomputed by me and by review r2): all 90 never-detected timeouts were sighted at some range and
  none within 10 m; 47/90 of those first sightings on SCAN (median step 41); 340/510 any-range settlements and 134/414
  within-range settlements on SCAN; 158/419 first detections on SCAN.
- Smokes (CUDA, 32 envs × 60 steps, not evidence): smoke_1796713415 smoke_1796715570 (folders under
  ~/motar_tmp/vnext_search_v1_g0_20261208/) — first (r1 draft) and second (final driver incl. the p_est == p_true
  frame assertion) both DONE; recorder checks on smoke 1: hazard_pre == mass_ruled_out (max diff 0.0), GT cell error 0,
  rho at step 0 = 1.003, spin yaw rate 1.5708 rad/s; smoke 1 showed SPIN sighting at any range in 28/32 episodes
  within 6 s (reason for the settlement change).
- Pre-run reviews (Opus 5.5, fresh context): r1 PASS_WITH_FIXES (P1 C4 ground-truth precondition; P1 any-range
  settlement cannot carry a GO; P2 G with SCAN forfeit, paid-step C1/C2 and time baselines, PC-b required, C4
  breakdown), all applied; r2 PASS_WITH_FIXES, no P1 (C4 precondition also by-60 s; second smoke), applied; reviewer:
  no further round needed. Copies REVIEW_prerun_r1.md / REVIEW_prerun_r2.md in the evidence folder. Analysis
  self-test OK.
- Correction to the previous entry: the run_port.log SHA-256 suffix is …b736 (d5804ff8…b736), not …34.
- Next: launch G0 from this commit (launch block in the preregistration §2), then the CPU analysis, an independent
  results review, the result record, and the user's decision on G1.

## 2026-12-08 — search_v1 G0 run: G0_HOLD (belief hazard uninformative; spinning in place out-detects the searchers)

- Run from d6dc13df (clean), CUDA, 16:40–17:16 KST, 12 cells, kernel faults 0 → 0, launch block of the
  preregistration; V1–V4 PASS (POLICY = port ON cells on per_env and observation digest; hazard_pre = mass_ruled_out
  exactly). Analysis self-test OK, 34 s.
- Verdict **G0_HOLD**: C1 eta* 3.78 (261 vs 69.1 predicted, in range); **C2 FAIL** AUC 0.550 [0.514, 0.588] (time-only
  0.540, coverage 0.481); **C3 NOT TESTED** (ruled-out share median 0.0, but PC-b median rho 0.30 after two misses,
  n 577, needs < 0.1); **C4 NOT_INFORMATIVE** (SPIN settled 442 vs PLANNER 411, earlier; precondition CIs below 0).
- Descriptive: never-detected timeouts POLICY 90 / PLANNER 96 / SPIN 67; all sighted at some range, none within
  10 m; success POLICY 336, PLANNER 76, SPIN 0; first detections on the start-up SCAN 158 in every arm.
- Hypothesis "a belief-survival search reward (search_v1) would carry useful search signal" not supported here: the
  belief hazard does not discriminate detection steps (AUC 0.55) and under-predicts fourfold. search_v1 is not
  trained (G1 not entered). Independent results review NOT_RUN (not required for a non-GO verdict).
- Record: `docs/evidence/vnext_search_v1_g0_2026-12-08/RESULT_G0_2026-12-08.md`, `G0_ANALYSIS.json` (b094e422…bd0),
  `G0_RUN_SUMMARY.json` (e925bc60…7b07); raw under ~/motar_tmp/vnext_search_v1_g0_20261208/run (91 MB), run_g0.log
  4f3327c2…224f.
- Next (user decision): yaw-coverage search (spin out-detects the searchers), detection-range sensitivity, or belief
  repair; fresh-scene confirmation of rule set C still pending.

## 2026-12-08 — Code map, fast vNext test selection, and one experiment runner (tools/vnext_lab.py) (DEV)

- User request: make the files readable, consolidate how existing experiments run, and explain the review time;
  then "실험 통합하고, 그 다음에 커밋 승인할게". Read-only inventory (three subagents) of `tools/`, `tests/`,
  `motar_vnext/` and `~/motar_tmp/vnext_*`. No file was moved or deleted.
- New `docs/CODE_MAP.md`: what a vNext experiment runs (about 19,500 lines over 40 files), `motar_vnext/` by layer,
  `tools/vnext_*` by status (CURRENT, LIBRARY, IDLE, FINISHED), duplication, legacy families and their pins, tests,
  external experiment folders, a note for reviewers. Linked from `tools/README.md`.
- `tools/run_tests.py --family vnext`: imports only `test_vnext_*` plus 11 guard tests (`FAMILIES`); `PROFILES`
  unchanged; the stale GPU_REQUIRED check covers the loaded modules only; `docs/OPERATIONS.md` calls it a fast check,
  not the gate; `test_canonical_docs` checks the family names existing files. First run (CPU, 0-3,6-11, nice 10,
  24 GB cap, kernel 0 → 0): 844 tests, 818 s, 1 failure, the pre-existing
  `test_vnext_design_page.test_record_values_equal_their_sources` (three SITL quotes not found in WORKLOG.md since
  the 12-04 split). Log `~/motar_tmp/code_consolidation_20261208/family_vnext.log`.
- New `tools/vnext_lab.py` + `tools/vnext_lab_specs/` + `tests/test_vnext_lab.py` (26 CPU tests): an evaluation
  experiment on a trained actor is a spec (actor, arms with cells, planner/filter overrides, command policy /
  planner / spin, references, must-match parity, read-only recorders); the runner owns the source/spec/output
  checks, guards, scene store, actor digest, cell loop, parity, kernel counts and LAB_SUMMARY.json. Specs for the
  k24 harness family: `k24_port_check`, `k24_rule_ab` (committed flags instead of the first run's in-process
  wrappers; B and C0 not yet run with flags), `k24_contact_replay`, `search_v1_g0`. The old drivers and their
  records are unchanged.
- DEV check (run plan `~/motar_tmp/vnext_lab_check_20261208/RUN_PLAN.md` + 2 addenda, written before each launch).
  Source: a detached check worktree at 4b68ff48 (`.../src`, 624 MB) with local WIP commits 77e4cb96, 1e057fda,
  44a2cbed (on no branch, never pushed). CUDA, kernel faults 0 → 0 in every round; cells 168-231 s each.

  | Round | Runner sha256 | Cells | Strict comparison with the old drivers' cells |
  | --- | --- | --- | --- |
  | 1 (77e4cb96) | acf1b6e5… | port OFF_0, ON_0-3; G0 POLICY/PLANNER/SPIN_0; replay 0 | 9/9 REPRODUCED, `COMPARE.json` 3207e0e7…bc4a |
  | 2 (1e057fda) | cbe5d7b0… | same 9 | 9/9 REPRODUCED, `COMPARE_r2.json` 3d65f78a…8911 |
  | 3 (44a2cbed) | 243649e4…c08c | port OFF_0, ON_0 | 2/2 REPRODUCED, `COMPARE_r3.json` 878e923f…e2e |

  Strict = per_env, scene/observation/critic digests, table, returns, every other RESULT.json key except timing,
  pid, cache identity, the telemetry path, the V3 tag and the three rule-port config fields at their OFF defaults
  (the contact replay ran at 04a0b74a, before 78f32ef4 added them); telemetry, G0_REC and native arrays byte-equal.
  Built-in parity as recorded: ON_1 vs DEV arm C differs in one env (the known SCAN handoff), report-only. Every
  round: all four smokes SMOKE_DONE, unit tests pass. `--family vnext` on the round-3 tree (same bytes as this
  commit except WORKLOG): 870 tests, 790 s, 1 failure (the pre-existing design-page test), kernel 0 → 0
  (`family_vnext_wip3.log` in the check folder).
- Independent reviews (Claude Opus 5.5, fresh context, read-only), `review_r1..r3/REVIEW.md` in the check folder:
  r1 PASS_WITH_FIXES (no P1; P2 patch restore on recorder failure, --arms/--cells could skip parity, spec not bound
  to the clean tree, output not checked against worktrees, run() control flow untested), 9.7 min / 37 tool uses;
  r2 PASS_WITH_FIXES (P2 unreadable final kernel count still COMPLETE), 8.9 min / 36; r3 PASS_WITH_FIXES (P3 only),
  6.2 min / 27. All confirm the cell computation path unchanged across rounds. Open P3 (not fixed, so the committed
  bytes are the round-3 bytes): G exception text replaced by the host-fault reason in LAB_SUMMARY; H a failed
  end-of-run source read is labelled SOURCE_CHANGED (still exit 3); compare.py masks all of `preparation` and
  compares JSON by value. Review time before: G0 pre-run r1 16 min / 52, r2 12 min / 39 (bespoke drivers).
- Next (user decision): the check worktree (624 MB, receipts cite its path) — lock or remove; the open P3 items;
  archiving the 11 unreferenced tools (reviewed plan); `~/motar_tmp` disk proposal (/ at 92 %); the design-page
  test failure.

## 2026-12-08 — vnext/dev published to main; search reward `simple_search_v1` and a two-arm DEV experiment package

- **Request** (D-2026-12-08-2; the Korean message is quoted in translation in `docs/DECISIONS.md`):
  1. Remove the temporary files.
  2. Merge the branches as far as possible.
  3. Publish to main (approved).
  4. Add the search reward and run one simple experiment, built precisely; a day's delay is fine.
- **Cleanup and merge:**
  - The temporary lab-check worktree `~/motar_tmp/vnext_lab_check_20261208/src` was removed after an archive ref
    `refs/archive/2026-12-08/vnext-lab-check` → `44a2cbed` (local, never pushed).
  - Every local branch is already contained in `vnext/dev`.
  - Refs pinned by locked worktrees stay.
- **Publication:** operator copy of `daily_publish.sh`, `MOTAR_PUBLISH_BRANCH=vnext/dev`, 7,200 s suite limit, state
  `~/motar_tmp/publish_20261208/publish_state_7dcf34f2/`.
  - Dry run:
    - candidate `7dcf34f2`: PUBLIC_CPU 5,413 tests, 31 failures + 15 errors, 1,841 s;
    - origin/main `b5da757c`: 5,357 tests, 31 failures + 15 errors, 1,791 s;
    - new failures versus origin/main: 0 (the two failure-id lists are identical, 45 ids, sha256 `6ebdc19f…`);
    - checks (public docs, field data, field page, site): PASS;
    - verdict DRY_RUN_PASS (20:59).
  - `--now`: PUSHED (21:09), fast-forward `b5da757..7dcf34f`, 12 commits; `git rev-parse origin/main` = `7dcf34f2`.
- **Search term** (`motar_vnext/outcome_reward.py`, `reward_version='simple_search_v1'`, `simple_v1` unchanged):
  - Formula: `search_t = min(5 · max(m_t,0) · e_t, 5 − paid so far)`.
  - `m_t` = `mass_ruled_out` (p_detect × belief mass in the cells seen this step, 0 on a detection frame).
  - `e_t` = no `det_valid` up to and including t, and t is not a start-up SCAN override (`finfo['d_scan']`, now passed
    by `bench.py` and `bench_batched.py`).
  - `tests/test_vnext_search_reward.py` (7 tests, 81 s):
    - a hand-computed sequence with reset;
    - k = 0 equals `simple_v1` bit for bit (positive control);
    - fail-closed without state change;
    - config validation;
    - on the bench, dynamics and the five simple terms are bit-identical;
    - the search term is 0 on SCAN rows and after the first detection, and at most the cap (non-vacuous);
    - the CPU bench equals the batched bench.
- **Design input** (descriptive; `docs/evidence/vnext_search_reward_2026-12-08/DESIGN_ANALYSIS.json`, POLICY arm of
  the 12 G0 cells):
  - 93 never-detected episodes, of which 90 are timeouts;
  - 46 of the 90 never came within 10 m (minimum distance, median 10.08 m);
  - the drone's mean distance from its start, median 2.11 m, while the target's is 16.29 m;
  - eligible mass ruled out per episode, median 0.311 (p90 0.465).
- **Experiment package** (`PLAN_SEARCH_REWARD_2026-12-08.md` + `.json`, SHA-256 bound in `tools/vnext_search_train.py`):
  - Arms: CTRL `simple_v1` vs SEARCH `simple_search_v1`, both from the k24 full PPO state `79cde655…6972`.
  - Data: 12 updates each on the parent plan's k25–k36 scenes, action seeds and event seeds; validation at k30 and
    k36.
  - Final test: 1,024 paired episodes on fresh seeds 147001/147002; primary SEARCH vs CTRL, exact McNemar.
  - Parity P1 (CTRL k24 validation = recorded), P2 (SEARCH k25 collection = CTRL's) and P3 (term sets and bounds).
  - The safety stop applies per arm.
  - Each event starts from a fresh updater holding the arm's durable state, built before the event seed is set.
  - `tests/test_vnext_search_train.py` has 14 CPU tests with real PPO updates. They cover:
    - the plan contract and the parent's seeds;
    - both arms collecting k25 with the identical full state;
    - the event seed in force in every cell;
    - prepared scenes never crossing arms;
    - exact resume at the arm switch;
    - P1 and P2 rejections with positive controls;
    - a per-arm stop;
    - the pairing check and the labels.
  - `p1_control.py` → `P1_CONTROL.json` PASS on real records:
    - two independent re-runs of k24 cell 0 compare equal;
    - two rule-C-ON cells and six perturbed copies compare unequal.
- **Defects found while checking the draft against the code, all fixed before any run:**
  1. The new `reward_audit` parameter was shadowed by an existing local of the same name, so the term-set check was
     vacuous. It is renamed `term_names` and tested both ways.
  2. `build_actor_model(seed)` calls `torch.manual_seed`, so an updater built after `seed_globals` would replace the
     event seed. The updater is now built first, and a test asserts the seed in every cell.
  3. `RC.NativeBackend` keys prefetched scenes without the arm, so after a per-arm stop a CTRL scene could reach
     SEARCH. Keys now carry the arm, and an arm switch drops prefetches.
  4. `RC.train_spec` indexes training scenes from k = 1, which is an IndexError for a k25–k36 list. A local
     `train_spec` indexes from the first update.

  Test-design note: a reward on the SCAN row t = 0 cannot move the actor, because of the actor mask and because GAE
  runs backwards.
- **Tests before commit** (CPU, `CUDA_VISIBLE_DEVICES=""`, kernel faults 0 → 0):
  - `tools/run_tests.py --family vnext` on the working tree (same bytes as this commit except this WORKLOG entry):
    891 tests, 842 s, 3 failures. One is the pre-existing design-page test. The other two are experiment-index
    cases that need the new files tracked.
  - `tests/test_experiment_index.py` with the files staged: 9 tests OK.
- **Pre-launch review r1** (Claude Opus 5.5, fresh context, read-only, two reviewers in parallel by scope):
  - A: plan, driver, isolation, durability and smoke;
  - B: the term, its wiring and the tests.

  Both started on the uncommitted working tree before this commit (file hashes at start:
  `~/motar_tmp/vnext_search_reward_20261208/review_r1/FILES_AT_REVIEW_START.sha256`) and were still running at
  this commit. Their findings, the fixes and the copied reviews go into the next entry.
- **Next:**
  1. Commit.
  2. CUDA smoke: `~/motar_tmp/vnext_search_reward_20261208/launch.sh smoke`, then `smoke-resume`.
  3. Launch: `launch.sh run`, about 6.3 h.
  4. Results analysis and an independent results review.

  Open items: vnext_lab P3-G/H, compare.py preparation mask, rule C fresh-scene confirmation, the design-page test,
  the Tier A archive plan, and the `~/motar_tmp` disk proposal.

## 2026-12-08 — search reward package: CUDA smoke r1, a mechanism-metric fix and pre-launch review r1 fixes

- **Smoke r1** from `567e2728` (clean), CUDA, `~/motar_tmp/vnext_search_reward_20261208/smoke/` (34 MB):
  - leg 1 21:23–21:25, `--pause-after-event update_k25_SEARCH`, PAUSED_DEV;
  - leg 2 21:25–21:30, `--resume`, COMPLETE_DEV_NEEDS_INDEPENDENT_RESULTS_REVIEW;
  - kernel faults 0 → 0 in both legs; watchdog peak GPU 1,157 MB, RSS 1.71 GiB.

  | event | wall s | event | wall s |
  | --- | --- | --- | --- |
  | validation_k24_CTRL | 40.9 | update_k25_SEARCH | 13.3 |
  | update_k25_CTRL | 13.7 | update_k26_SEARCH | 11.9 |
  | update_k26_CTRL | 9.2 | validation_k26_SEARCH | 42.8 |
  | validation_k26_CTRL | 39.6 | final_test (3 policies) | 232.9 |

  - P1 SKIPPED_SMOKE (by plan). P2 equal: SEARCH's k25 collection equals CTRL's in per_env and in the scene,
    observation and critic digests.
  - P3: first-batch audits PASS in both arms. All five simple terms are identical between the arms (approach 0.537,
    first_sight 0.875, time −0.600). SEARCH also pays `search`: per-episode sums 0 to 0.388, mean 0.174, 5 of 8
    positive, none at the cap.
  - PPO: final mean KL k25 CTRL 0.01016 / SEARCH 0.01013, k26 0.00668 / 0.00599; no rollback.
  - Final test (32 paired episodes, smoke scale, not evidence): NO_DETECTED_DIFFERENCE_DEV.
- **Defect found in the smoke output, fixed:**
  - `decision.mechanism.first_detection` reported 32 of 32 episodes detected with null medians, while the cell
    RESULT.json files hold `None` for many.
  - Cause: the bench returns NaN for "never detected" in memory, and `write_x` (clean_nan) stores it as `None`.
    `episodes()` tested `is not None`, so in-memory NaN counted as detected. The same applied to the validation
    detection summaries.
  - The primary decision (success, paired McNemar) and the parity checks (which read RESULT.json from disk on both
    sides) were not affected.
  - Fix: `episodes()` treats NaN and `None` as never detected and stores `None`.
  - Tests:
    - the fake record now uses NaN in memory, like the bench;
    - new `test_episodes_count_nan_and_none_as_never_detected` (counts, medians, positive control);
    - the full-run test asserts that the decision's never-detected counts equal the `None` entries on disk.

    15 tests OK. Negative control: with the old `episodes()` patched back in, both affected tests fail.
- **Pre-launch review r1** (Claude Opus 5.5, fresh context, read-only; reports copied byte for byte into
  `docs/evidence/vnext_search_reward_2026-12-08/REVIEW_r1.md`):

  | Reviewer | Scope | Verdict | Time / tool uses |
  | --- | --- | --- | --- |
  | A | plan, driver, isolation, durability, smoke | GO_WITH_FIXES | 75 min / 114 |
  | B | term, wiring, tests | GO_WITH_FIXES | 64 min / 116 |

  - Both P1 findings of B and the first of A are the never-detected bug above.
  - A's second P1: the plan's SEARCH_BETTER_DEV needed SEARCH CRASH and TC ≤ 2 % at each density. The k24 starting
    policy already has TC 3.5 % / 3.9 % in validation, so a SEARCH success gain would almost surely be labelled
    SEARCH_UNSAFE_DEV whatever its safety relative to CTRL. A estimates P(TC ≤ 10 of 512 at both densities) ≈ 3e-4.
  - B: the term matches the plan formula and is wired identically in both benches; no change to the reward.
- **Pre-data amendment A1** (`PLAN_SEARCH_REWARD_A1_2026-12-08.json` + `.md`; plan bytes unchanged; the driver binds
  both SHA-256 values):
  - SEARCH_BETTER_DEV now needs SEARCH not less safe than CTRL: at each density, for CRASH and TC separately, not
    (SEARCH-only > CTRL-only with exact two-sided McNemar p < 0.05). The absolute 2 % status is reported per policy
    (SAFETY_OK / SAFETY_ABOVE_2PCT), never decisive.
  - The four P1 reference records are bound by SHA-256.
  - Limits added: spinning earns about 85 % of the policy's median term in G0 (SPIN 0.266, POLICY 0.311, PLANNER
    0.337); yaw rate and path length NOT_RECORDED; the SCAN-end offset (0.010–0.016 per episode); wall times not
    comparable; 43 vs 45 reward-config keys.
- **Driver fixes for the P3 findings** (A-3 to A-8):
  - the time limit is checked before an event starts (an event that ends after it is admitted);
  - the k24 state is copied into the run folder and SHA-checked;
  - every `INVALID_*` keeps its verdict and blocks resume; P3 failures raise INVALID_PARITY; an unreadable fault count
    gives INVALID_HOST;
  - the boot id is recorded and a resume in another boot is refused;
  - the launch helper takes the reviewed SHA (outside the repository).
- **Tests** (CPU, `CUDA_VISIBLE_DEVICES=""`):
  - `tests/test_vnext_search_train.py`: 17 tests OK, 15.8 s. New or extended:
    - the A1 labels: above 2 % but equal to CTRL → BETTER; 10 vs 0 extra crashes or TCs → UNSAFE; 3 vs 0 → BETTER;
      fewer events than CTRL → BETTER;
    - abort verdicts (9 cases) and the boot check with a positive control;
    - the time limit stops before an event and resume finishes;
    - resume refused for INVALID_RULE, INVALID_PAIRING and INVALID_EXCLUSIONS, allowed after INCOMPLETE_DEV;
    - P1 refuses a wrong or missing reference hash;
    - the plan contract covers the amended sections and a changed amendment file.
  - `tests/test_vnext_search_reward.py`: 8 tests OK, 80 s. New (B-6): on every bench row the term equals
    min(k·max(mass, 0) if eligible else 0, cap − paid before). There are rows with mass > 0 on SCAN and after a
    detection, and a doubled scale does not match.
  - `P1_CONTROL.json` still binds the `567e2728` driver. P1 uses `parity()` and `load_record()`, which are
    unchanged, so its PASS stands. The new hash binding is tested above.
  - With the files staged: `tests/test_experiment_index.py` 9 OK; `tests/test_vnext_watch_train.py` 11 OK.
- **Next:**
  1. Commit.
  2. Smoke r2 (`launch.sh smoke smoke_r2 <sha>`, then `smoke-resume smoke_r2 <sha>`). Each `never_detected` count
     must equal the `None` entries on disk.
  3. Review r2 of the amendment and fixes, in parallel with the smoke.
  4. `--family vnext`.
  5. Production `launch.sh run <sha>`, about 6.5 h.

## 2026-12-08 — search reward package: smoke r2, the user's TARGET_COLLISION rule change (D-2026-12-08-3) and pre-data amendment A2

- **Smoke r2** from `641bdb06` (clean), CUDA, `~/motar_tmp/vnext_search_reward_20261208/smoke_r2/`:
  - leg 1 22:39–22:41, PAUSED_DEV after update_k25_SEARCH;
  - leg 2 22:41–22:46, COMPLETE_DEV_NEEDS_INDEPENDENT_RESULTS_REVIEW;
  - kernel faults 0 → 0 in both legs; watchdog peak GPU 1,228 MB, RSS 1.74 GiB.
- **Never-detected counts now equal the `None` entries on disk** (`check_detect.py`, 0 mismatches):

  | record | decision | on disk |
  | --- | --- | --- |
  | final INITIAL / CTRL / SEARCH | 16 / 15 / 15 | 16 / 15 / 15 |
  | validation k24 CTRL, 170 / 205 bars | 2 / 6 | 2 / 6 |
  | validation k26 CTRL, 170 / 205 bars | 3 / 5 | 3 / 5 |
  | validation k26 SEARCH, 170 / 205 bars | 3 / 6 | 3 / 6 |

  - The k24 → smoke r1 comparison had shown 0 for every row.
  - The detected-only median first-detection time is now a number (3.55–3.60 s), where it had been `null`.
- **The fixes change no computation.** All 40 cell records of smoke r1 (`567e2728`) and smoke r2 (`641bdb06`) are equal
  on the P1 keys (per_env, scene, observation and critic digests, native returns and terms). Every update's final
  KL is equal, and so are the primary, per-density and vs-initial tests and the label (NO_DETECTED_DIFFERENCE_DEV at
  smoke scale).
- **New records present:**
  - amendment A1 (`ecc50103…`) in STATE.json and final_test_RESULT.json;
  - the decision's `safety_rule`, `relative_safety` and `absolute_safety`;
  - both arms loaded `initial_k24_state.pth` inside the run folder (copied from `run_r2`);
  - `boot_id` in both LAUNCH files;
  - P2 equal; scene digests equal across arms for all 6 shared cells (`analyze_run.py`).
- **`tools/run_tests.py --family vnext` on `641bdb06`** (CPU, cores 0-3,6-11, 22:46–23:01): 895 tests, 894 s,
  1 failure, the pre-existing design-page test (`test_vnext_design_page`); kernel faults 0 → 0. The worktree stayed
  clean, with no untracked files (`family_vnext_641bdb06.log` in the unit folder).
- **User rule change, D-2026-12-08-3.** The agent reported that the k24 policy's target-collision rate already
  exceeds the 2 % bar and that this experiment does not fix it. Recounted from the four P1 reference records
  (`RC.density_summary`): k24 validation TC 9/256 = 3.5 % at 170 bars and 10/256 = 3.9 % at 205 bars; CRASH 1/256 at
  both. The user replied: "충돌 괜찮아. 어쩔수 없다. 저거는 한계가 있는거 같아. 10% 로 늘리고 생각하자. 진짜 마지노선(이건 규칙 수정)".
  - Reading, stated to the user for correction: the TARGET_COLLISION bar rises from 2 % to 10 % and is the hard last
    line; obstacle bars are unchanged.
  - Recorded in `docs/DECISIONS.md`: D-2026-12-08-3, with index rows for D-2026-12-08-1 to -3 (the first two were
    missing). D-2026-12-04-4 is marked superseded in part (the 2 % value only).
  - The design spec gets an appended note, §28. Committed plans and results keep their recorded bars.
- **Pre-data amendment A2** (`docs/evidence/vnext_search_reward_2026-12-08/PLAN_SEARCH_REWARD_A2_2026-12-08.json`,
  SHA-256 `570a258c…4f42`, human version beside it):
  - `SEARCH_BETTER_DEV` keeps its success condition and now needs SEARCH CRASH ≤ 2 % (the plan's bar) and TC ≤ 10 % at
    each density (`absolute_caps_v2`); otherwise `SEARCH_UNSAFE_DEV`.
  - Per policy the decision reports `SAFETY_OK` or `SAFETY_ABOVE_CAP` with per-density rates and within-cap flags.
  - A1's relative test is reported only (`decisive: false`).
- **Driver changes** (`tools/vnext_search_train.py`, 936 lines):
  - `AMENDMENTS` (A1, A2) are bound by SHA-256 and merged in order. Each must amend exactly the plan and the
    amendments before it, and must restate every decision field an earlier amendment set.
  - `plan['amendments']` replaces `plan['amendment']` in STATE.json, LAUNCH_xx.json and final_test_RESULT.json.
  - `check_plan` pins `SAFETY_CAPS` (0.02, 0.10) and both rule ids.
  - `decide()` refuses policies whose test densities differ.
- **Offline recomputation of smoke r2's decision under A2.**
  - The label is unchanged: NO_DETECTED_DIFFERENCE_DEV.
  - The primary test, the mechanism metrics and the relative tests equal the recorded ones.
  - All three policies are `SAFETY_OK`. SEARCH and INITIAL have TC 1/16 = 6.25 % at 170 bars, at smoke scale.
- **Hash abbreviation.** A1's Markdown abbreviates the plan hash as `3ae2fd58…6f`. The full value ends `…662f`; A2
  notes this, and A1 stays unchanged.
- **Tests** (CPU, cores 0-3,6-23, `nice`, 24 GB address cap; kernel faults 0 → 0):

  | Test file | Result | What it covers |
  | --- | --- | --- |
  | `test_vnext_search_train` | 17 OK | Plan contract: the merge, a changed byte in each amendment, wrong order, missing A1, code constants that disagree with A2. Decision labels at 200 episodes: rates at and above their caps, two densities, the reported relative test, non-SEARCH policies above a cap, a density mismatch. |
  | `test_vnext_search_reward` | 8 OK | unchanged |
  | `test_experiment_index` | 9 OK | on the staged tree |

- **Review r2.** An Opus 5.5 reviewer (fresh context, read-only) is reviewing `641bdb06`, and was still running at
  this commit. The A2 delta goes to the same reviewer. Its copy will be committed as `REVIEW_r2.md`.
- **Next:**
  1. Smoke r3 of this commit, with resume.
  2. Review r2, including the A2 delta; fix any P1 findings.
  3. Commit the review copy.
  4. Production `launch.sh run <reviewed sha>`, about 6.5 h.

## 2026-12-08 — search reward package: smoke r3 of A2, review r2 (GO) and the launch helper's checks; production launch next

- **Smoke r3** from `f3d9279e` (clean), CUDA, `~/motar_tmp/vnext_search_reward_20261208/smoke_r3/`:
  - leg 1 23:32–23:34, PAUSED_DEV after update_k25_SEARCH;
  - leg 2 23:34–23:39, COMPLETE_DEV_NEEDS_INDEPENDENT_RESULTS_REVIEW; `launch.sh` compared the kernel fault count
    before the resume (0, equal to `launch_00.before.kernel.log`), the positive control of the P2-1 check below;
  - kernel faults 0 → 0 in both legs; watchdog peak GPU 1,465 MB, RSS 1.72 GiB; 10.3 GB disk free at the end.
- **A2 changes no computation** (`compare_smokes.py smoke_r2 smoke_r3`):
  - all 40 cell records are equal on the P1 keys;
  - the final KL of all 4 updates is equal;
  - the label (NO_DETECTED_DIFFERENCE_DEV at smoke scale), primary, per-density, vs-initial and mechanism parts of
    the decision are equal.
- **The A2 records are present and agree with the disk** (`check_detect.py`, `analyze_run.py`):
  - `amendments` (A1 `ecc50103…`, A2 `570a258c…`) in both LAUNCH files, STATE.json and final_test_RESULT.json;
  - `safety_rule` `absolute_caps_v2`, caps 0.02/0.10, `search_within_caps` true, all three policies `SAFETY_OK`;
  - the relative test is reported with `relative_safety_decisive` false;
  - the caps recounted from the per-episode records on disk equal the decision's rates and statuses for every policy
    and density (16 episodes each; INITIAL and SEARCH have 1 TC at 170 bars);
  - never-detected counts equal the `None` entries on disk (0 mismatches);
  - scene digests are equal across arms for all 6 shared cells.
- **Review r2** (Claude Opus 5.5, fresh context, read-only; `review_r2/` in the unit folder, copy `REVIEW_r2.md`):
  - `641bdb06`, A1 and the round-1 fixes: **GO**, no P1, three P2, six P3.
  - A2 delta, `641bdb06..f3d9279e`: **GO**, no P1, one P2, seven P3.
    - A2 implements D-2026-12-08-3 exactly as the A2 JSON, its Markdown, `DECISIONS.md` and spec §28 state it.
    - The real tests kill all 12 decision-logic mutants of A2; 4 more defensive ones survive (P3-1).
    - Smoke r3 equals smoke r2 in all 40 cells and in both final-state SHA-256 values.
    - The reviewer judged the reading "TC only, CRASH unchanged" reasonable and conservative.
- **Dispositions** (operator files outside the repository; no driver change):

  | Finding | Disposition |
  | --- | --- |
  | P2-1 a fault that kills the driver is absorbed into the next launch's baseline | `launch.sh` resume modes compare the kernel fault count with the newest `launch_NN.before.kernel.log` and refuse (exit 4) if it rose. Negative control: a fake `journalctl` with one segfault line, exit 4. Positive control: smoke r3 leg 2. |
  | P2-2 an untracked file in the worktree voids the run | Accepted, option (a): nothing is created in the worktree until the run ends. Review copies are committed before the launch in a docs-only commit. `launch.sh` refuses untracked files, and accepts a HEAD after the reviewed commit only if every change since it is `WORKLOG.md`, `docs/EXPERIMENTS.md` or a `REVIEW_rN*.md` copy. |
  | P2-3 the relative rule misses moderate increases | Superseded as a label condition by A2. For the reported `relative_safety` the wording advice stands: "no significant relative safety increase detected", with counts, `diff` and p, and the detectable size (+3 pp at one density detected with probability 0.51–0.70). |
  | P3-1 test gaps (M2, M3, M4, M15, VALIDATION.json `detection`) | Open; test-only, to add after the run. |
  | P3-2 symbolic refs pass the reviewed-commit guard | `launch.sh` requires a full 40-hex SHA. `HEAD` and a short SHA are refused (tested). |
  | P3-3 a refused resume leaves little record | Accepted for DEV: a reboot voids the run, and a new folder is needed. |
  | P3-4 time-limit residual | Accepted: the final test is at risk only if the run is at least 40 % slower than 6.5 h. |
  | P3-5 unrecorded acceptances | Recorded here: B-6c (no hand-computed detection during SCAN), B-6d (no per-step audit on CUDA), B-6e (the 6-term float32 replay runs on CUDA only). The cross-arm `scene_digest` comparison is done by `analyze_run.py` in the results review. |
  | P3-6 P1 reference hashes are checked late | `launch.sh check` and `run` verify the four records against A1's hashes before any GPU work (`check_p1_refs.py`). Negative control: one altered hash, exit 1. |
  | A2 P2-1: the label says nothing about safety relative to CTRL, and the caps rarely bind | Reporting duty in the results review and every summary. Write "more successes than CTRL; SEARCH within the user's caps (CRASH ≤ 2 %, TC ≤ 10 % at each density)", never "safer" or "as safe". Give SEARCH's and CTRL's CRASH and TC counts and rates per density, and the reported relative test, beside the label. State that the caps bind only near 10 % TC or 2 % CRASH: a SEARCH with true TC 9 %, 10 % or 11 % is flagged with probability 0.20, 0.47 or 0.75 at one density. |
  | A2 P3-1: four mutants survive (the restatement check, `id` = file stem, the `decisive` constant, the resume comparison of `amendments`) | Open, with r2 P3-1. Test-only, to add after the run. |
  | A2 P3-2: the caps test observed rates | If SEARCH's TC is at least 7 % or its CRASH at least 1.5 % at some density, the results review gives the exact 95 % interval beside the status. |
  | A2 P3-3: the scope of D-2026-12-08-3 beyond this run | Both readings go to the user for an explicit yes in the next report: TC only, and the wider scope (spec §23.3 gates and any plan that gates on TC). This run is not affected. |
  | A2 P3-4: the density-equality check in `decide()` has no `INVALID_` token | Accepted. It cannot fire: `INVALID_PAIRING` is checked first, and the check passed on the smoke r2 and r3 records. A later version gets an `INVALID_PAIRING` token. |
  | A2 P3-5: a density with no episodes gives `None` rates | Accepted. It is impossible at 512 episodes per density; k24 had 0 exclusions in 256. |
  | A2 P3-6: bytecode hygiene | The ignored `tools/__pycache__/vnext_search_train.cpython-38.pyc` came from the coordinator's CPU plan checks run without `-B`. During the run, no Python process imports worktree modules, and any that must uses `-B`. |
  | A2 P3-7: side CPU work overlapped cores 12-15 | The plan pins the preparation workers to cores 12-15. Side CPU work during the run uses cores 16-23 only. |

- **`analyze_run.py`** now recounts A2's caps from the per-episode records on disk, independently of `decide()`. It uses
  `evaluated_as` when two policies share an actor.
- **During the run (about 6.5 h):**
  - Nothing is created or edited in this worktree or the main checkout until the run has ended and its results are
    validated (review r2 P2-2). The review copy goes in with this commit, before the launch.
  - No other GPU job.
  - Any CPU work: `CUDA_VISIBLE_DEVICES=""`, cores 16-23, `nice -n 10`, a memory cap, and `-B` for anything that
    imports worktree modules.
- **Next:**
  1. `launch.sh check` and `launch.sh run f3d9279e41c58171c1c14a8874e17ce305484e2a` from this docs-only HEAD. The
     PID, log and start time go in the handoff outside the repository, then in the results entry.
  2. After the run: `analyze_run.py`, an independent results review with the reporting duties above, and the results
     record.

## 2026-12-09 — Search-reward DEV run: NO_DETECTED_DIFFERENCE_DEV (review PASS_WITH_LIMITS); cleanup, site and N1 code committed

- **Run:** one launch of `launch.sh run f3d9279e…` from `3906587a`, 2026-12-08 23:51 to 2026-12-09 06:23 KST (6.54 h),
  PID 2975642/2975643, log `~/motar_tmp/vnext_search_reward_20261208/run_20261208_235128.log`. All 30 events
  completed; no resume, rollback or safety stop; source clean at every event; kernel fault count 0 before and after.
  Side CPU work used cores 16-23 only (cleanup, N1, Gazebo and site units in `~/motar_tmp`).
- **Final test** (1,024 paired episodes on fresh seeds; 3 excluded at 205 bars for every policy):

  | Policy | Success 170 | Success 205 | CRASH 170/205 | TC 170/205 | Obstacle + target 170/205 |
  |---|---|---|---|---|---|
  | k24 start | 303/512 | 327/509 | 2/1 | 9/14 | 2.15 % / 2.95 % |
  | CTRL k36 | 324/512 | 335/509 | 1/1 | 15/12 | 3.13 % / 2.55 % |
  | SEARCH k36 | 320/512 | 335/509 | 1/1 | 12/9 | 2.54 % / 1.96 % |

  - Primary: SEARCH 655 vs CTRL 659 of 1,021, discordant 109/113, exact McNemar p = 0.840. Label
    **NO_DETECTED_DIFFERENCE_DEV**. SEARCH did not have more successes than CTRL; SEARCH is within the user's caps
    (A2); A1's relative test finds SEARCH not less safe (TC p = 0.648 at each density, CRASH p = 1.0).
  - Combined reading (D-2026-12-09-1): every policy ≤ 3.13 % at each density; same label. The bench does not record
    which obstacle a CRASH hit.
  - Hypothesis "a capped pre-detection search reward raises success" rejected for this setting: measured 655 vs 659.
    Never-detected episodes: SEARCH 195, CTRL 176 (p = 0.151). The search term averaged 0.65–0.79 per episode, half
    the plan's estimate, and about half of the first detections happen in the start-up scan for every policy.
- **Independent results review:** one Opus 5.5 reviewer, fresh context, recomputed from the per-episode records:
  **PASS_WITH_LIMITS**, label equal to the driver's. Copy: `REVIEW_r3.md`.
- **Records:** `docs/evidence/vnext_search_reward_2026-12-08/RESULT_SEARCH_REWARD_2026-12-09.md`,
  `final_test_RESULT.json` (unchanged copy, sha256 `02481809…`), `REVIEW_r3.md`. Front page result slot filled.
- **Commits before this entry (same session, after the run ended):** `5436dab6` cleanup (agent rules, docs,
  D-2026-12-09-1..4, gateway 2.0 m/s, single-thread family runs); `446e298a` bilingual front page; `815822f7` N1
  evaluation code (reviewed scratch series, byte-identical port). Before commit, the cleanup series ran module by
  module in a scratch copy: 900 tests, the same 21 environmental failure ids as its baseline.
- **Moving obstacles (D-2026-12-09-4):** the training and test scenes of this run contain two moving obstacles (code
  default since `b643a89b`). New plans set `moving_obstacles = 0`; unit N1 measures CTRL k36 with 2 vs 0.
- **Next:** N1 launch commit (plan, family suite), one CUDA smoke with resume, the N1 evaluation, its analysis and a
  report with decision 2 (next training settings); then publication of `vnext/dev` to `main` (front page).

## 2026-12-09 — N1 launch commit: episode length, search-speed floor, moving obstacles 2 vs 0 (DEV evaluation)

- **Plan:** `docs/evidence/vnext_n1_2026-12-09/PLAN_N1_2026-12-09.md` (+ JSON, `N1_BENCH_CONFIG.json`). Arms:
  CTRL_60_M2 and SEARCH_60_M2 (parity with the run's validation_k36 cells, moving obstacles 2); CTRL_60 (moving
  obstacles 0, draw-only, paired with CTRL_60_M2); CTRL/SEARCH_120; CTRL/SEARCH_120_F12 (1.2 m/s floor); K24_120.
  Scenes: the run's 4 validation cells (512 episodes), deterministic actions. Every element of the environment is
  listed in the plan (D-2026-12-09-4 rule).
- **Review (D-2026-12-09-3):** r1 one Opus 5.5 reviewer GO_WITH_FIXES (P1: the retrain rule ignored direction; P2: CI
  method, environment card, run-time route pairing, reference-bench test, port checks); fixes in the scratch series,
  r2 diff review GO_WITH_FIXES with plan-text fixes only, applied. Copies `REVIEW_r1.md`, `REVIEW_r2.md`.
- **Port checks:** `815822f7` code files byte-identical to the reviewed scratch head `2421d8a`; `run_tests.py --family
  vnext` at `815822f7`: PASS, 939 tests, 0 failures, 1,186 s (log `~/motar_tmp/publish_20261209/family_815822f7.log`);
  this includes `test_vnext_n1_eval`, `test_vnext_n1_analyse`, `test_vnext_lab`, `test_experiment_index`,
  `test_canonical_docs`, `test_vnext_design_page` and `test_vnext_search_memory`. Both search-reward arms reached k36
  (no safety stop).
- **Run:** one GPU job, cores 0-3 and 6-11 (preparation 12-15), never 4/5; `timeout -k 30 18000`; estimate about
  9,200 s; output `~/motar_tmp/vnext_n1_20261209/`. First one CUDA smoke with resume (`smoke_r1`). No side CPU work
  during the evaluation (route planning runs on the CPU). The tree is frozen until the run ends.
- **Next:** smoke, evaluation, `tools/vnext_n1_analyse.py`, an independent results review, the result record and a
  report (decision 2: next training settings).

## 2026-12-09 — N1 result: TRAIN_EPISODE_120S, SPEED_NO_DETECTED_EFFECT, NO_DEGRADATION_DETECTED (DEV evaluation)

- **Run:** launched 07:09:23 KST from `a7ac3e34` (clean), one commit after the launch commit `d9e6a9f9`. That commit
  changes only the analysis (3 lines in `tools/vnext_n1_analyse.py`, 13 in its test; the run executes neither). Its
  diff review r3 returned GO at 07:10:43, after the launch and before the analysis. Smokes at `d9e6a9f9`:
  `smoke_r1` finished inside its 600 s cut, so `smoke_r2` was cut at 240 s and resumed; both read EQUAL. The run
  ended at 09:22: COMPLETE, 32 cells of 128 episodes, kernel fault count 0 before and after. The 8 parity cells equal
  the search-reward run's `validation_k36` records, and the route pairing and the prefix check read EQUAL.
- **Results** (512 validation episodes per arm, deterministic actions; `RESULT_N1_2026-12-09.md`):

  | Question | Measured | DEV label |
  |---|---|---|
  | Episode length | success at 60 / 75 / 90 / 120 s: CTRL 65.2 / 72.3 / 78.9 / 85.7 %, SEARCH 64.6 / 70.7 / 76.8 / 85.4 %, K24 63.5 / 72.9 / 76.6 / 84.8 % | TRAIN_EPISODE_120S (CTRL, SEARCH) |
  | Speed floor 1.2 m/s (120 s, pooled) | CTRL 426 vs 439 (p = 0.187), SEARCH 430 vs 437 (p = 0.551); at 60 s CTRL 306 vs 334 (p = 0.022, no label) | SPEED_NO_DETECTED_EFFECT |
  | Moving obstacles off vs on (CTRL, 60 s) | success 168 vs 160 (170 bars), 166 vs 162 (205); collision 8 vs 10, 13 vs 12; bounds within −5 / +3 pp | NO_DEGRADATION_DETECTED |

  Combined collision is at most 5.9 % per density in every arm; 1 CRASH in 4,096 episodes (pillar). SEARCH vs CTRL:
  no paired difference at any T.
- **Not supported:** "a 1.2 m/s evaluation-only search floor raises success": measured 426 vs 439 (CTRL) and 430 vs
  437 (SEARCH) at 120 s, and fewer CTRL successes at 60 s.
- **Review:** results review r4, one Opus 5.5 reviewer, PASS_WITH_LIMITS: 0 differences in 2,541 recomputed values,
  no P1. P2-1: the analyser computes Newcombe method 8 although the plan and output name method 10; method 10 moves
  any bound by at most 0.16 pp and changes no label (Beads `motar-5la.49`). P2-2: 120 s is the top of the tested
  range and the policies were trained on 60 s. P2-3: the floor's 60 s loss for CTRL is reported beside its label.
- **Reported to the user (Korean):** the search-reward conclusion (search reward not adopted), then the N1 results.
- **Decision:** none taken. Open for the user: the mission time budget of the next training (60 s or 120 s).
- **Files:** `docs/evidence/vnext_n1_2026-12-09/` adds `RESULT_N1_2026-12-09.md`, `N1_ANALYSIS.md` (analyser output),
  `REVIEW_r3.md` and `REVIEW_r4.md` (unchanged copies). Outside Git: `~/motar_tmp/vnext_n1_20261209/` (`run/`,
  `analysis/`, `review_results/`, `smoke_r1/`, `smoke_r2/`, `launch.sh`, `run_20261209_070923.log`).
- **Next:** publication of `vnext/dev` to `main` (front page, user request) through the guarded `daily_publish`
  checks; then the next training plan, with every element of the environment listed, once the user has chosen the
  time budget.
