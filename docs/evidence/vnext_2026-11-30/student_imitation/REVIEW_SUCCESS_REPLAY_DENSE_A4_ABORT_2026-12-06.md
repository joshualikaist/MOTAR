# Independent A4 abort audit — R1

Reviewer: `/root/a5_review`. Provider/model: UNKNOWN (not exposed). Read-only metadata and SHA-256 inspection; no checkpoint unpickling, CUDA work or source mutation.

Verdict: **PASS_WITH_LIMITS** for 30 audited record checks. **A5 training GO is not granted by this report.**

A4 exited during its second training cell. The whole-GPU watchdog observed 7,813 MiB against the unchanged 7,800 MiB cap and exited rc 86. At the triggering sample PyTorch allocated memory was 1,793.077 MiB while its allocator reserved 6,916 MiB. Large cached allocation is an execution issue; these numbers do not establish learning failure or identify every live tensor.

The first cell remains valid: 656 environments × 600 steps, 388,187 eligible transitions, four PPO epochs, 592 accepted actor and 592 accepted critic steps, zero rejected steps, no rollback or cutoff. The full post-checkpoint SHA-256 matches its receipt (`1ed992d115c9aaa0375f90e8faa6ce70a54d2287614b21f4adaa796b06cd7018`, 9,176,594 bytes). Ten immutable external success episodes and their 640 replay rows remain present. The second cell has `PREPARED.json` but no completed `RESULT.json`, `_UPDATE.json` or post-checkpoint. It must not be counted as a completed batch.

Outer source and HEAD stayed exact, full kernel fault counts are 0 → 0, closure errors are empty and all owned CPU preparation groups ended. The whole A4 attempt remains **INCOMPLETE_DEV**; the first accepted update does not turn the original attempt into a completed result.

The first rollout's ten successes out of 655 admissible environments were collected before that update, on a different stochastic training cohort from validation. They are not a measured learning gain. No post-update validation or A/B comparison exists yet, so choosing a fixed number of further imitation iterations is unsupported. The existing plan already tests on-policy PPO A against PPO plus bounded successful-experience replay B from the same original initialization; continuing that paired protocol is the supported next experiment after execution repair, not treating one updated student as a qualified teacher.

Continuation review must verify full actor/critic/Adam, shuffle RNG, replay state and global RNG restoration; skip exactly completed A cell 0 while carrying its receipt into round 1, preserve the original incumbent and original B initialization, and never ingest the unfinished second rollout. The fresh amendment must name new output/source bindings and retain original negative evidence. CPU-offloaded snapshots and allocator release require exact state equivalence controls; actual full GPU effectiveness remains unproven until launch.

Machine-readable evidence, 30 checks and seven SHA-256 bindings: `A4_ABORT_AUDIT_R1.json` in this audit directory.
