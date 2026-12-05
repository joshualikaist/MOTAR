# Amendment A1 to PLAN_STUDENT_IMITATION_2026-12-05 (before any data)

Dated 2026-12-05, written after S0 and code review r2, **before any S1–S6 run**. The committed plan is not edited;
this file states what changed and why. Usage: USAGE_UNKNOWN.

1. **Run-to-run determinism on CUDA (S0 finding).** Two identical CUDA collections (N = 64, 600 steps, β = 0, untrained
   student, 20 bars) differed in the recorded actor observation from step 1: 37,443 of 37,917 samples
   (`~/motar_tmp/vnext_student_20261205/s0/diag_twin.log`; with cuDNN deterministic still 37,443,
   `diag_twin3.log`). Cause: `belief.PresenceBelief.update` sums the target-presence motion transport with a float
   `scatter_add_`, which on CUDA adds with atomics in a run-dependent order (ulp differences in `actor_belief`, then
   closed-loop divergence through the student). Fix: `gpu_port.DeterministicPresenceBelief` (used by
   `BatchedPipeline`) sums each cell's incoming mass by an ordered gather in the same order as the CPU
   `scatter_add_`. It is bit-identical to the original on the CPU (`tests/test_vnext_gpu_port.py::DeterministicBeliefTest`,
   Level A legacy byte-equality unchanged) and deterministic on CUDA (repeat: 0 of 37,917 samples differ,
   `diag_twin4.log`; N1 PASS, `n1_run3.log`). Consequence: CUDA runs of this code are not byte-reproductions of
   earlier CUDA cohorts (R7 teacher numbers, §3.1 throughput, GPU-port Level B); those stay descriptive references.
   The CPU reference modules are byte-unchanged.
2. **`torch.use_deterministic_algorithms` is not set** (plan §12.3 said `True, warn_only=True`). On torch 2.4.1 it
   makes the broadcast `index_put` in `belief.CVTrack.reset` raise (`diag_twin2.log`). Kept: TF32 off, cuDNN
   deterministic, benchmark off, `CUBLAS_WORKSPACE_CONFIG=:4096:8`. Reproducibility is gated by S1.
3. **S1 calibration gets two extra repeats** (review r2 P3-1): besides the plan's N = 64 / 150 steps / 20 bars / β = 1
   repeat (`calib`), a repeat at 205 bars with β = 1 (`calib205`) and one at 205 bars with β = 0.5 and an untrained
   student (`calib_mix`). Each must be identical with its negative control (seed 7003) differing; any failure is the
   §8.1 stop (pairing NOT_SUPPORTED, replay disabled).
4. **Smoke-only flag.** `train --smoke-ignore-gate` continues past G-BC; it is refused without `--allow-dirty`, so it
   cannot be used from the pinned clean tree.
5. Independent code review: r1 FAIL (watchdog thread never ran, fixed), r2 PASS_WITH_FINDINGS (0 P1); copies in this
   folder as `REVIEW_code_r1.md`, `REVIEW_code_r2.md`.
