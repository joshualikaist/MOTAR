# Independent route-repair review r0 — HOLD

Reviewer: Codex delegated read-only reviewer `/root/route_review`; inherited model, exact model identifier unavailable. Scope: immutable `route_review_input_r0`, not subsequently edited working source. Candidate `moving_target.py` SHA-256 `8e4f3d6ad686d1b90a6ff19348dfb04d4acbea56df059be7d2cffc1e56183e72`; all 28 manifest entries independently verified.

## P1 — Continuation acceptance proves raster reach, not an executable continuation

`motar_vnext/moving_target.py:437–446` accepts an exit whenever its forward connected component contains any cell at the minimum leg distance. The next search additionally requires a free 3×3 neighbourhood (`567–568`), acceptable reversal/corner speed (`594–608`), and another accepted exit (`599–602`). Thus the acceptance predicate omits conditions that can eliminate every outgoing leg. An ordinarily appended leg uses only this proxy (`746–748`); the stronger actual-next-leg check applies only to replacement candidates (`761–763`). When extension later fails near the braking reserve, the episode aborts immediately (`798–809`). The repair therefore does not establish the required zero route failures over a 60 s episode.

Independent deterministic counterexample in `corridor.py`/`corridor.json`: a locally wide start bay in a long narrow free corridor, default configuration, speed 1 m/s, heading +x, seed 5. Start is route-safe **and has a free 3×3 neighbourhood**. `_exit_ok` returns true, but 12 continuing searches return **0 legs**, with 472 `goal_tight` and 5,672 `goal_repeat` rejections. The paired open-space control accepts **12/12** with the same start, heading, speed and seed. This isolates a real inconsistency in the continuation predicate; it does not claim to identify the sole cause of the separate seed-203 failure.

Concrete fix: share the actual outgoing-goal and corner-feasibility predicates with exit testing, and retain a certified outgoing leg/state before committing a goal. Backtrack unexecuted route while braking reserve remains; raster distance alone must not be labelled verified continuation. A bounded feasible route horizon/cycle is preferable to consuming the reserve on repeated infeasible continuations. Keep acceleration, velocity-heading and execution-clearance checks and the explicit failure policy.

External corroboration, not independently reproduced to completion here: `route/pilot_b205_s203_r0.json` records env 26 route failure at zero-based step 346 (34.6 s), 21,745 planner calls. That external record is not source-bound by its JSON alone. The independent counterexample above is bound to the reviewed manifest.

## P2 — Passing regressions do not exercise the required episode horizon

`tests/test_vnext_route_lookahead.py:73–85` and `100–111` stop after **30 × 0.1 = 3 s**, with 32 environments at each of two 205-bar seeds. They cover neither ≥200 complete 60 s episodes at each of 205 and 20 bars nor sustained replenishment near the reserve. Seed 202 checks support clearance only at its final sampled position; seed 101 has an explicit velocity-direction check, seed 202 does not. All six supplied tests pass on this candidate, including the positive/negative pocket and planner-equivalence controls. They are non-vacuous in their stated short scope, but cannot serve as the acceptance gate.

Concrete fix: keep these quick regressions, add the exit-valid/no-outgoing-leg counterexample with its open-space positive control, and separately run a frozen-source acceptance harness for ≥200 episodes ×60 s at each density. Record actual displacement velocity acceleration and heading change, swept support clearance/contact, route failures and route-end stationary fallback throughout every episode. Preserve the known seed-203 failure as a regression after repairing it. Count completed episodes explicitly; a timeout or aborted cohort is incomplete.

## Validation and limits

- Manifest: 28/28 exact matches. Supplied tests: 6 run, 0 failures, 0 errors.
- Independent seed-203 replay: 32 environments, 205 bars, requested 600 steps, CPU10/nice10, one Torch/BLAS thread, CUDA hidden, `PYTHONNOUSERSITE=1`, 8 GiB virtual-memory cap, timeout120 s. Exit124: **TIMEOUT/incomplete**. Last durable checkpoint: 301 completed steps (30.1 s), 16,742 planning calls. It contains no observed route exception; no 60 s success is inferred. Checkpoint maxima: actual vector acceleration 0.848450 m/s²; velocity-direction change 40.535507°/s. These describe that prefix only. No support-contact metric was independently recorded for this replay.
- Kernel crash-pattern count before and after: 0→0. Wall duration is operational metadata, not a planner-performance result; concurrent host CPU jobs were visible.
- Loops/searches are finitely capped; no unbounded loop found. Execution certificate continues to fail explicitly, without a route-end stationary fallback. Bounded termination can still be a route failure, as P1 describes.
- Cached A* duplicates planner implementation and private neighbour ordering. Current equivalence controls pass; future changes should share implementation or retain strict differential tests to prevent drift.
- Full ≥200×60 s qualification for either density: **NOT_TESTED by this review**. Overall verdict **HOLD**, with P1/P2 open. No performance GO, TM-v2 adoption, diversity/ETH qualification, teacher qualification, GPU or Isaac claim.

Usage: inherited helper observation was user-reported 100% in a newly confirmed five-hour quota window, observed `2026-12-02T03:31:41.653412+00:00`, `LAST_OBSERVED_NOT_LIVE`. No live remaining quota or wall-clock deadline inferred.

**Git Traceability:** inspected worktree `MOTAR-vnext`, branch `vnext/dev`; root session base `75f6caf731e3f8832f7395968739759eada8a648`; observed working HEAD `3dfb2d69546e06395df1c651da581b5eea943bca` (concurrent root work). New Commit SHA: NONE, read-only review. Changed files: only this external audit directory. Tests: as above. Working tree observed dirty: `motar_vnext/moving_target.py`, `tests/test_vnext_route_lookahead.py`, `tools/vnext_wm0_factorial_analyse.py`; reviewer did not alter them. Remote Push NO; Main Merge NO. Raw/Checkpoint Integrity: no existing source/raw/checkpoint bytes edited; immutable input hashes verified, external prior failures preserved. No owned process remains running.
