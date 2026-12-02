# vNext full-geometry route CPU validation v1 — 2026-12-02

Status at commitment: NOT_RUN. User authorizes resumed CPU experimental verification. No GPU, flight,
training, checkpoint replacement or TM-v2 adoption is included. This extends the approved route-repair
unit and preserves every old failed attempt. No premeasurement criterion is edited after execution.

## Source and sample

Source preparation: `docs/evidence/vnext_2026-11-30/moving_repairs/FULL_GEOMETRY_PREPARATION_2026-12-02.json`.
The frozen external PLAN.json binds the actual committed source, all imported package/planner bytes, driver
and metric runner before launch. Independent source review and independent driver review must pass before
launch; a positive preflight is necessary, not a measured gate result.

Fixed seeds:101,102,103,104,202,203,301;32 environments each;20 and205 static-bar slots, plus the default
TWO moving obstacles;600 control steps of0.1s per episode. Thus224 intended episodes per density and448
in total. Existing scene-generation inactive bar slots retain their original contract and are recorded.
Do not replace any failed seed or pool old/pilot results. These deliberately include known development
failures, so no held-out generalization claim is possible.

The normal bench initializes the actual scene, target and moving obstacles. A simulation-only hook captures
these objects AFTER the complete route reset, before any actor/teacher simulation. All target environments
then remain alive for60s. This is target-route qualification under full benchmark geometry; it is not an
end-to-end expert/ego/Isaac qualification. Shared target goal RNG differs from a full bench after the first
ego terminal event. Isaac wrapper geometry is covered by independent CPU controls, not an Isaac run.

## Frozen criteria

PASS requires every intended cell/episode to complete and all of the following, with independent results
review complete. Before that review the strongest label is COMPLETE_PENDING_REVIEW. Any failed, missing,
interrupted, invalid-schema or timed-out cell yields FAIL/INCOMPLETE, never a smaller passing-only cohort.

- Zero reset/route failures; each density has at least200 complete60s episodes (this fixed plan requires all224).
- Actual velocity-vector acceleration at most1.0m/s² and actual velocity-heading rate at most45degrees/s,
  including corners. Retain BOTH reported-velocity checks and independent position-difference checks;
  position-derived velocity must match reported velocity within1e-5m/s. Position acceleration has599 samples
  per episode; reported-velocity acceleration includes initial rest-to-first-motion,600 samples per episode.
- Zero support/obstacle contacts in point and independently swept checks, strict arena margins. Each cell
  has19200 static/full-envelope swept checks and19200 actual moving-obstacle relative swept checks, with
  nonzero accepted and rejected controls for both. The sine/chord deviation bound is included.
- Zero actual stationary steps after the initial state, and zero slow steps with remaining route<=1e-4m.
  Slow speed below0.3m/s is also reported without claiming that it is unnecessary. No stationary fallback.
- Source/runner/driver/plan hashes match before/after. Unavailable host telemetry or kernel crash-count
  increase prevents valid evidence; a host-fault attempt is INVALID_HOST_FAULT and preserved.

Current fixes preserve speed/acceleration/turn/margin/minimum-leg values, prohibit real obstacle teleport,
and share full swept geometry between placement and reset. Geometry resampling preserves moving-obstacle
count and is bounded. Start eligibility and resampling change distributions, so results belong to this new
repaired-motion lineage; historical TM-v1 WM/teacher results cannot be transferred.

## Execution and stop rules

Sequential cells on CPU0/2 (never4/5), nice10, one BLAS/Torch thread, CUDA hidden. Per-process VM<=16GiB,
per-cell timeout600s, overall timeout2400s; exact commands/PIDs are recorded. Timing is DEV diagnostic only,
never a latency or throughput acceptance claim. Keep the host free of other research compute for the matrix.
On first failure stop queued cells, preserve the current outcome and every not-run status; do not silently
retry. A repair requires a new source/output/plan amendment and the entire seed matrix again.

Save per-cell JSON and NPZ positions, reported velocities, route remainder, complete static planning geometry,
moving centres/phase/half extents, independent swept outcomes and source bindings. Driver receipts preserve
positive/negative controls, errors, host logs, intended/executed counts and resource limits. Analysis recomputes
physical metrics from raw positions and verifies hashes/counts; a fresh-context read-only reviewer audits actual
source, plan and data before PASS. No additional metric tuning or exclusion is allowed after measurement.

No claim about unnecessary-stop feasibility, diversity/ETH distribution, full TM-v2 adoption, teacher success,
GPU rendering, actor performance, flight or C1′ readiness follows from this CPU route gate alone.
