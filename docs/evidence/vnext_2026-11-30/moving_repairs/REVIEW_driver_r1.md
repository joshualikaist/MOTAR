# Independent driver recheck r1 — PASS within CPU orchestration scope

Reviewer: Codex delegated fresh-context read-only reviewer `/root/driver_independent_review`.
Model identifier: UNKNOWN; exact provider model identifier is not exposed.
Date: 2026-12-02. Exact reviewed driver SHA256: `a844de18ca0ed55db697482da7a748e486f382d4aa1ebcc5d2a72575bb70233d`.

No open P1/P2 findings in this driver scope. Prior r0/P2-1 is fixed in r3; the original r2 and failed review remain preserved.

## P2-1 fix verified

Diff from r2 changes the usage filename and moves initial host capture after strict plan reading, cell enumeration, durable queued-manifest persistence and plan validation. A successful host check still precedes child launch. No metric thresholds, process caps or failure status rules changed.

Independent initial-host-error reproduction uses the complete two-density/seven-seed plan. It exits1/statusFAIL with14 terminal cells: one FAIL_DRIVER and13 NOT_RUN_AFTER_FAILURE. All14 durable `.receipt.json` files equal their corresponding EXECUTION entries. There are zero child_pid fields, zero cell logs and zero metric outputs. The paired full14 positive control exits0/statusCOMPLETE_PENDING_REVIEW with14 PASS cells and14 receipts. Full14 first-negative control also retains all14 planned-cell entries.

Evidence: `adversarial_runs/host_before_error/EXECUTION.json`, its PLAN and14 receipts; paired `adversarial_runs/full14_positive/EXECUTION.json`.

## Verification

- Supplied r3 suite:12 tests,0 failures,0 errors;33 persistent fixtures. Copied into this owned directory, adapting only two CPU8 literals toCPU10; originals untouched.
- Additional independent process cases:10; all expected pass/failure outcomes and all planned-cell counts pass.
- Required-field removal/null/type mutations:154 non-no-op cases, all rejected.
- Exact/above/below/nonfinite acceleration and heading threshold cases:20, all expected outcomes pass.
- Prior behavior retained: source/runner/plan changes fail; invalid/duplicate/nonfinite JSON fails; nonzero/signal/timeout paths fail; existing evidence preserved; owned ordinary descendants cleaned; final host failure invalidates completion.
- Driver, r3 tests, historical r2/tests and metric runner unchanged between pre/post hashes. Host crash count0→0, both journalctl calls exit0; raw logs retained.

| Independent process case | Exit | Status | Planned cells recorded |
| --- | ---: | --- | ---: |
| full14_positive | 0 | COMPLETE_PENDING_REVIEW | 14 |
| full14_first_negative | 1 | FAIL | 14 |
| duplicate_key | 1 | FAIL | 2 |
| nested_overflow | 1 | FAIL | 2 |
| root_array | 1 | FAIL | 2 |
| self_sigterm | 1 | FAIL | 2 |
| runner_mutation | 1 | FAIL | 2 |
| plan_mutation | 1 | FAIL | 2 |
| host_before_error | 1 | FAIL | 14 |
| host_after_error | 1 | HOST_FAULT_OR_UNVERIFIED | 2 |

## Bindings and scope

`bindings_before.json`, `bindings_after.json`, `ready_binding.json` and `BINDINGS.json` bind inputs/evidence. Lowercase `DRIVER_READY_r3_20261202.json` was read after execution and matches the parent-provided writer freeze SHA `e32e2ae735c69670da1690de7339edc65861dfe89cdfbf9bacd7120c1779781d`; driver/tests were bound before and after execution. Logs: `provided_controls.log`, `adversarial.log`; detailed outcomes: `ADVERSARIAL_RESULTS.json`.

Commands used CPU10,nice10,VM8388608KiB,timeout120s/kill grace3s,CUDA hidden and one-thread environment. Synthetic fixtures retain N32,600steps,dt0.1 and production thresholds. No real route simulation, Isaac/GPU, training, repository edit, push or raw/checkpoint modification occurred.

This PASS covers CPU orchestration and caller-schema compatibility. It is not route-source/geometry qualification, a completed actual224-per-density cohort, TM-v2 adoption or GO. The plan-driven driver requires an independently frozen exact production14-cell plan. `COMPLETE_PENDING_REVIEW` is its strongest success label.

Last observed shared usage is the user's50% report (2026-12-02T05:07:31.029642Z), superseding100%; helper labels it LAST_OBSERVED_NOT_LIVE. No current quota estimate was made.
