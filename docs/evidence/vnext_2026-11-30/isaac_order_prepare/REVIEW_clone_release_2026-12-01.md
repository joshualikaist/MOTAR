# Independent fixture repair and ordering release review

Reviewer: Codex fresh context `/root/launch_audit`, GPT-6 family, exact variant not exposed. Read-only actual source/diff/log/evidence audit, no tests or GPU run by reviewer. Only this external report and its JSON were written.

**Verdict: ACCEPT_FIXTURE_ONLY_REPAIR. No P1 finding. CONDITIONAL_ORDERING_RELEASE_READY after root's local preparation commit and immediate idle-host preflight. Full PUBLIC_CPU remains FAIL, not PASS.**

## Actual diff and why it is valid

The only tracked change observed is `tests/test_vnext_c1_prereqs.py`: `_launch()` now sets subprocess `cwd=str(root)`, plus a new positive/negative import-origin control. The production launcher, runtime, reward, outcomes, environment parameters, preregistration and pin table are unchanged. No old assertion or rejection case was removed.

The `_TempRoot` fixture deliberately copies the launcher into a temporary tree, supplies an empty `aerial_gym` package and C1 plan files, and symlinks the actual entry helper. Production `train_vnext_c.sh` exports PYTHONPATH to its own script root, then calls Python with `-c` to find `aerial_gym` without executing it. With `python -c`, the current directory is searched before PYTHONPATH. The old helper inherited the enclosing clone's cwd, so the positive fixture resolved the enclosing clone's package, correctly tripping the unchanged foreign-origin guard before otherwise-valid fixture behavior could complete.

Setting the helper's cwd to its intended fixture root exercises the valid in-tree package. Existing kind-binding tests still reject a mismatched filename/kind, wrong title, unrelated/amendment plan and C1 test-only switch; the positive C1 control checks its resolved settings/guard flags. The fallback test still rejects an unmentioned minibatch fallback and accepts/selects the named YAML only when the plan explicitly names both YAML and flag. The added test first accepts the same valid fixture, then deliberately runs its launcher from the real source tree and requires rc2, the foreign-origin diagnostic and the actual outside package path. Thus the fixture repair does not achieve success by bypassing the production guard or rejecting every input.

These are launcher `--preflight-only` tests, not a committed-C1 preregistration, full training-entry launch or GPU result. Their scope remains honest.

## Measured evidence inspected

The preserved full clean-clone PUBLIC_CPU run at exact2d844ee executed4946 tests in1437.611s, returned1:25 failures,16 errors,28 skipped,10 expected failures. Clean before/after, kernel0->0. It remains **FAIL**. Its raw log SHA256 is `9594981e85c9f6a6789c1da0caa2462ef21180e7d5ed7d3924a7e20fbf00fd9e`.

Independent raw-header comparison against all seven bound historical logs confirms exactly two of41 raw failure/error headers are absent from that historical union: the C1 launcher kind/fallback positive fixture failures. All seven historical log hashes match their comparison bindings. The classification is37 existing clean-clone baseline raw headers,2 historically observed BOIA3GB free-disk-floor errors and2 newly exposed C1 fixture-cwd failures. All23 non-C1 traceback source files independently match their actual `ab79944` Git bytes. This does not make those historical failures pass; it identifies their scope and excludes a newly observed executed-ordering-source failure in this run.

Focused preserved evidence reproduces both old helper failures2/2, then accepts both corrected-cwd fixture controls2/2. Independent direct origin controls reject foreign cwdrc2 and accept fixture cwdrc0. The actual repaired source suite log now ends **Ran27 tests in50.880s; OK**, including both original failures and the new valid/foreign-origin test. Root reports processrc0; the reviewer inspected the final log and bound its hash. No new full-suite run or all-green full-suite claim is needed to describe that specific repair.

## Ordering release scope

The frozen launch clone remains clean exactHEAD `2d844ee807cc588d1731b02e478a1e87f2e1b66c`. All35 executed-source pins plus3 additional evidence table rows still match both original source and launch clone. The fixture file is not an executed ordering source pin, so this test-only repair does not alter the scientific launch bytes or require an ordering source amendment/repin. Do not copy the repair into the launch clone and accidentally dirty it. A separate local preparation record may truthfully bind the exact launch commit and this repaired-test evidence.

The registered ordering focused tests, all12 behavior smoke, accepted independent preparation review, clean committed clone and source bindings were established in the prior review. X2-F closure has separately been verified complete with host0->0. Full PUBLIC_CPU's generic all-green expectation remains unmet and explicitly recorded; the frozen ordering contract does not impose a universal unrelated-baseline-zero launch gate. The two newly observed relevant fixture failures are now diagnosed with retained failures, positive controls and the actual27-test repair verification. No unresolved ordering-relevant failure was identified by this audit. Proceed only when every CPU job has ended and current per-batch kernel/load<=3/GPU/disk/source checks pass. No C1 launch approval or filter-safety verdict follows.

Git Traceability: sourcevnext/dev baseHEAD2d844ee807cc588d1731b02e478a1e87f2e1b66c; New Commit NONE_BY_REVIEWER; Changed Files reviewer-only external reports; root's tracked change tests/test_vnext_c1_prereqs.py; Tests reviewed27PASS plus preserved full4946FAIL, none run by reviewer; launch clone CLEAN; Remote Push NO; Main Merge NO; Raw/Checkpoint Integrity UNCHANGED. Usage inherited last-observed30%01:54:08Z user report, liveUSAGE_UNKNOWN.
