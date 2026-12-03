# Review r2: runner_r4 fixes for review r1 (fresh-context, read-only)

Reviewer: Claude subagent (Opus 5.5), 2026-12-03. This is the same reviewer as r1, so this round is not independent
of r1. Writes went only to this directory. No `--execute`, no GPU, CPU 2,3 only.

## Verdict: PASS_WITH_LIMITS

All four fixes are in place. No P1 or P2 findings remain. The accepted limits are P3-2 (no end-to-end real-prepare
test), P3-4 (the A2 key "measured" names computed budgets; this is to be disclosed in the record) and P3-7 (the
44100 s pair-sum ceiling can now be the binding constraint).

## Status of r1 findings
- **P2-1: FIXED.**
  - `phase2_full_dev.py:81-82` pins `ACCEPTED_PHASE1_RECEIPT_SHA256` = b20c550a…, as a frozenset.
  - `:185-186`: `load_receipt` refuses any other sha before parsing the receipt.
  - `:389-391`: `execute` refuses a BUDGET whose `phase1_receipt.sha256` is not pinned, or whose
    `phase1_runner.sha256` is not 19f1e176….
  - Independent re-run of my r1 forged-receipt script (`independent_checks.out`): the forged receipt is now
    **refused** ("not the pinned r3 calibration receipt"). The real receipt is still accepted and reproduces the r3
    BUDGET numbers exactly (hyb_mod 15152, pair sum 41988, unit sum 74388, problems [] at 16200).
- **P3-3: FIXED.** `:392-395`: `execute` requires `per_arm_B_s` keys to equal the six arms, and every B to be an int
  with 0 < B <= 16200. Tests cover hyb_mod=16201 and a missing arm, plus a positive control.
- **P3-1: FIXED.** The positive control now asserts "reached" and the absence of the guard message (test :1280).
- **P3-5: FIXED.** The runner_common docstring names test_runner_r4.py.
- **P3-6: re-frozen.** RUNNER_FROZEN_r4.json sha is e8edc81a…, and all 8 file hashes match the files.

## Does SYN_PINNED hide production behaviour? No.
`setUpModule` replaces `P2.ACCEPTED_PHASE1_RECEIPTS` with the mutable test set `SYN_PINNED`. That set holds the real
sha plus the sha of every synthetic receipt the fixture writes, through `pin()`. With that patch, the pin check
passes for synthetic receipts, so the carried r3 tests exercise only the field checks behind the pin. This is
intended and stated in the test comments.

The production pin is tested separately in four ways:
- `REAL_ACCEPTED_PHASE1_RECEIPTS` is captured at import, before `setUpModule`, so it is the production constant.
  `test_real_r3_receipt_accepted_and_budget_reproduced` restores it with `mock.patch`, and inside that context:
  - the real receipt is accepted (positive);
  - the five field variants and the forged receipt are refused, and the assertion checks the "pinned r3" message;
  - the forged receipt is shown to pass when its own sha is pinned, which shows the pin is what stops it;
  - each field variant is still refused when it is pinned itself, so the field checks are not made redundant by
    the pin;
  - the test asserts that the restored set equals `{b20c550a…}`.
- `test_execute_refuses_r3_or_unbound_budget` checks the execute-side pin with `phase1_receipt` = 0*64. That value
  is not in `SYN_PINNED`, so the refusal is real. It also checks `phase1_runner` = 0*64.

One residual: the module-level patch also stays active in `Phase2PrepareFlow`. So no test drives `main prepare` with
an unpinned receipt. `prepare` calls the same `load_receipt` (`:300`), so the real-pin unit test covers the code path.
This belongs to the already-accepted limit P3-2.

## New findings
- **P3-8 (nit)** `phase2_full_dev.py:393`: `isinstance(v, int)` also accepts `True`/`False`. A `true` value could
  only reach this check through an approved, sha-pinned BUDGET.json that `budgets()` wrote, and `budgets()` only
  writes ints. No change is needed. If the code is touched again, use `type(v) is int`.
- **P3-9 (process)** The manifest will be re-frozen once more to update the `reviews` field. Do it before any phase-2
  `prepare`, so BUDGET.json records the final manifest sha. Re-check afterwards that only RUNNER_FROZEN_r4.json
  changed: `files` and the runner file hashes must be identical to the current ones.

## Independent checks run
- `diff -ru runner_r3 runner_r4` is byte-identical to the provided `r3_to_r4.diff`. I reviewed the whole diff. The
  only behavioural changes are:
  - the ceiling (16200);
  - the A2 binding;
  - the r3 runner/receipt binding and pin;
  - the r4 schemas;
  - the execute-side B checks;
  - the phase-1 execute guard;
  - the manifest and test file names.

  Cores, caps, data generation, training flags, the formula, pairs and evaluation are unchanged.
- **Hashes:** plan 6acd1911, A1 dd389f8b, A2 2292aedb, trigger BUDGET f6ddb0e1 and receipt b20c550a are unchanged.
  runner_r3 still matches `r3_dir_before.sha` (9 files). Neither runner directory has a `__pycache__`.
- **r4 suite** on CPU 2,3 (ulimit -v 12 GiB, python -B, CUDA hidden, test tmp in this directory):
  **Ran 72, OK** (`r4_tests_reviewer.log`).
- **`independent_checks.py`** (from r1, CPU 2,3):
  - real `_common_refusals`: PASS, env binding PASS;
  - real receipt: budget equal to the r3 BUDGET.json, with problems [] at 16200;
  - forged receipt: REFUSED.
