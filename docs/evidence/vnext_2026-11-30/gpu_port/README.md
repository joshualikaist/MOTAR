# vNext GPU port (D-2026-12-04-6): batched bench / teacher / DAgger path

DEV engineering record, 2026-12-04. Local branch `vnext/gpu-port` (base `vnext/dev` 0460b542). This folder records
the port and its equivalence evidence. Results numbers come from the JSON files named below; raw run directories stay
outside Git under `~/motar_tmp/vnext_gpu_port_20261204/` (SHA-256 bindings in `BINDINGS.json`).

Read in this order:
1. `PLAN.md`: inventory, architecture, equivalence criteria. Section 4a (Level B criteria) was fixed before any
   Level B data. 4b (route_fail exclude) and 4c (after review r1) are amendments, also written before any Level B
   result was read. 4d records a mistaken comparison against a stale file, 4e a digest-timing bug found after the
   53f112e0 results were seen (recorded verdicts kept), and 4f the corrections after review r2. None changes a criterion.
2. `REVIEW_r1.md`: independent review r1 (Claude Opus 5.5 subagent), verdict FAIL. Fixes in 53f112e0 and e68ff592.
   Per review r2, P1-1, P2-1 and P2-5 are resolved, P2-2 is LIMITED_VALIDITY, and P2-3 and P2-4 are partly resolved.
3. `LEVEL_A_AND_PERF_2026-12-04.json`: Level A (restructured path == `bench.run_batch`, byte for byte) and the CUDA
   throughput sweep.
4. `LEVEL_B_RESULT_2026-12-04.json`: Level B (counter RNG, CPU vs CUDA on identical scenes), positive / repeat /
   known-bad controls.
5. `REVIEW_r2.md`: review of the fixes and the final evidence.

What changed in the code: new files only. The CPU reference modules (`bench.py`, `pipeline.py`, `local_map.py`,
`safety_filter.py`, ...) are byte-unchanged, so sealed-runner source pins are unaffected.
- `motar_vnext/rng.py`: counter RNG, identical on CPU and CUDA, independent of N.
- `motar_vnext/gpu_port.py`: sync-free and device-constant replacements; the claims are tested in
  `tests/test_vnext_gpu_port.py`.
- `motar_vnext/bench_batched.py`: `run_batch_batched` in two modes. rng='legacy' reproduces `bench.run_batch` on the
  CPU. rng='counter' runs on CPU or CUDA; scenes are prepared on the CPU and tagged with a per-env `scene_digest`.
- `motar_vnext/imitation/dagger_batched.py`: batched DAgger collection (scene prefetch) and BC on the device.

Deliberate differences of the counter mode from `bench.run_batch` (disclosed; none changes an alive env's record
except through its own scene):
- per-env counter streams instead of shared generators;
- one route generator and one route target per env (the shared generator couples envs:
  `~/motar_tmp/vnext_gpu_port_20261204/FINDING_route_rng_coupling_2026-12-04.md`);
- the target support is the config bound, not the batch maximum;
- per-env moving-obstacle retries;
- the target trajectory is precomputed and keeps moving after its env ends;
- `alive.any()` is checked every `sync_every` steps;
- opt-in `route_fail='exclude'` (outcome ROUTE_FAIL = -2) instead of aborting the batch;
- `raycast_ew` is element-wise. It is not bit-equal to the einsum raycast: the float32 quadratic's conditioning gives
  ~1e-4 m at far bars.

## Status (2026-12-04, commit e68ff592)
- Level A, CPU, rng='legacy' against `bench.run_batch`. Every result field is equal:
  - R4 planner, 30 steps;
  - R6 planner, 120 and 600 steps;
  - R6 teacher, 120 and 600 steps, the latter with terminal outcomes;
  - in two 53f112e0 log lines, only the two metadata keys added at that commit differ (PLAN 4f).
- Level B (teacher R6, N = 64, 600 steps, seed 101), verdicts per PLAN 4a/4c:
  - Main, CPU vs CUDA: **LIMITED**. B0 scene gate ok. B1 decision agreement 0.909 < 0.98. B2 outcome agreement
    0.906, which is 58 of 64 and one episode above the 0.90 bar. B3 every class rate inside its Wilson half-width.
    13 of 64 envs diverged; first-divergence step quartiles 113 / 270 / 322.
  - Known-bad: **FAIL** as required (B1 0.471, B2 0.813).
  - Positive control, CPU vs CPU: PASS, bit-identical decisions.
  - CUDA repeat: PASS. Decisions and outcomes are bit-identical; returns differ by up to 1.9e-6 (review r2 P2-B).
  - The runs at e68ff592 reproduce those at 53f112e0 bit for bit.
  - Recorded failures stay as recorded: 53f112e0 B0 FAIL (digest-timing bug, PLAN 4e); a stale-file comparison,
    INVALID (PLAN 4d).
- Separation is weak. On B2, the gated outcome-level criterion, the known-bad port is only 6 episodes from the
  correct one. A smaller port error could also read LIMITED. A PASS/FAIL that chaos does not decide needs a new
  preregistered check (for example a teacher-forced per-step decision comparison).
- Throughput, CUDA, final code, teacher R6, 150 steps, measured in `LEVEL_A_AND_PERF_2026-12-04.json`:
  - N = 256: 566 env-steps/s; N = 512: 600 env-steps/s.
  - nvidia-smi utilization.gpu over the loop window: 93.6 % and 97.2 %. Method: sample-count alignment at 250 ms;
    the runs overlapped the CPU Level B reference job.
  - Peak 6.6 MB/env allocated; 5.1 GB reserved at N = 512.
  - The unported-bench baseline (154.7 env-steps/s at N = 64) was reported by the coordinator; it is not in this
    unit's JSON.
- DAgger / BC on CUDA (`dagger_cuda_e68ff592.json`): engineering smoke only. It ran from the worktree at e68ff592
  (unpinned) on a shared GPU. Labels CPU vs CUDA agree within 7.2e-7. Observations differ in every sample (map-bit
  flips, review r2 P2-D, no breakdown).
- **Not adopted for training. Open:** a user decision on LIMITED, plus review r2 P2-A..D (PLAN 4f) and its P3 list.
