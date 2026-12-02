# Independent driver review r0 — FAIL (one open P2)

Reviewer: Codex delegated fresh-context read-only reviewer `/root/driver_independent_review`.
Model identifier: UNKNOWN; no exact provider model identifier is exposed in this session.
Date: 2026-12-02. Scope: external CPU cohort orchestration, JSON schema and caller compatibility; source physics is reviewed separately.

## P2-1 — a preflight host-read failure loses all planned-cell accounting

`run_route_cohort_r2.py:347` calls `capture_host("before")` before reading and enumerating the plan at lines349–360. An exception from journalctl or durable kernel-log creation transfers to outer exception/finalization with `results=[]`. Reproduction uses a valid frozen plan with densities205/20 and seven seeds (14 cells,224 environments/density); an injected initial host-read error exits1 with statusFAIL but zero cells and no cell receipts. The plan remains on disk, but the execution receipt does not account for all planned cells as required.

Evidence: `adversarial_runs_r1/host_before_error/PLAN.json` and `EXECUTION.json`. The paired `full14_positive` accepts all14 cells, and `host_after_error` fails while retaining both planned cells. This is an accounting failure, not a demonstrated false GO.

Fix: after acquiring the exclusive ownership lock, read and strict-parse the frozen plan and enumerate its cells before the first fallible host snapshot. Persist that queued manifest before host capture, retain the requirement for a successful host snapshot before child launch, and finalize all14 cells on initial host failure. Add a control asserting zero launches, nonzero exit,14 terminal cell entries and14 durable receipts on initial host-read error.

## Verified behavior

The supplied10 tests pass in31 synthetic fixtures after copying into this owned directory and adapting only the plan/expected affinity from CPU8 toCPU10. Original source/tests were untouched. Additional10 process cases,154 non-no-op field removal/null/type mutations and20 exact/above/below/nonfinite bound checks complete. Positive controls are nonzero, including a full14-cell synthetic completion. There is no actual route simulation, Isaac/GPU, training, push or source mutation.

Null/missing/wrong-type required metrics, zero controls, nonfinite values including nested overflow, duplicate JSON keys, wrong N/dt/steps/source/manifests, contact counts and actual-position bound violations fail. Invalid JSON/root arrays, missing output, nonzero/self-signal exits, timeout, parent SIGTERM and source/runner/plan mutation fail. Prior passing cells are retained and queued cells stop after a failed cell. Existing raw/execution evidence remains preserved. Normal descendants are cleaned only through the owned process group. Every successful cell checks pre/post source, runner, driver and plan bindings. Final host faults invalidate overall completion.

The metric runner's CLI positional order matches the driver. Its required JSON fields and planned sample counts match N32,600 steps,dt0.1:19200 position-speed/swept samples,19168 acceleration/heading samples, two dynamic obstacles and nonzero positive/negative controls. Independent measurement validity and geometry are outside this driver's audit.

The driver is plan-driven: it does not hard-code the approved14-cell density/seed membership. A separately frozen, reviewed production plan must carry the exact intended two densities and seven seeds; a smaller synthetic plan can complete by design. `COMPLETE_PENDING_REVIEW` is the strongest success label and is not adoption or GO.

| Additional process case | Exit | Overall status | Recorded cells |
| --- | ---: | --- | ---: |
| full14_positive | 0 | COMPLETE_PENDING_REVIEW | 14 |
| full14_first_negative | 1 | FAIL | 14 |
| duplicate_key | 1 | FAIL | 2 |
| nested_overflow | 1 | FAIL | 2 |
| root_array | 1 | FAIL | 2 |
| self_sigterm | 1 | FAIL | 2 |
| runner_mutation | 1 | FAIL | 2 |
| plan_mutation | 1 | FAIL | 2 |
| host_before_error | 1 | FAIL | 0 |
| host_after_error | 1 | HOST_FAULT_OR_UNVERIFIED | 2 |

## Evidence and limitations

- `provided_controls.log`:10 tests,0 failures,0 errors;31 fixtures.
- `ADVERSARIAL_RESULTS.json`: new process cases and all154 mutation outcomes;20 boundary assertions.
- `adversarial_r1.log`: successful independent harness completion.
- `adversarial.log` and `adversarial_runs/`: preserved initial reviewer-harness failure. It incorrectly treated existing `source_unchanged=True` and `error=None` no-op replacements as negative mutations. The r1 harness skips no-op mutations; this was not a driver defect.
- `bindings_before.json` and `bindings_after.json`: frozen reviewed inputs; all unchanged=True.
- Host crash count: 0 → 0; both journalctl calls exit0. Raw logs retained.
- Commands used CPU10,nice10,VM8388608KiB,timeout120s/kill grace3s,CUDA hidden and one-thread environment. Driver child affinity/nice/thread settings were observed by the paired synthetic controls.
- SIGKILL cannot run Python finalization; last durable RUNNING snapshot and exclusive lock remain the truthful recovery boundary. Malicious child process-group escape is outside the trusted-runner contract.
- No exact current quota telemetry is available. Shared helper reports the user's renewed100% observation as LAST_OBSERVED_NOT_LIVE, not a live remainder. No quota estimate was made.

No P1 was found in this scope. P2-1 remains open; fix and independently recheck before calling this driver review complete/PASS.
