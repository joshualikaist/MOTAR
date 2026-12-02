# Independent runtime repair review r1

Verdict: **PASS for the exercised synthetic runtime repair scope**, with the limits below. No open P1/P2 finding remains from this review. This is not scientific qualification or permission to start a new run.

Reviewer: Codex delegated fresh-context reviewer `/root/nmf_runtime_review`; model **UNKNOWN** (not exposed). Inherited account usage is the user's 90% snapshot at 2026-12-02 13:05:44 UTC, not live telemetry. Branch vnext/dev; base c063d0b03e256182cb48a073bd1c6baf09d183be. Source binding: `../SOURCE_FROZEN_r1.json`, verified against all21 listed files. Runtime train.py SHA-256: `136bcc4bde3be53bdbe0f3bc5210ad0f9f3cf52c75244274efd87fb6a22b35e2`.

## Finding resolution

The r0 P2 was reproduced before repair and remains preserved in `../review_r0/controls_r0.log`, its observed.json and REVIEW_r0.md. With a scalar model and two validation episodes returning no log probabilities, the r0 code published a zero metric and `best_validated=true`. Its scored positive was accepted.

R1 separates coverage completion from usable validation, requires scored_episodes >0, and returns `no_scored_episodes` with nll=None for an entirely censored cohort. The independent control was copied unchanged into a new directory and rerun. It now rejects the unscorable best while accepting the scored positive. This closes the observed P2; no historical failure artifact was rewritten.

## Independent controls and measured results

`controls_r1.log`: **7 independent test methods PASS in9.390s**; 18 actual subprocess phase-failure controls and1 full positive pipeline. The reviewer wrote these controls separately from the producer's test suite. Scalar tensor/mock episode fixtures and fake subprocess scripts were used throughout.

- Every phase failure stops the fake pipeline without ALL_DONE. This includes each of the six parallel training arms, missing preflight passage after training failure, both evaluation phases, both analysis phases, both generators, the initial tests and all plotting phases. Owned children are cleaned. The complete positive traverses both evaluation/analysis cohorts and ends with `EXECUTION_COMPLETE_NOT_CLAIM_VERDICT`.
- An actual SIGTERM to pipeline main after launch of an owned sleeping subprocess yields nonzero return, child termination/reaping, restored signal handler and FINAL FAILED without ALL_DONE.
- Shared monotonic train/validation budget stops validation after two of three mocked episodes; latest is preserved and no best is published. One in-flight episode/checkpoint I/O may overrun by design. This checks episode-boundary enforcement, not a hard real-time deadline.
- Injected serialization failure after a partial temp write preserves prior latest bytes and removes the temp file. A valid replacement then succeeds. Metadata explicitly describes weight-only checkpoints and `exact_resume=false`.
- Actual parent checkpoint deserialization rejects missing, corrupt, nonfinite Inf, and wrong-key synthetic state dictionaries before output creation or Pool creation. A compatible scalar checkpoint is accepted and the fake Pool produces one result record. This is a non-vacuous parent-preflight test.
- Six compatible synthetic checkpoints with validated matching status digests pass preflight; a digest mismatch and unvalidated status fail.
- Existing best/latest/status/log and generator/evaluation output paths are rejected before model/Pool creation, preserving sentinel bytes.
- All69 original manifest entries hash-identically to the post-stop original manifest, including the original checkpoint bytes; all21 frozen successor entries match SOURCE_FROZEN_r1. These are byte hashes only: no original checkpoint/episode was deserialized. The post-stop manifest is not a reconstructed launch binding.

## Machine binding, preservation and limits

`BINDINGS.json` records the host, interpreter, affinity, source/manifest SHA-256, all artifact hashes existing at binding time and the independent integrity comparisons. `bindings.py` is the recorded hash procedure. It measured source_mismatches=[], original_mismatches=[], kernel_fault_counts={before:0,after:0}. Durable kernel logs are `kernel_before.log` and `kernel_after.log`.

Commands used CPU10, nice10, CUDA hidden, OMP/MKL/OpenBLAS threads1, VM4GiB and timeout60s/-k5s. Actual fake children inherit the4GiB hard memory cap. All audit compute has ended. All reviewer writes are in review_r0/review_r1; source, raw scientific artifacts and repository files were not changed.

No NMF model was constructed for training/evaluation, no scientific episodes were consumed, no original checkpoint was loaded with torch, and no actual training/evaluation/GPU run occurred. Static inspection covered the source diff, import/env shims and entry point. This audit does not establish scientific accuracy, learning performance, run-time feasibility for the real workload, hard power-loss durability, or all multiprocessing worker-death behavior. The external phase timeout and owned-process cleanup were exercised with fake scripts; this is the bounded fail-fast scope claimed here.

Git Traceability: Branch vnext/dev; Base SHA c063d0b03e256182cb48a073bd1c6baf09d183be; New Commit SHA NONE (read-only reviewer); Changed Files external review_r0/review_r1 only; Tests7 independent methods PASS, 18 phase failures +1 full positive; Working Tree not modified by reviewer; Remote Push NO; Main Merge NO; Raw/Checkpoint Integrity69/69 post-stop manifest byte hashes preserved, synthetic tensors only deserialized.
