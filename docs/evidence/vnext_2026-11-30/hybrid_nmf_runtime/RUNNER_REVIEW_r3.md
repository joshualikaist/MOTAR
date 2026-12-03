# Confirmation review (round r3): NMF recovery runner r2

- Reviewer: fresh-context Claude subagent, model **Opus 5.5** (claude-opus-5-5). Read-only. 2026-12-03.
- Scope: the fixes made after round r2 (`../review_runner_r2_r2/REVIEW.md`), and any regressions they caused.
- Not done: no `--execute`, no training, evaluation, data generation or `.pt` loading, and no edits outside this
  directory. Usage: USAGE_UNKNOWN.

## Verdict: **PASS_WITH_LIMITS**

Phase 1 is launch-ready once the runner is frozen (`RUNNER_FROZEN_r2.json` is still absent, and its absence is
enforced) and the user has given concrete approval. Phase 2 is held by two gates: the open SMT-pair decision and the
known data blocker 101279. I found no P1 and no P2.

## Verification

| r2 item | Status | Evidence |
|---|---|---|
| P2-A: phase 2 could run before the SMT-pair decision | **FIXED** | `phase2_full_dev.py:60`. `prepare` returns BLOCKED (exit 8) after the receipt gate and before any root is created (`:218-220`). `execute` refuses (`:274-275`). `BUDGET.json` records `smt_pair_decision`. Changing the decision means a code change, which the frozen runner_files check refuses. |
| P3-1: signal during the final write lost the receipt | **FIXED** | `runner_common.py`, `run_unit(finalize=...)`: the receipt is written while signals are blocked, before the handlers are restored. All four writers were converted (`phase1_calibration.py:244-250,282-289`, `phase2_full_dev.py:256-263,331-336`). Control C5-finalize: with SIGTERM pending during the final write, the receipt is written first and the runner then dies (rc −15). If finalize raises, the error is recorded as `finalize_error`, `exit_code` becomes 7, and no receipt is written, so the next stage refuses (fails closed). |
| P3-2: stray `__pycache__` | **FIXED** | The runner directory holds only the 8 manifest files. |
| P3-4: blocking wait in `cancel_all` | **FIXED** | It polls WNOHANG for up to 30 s after SIGKILL, then records `UNREAPED` and does not hang. |
| P3-5: KeyError on a receipt without env_binding | **FIXED** | `phase1_calibration.py:264` uses `.get` and raises a Refusal. |
| P3-6: bare `timeout`, test temp directory | **FIXED** | `phase1_calibration.py:141` uses `R.TIMEOUT_BIN`. `test_runner_r2.py:433` uses `R2_TEST_TMP`. |
| P3-3 (PID-reuse window), P3-11 (cancelled-peer timing receipt) | Disclosed limits | Unchanged and acceptable. |

## Residual (P3, informational only)

1. After a late signal, the runner process exits −15, while STATUS and the receipt record the body's own exit code
   (for example 0). The receipt is complete, so no evidence is lost. An operator should treat the receipt as the record
   and the shell exit code as a signal artefact. Optionally, note `signal_after_finalize` in a log line.
2. On a finalize error, `state` keeps the body's state (for example `DONE`) while `exit_code` is 7 and
   `finalize_error` is set. That is unambiguous only if readers check `exit_code`. Optionally, also set `state` to
   `FINALIZE_FAILED`.
3. A child marked `UNREAPED` is removed from the supervisor and left as a potential zombie. It is recorded, and its
   `returncode` is None, so it is never counted as a success.

## Commands run

1. Read the changed sections of `runner_common.py`, `phase1_calibration.py` and `phase2_full_dev.py`, and listed the
   runner directory.
2. Ran the test suite with the prescribed capped command, `R2_TEST_TMP=review_runner_r2_r3/test_tmp`. **Result: Ran 52
   tests in 13.448s, OK** (rc 0). Log: `unittest_run1.log`. No `r2test`/`r2data` directories were left in /tmp.
3. Ran `c5_finalize.py` under the same caps (rc 0). Log: `c5_finalize.log`.
   - ok mode: rc −15, STATUS `DONE`/0, receipt written.
   - fail mode: rc −15, `exit_code` 7, `finalize_error` set, no receipt.
