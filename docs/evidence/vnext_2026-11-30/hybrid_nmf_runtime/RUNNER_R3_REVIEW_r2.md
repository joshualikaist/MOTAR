# Re-review (round r2): fixes to review_runner_r3_r1

- Reviewer: fresh-context Claude subagent, Opus 5.5. Read-only; cores 2,3 only; usage USAGE_UNKNOWN; 2026-12-03.
- Not done: no `--execute`, no training, evaluation or phase stages, and no edits outside this directory.

## Verdict: PASS_WITH_LIMITS

All of the r1 findings are fixed or disclosed. I found no P1 and no P2. One wording nit remains (P3 below).

| r1 item | Status | Evidence |
|---|---|---|
| P2-1: plan amendment | **FIXED** | Amendment SHA `b81ac081…` matches. Pinned at `phase1_calibration.py:38-39`. Checked in `P1._bindings` (:165) and `P2._common_refusals` (:255). Recorded in the data receipt (:259), the calibration receipt (:297) and BUDGET (`phase2_full_dev.py:309`). `P2.load_receipt` requires it (:147). Suite `test_plan_amendment_binding` refuses a missing or changed amendment and a receipt with the wrong amendment SHA. |
| P3-3: scan gate | **FIXED** | My own controls (`ctl.log`): the frozen scan passes. These variants are refused: identical−1, n_seeds 2051, a shortened phase-1 train range, and a missing phase-1 range. An unmodified copy passes, which is the harness positive control. |
| P3-6: data-receipt schema | **FIXED** | `phase1_calibration.py:230`. |
| P3-4: offline CPU4/5 | **DOCUMENTED** | `check_core_layout` docstring (fails closed). |
| P3-7: comments and test name | **FIXED** | `phase2_full_dev.py:42` now cites sysfs core_id 24/28. |
| P3-1, P3-2, P3-5 | **DISCLOSED** | Amendment `disclosed_limits` and `smt_limit`. |

## Amendment checked against the facts

- These match SCAN_SUMMARY, my r1 recount, the files and the code constants:
  - the v1 and v2 scenes.py SHAs, which are unchanged since r1 (`0c3925fb…`, `179b7af9…`);
  - the scan SHA `0d3225bd…`, 2052 seeds, v1 failing only on [101279], v2 failing on none;
  - 2051 of 2051 v1-successful seeds identical in v2;
  - the 12582912 KiB cap;
  - phase 1 on [14] with [14, 15] idle, and phase 2 on [12, 14] with [12–15] idle (sysfs core_id 24/28);
  - the new root `..._r3`, which does not exist yet, and the preserved failed attempt `..._r1/calib`, which exists;
  - the hover counts 3980/4104 (v2) and 3978/4102 (v1), i.e. 97.0 %;
  - turn rate 4103/4104, with seed 100379 at 45.86 deg/s.
- The WM-0 v2 diff is unchanged: one scenes.py hunk plus the env path.

## Remaining

- **P3 (wording only).** The "no stops" limit in the amendment says the speed goes "to about 0 in a share" of
  trajectories, but it quantifies this with the ≥1 s below 0.3 m/s statistic (97 %).
  - The share that actually reaches ≈0, i.e. the 0.001 m/s `vlim` floor, is 1285/4104 v2 trajectories (31 %), and
    36 % for patrol.
  - Optionally add that number. This needs no code change.
- Known limits carried forward, all disclosed:
  - the L3 and turbo effect of two concurrent loaded cores is untimed and fails closed;
  - the scan does not record the data.py SHA (data.py is bound through SOURCE_FROZEN_r1);
  - the scan covers scene generation only, not episodes.
- RUNNER_FROZEN_r3.json is still absent, so `--execute` refuses as intended. Freeze next. Launches still need the
  user's approval.

## Runs

- `test_runner_r3`: 64/64 OK, with R3_TEST_CORES=2,3, `env -i`, `ulimit -v 12582912`, cores 2,3 and nice 10
  (`runner_suite.log`).
- WM-0 v2 tests: 25/25 OK (`wm0v2_suite.log`).
- Own controls: `ctl.py` / `ctl.log`.
