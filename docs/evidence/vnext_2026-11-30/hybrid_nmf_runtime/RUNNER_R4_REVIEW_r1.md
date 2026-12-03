# Review: runner_r4 + plan amendment A2 (fresh-context, read-only)

Reviewer: fresh-context Claude subagent (Opus 5.5), 2026-12-03. Nothing outside this audit directory was written.
Nothing ran with `--execute`; no training, evaluation or data generation; no GPU; CPU 2,3 only.

## Verdict: PASS_WITH_LIMITS, conditional on P2-1

The change does what it says: exactly one quantity moves (per-arm ceiling 14400 -> 16200 s), A2 is a new dated
file, the plan, A1, the trigger BUDGET.json, the r3 receipt and runner_r3 are byte-unchanged, the r3->r4 diff contains
no other behavioural change, and the real r3 receipt reproduces the r3 BUDGET numbers exactly with `problems == []`
under 16200 s. One must-fix gap: r4 does not pin the specific r3 receipt that A2 and RUNNER_FROZEN_r4.json name, and a
forged but self-consistent receipt is accepted (shown below).

## Findings

### P1 (blocking)
None.

### P2 (must fix before use)

**P2-1. The accepted phase-1 receipt is not pinned. A forged or different r3-bound receipt is accepted.**
`runner_r4/phase2_full_dev.py:176-221` (`load_receipt`) checks schema/verdict/plan/A1/r3 runner binding/source/env and
that each timing file matches the sha recorded *in the receipt*. The receipt itself is unpinned, so a copy whose
timing values and timing-file hashes are edited consistently passes. Independent check (`independent_checks.py`,
output `independent_checks.out`): I halved hyb_mod's max_s in a copied timing file, re-hashed it into a copied
receipt, and `load_receipt` accepted it (sha c09dcde3...). hyb_mod B dropped from 15152 to 7876 s. A legitimately
re-run r3 phase 1 under another `--out-root` (runner_r3 still has a working execute path) would also be accepted.
RUNNER_FROZEN_r4.json (`accepted_phase1_receipt`, b20c550a...) and A2 (`reason.phase1_receipt`) both say the
acceptance is for this one receipt, but the code does not enforce it. `execute` (`phase2_full_dev.py:370-400`) also
does not check `bd["phase1_receipt"]["sha256"]` or `bd["phase1_runner"]`. The approver could still catch this by
reading the receipt sha in BUDGET.json, but the runner is meant to fail closed.
Fix: add `ACCEPTED_PHASE1_RECEIPT_SHA256 = "b20c550ae6da7529894c6f871a65d3716b613054b11b84736e2ae2876a6df52e"` and
make `load_receipt` refuse unless `R.sha256(p)` equals it. Optionally also pin the resolved path. In `execute`,
refuse unless `bd["phase1_receipt"]["sha256"]` equals that constant and `bd["phase1_runner"]["sha256"]` equals
`R3_RUNNER_MANIFEST_SHA256`. Add a negative test (the forged receipt above, refused) and keep the real receipt as the
positive control. The synthetic receipts in `Phase2.receipt` need the constant patched in the module-level setUp.
Then re-freeze, re-run the suite and have the delta re-reviewed.

### P3 (minor)

- **P3-1** `test_runner_r4.py:1236` The positive control of `test_phase1_execute_disabled` asserts only `EXIT_REFUSED`,
  which the guard would also return. Capture stdout and assert `"reached"` (and not "phase 1 is complete"), so the
  control shows the guard really was bypassed. The negative branch is non-vacuous (`_bindings` raises AssertionError).
- **P3-2** No test drives the production `prepare` path end to end with the real `_common_refusals`, the real
  `accepted_phase1_runner` and the real receipt. `Phase2PrepareFlow.run_prepare` (`test_runner_r4.py:776`) mocks
  `_common_refusals`, and the module-level `setUpModule` replaces `accepted_phase1_runner` with a synthetic binding.
  The pieces are each tested for real (`test_real_r3_receipt_accepted_and_budget_reproduced`,
  `test_amendment_a2_binding`, `test_r3_runner_binding_tamper_refused`), and my own check ran real `_common_refusals`
  + `load_receipt` + `budgets` (PASS). This is acceptable, but a test that runs real prepare up to `R.create_root`
  (mocking only preflight, core_layout and children) would close the gap.
- **P3-3** `phase2_full_dev.py:385` (pre-existing from r3) `execute` trusts `budget.problems == []` from the approved
  BUDGET.json and does not re-assert `max(per_arm_B_s) <= ARM_CEILING_S` or recompute the pair and unit sums. The
  BUDGET sha approval covers this. A recompute would be cheap defence in depth.
- **P3-4** `RUN_PLAN_r1_AMENDMENT_A2_2026-12-03.json:32` The key `"measured"` labels computed budgets (B is
  formula output from calibration timings, not a measured duration). Wording only, and A2 must stay byte-unchanged, so
  record any clarification in the review/worklog, not by editing A2.
- **P3-5** `runner_common.py:12` The docstring still says "exercised by test_runner_r3.py". Cosmetic.
- **P3-6** `RUNNER_FROZEN_r4.json` has `"reviews": ["pending"]`. Re-freezing after P2-1 changes this manifest's sha.
  Do it before any `prepare`, because BUDGET.json records `frozen.runner_manifest_sha256` (execute compares only
  `runner_files`, so a later re-freeze would not block execute, but the record would be stale).
