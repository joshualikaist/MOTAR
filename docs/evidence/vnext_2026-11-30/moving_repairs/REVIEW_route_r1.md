# Independent route-repair review r1 — FAIL / NO GO

Reviewer: Codex delegated read-only reviewer `/root/route_review`; inherited model, exact model identifier unavailable. Reviewed frozen `route_cohort_r3/src`, moving-target SHA-256 `dee16c24738fbeda4c19f15bec8afbbaaa67cac7ddfdc34853253decddc155c5`. All 30 PLAN source hashes and metric-runner hash match. Scope includes prospective PLAN, original cohort driver (preserved as `route_cohort_r3/driver_source_r0.py`), metric runner, completed outputs and regression tests. No source/raw/output modification or full cohort rerun.

## P1 — Point-safe target placement can make every reset goal unreachable

The planned 205-bar seed-104 cell fails at reset, env 18, before any simulated step. I independently reproduced the exact error on the frozen source. Seed 103 separately records the same reset failure for env 12. These are explicit route failures and violate the zero-route-failure criterion; additional passing cells cannot erase them.

Concrete seed-104 cause: start `[-3.747833251953125, 10.73782730102539]` passes `point_safe`, but its reachable raster component has only 66 cells. The farthest cell is 1.730477 m from the start; the farthest of its 28 acceptable 3×3 goal-anchor cells is 1.414056 m away. The sampled cruise speed is 1.201608 m/s, requiring a minimum leg displacement of 4.205629 m. Thus no eligible goal exists in that component. `_plan_from` draws the minimum-duration leg (`moving_target.py:450–451, 568–577`) and rejects disconnected goal anchors (`604–606`); reset retries with a relaxed corner floor (`915–923`), which cannot create reachable space. The source remains explicit/sticky on failure, as intended, but is not robust to its placed starts.

Concrete fix: admit target starts using the same route/continuation feasibility constraints, with bounded placement resampling that preserves obstacle count, hidden-start and existing scene contracts. Distinguish insufficient reachable space from unlucky goal sampling. If viability cannot be established, preserve the failure; do not silently drop failed environments/seeds, teleport after scoring starts, relax motion limits or add a stationary fallback. Add exact seed-103/104 layout regressions and rerun every originally planned seed against the next frozen source in a new folder.

Evidence: `checks.json` (independent reproduction/component distances), `output_inspection.json` (hash-bound original failures). Eleven focused tests pass despite this failure.

## P2 — The original cohort driver crashes while interpreting a valid failure record

`run_route_cohort.py:73–79` eagerly compares `realized_acc_max`/heading maximum to numeric limits even when `steps_done=0` and these fields are null. `driver.log` records `TypeError: '<=' not supported between instances of 'NoneType' and 'float'` at line 74. This prevents appending the failed cell, setting STOP and reaching final kernel/source checks or `EXECUTION.json`. Consequently, the configured fail-and-stop provenance is incomplete. No EXECUTION receipt existed at review time.

Concrete fix: classify reset errors, short runs, missing/non-finite metrics and parse/schema errors as failed cells before numeric checks; append their records and set STOP. Use exception-safe finalization to record all planned cells, already-running outcomes, not-run cells, source/runner/PLAN hashes and final kernel count, then return a failing exit code. Preserve this attempt unchanged and use a new output folder. Root has acknowledged a separate driver repair; that later driver is outside this review.

## Original r0 findings

- Specific P1 narrow-corridor mismatch: **FIXED**. `_goal_cells` shares the free-3×3 condition between goal selection and the continuation prefilter; the exact negative fixture and open-space positive control are now tested. `_exit_ok` truthfully describes itself as necessary, not sufficient for corner feasibility. Actual searches retain corner/turn/segment checks. No universal viability guarantee is inferred.
- Backtracking/growth: source now distinguishes geometric backtracking from route growth, rejects identical tails, records recent tail fingerprints and retries urgent failures up to the bounded attempt budget. Failure remains sticky until successful reset. No unbounded loop or stationary fallback found.
- Short regressions vs acceptance scope: the quick dense regressions remain 3 s, appropriately supplemented by a prospective 224 episodes/density ×60 s PLAN. That plan is adequate for the stated DEV gate, but this execution **fails**, rather than completing the original P2 acceptance requirement.

## Physical metrics and inclusion review

The metric runner independently certifies each executed position chord against support-inflated AABBs and strict admissible arena bounds. It checks both accepted and rejected certificate controls with non-zero counts. Conservative support is the 3-D half-diagonal, valid for any target orientation. Acceleration is the velocity-vector difference; heading uses velocity direction, not body yaw. Zero-velocity steps include every executed step after the initial state; near-end slow steps are separately recorded. Source failure exceptions prevent scoring a stationary fallback. These measures are meaningful for this kinematic target-only CPU scope.

I independently differentiated stored positions, rather than relying on reported velocities, for the two completed 205-bar cells:

| Seed | Complete episodes | Position-derived max acceleration (m/s²) | Position-derived max velocity heading (°/s) | Recorded swept checks / unsafe | Position-derived zero-speed steps |
|---|---:|---:|---:|---:|---:|
| 101 | 32 | 0.859265 | 40.555910 | 19,200 / 0 | 0 |
| 102 | 32 | 0.857193 | 40.573784 | 19,200 / 0 | 0 |

Reported velocity agrees with displacement-derived velocity within 1.35e-7 m/s. Both completed cells have 4 positive and 4 negative certificate controls and 600 steps, with all 32 environments represented. Recorded minimum support clearance is 0.750493 m / 0.739836 m respectively. The runner's clearance/slab code was reviewed; the complete support-slab calculation was not independently re-executed over the raw positions in this audit. There is no inference of contact safety from missing data: failed cells have zero swept checks and remain failures.

At inspection: only **64 complete 60 s episodes at 205 bars**; two other 32-environment cohorts fail at reset. No 20-bar output was present. Do not pool only the passing cells or claim ≥200/density completion. This review grants no latency/performance GO, TM-v2 adoption, ETH/diversity qualification, teacher qualification, GPU or Isaac claim.

## Validation and traceability

- Independent manifest verification 30/30; PLAN metric-runner hash matches.
- Focused tests: **11 PASS, 0 failures/errors**, including non-vacuous acceptance/rejection controls and sticky-failure recovery tests.
- Independent seed-104 reset reproduces the explicit failure and exposes its unreachable minimum-distance goals. No full cohort duplicated.
- CPU10/nice10, CUDA hidden, one Torch/BLAS thread, `PYTHONNOUSERSITE=1`, 8 GiB virtual-memory cap, timeout120 s; run exits 0. Kernel crash-pattern count **0→0**. No owned job remains running.
- Usage helper still contains the inherited user-reported 100% observation at `2026-12-02T03:31:41.653412+00:00`, `LAST_OBSERVED_NOT_LIVE`. No live quota or deadline inferred.

**Git Traceability:** worktree `MOTAR-vnext`, branch `vnext/dev`; root session base `75f6caf731e3f8832f7395968739759eada8a648`; reviewed snapshot source-base/observed working HEAD `01c222a0b63b9bfa325cbd121db7c31b9957c2f7`. New Commit SHA NONE: read-only review. Changed files: own external `route_review_r1/` only. Tests as above. Working tree observed dirty: `motar_vnext/moving_target.py`, `tests/test_vnext_route_lookahead.py`; reviewer did not edit them. Remote Push NO; Main Merge NO. Raw/Checkpoint Integrity: existing source/raw/checkpoint bytes unchanged, frozen source/runner and inspected raw hashes retained. Original r0 negative report is preserved.
