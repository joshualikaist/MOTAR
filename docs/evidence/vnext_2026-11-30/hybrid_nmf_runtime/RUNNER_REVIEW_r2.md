# Independent re-review (round r2): NMF recovery runner r2

- Reviewer: fresh-context Claude subagent, model **Opus 5.5** (claude-opus-5-5). Read-only. 2026-12-03.
- Scope: the fixes claimed for review r1 (`../review_runner_r2_r1/REVIEW.md`, left unchanged), plus a search for
  regressions they introduced. Files: `runner_r2/{runner_common,phase1_calibration,phase2_full_dev,nmf_timed_train,
  test_runner_r2}.py`.
- Not done: no `--execute`, training, evaluation, data generation, `.pt` deserialization, edits outside this
  directory, or commit. Usage: USAGE_UNKNOWN.

## Verdict: **PASS_WITH_LIMITS** for phase 1 (calibration). Phase 2 stays blocked.

Every r1 P2/P3 fix that was made in code is present and works (table below). The suite passes 49/49, and my own
controls confirm the fixes. I found no P1 and no new P2.

Phase 2 must not launch until two things are resolved:
- the SMT-sibling budget decision (r1 P2-3, deliberately left to the user; still open);
- the known data blocker 101279. The runner already enforces this one.

## Findings

### P2: open for phase 2 only (does not block phase 1)

**P2-A (carried from r1 P2-3).** Phase 2 runs paired training on the SMT siblings CPU14 and CPU15, but its budget
comes from calibration on one sibling with the other idle.
- Where: `phase2_full_dev.py:39` (CORES) and `:296-300`.
- Nothing in code stops phase 2 from running before the user decides. It is currently stopped only by
  `KNOWN_DATA_BLOCKERS` (`:55`).
- Fix: add an explicit gate, e.g. `SMT_PAIR_DECISION = None`, with `prepare`/`execute` refusing while it is None.
  This keeps phase 2 safe even after the data blocker is resolved by an amendment. Then record the user's choice
  (paired calibration, a measured slowdown factor, or different cores) in a reviewed amendment.

### P3 (minor)

1. **A signal during or after the final status write kills the runner before its receipt is written**
   (`runner_common.py:435-441`; every `stage_*`/`prepare`/`execute` writes its receipt after `run_unit` returns:
   `phase1_calibration.py:245-250,281-286`, `phase2_full_dev.py:250-257`).
   - Signals are blocked while the final status is written, the default handlers are restored, and then the signals
     are unblocked. A SIGTERM that arrived in that window, or any time before the receipt is written, terminates the
     runner with the default action.
   - Control C5: rc −15, STATUS says `state=DONE, exit_code=0`, and no receipt was written.
   - The result fails closed, because the next stage refuses without the receipt. But STATUS then says exit 0 for a
     run that died before its receipt.
   - Fix: let run_unit take a `finalize()` callback that writes the receipt inside the blocked section, before the
     handlers are restored. Alternatively, ignore TRAPPED signals until the receipt is written and record any that
     arrive.
2. **Runner directory contains `__pycache__/phase1_calibration.cpython-313.pyc` and `runner_common.cpython-313.pyc`.**
   They come from a Python 3.13 import, not the 3.8 interpreter. They are harmless to 3.8 and are not in
   RUNNER_FILES, but delete them before freezing so the frozen directory holds only manifest files.
3. **The leftover-process kill now runs right after the group leader is reaped** (`runner_common.py:345`; also
   `:393`). In theory the PID could already have been reused as an unrelated process-group id, so the kill would hit
   that group. The window is microseconds and PID wrap is required, so it is negligible. Optional fix: kill the group
   before reaping, then wait.
4. **`cancel_all` can block indefinitely** (`runner_common.py:389`). It does a blocking `wait4(pid, 0)` with
   TRAPPED signals blocked. A child stuck in uninterruptible I/O would leave the runner responsive only to SIGKILL.
   Optional fix: poll with WNOHANG and a bounded deadline.
5. **A data receipt without an `env_binding` key raises KeyError instead of a refusal**
   (`phase1_calibration.py:261`). It is still a nonzero exit, created before any root, so it fails closed. Use
   `.get` with a Refusal for a clean record.
6. **Consistency nits.** `bind_check` still calls bare `timeout` (`phase1_calibration.py:141`); it resolves to
   `/usr/bin/timeout` through the fixed child PATH. `CheckArm` uses `tempfile.TemporaryDirectory()` without
   R2_TEST_TMP (`test_runner_r2.py:433`); it is auto-cleaned, and no /tmp leftovers remained after my run (0 before,
   0 after).