- **P3-7 (disclosed limit, not a defect)** With 16200 s per arm, the 44100 s pair-sum ceiling, which was derived as
  3x(14400+300), is now the binding constraint for some admissible per-arm combinations: 3x(16200+300) = 49500 > 44100.
  This is correct per the "change exactly one quantity" decision and the runner enforces it. Current numbers:
  41988 s, 2112 s headroom.

## Gate criteria

1. **A2 scope / truthfulness: PASS.** `change` = `{budget_ceiling_s_per_arm: 14400 -> 16200}` only. It binds the plan
   (6acd1911) and A1 (dd389f8b), and both are unchanged. `unchanged` lists outer cap B+300, train 44100, unit
   86400, the formula, data/seeds, epochs, sizes, cohorts, gates and criteria. All of these agree with
   RUN_PLAN_r1.json `phase_2_full_dev`. The reason figures (hyb_mod 15152; others <= 13226; pair sum 41988; unit
   74388; exit 9) agree with BUDGET.json f6ddb0e1. The user quote and channel are relayed and cannot be checked
   independently. A2's option text matches the decision as relayed in the brief.
2. **Diff scope: PASS.** `diff -ru runner_r3 runner_r4` shows:
   - ARM_CEILING_S 16200.
   - The A2 sha-pinned check, which refuses on any change to the ceiling, A1, the plan, train or unit values.
   - A receipt runner binding against the pinned r3 manifest, plus the CARRIED_UNCHANGED equality.
   - BUDGET/RESULT schema r4 with the A2/phase1_runner fields; execute refuses non-r4 budgets.
   - A phase-1 execute guard.
   - Manifest and test file names.
   - Docstrings.

   Cores, caps, the vm cap, data generation, TRAIN_FLAGS, the formula, pairs and eval are unchanged. No hard-coded
   14400 remains outside the A2 "from" check.
3. **Receipt validity: SOUND as evidence; acceptance check NOT strict enough (P2-1).** The receipt binds the source
   manifest 8bc783e1 (equal to r4's), ENV_BINDING_r3.json 0f518a94 (byte-identical in r4), the r3 manifest 19f1e176
   (r3 dir verified unchanged), and nmf_timed_train.py 5daf020d (the timing wrapper; byte-identical in r4, imports
   only the stdlib + frozen source tools). The calibration-time phase1_calibration.py and runner_common.py are pinned
   through the r3 manifest. The r4 changes to them do not touch measurement or the child environment. The per-arm
   ceiling is not a calibration input. The receipt has kernel 0/0, verdict COMPLETED and full coverage.
4. **Tests: PASS (non-vacuous), with P3-1/P3-2.** The boundary table checks 14400, 14401, 15152, 16199 and 16200
   pass, and 16201 and 17000 are refused; under a patched 14400 the r3 refusal is reproduced. The real-data test
   reproduces every r3 BUDGET number and the r3 problem string under 14400. Tamper tests (r3 dir copy drift, manifest
   sha, A2 mutations, receipt runner/source/A2 swaps, CARRIED_UNCHANGED drift) each have a positive control.
   Module-level mocks (`PHASE1_EXECUTE_DISABLED=False`, synthetic `accepted_phase1_runner`, cores 2/3) are
   compensated by explicit real-value checks in ReviewR4Controls. No test covers the unpinned-receipt case (P2-1).
5. **Manifest / r3 untouched: PASS.**
   - All 8 RUNNER_FROZEN_r4.json file hashes match the files. No `__pycache__`, no extra files.
   - runner_r3 matches `r3_dir_before.sha` and RUNNER_FROZEN_r3.json (19f1e176), before and after my test run.
   - The plan, A1, A2 (2292aedb), BUDGET.json (f6ddb0e1) and the receipt (b20c550a) are unchanged.
   - Execute refuses an r3 budget (schema, missing a2 sha, ceiling 14400; test + code at phase2_full_dev.py:380-383).
6. **Other risks:** see P2-1 (a misleading BUDGET from an unpinned receipt) and P3-3/P3-6. Phase 1 cannot be rerun
   from r4. The A1 core/SMT rules and the 1.5x margin (the only allowance for two loaded P-cores) are unchanged and
   remain the disclosed A1 limit.

## Independent checks run
- sha256 of the plan, A1, A2, BUDGET.json and the receipt: all equal the expected values.
- `diff -ru runner_r3 runner_r4`: reviewed in full (above).
- runner_r3 hashes vs `r3_dir_before.sha` and RUNNER_FROZEN_r3.json: unchanged. r4 hashes vs RUNNER_FROZEN_r4.json:
  8/8 match.
- r4 suite on CPU 2,3 (ulimit -v 12 GiB, python -B, CUDA hidden, R2_TEST_TMP inside the audit dir):
  **Ran 72, OK** (`r4_tests_reviewer.log`). The r3 rerun log confirms 63/64 with the expected
  `test_phase1_dry_run_names_new_root` failure.
- `independent_checks.py` (CPU 2,3; P1.CORE patched to 2 for bind_env), writing only in the audit dir:
  - Real `_common_refusals`: plan/A1/A2/manifest PASS, env binding `{"status": "PASS", "drift": []}`.
  - Real `load_receipt(b20c550a)` + `budgets`: per-arm B {hyb 13226, hyb_mod 15152, C 1332, hyb_unif 13051,
    hyb_conv 1341, hyb_nores 12885}, pair sum 41988, unit 74388, ceilings 16200/44100/86400, problems [].
    These equal the r3 BUDGET.json.
  - Forged self-consistent receipt: **accepted** (hyb_mod B 7876). This is the evidence for P2-1.
