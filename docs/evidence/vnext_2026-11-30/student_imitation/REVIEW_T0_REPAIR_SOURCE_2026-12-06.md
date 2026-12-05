# Independent actual-source T0 repair review — 2026-12-06

Reviewer: `/root/t0_repair_review`; model UNKNOWN (not exposed); usage USAGE_UNKNOWN. Scope is the approved DEV repair unit on `/home/fair/workspaces/aerial_gym_ws/src/MOTAR-vnext`, branch `vnext/dev`, base `5427935dd0be62b5545e51704955021d9f2caa6a`. Source producer and reviewer are separate agents. This reviewer changed no repository source, run output, old evidence or checkpoint; no GPU/training/commit/push/merge.

**Verdict: GO, limited to this DEV repair unit and source/CPU controls.** No implementation P1/P2 identified. This does not qualify the expert, approve training or establish repaired closed-loop performance. The new DEV launch plan requires its own prelaunch inspection.

## Source findings

- `PrivilegedTeacher.act` now supplies `pipe.modes.confirmed & alive` to the private core while retaining `used_gt` from GTView as `TeacherOutput.known`. The core already constrains its known/latch/trailing logic to OBSERVE/FINAL, so SEARCH/CONFIRM and dead behavior do not gain GT privilege. T0 receives measured p/v and zero acceleration from GTView, gains the same confirmation-dependent approach/latch eligibility, and retains known=false.
- Both pipeline command implementations continue to substitute GT p/v and zero sigma only under oracle teacher_known, confirmed state and OBSERVE/FINAL. T0 therefore retains measured target state and measured covariance in teacher F. The private teacher latch is published as the executed d_latch and never assigned to the student's ModeMachine latch or actor input.
- CPU and batched direct teacher entry points forward the configured allowed GT modes to GTView. The CPU constructor binds the explicit config; the batched configured teacher extension is exercised by the regression test. The no-GT empty tuple therefore reaches the view rather than silently defaulting to OBSERVE/FINAL.
- per_env now preserves bench's existing latched_steps vector. This introduces no new success predicate or controller rule.
- For canonical T, old core known equals OBSERVE/FINAL & used_gt; default used_gt equals OBSERVE/FINAL & confirmation & alive. New core known equals OBSERVE/FINAL & confirmation & alive, hence identical. Selected target p/v/acc and returned known are also identical. The independent actual-call comparison below supports bit identity within its fixed fixtures.

## Independently executed controls

Root authorized CPU13, nice10, CUDA hidden, PYTHONNOUSERSITE=1, one OMP/OpenBLAS/MKL thread, VM8GiB, timeout300s with kill-after5s. Full saved kernel journals before/after are byte-identical and contain zero specified faults. No CUDA operation was performed.

- Current regression file: 7 tests PASS in 0.713s. These exercise measured latch positive, fresh unconfirmed/no-detection/clipped/dead negatives, confirmation-loss release, GT p/v/acc twins with positive T response, actual CPU/batched requesters -> command -> executed d_latch -> real OutcomeTracker positive SUCCESS at ten steps plus negative no-hold cases, measured covariance versus actual-GT zero sigma, and both direct teacher entry points. The requester's teacher execution also asserts the student latch remains false.
- Reviewer script `approach_review.py`: 46 assertions PASS. Independent pre-latch moving-target fixtures for both pipeline classes show a nonzero measured trailing-approach effect versus radial-only control and a nonzero response to changed measured target position. Under combined GT p/v/acc perturbation, T0 v_des/yaw/actions/priv/override/latch/known, teacher filter v_des/target p/v/sigma/active/final flags and executed command remain exactly equal. Positive T controls change both request and filter target state, with actual-GT known=true and zero sigma. Both T0 cases have nonzero measured sigma and private student latch=false.

The new regression is not vacuous: each rejection family has the favorable measured latch/hold positive, positive T responds to target privilege, measured approach responds to its intended input, and covariance is explicitly nonzero in T0. Reverting confirmed to used_gt must break measured latch/hold/approach positives; the independent executed-baseline/mutant controls below confirm the intended catches.

## Limits

Fixed-state requester and command tests deliberately replace reach/subgoal construction and pass through F to inspect its input. They validate source wiring, uncertainty selection and the real outcome hold predicate, not closed-loop tracking, R6 geometry, sensor sufficiency or GPU performance. The independent pre-latch test is similarly synthetic. T0 retains GT map privilege. Existing T0 negative results remain unchanged and cannot establish essential GT; repaired DEV outcomes will be new evidence. This review attests no literal Opus condition.

Artifacts: this directory's APPROACH_RESULT.json, UNIT_TEST.log, approach_review.py, approach_stderr.log, RECEIPT.json and full KERNEL_BEFORE/AFTER.log. Receipt binds the reviewed five source/test files by SHA-256.

## Independent frozen-source replay and mutations

The frozen teacher module was loaded from `/home/fair/motar_tmp/vnext_student_20261205/pin_033f5aa6/motar_vnext/imitation/teacher.py` with its import spec registered in sys.modules. Both old and current real teacher/core/GTView classes used identical actual pipeline state and fixed reach/subgoal fixtures. Canonical default GT modes were retained.

- 512 cases cover every mode and all combinations of confirmation, alive, current detection, clipping, trailing approach and initial private latch. Another48 calls cover four stateful sequences through SEARCH, CONFIRM, OBSERVE, FINAL, missing detection/clipping, confirmation loss, death/revival, RE_SEARCH and HOLD, plus actual reset. All8 TeacherOutput fields are exactly torch.equal:4,480 field comparisons, including30 calls with a nonzero private latch. Private latch state also matches. This is actual frozen/current wrapper execution, not a detached restatement of the boolean identity.
- Current7-test suite passes. Replacing only the current act method with the actual frozen wrapper produces5 expected assertion failures: measured latch positive, positive re-engagement case, pre-latch approach, and both requester/command hold positives. No errors occur; GT twins/positive T, filter selection and direct forwarding controls remain passing. The negative rejection subcases also remain valid. This isolates the old confirmation/provenance coupling while preserving current direct-entry forwarding.
- An external in-memory mutant incorrectly returns confirmed tracking eligibility as known instead of actual used_gt. The suite produces12 assertion failures and no errors, including T0 covariance/target selection checks in both pipeline classes. Thus the suite detects a tempting repair that would leak GT into F. Source files were never mutated.
- First reviewer harness attempt stopped on a matching assertion because unittest includes subtest parameters in a test ID. The selector was corrected from suffix equality to substring matching; this was a reviewer harness issue, not a production/test failure. Original stderr is preserved as equivalence_attempt1_stderr.log. Re-execution passes all intended audit assertions.

The bounded runs used the same authorized caps and core13. All six full saved kernel snapshots from approach/unit and both equivalence attempts are byte-identical with fault count0. Final source/frozen-source/script/log/JSON SHA bindings are in FINAL_RECEIPT.json. Script and detailed test logs are retained alongside EQUIVALENCE_BASELINE_RESULT.json.

## Git Traceability

Branch vnext/dev; base5427935dd0be62b5545e51704955021d9f2caa6a; new commit NONE by reviewer; changed repository files NONE by reviewer; tests as above; source producer's five changed/untracked source/test paths remain outside review ownership. Remote Push NO; Main Merge NO; old raw/checkpoint integrity preserved (not written or loaded).