7. **Carried r1 P3-11 (disclosed, unchanged).** The timing receipt of a cancelled training peer survives only if the
   child finishes within the 10 s grace.

## Verification of r1 findings

| r1 item | Claimed fix | Verified | Evidence |
|---|---|---|---|
| P2-1 host fault masked by exit 10 | run_unit converts OK/AWAITING_APPROVAL; refuses on unreadable log before body; execute checks BUDGET kernel | **FIXED** | `runner_common.py:408-411,431-434`; `phase2_full_dev.py:275-276`; C1 → 5; tests `test_host_fault_overrides_*`, `test_prepare_host_fault_blocks_execute`, `test_execute_refuses_prepare_kernel_mismatch_*` (positive: `test_execute_positive_control`, `test_prepare_reaches_budget_and_awaits_approval`) |
| P2-2 ENV_BINDING unfrozen | added to RUNNER_FILES; phase-1 train and phase-2 execute compare sha | **FIXED** | `runner_common.py:34-35`; `phase1_calibration.py:261-262`; `phase2_full_dev.py:273-274`; tests with positive controls (matching sha passes to the next gate) |
| P2-3 SMT pair budget | phase-1 preflight requires 14 and 15 idle; phase-2 slowdown left to the user | **PARTIAL (by design)** | `phase1_calibration.py:50,230,263`; phase-2 gap → P2-A |
| P3-1 leftover grandchildren | killpg after every reap | **FIXED** | `runner_common.py:345`; C2 → not alive; test `test_leftover_grandchild_*` |
| P3-2/3 reap/launch races | signals blocked around Popen→registration and wait4→reap; ECHILD = already reaped (nonzero → failure) | **FIXED** | `runner_common.py:297-321,323-336,339`; test `test_already_reaped_*`; C4: child SigBlk=0 and SIGTERM not ignored, so no mask/handler leak to children |
| P3-4 final kernel probe after restore | handlers restored only after final status write | **FIXED, residual** | `runner_common.py:427-441`; a signal during journalctl now becomes missing telemetry; residual receipt-window issue is P3-1 above |
| P3-5 vacuous kernel count | None on rc≠0 / empty / "-- No entries --" | **FIXED** | `runner_common.py:158-171`; C3 → None, None; real journal → int |
| P3-6 1800 s semantics | data stage 630 s, asserts | **FIXED** | `phase1_calibration.py:49,53-59,174,301-302` (data child bound 420 ≤ 630; 1170 + 630 = 1800) |
| P3-7 VmPeak / shard bytes | recorded | **FIXED** | `nmf_timed_train.py:146-151`; `phase1_calibration.py:124`; `phase2_full_dev.py:242` |
| P3-8 receipt trust | timing files re-hashed, maxima/coverage compared, label + plan sha | **FIXED** | `phase2_full_dev.py:95-117`; test `test_receipt_timing_file_tamper_refused` |
| P3-9 tests | R2_TEST_TMP, prepare flow, regression class | **FIXED** | `test_runner_r2.py:110,667-771`; 49 tests |
| P3-10 PATH | /usr/bin/timeout, fixed PATH | **FIXED** | `runner_common.py:36-37,103,294`; `/bin/journalctl` exists (/bin → usr/bin) |
| P3-11 | disclosed | unchanged | P3-7 above |

## Phase-1 gate criteria from r1 re-checked

The phase-1 command set, flags, caps, core/nice/VM/env limits, success contract, timing wrapper targets and
data→train binding are unchanged except for the hardening above. All remain PASS. Phase-2 items 5a–5g remain PASS,
and 5h (host-fault gate) is now PASS. The one open item is the P2-A decision.

## Commands run

1. File reads (`cat -n`, `sed`, `grep`) of all changed runner files. `ls -la /bin/journalctl /usr/bin/timeout /bin`.
2. Suite, exactly as prescribed, with R2_TEST_TMP=`review_runner_r2_r2/test_tmp`: **Ran 49 tests in 11.990s — OK**,
   rc 0. Log: `unittest_run1.log`. /tmp r2test/r2data dirs: 0 before, 0 after.
3. `own_controls_r2.py`, same caps (env -i, ulimit -v 4194304, timeout -k 10 120, nice 10, taskset 14,15), rc 0, log
   `own_controls_r2.log`:
   - C1: AWAITING_APPROVAL with a kernel delta → exit 5.
   - C2: grandchild of a successful child killed.
   - C3: unreadable journal and empty journal → None.
   - C4: child SigBlk 0, SIGTERM at default.
   - C5: pending SIGTERM at final write → runner rc −15, STATUS `DONE/0`, no receipt (P3-1).
