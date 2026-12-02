# Independent runtime repair review r0

Verdict: **FAIL — one open P2**. No P1 found in the exercised runtime scope.

Reviewer: Codex delegated fresh-context runtime reviewer `/root/nmf_runtime_review`; model **UNKNOWN** (not exposed). Inherited usage: user-reported 90% remaining at 2026-12-02 13:05:44 UTC, a snapshot rather than live quota. Repository base c063d0b03e256182cb48a073bd1c6baf09d183be, vnext/dev. Source binding: `../SOURCE_FROZEN_r0.json`; train.py SHA-256 `8b5c8b4db02f96c83bbc21d376f11677f8a3220b22c445f26054cb8356ef74de`.

## P2 — zero scored validation episodes are accepted as a validated best

`source/motar_vnext/wm/nmf/train.py:186–188` treats visiting every episode as completion and computes `tot / max(n, 1)`. With two fully censored episodes, `n == 0`, yet the metric is zero. Lines 285–294 select that metric and publish `best_validated=True`.

Independent reproduction: `review_controls.py`, `Audit.test_best_validation_nonvacuous_probe_and_scored_positive`. It uses one scalar parameter, a mocked scalar training loss and `run_episode` returning an empty log-probability list for both validation episodes. It never constructs an NMF model or reads scientific episodes. Observed `status=completed`, `validation_completed=true`, `validation_episodes=2`, `best_metric=0`, `best_validated=true`, and a best checkpoint exists. Exact artifact: `fixtures/test_best_validation_nonvacuous_probe_and_scored_positive/observed.json` (False case). The paired positive returns scored log probabilities; it is accepted with best_metric=2. This is a non-vacuous rejection test, currently failing as expected.

Requested correction: require a finite metric derived from a non-zero number of scored validation episodes before publishing validated best. Keep a fully visited but unscorable validation distinct from a usable model-selection metric, so CLI/preflight cannot report successful validated completion from this case. Preserve the scored positive.

## Independently exercised controls

`controls_r0.log`: 7 test methods in 9.273 s, 6 PASS and the P2 method FAIL. These are independent controls written in this audit directory, not executions of the producer's tests.

- All 18 fake subprocess phase failures (core tests, both generators, each of six parallel training arms, checkpoint preflight, both evaluations, both analyses and four plotting phases) stop execution, never emit ALL_DONE, and clean owned jobs. Full fake success traverses both evaluations/analyses and emits EXECUTION_COMPLETE_NOT_CLAIM_VERDICT. Non-zero counts: 18 failed phase controls and 1 full positive pipeline.
- Actual SIGTERM delivered to pipeline main after it launches a sleeping owned child causes nonzero return, kills/reaps the child, restores the handler and writes FINAL FAILED without ALL_DONE.
- A mocked monotonic deadline stops validation after two of three episodes; latest exists but best is absent. Injected partial torch.save failure leaves prior latest bytes intact and removes its temp file; a subsequent successful write replaces them. Metadata says weights_only/exact_resume=false.
- Real parent checkpoint deserialization with scalar synthetic state dictionaries rejects missing, corrupt, nonfinite (Inf), and wrong-key state before Pool creation/output creation. The valid synthetic state writes one output record through a fake Pool.
- Preflight accepts all six valid synthetic checkpoints and matching status digests, then rejects a mismatched digest and unvalidated status.
- Existing best/latest/status/log paths are refused before building a model, and existing eval/generator raw artifacts are refused before creating a Pool, preserving sentinel bytes.

## Execution boundaries and limits

No scientific training/evaluation, original checkpoint deserialization, original episode read, GPU use, repository modification, local commit, push, or main merge occurred. All fixture writes are under `review_r0/`. The command used CPU10, nice10, CUDA hidden, all numerical library threads1, virtual memory4GiB, and timeout60s/-k5s. Child source uses min(inherited cap,16GiB), retaining the4GiB hard cap.

Host logs: `kernel_during.log` was persisted during execution and `kernel_after.log` after it; both contain zero Machine check/segfault/general protection matches. The pre-start kernel was read with no fault matches visible in returned truncated output; its full text was not persisted. Thus this audit's durable logs independently establish zero mid-to-end faults; root's separate before/after logs supply the full start binding.

Atomic writes were checked against an injected serialization failure, not power-loss durability. Process controls used fake scripts and scalar mocks, not scientific model/data paths. The original manifest is a post-stop binding, not original-launch provenance. Original bytes were not mutated by this reviewer; full original-directory hash comparison is left to root's preservation record, rather than overstated as independently measured here. Shell syntax/env/import changes were inspected read-only. No scientific claim or readiness-to-run approval follows from this runtime audit.

Git Traceability: Branch vnext/dev; Base SHA c063d0b03e256182cb48a073bd1c6baf09d183be; New Commit SHA NONE (read-only review); Changed Files external review_r0 only; Tests 7 independent methods, 6 PASS/1 P2 failure; Working Tree not modified by reviewer; Remote Push NO; Main Merge NO; Raw/Checkpoint Integrity original bytes not written or deserialized, synthetic fixtures only.
