# Moving-task CPU implementation candidate and D5 closeout (2026-12-02)

**HOLD_QUALIFICATION. C1′ NOT_READY / NOT_RUN.** This is development work after
`15935f1`, including the user's concurrent decision commits `f3fccc1` and
`296fa1a`. No GPU, training, push or main merge was performed. The user reported
15% usage remaining and requested closeout; no new long unit was started afterwards.
See `VALIDATION.json` for source hashes, external evidence paths and exact limitations.

## Implemented candidate

- **Common continuation (P1 F2/F3).** Target and obstacle tests use the same yaw,
  response and queued-command chronology. An accepted brake/hold alternative
  must clear both on that one continuation; R6 escape uses its own target mask.
  An already-close moving track can leave the non-FINAL soft radius only while
  increasing separation after latency and preserving the FINAL floor throughout.
  The geometry oracle now checks all potentially intersecting bars using a
  conservative query-box exclusion, instead of selecting only 32 nearest bars.
  These remain nominal model checks, not a safety guarantee.
- **Planner A.** Confirmation velocity matching, bounded estimated-acceleration
  feed-forward, bearing-rate feed-forward and detection-gated RGB-D range
  association were added. Generic track-near erasure of static occupancy was
  rejected by review and removed. Sensor-only A remains **NOT_QUALIFIED**.
  A separate privileged teacher API uses target GT only after deployable track
  confirmation, keeps its latch separate, and requires R6_ORACLE with target
  protection. It does not add GT to the student actor. Its SEARCH still uses the
  student's subgoal; this is not a fully known-map search expert or a C1 driver.
- **Vehicle/motor priors.** Validated opt-in vehicle and gain randomization can
  install through the vNext entry. The C1 launcher selects inferred T/W 3.5,
  thrust spread 20%, motor imbalance 5%, motor lag 20–60 ms and gain spread 20%;
  action standard deviation is 0.225 normalized (0.45 m/s). B0 remains off by
  default. This uses the actual simulator mass to match translational T/W; it
  does **not** make the navrl_quad a measured 1.1 kg inertia/geometry model.
- **Target/environment.** Thin quad primitives with open gaps, per-episode
  width 0.165–0.222 m, acceleration tilt plus a wobble vector bounded by 5°,
  upward no-hit sky false ranges and two slow moving obstacles are implemented
  in the bench and wrapper. Primitive shape/thickness, sky probability and
  obstacle motion are explicit priors, not calibrated meshes or pixel statistics.
  Dynamic collision checks preserve the pre-physics position and use the
  matching endpoint time plus a relative swept test.
- **D-2026-12-02-5.** Tracking margin is 0.75 m. Exact tangent circular fillets
  have curvature-based speed limits and a backward/forward braking envelope.
  Realized displacement velocities are checked for total acceleration ≤1 m/s²
  and heading rate ≤45°/s, including corners. Several complete goal legs are
  planned ahead; dead-end tails are resampled before execution. Completed legs
  are rebased without changing the current primitive. There is no terminal-zero
  speed. Goal distances use episode cruise speed × U[3.5,9] seconds; obstacle
  detours and fillets mean this is a **leg prior**, not a demonstrated distribution
  of realized straight durations. Dense-scene qualification is unfinished.
- **I4 / placement / replay.** Blind translation cannot receive the first-track
  bonus, and the bonus can still be earned once after alignment. FINAL placement
  uses 1024 candidates with bounded memory. Current logs record reward settings;
  legacy replay is explicit. Historical outcome selection belongs to the static
  ordering runner, not every wrapper test with a stationary target. Historical
  records, preregistrations and raw data were not edited.

## Validation and reviews

- Closeout contract tests: **31 PASS / 7.444 s**, including D5 corner slowdown,
  realized acceleration/heading bounds, continuing goals, a 400 s small-buffer
  run, invalid-dt refusal, common-continuation positive/negative controls,
  geometry oracle omission regression, realism, I4, randomization validation,
  controller gain draws and isolation. Final-source closeout: **35 PASS / 14.566 s**, adding all four wrapper
  reward/outcome wiring controls after the replay correction. The broader
  ordering recheck timed out at 60 s; its full-suite result remains incomplete.
  Experiment index: **9 PASS / 0.342 s**. See `VALIDATION.json`.
- Earlier intermediate source: **123 core tests PASS / 109.317 s**. This predates
  D5 and the final review repairs and is not a current-tree full-suite pass.
- Final dense target cohort (24 × 60 s): **TIMEOUT at 180 s**, no cohort verdict.
  Integrated attempt: **TIMEOUT at 240 s**, with two failures visible before
  summary (the over-broad static outcome switch was subsequently repaired).
  That command also named three nonexistent modules. Preserve these attempts;
  do not count dots as an all-suite pass. Historical PUBLIC_CPU FAIL remains.
- CPU fake-task placement, 205-bar fixture: 128/128 valid for each of seeds
  69751, 69771 and 69811. This is not the Isaac placement floor.
- Pre-D5 privileged teacher development: 32 of planned 64 episodes serialized
  before stopping to implement the new rule. Seed 101 / 205 bars: 9 success,
  0 contact, 7 timeout; seed 102 / 20 bars: 8 success, 1 contact, 1 safe miss,
  6 timeout. No crashes or target-bar contacts. These used an intermediate
  oracle and are **LIMITED_VALIDITY**, not a matched improvement over 0/64 and
  not evidence for the final D5 source. Source bytes and outputs are retained.
- Kernel fault count: **0 → 0**. CUDA hidden; bounded CPU processes. Warp CPU
  checks can print CUDA-unavailable diagnostics; no GPU work was performed.
- `REVIEW_r1.md`, `REVIEW_r2.md`, `REVIEW_r3.md`: separate Codex CLI contexts,
  model header `gpt-6.1-sol`, read-only root-supplied complete source packets.
  Reviewers did not invoke tools, independently recompute hashes or run tests.
  Markdown trailing hard-break spaces were normalized in these copies; original
  report bytes and hashes remain external. Their findings drove repairs. R3's invalid-dt and unbounded-prefix findings
  are repaired and tested. Later lookahead/replay repairs have **not** received
  an independent re-review; there is no release/readiness GO.

## Required continuation

1. Finish the dense D5 cohort and profile route-planning cost. Preserve the
   timeout; optimize bounded goal planning if needed, then rerun in a new output.
   Measure realized straight durations and rate/acceleration maxima.
2. Fresh independent review of the final source and all repair deltas.
3. Qualify sensor-only A and the explicitly privileged teacher on the final
   moving task; preserve failures and inspect the remaining stale-target map
   protection/measurement lag. Do not substitute the limited pre-D5 numbers.
4. Let Claude rerun the 2.0 versus 1.2 m comparison on the eventual qualified
   source; the default remains 2.0 m. Leave WM files under Claude's ownership.
5. Obtain separate approval for Isaac DEV checks (moving target, dynamic
   collision chronology, actual randomization installation, I4/placement).
   C1′ preregistration and learning-driver qualification are still required.

External unit: `/home/fair/motar_tmp/vnext_repairs_20261202/`. Source snapshot:
`closeout_source_v2/`; failed attempts, packets, scripts and raw traces stay there.
The shared account-neutral session handoff names the single resume action.
