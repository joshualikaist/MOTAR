# Bounded diagnosis of full-geometry seed203 route failure

Status: **original cohort FAIL preserved; cause narrowed; no qualification or repair verdict**. Read-only diagnosis of frozen `route_full_v1/source` (moving-target SHA-256 `7298b5924d53e3959dc30bdb3dd8469ce03a7d385fdf4a58e000a2d636feb553`), source commit74041a86. Reviewer: delegated Codex `/root/r4_review_resume`, inherited model; exact model identifier unavailable.

## Exact reproduction

The actual EXECUTION record has five complete205-bar cells, the203 cell failed, and eight cells NOT_RUN_AFTER_FAILURE. This diagnosis does not pool passing cells or change that FAIL.

One32-environment seed203/205-bar replay used the actual benchmark post-route initialization, including both moving obstacles. Instrumentation recorded only env26 planner/extension decisions and did not consume RNG. It reproduced339 complete steps and the exact exception on attempted step340. **Every stored position in all32 environments matches the original340-frame NPZ prefix exactly, maximum difference0.0; total planner calls25762 matches the original.** Failed numeric state, route, geometry, tensors and global RNG were preserved in `failed_state.pkl`; positions in `reproduction_positions.npz`. See `REPRODUCTION.json`.

At failure, env26 is at `[-16.09683037,-9.00130367,1.5]`, path coordinate13.56517124m, path speed0.62144703m/s. Remaining route4.202132225m has fallen below its4.246866111m reserve. The explicit failure occurs before motion of the next step; the preserved original prefix reports no contact or motion-limit violations. None of this establishes safety beyond the failed prefix.

## Immediate failure: replacement would alter already executed geometry

At step340,64 extension attempts generated121 candidate routes. **All121 fail the existing `same` current-position preservation check**;10 also fail the current-speed-cap check. The624 goal-planning calls returned401 accepted legs, so “no leg could be sampled anywhere” is rejected as the immediate explanation. Accepted local legs can still form a replacement whose fillet changes the target's already executed primitive. Such replacements must remain rejected; loosening the current-point or cap guard would change executed motion and invalidate the chronology/physical contract.

The current raw route has four goal legs:

1. `[-6.875,-8.125] → [-9.625,-11.875]`
2. `[-9.625,-11.875] → [-12.375,-9.375]`
3. `[-12.375,-9.375] → [-12.625,-7.625] → [-14.875,-7.625] → [-16.375,-9.125]`
4. `[-16.375,-9.125] → [-14.125,-12.625]`

The target has approached the third leg's final corner. Replacing the last1..3 legs can therefore alter its current fillet. The fallback horizon was allowed to erode until the search's available replacements could no longer preserve the executed path.

Step340 goal-draw rejection counts include5156 `goal_pocket`,123905 `goal_repeat`,236 forward-region fallbacks,44 call caps and4 hard-corner rejections. These describe bounded sampled search, not an exhaustive proof that no feasible route exists in the scene. The room and exit predicates remain necessary topology tests; they do not certify a continuing route or a viable cycle.

## Earlier enabling defect: relative growth can revisit a seen future suffix

`_extend_once` accepts `growth` even when `seen=True`; it records history only for backtracks. A shorter backtrack followed by return to an earlier longer suffix can therefore receive another growth credit. Relative gain against the immediately preceding shorter route does not demonstrate new future horizon.

Trace totals:293 extension calls,47 accepted growths,67 accepted backtracks,179 false returns. Among114 accepted candidates,25 have both `growth=True` and `seen=True`. One last-three-leg hash `f7f14734…` is accepted24 times. Twenty of those have four candidate legs and exactly19.47608185m resulting fillet length; four have five legs and23.82281876m. The four-versus-five distinction also shows why a last-three-leg identity is insufficient to characterize the full candidate. The repeated four-leg suffix/length over many steps supports future-route churn while physical motion consumes the reserve; the exact full raw candidate was not logged at every decision, so this report does not claim all repeated tail hashes are identical complete routes.

Source-level defect and trace support a narrow repair: fingerprint the **complete combined raw route**, record every accepted state, and reject a repeated full state even when its gain relative to the immediately prior shortened route is positive. Seed history from reset. Reset history only after successful completed-leg trimming establishes physical prefix progress; failed rollback must not clear it. Complete-route identity permits genuine appended closed-loop growth because the stored prefix grows, unlike a last-three-leg identity. Use bounded/digest storage. Preserve all physical limits, geometry checks, current-point/cap guards and explicit failure behavior.

This repair addresses the demonstrated cycle/progress loophole. It is not proof that the scene has a viable continuing route or that the full cohort will pass. Increasing the attempt budget alone is unsupported by this diagnosis.

## Failed-state probe and practical limit

A separate short single-environment probe reconstructed the exact frozen failed state and RNG. Baseline and a private full-raw no-cycle function each received eight extension calls. Both returned0 accepted extensions, all14 candidate routes failed current-point preservation, each used734 planner calls, and both retained the exact raw route and current point. See `FAILED_STATE_PROBE.json` and `private_modified_extend_once.py`.

Thus a history fix cannot retroactively rescue this already committed state by itself. Its value must be tested prospectively from reset, where it may prevent earlier future-route churn. The probe does not test the root's production patch, which was implemented separately, and is not a qualification run.

## Evidence, bounds and traceability

- `events.jsonl`: each env26 extension's outcome, reserve, remainder and counters.
- `plans.jsonl`: env26 goal searches, accepted points and rejection deltas.
- `decisions.jsonl`: exact acceptance locals, including current-point/cap/growth/history checks.
- `TRACE_SUMMARY.json`, `REPRODUCTION.json`, `FAILED_STATE_PROBE.json`: compact derived records.
- `INPUT_BEFORE.json` / `INPUT_AFTER.json`: original EXECUTION, failed JSON/NPZ and all frozen Python source hashes; all unchanged.
- Initial instrumentation attempt failed before simulation because Python3.8 lacks `ast.unparse`; that script/log are preserved. `reproduce_r1.py` uses supported AST source extraction and is the successful exact reproduction.

Exact replay: CPU8, nice10, CUDA hidden, one Torch/BLAS thread,8GiB VM, timeout180s with5s kill grace; completed in128.24s (diagnostic metadata, no performance claim). Separate failed-state probe: same caps, timeout60s,6.76s combined diagnostic time. Its launch preceded the root's request for no further probe; it had completed when that message was handled. No additional compute started afterward. Kernel crash-pattern count0→0. No owned process remains running.

Usage inherits the root's latest user-reported50% observation, LAST_OBSERVED_NOT_LIVE. No current quota or deadline inferred from duration.

**Git Traceability:** Branch `vnext/dev`; frozen source commit74041a86; New Commit SHA NONE; Changed Files only own external `diagnose_route203/`. Tests: exact-prefix reproduction and failed-state bounded controls above. Working Tree contains root-owned subsequent candidate patch, not changed by reviewer. Remote Push NO; Main Merge NO. Raw/Checkpoint Integrity: original cohort/source/raw/checkpoint bytes unchanged and hash-verified before/after. Original FAIL remains FAIL.
