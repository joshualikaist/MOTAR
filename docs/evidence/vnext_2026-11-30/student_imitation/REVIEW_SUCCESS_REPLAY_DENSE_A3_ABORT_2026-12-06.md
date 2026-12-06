# Independent dense A3 incomplete-run result audit

Verdict: **PASS_WITH_LIMITS** for accurate failed-execution records. This is **not a training GO**, memory admission, timing benchmark, qualification or efficacy PASS. Runtime verdict remains **INCOMPLETE_DEV**.

Reviewer: `/root/dense_a3_abort_review`; model: **UNKNOWN**. Fresh read-only review of actual plan, source, raw artifacts and staged result/state/index/WORKLOG; writes confined to this external audit directory. User usage60% snapshot inherited, no hidden telemetry or reset inferred. No GPU execution or heavy CPU tests.

## Independently checked

`CHECKS.json` records 59 passing checks. All companion-result raw SHA-256 and byte lengths match actual files, including original actor checkpoint. Per-environment outcomes independently reconstruct success4/128 and5/128, crash0/0, targetcollision2/0, terminalcontact0/0, contactepisodes3/0 and zero prior route exclusions. Both densities meet the preregistered empirical2% crash/targetcollision baseline safety gate; these are untrained-policy baseline outcomes only. Native wall/preparation and kernel fields agree with raw files. Full internal and enclosing kernel journals independently count0 fault patterns before/after.

Initial validation is admissible. A contains only the initial policy checkpoint; no training RESULT, UPDATE, post checkpoint or FIRST_FULL_BATCH_GATE exists. This supports zero completed training cells/updates, full600 memory NOT_TESTED and no measured training ETA. The planned first spec is203bars/N656/600steps and batch limit1800s. Control time minus persisted cell-start time reproduces1810.3971288204193s. Actual driver termination rc-15 and enclosing abort INCOMPLETE_DEV agree. Source before/after SHA, clean status and digest are identical; no closure errors were recorded by launcher. Current source and plan were read directly; no runtime source mutation is evidenced.

`RoundScenePrefetch.take` calls future.result(timeout1800); exception exit can call another1800-second result wait and then blocking shutdown(wait=True). Thus the existing preparation timeout does not guarantee process lifetime1800s. Manual stop is correctly disclosed rather than represented as clean timeout enforcement. The tape implementation deterministically splits656 environments into four static164-environment chunks. The exact slow environment/operation is not recorded; neither a particular pathological route nor GPU memory is established as root cause. Preparation waiting is the immediate observed bottleneck.

Driver/outer/timeout and all observed spawned route jobs are absent in final process inventory. Metadata monitor initially remained alive after outer abort, contrary to a producer conversational claim, which was corrected before this audit ended. Explicit A3_ETA_STOP.json records its termination; monitor PIDs3256958/3256959 are now absent. TensorBoard362987 and RustDesk3039730 remain. Inner RUNNING_DEV/ETA status is stale and does not establish active training. Staged result/state/index/WORKLOG consistently describe an incomplete attempt, no retry, and need for bounded deterministic preparation repair before a fresh amended run.

## Limits

- Full tracking digest equality is closure evidence from the actual launcher receipt; a retrospective audit cannot independently observe all file bytes continuously throughout runtime.
- Three idle/one active worker is an operator observation; no per-environment timing artifact identifies the slow route. Static chunking is independently source-confirmed.
- training.log contains a resource_tracker warning about10 leaked semaphore objects at shutdown. closure_errors=[] describes launcher closure checks, not absence of runtime warnings or a proof of zero OS resource residue.
- Resource timings are descriptive telemetry with metadata monitoring; no benchmark/latency conclusion is supported.
- No new training attempt, full600 update, A/B comparison, learned checkpoint, efficacy improvement, GPU90% claim or revised gate is endorsed.
- Global PUBLIC_CPU remains historical FAIL. Narrow docs39PASS is recorded by producer receipt, not independently rerun here.

Bindings in BINDINGS.json freeze audited result/source/plan/index/log bytes and raw evidence references. CHECKS.json and final process snapshots are independently generated audit receipts. No blocking discrepancy remains in the staged failure records. A copied review reference may be added to the result/index without changing the raw metrics; any substantive result/source edit requires renewed audit.
