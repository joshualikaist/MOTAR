# Independent transactional future-tail source review r0

Reviewer: delegated Codex agent `/root/transaction_source_review`; exact model identifier UNKNOWN (not exposed to reviewer). Branch `vnext/dev`; base/HEAD `0171bb346a99022cc97067461d9c1bad572f6015`. Read-only review of the actual uncommitted source/test diff and committed `docs/plans/prereg_vnext_route_cpu_v1_2026-12-02.md`. Reviewer writes only this audit directory.

Usage state inherited from root helper: user explicitly reported95% remaining at2026-12-02T05:43:57.134184+00:00, phase WORK, LAST_OBSERVED_NOT_LIVE. This is a historical observation; live usage UNKNOWN. No quota inference from time, no GPU, training, checkpoint, push or merge action.

## Verdict at r0

**LIMITED_VALIDITY: nine independent bounded controls PASS; paired old-source negative regression established.** This is a source/control review, not route qualification. No P1 or confirmed default-configuration P2 was found in these controls. A known-invalid route compilation exception has an unresolved robustness concern below. Full14cell/448episode plan is NOT_RUN for this candidate and the previous full gate remains FAIL/INCOMPLETE. Root reports the current candidate DEV203 attempt timed out180s without metrics; no positive replay claim is made here.

## Actual code reviewed

- `motar_vnext/moving_target.py`: SHA256 `e62bc683dcf65c8819a8ab7d62485e58613fcd0e38040ccfaaa6daefd1da719c`.
- `tests/test_vnext_route_lookahead.py`: SHA256 `33eff1020093f0e049c57ea9cd7de62c2e0abe77ad725de0bbc1947ada462341`.
- Committed v1 preregistration: SHA256 `a596aa86238ff0b1c0eeb55400cbae39b6284db3fc27bf686850d248de6ecff1`.

The search retains1ordinary append and at most12goal searches per retained-prefix root, with at most3roots: <=37 `_plan_from` calls per `_extend_once`. The depth limit is `back+2`; each node samples at most2children. Production `_plan_from` retains its existing bounded goal/A* limits and consumes the existing RNG; no RNG rewind is introduced. This proves a finite sampled search, not existence or absence of a viable route.

Trial compilation restores the original raw route, all compiled route buffers and `routes` before yielding or calling the planner again. Accepted replacements require positive physical fillet-horizon gain. No short suffix is accepted merely because it has a continuation. Full-path history still rejects previous states, normalizes signed zero, remains bounded128entries, seeds on reset and rebases after actual prefix trimming. `tail_backtracks` now counts accepted suffix replacements that also grow the horizon.

The prefix guard compares all completed primitives and the current primitive origin, cumulative offset, curvature and tangent. The current primitive endpoint may move ahead of `s`; this permits valid straight extension while retaining all already traversed geometry. The old carrot point and braking-cap checks remain active.

## Independent execution

Executed only after root confirmed idle host; CPU10, nice10, CUDA hidden, OMP/MKL/OpenBLAS threads1, VM cap8GiB, timeout60s with kill-after5s, `/home/fair/miniconda3/envs/aerialgym/bin/python -B`. Both owned processes ended before root launched its next trace. These subsecond controls are not timing evidence.

`test_independent.py`:9tests PASS,0.086s, log `current.log`:

1. Exhaustion restores18route/physical tensors plus raw route, leg list, accepted history and sticky-failure map. Every planner call sees the complete original snapshot;1..37calls asserted.
2. Multi-leg future-only replacement genuinely grows horizon, records one replacement and one route acceptance, with original snapshot visible to every planner call.
3. Current straight endpoint can move ahead while current carrot remains unchanged (positive).
4. Equal current crossing point and equal current tangent cannot erase a different already executed loop (negative). The adversarial route reflects the completed loop and rejoins the same straight at the same arc coordinate; it is deliberately a valid point/tangent coincidence.
5. Altered current tangent is rejected and state restored. Despite the test method's `or_curvature` wording, this fixture mutates tangent only; curvature is covered by static guard inspection, not a separate injected mutation in r0.
6. Low speed cap rejects and rolls back; same valid candidate without the low cap is accepted (paired control).
7. Previously seen growing full route rejects; signed zero has the same key; fresh extension accepts (paired control).
8. Successful physical trim preserves carrot/remainder and route count while rebasing history; subsequent genuine lap extension accepts and history stays128entries.
9. Reset seeds history from the new initial route and resets growth/replacement counters.

Paired exact old0171 moving_target bytes:6PASS,3expectedFAIL, log `old.log`. The same fixtures detect old source accepting a reflected executed loop as growth, accepting a horizon-shrinking dead end as `backtrack`, and returning `backtrack` instead of genuine multi-leg `growth`. The old module's `__file__` is bound to the worktree source path only so its unchanged path-relative planner dependency resolves correctly. `old_moving_target.py` itself contains exact git-show bytes. Initial old harness path resolution failed before exercise; preserved as `old_harness_error.log`, not counted as a source regression.

## Open robustness concern and limits

`_load_route` writes `_raw` before validating compiled primitive count and reversal. In direct append acceptance, a known-invalid compilation exception can escape without rollback; in the new DFS `finally` restores state but the exception still aborts the whole sampled search instead of rejecting just that invalid branch. This is a static finding; r0 has not established default-scene reachability and does not manufacture an observed failure. A narrow follow-up should transactionally restore direct-append state and distinguish known candidate-invalid compilation conditions from unexpected exceptions. Do not blanket-catch every RuntimeError or waive the final full-matrix criteria.

The raw tangent equality treats equivalent ±pi representations as different. Existing retained raw prefixes recompile deterministically, so r0 has not shown this causes the DEV timeout. Comparing wrapped angular differences would be a conservative representation fix if needed. No evidence here permits weakening preservation of executed geometry.

The focused controls do not recompute actual kinematic/contact metrics or establish600step continuation for seed203, other seeds, or the required448episodes. Actual planner sampling, route viability, speed/heading/contact criteria, raw-data review, new immutable source/plan bindings and the complete matrix remain necessary before a PASS.

**Git Traceability:** Branch `vnext/dev`; Base SHA/HEAD `0171bb346a99022cc97067461d9c1bad572f6015`; New Commit SHA NONE; Changed Files only reviewer-owned external audit files; Tests9PASS plus old paired3expectedFAIL/6PASS; Working Tree root-owned modifications to `motar_vnext/moving_target.py` and `tests/test_vnext_route_lookahead.py`; Remote Push NO; Main Merge NO; Raw/Checkpoint Integrity unchanged by reviewer.
