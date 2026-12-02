# Independent transactional future-tail source review r1

Reviewer: delegated Codex `/root/transaction_source_review`; exact model identifier UNKNOWN (not exposed). Actual worktree `MOTAR-vnext`, branch `vnext/dev`, base/HEAD `0171bb346a99022cc97067461d9c1bad572f6015`. Reviewer owns only external `source_review_r0/`; no tracked source, old evidence or checkpoint edits.

**Verdict: PASS for bounded source/control review. No open P1/P2 finding in the reviewed scope. This is a launch prerequisite, not route qualification.** The final full14cell/448episode cohort is NOT_RUN. The historical route gate remains FAIL/INCOMPLETE. Root's DEV203 result is separate development evidence; this reviewer has not audited its raw physical metrics and makes no qualification claim from it.

Shared usage is inherited: last explicit user95% remaining observation2026-12-02T05:43:57.134184+00:00, WORK, LAST_OBSERVED_NOT_LIVE. Current/live usage UNKNOWN; no elapsed-time quota inference. No GPU/training/push/merge action.

## Exact reviewed bytes

- `motar_vnext/moving_target.py`: SHA256 `0136d20a8bd4fec3ff3d59edf44f7684611295bd5ac6b37617b72d859571db34`.
- `tests/test_vnext_route_lookahead.py`: SHA256 `33eff1020093f0e049c57ea9cd7de62c2e0abe77ad725de0bbc1947ada462341`.
- Committed v1 preregistration `docs/plans/prereg_vnext_route_cpu_v1_2026-12-02.md`: SHA256 `a596aa86238ff0b1c0eeb55400cbae39b6284db3fc27bf686850d248de6ecff1`.
- Scope also includes the final actual diff from0171 and source implementation of `_load_route`, `_trim_route`, `_path_at`, `_speed_at`, `_extend_routes`, reset and history.

A new immutable plan amendment and frozen committed source/runner/driver bindings are still required before the complete qualification rerun; this report does not amend the old preregistration or measured failures.

## What r1 resolves

The final source explicitly recognizes initial rest only when `s==0`, `path_speed==0` and every reported velocity component is zero. No primitive/heading has yet been traversed in that state, so a future route may choose its initial tangent. The separate current-point and speed-cap checks still apply. Any nonzero arc progress, path speed or velocity retains the entire completed-prefix/current-primitive guard. This is reset freedom; it does not allow changing already executed path geometry.

Tangent preservation now compares wrapped angular differences. Equivalent ±pi/2pi representations no longer falsely reject the same primitive. Completed origins, cumulative lengths and curvature retain the same tolerance. Future straight endpoints may still move ahead of the current arc coordinate.

Known candidate-invalid compilation messages are precisely limited to primitive-buffer exhaustion/degeneracy and infeasible reversal. The direct-candidate path restores the original installed route and route counter before rejecting either message. Other exceptions propagate after rollback; the DFS trial compilation restores in `finally`. This resolves r0's static direct-append inconsistency concern without swallowing unexpected faults. An unexpected failure while restoring the original route itself is not intentionally hidden.

The search remains finite:1ordinary append +<=12goal draws per root for<=3backtracking roots, <=37calls to `_plan_from` per `_extend_once`. Each goal search keeps its existing goal/A* bounds. A yielded but rejected growing candidate can still explore bounded descendants; a complete accepted candidate must preserve point/prefix/cap, be unseen and increase physical fillet horizon. No intermediate short route is visible to later planner calls or committed as the route. RNG consumption is intentionally not rewound.

## Independent controls

Final exact r1 harness `test_independent.py`, `current.log`: **12tests PASS,0.125s**. CPU10/nice10, CUDA hidden, OMP/MKL/OpenBLAS1thread, VM<=8GiB, timeout60s/kill5s, aerialgym Python with `PYTHONNOUSERSITE=1` and `-B`. Root confirmed idle host before the reviewer process; all reviewer CPU processes ended before root's focused suite. Duration is diagnostic only.

The original9controls remain: transactional multi-leg growth positive; short/exhausted branch full rollback and <=37planner calls; valid future straight endpoint change; reflected completed-loop crossing rejection despite equal point and equal current tangent; current-primitive preservation; cap rejection paired with valid acceptance; seen full-path/signed-zero rejection paired with fresh growth; valid repeated lap/history128bound/physical trim rebase; reset history/counter behavior. Planner callbacks compare18route/physical tensors plus raw/legs/history/failure map against the original installed snapshot during candidate search.

The current-primitive control is strengthened at nonzero`s=2`: independent injected tangent2e-5, curvature2e-5 and origin5e-5 changes each remain within the old current-point1e-4tolerance for the canonical ordinary append, yet are rejected and the full state is restored. Thus matching the current point does not bypass the prefix guard.

Three additional test methods cover these paired subcases:

- Initial-rest replacement with a changed initial heading is accepted; otherwise identical cases with nonzero`s`, nonzero`path_speed`, or nonzero`v` reject and fully restore. The`s=.001`case uses a small angular difference so its point difference remains below the old same-point threshold. This distinguishes the executed-prefix guard from the point check.
- A moving route with the same tangent represented modulo2pi accepts genuine growth and preserves the carrot.
- Actual configuration `max_route_pts=5` produces real primitive-buffer overflow; a separate actual180degree reversal produces the other exact known compile failure. Both reject locally and restore state when no valid branch exists; both still accept a later valid under-limit replacement. Unexpected RuntimeError injected after candidate installation propagates from both direct append and DFS trial paths, after full route/physical/history rollback.

The earlier r0 paired regression is preserved separately: exact0171 moving_target bytes yield6PASS/3expectedFAIL on its9fixtures, specifically accepting an altered executed loop, committing a short dead-end backtrack, and returning a short backtrack rather than multi-leg growth. It is not relabeled or overwritten by r1. r1 did not run a new old-source cohort.

One reviewer harness revision briefly asserted current-point preservation during every temporary `_load_route`, including deliberately short internal trial compilations. That assertion was invalid: those internal candidates need rollback, not acceptance. Its3subtest failures are preserved in `harness_assertion_error.log`. The corrected assertion applies to the canonical growing append; all candidate mutations still apply, rejection and full rollback remain asserted. The final12PASS is from the corrected harness. This was a harness error, not a production-source finding.

## Remaining limits

Bounded fixtures and static inspection do not prove arbitrary route viability or establish actual position-derived acceleration, heading, obstacle sweeps or complete600step performance. The exact full plan must still run all14cells/448episodes with new committed source/amendment, immutable raw outputs, before/after hashes and host checks, followed by independent measured-data review. Prior failure, timeout and provisional DEV folders must remain intact. No GPU, teacher, actor, full TM-v2 adoption or C1prime readiness follows from this source PASS.

**Git Traceability:** Branch `vnext/dev`; Base SHA/HEAD `0171bb346a99022cc97067461d9c1bad572f6015`; New Commit SHA NONE by reviewer; Changed Files only owned external audit files; Tests12PASS0.125s, prior paired old3expectedFAIL/6PASS preserved; Working Tree root-owned modifications to `motar_vnext/moving_target.py` and `tests/test_vnext_route_lookahead.py`; Remote Push NO; Main Merge NO; Raw/Checkpoint Integrity unchanged by reviewer.
