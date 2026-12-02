# Independent R4 full-geometry source/runner review r1

Reviewer: delegated Codex `/root/r4_review_resume`, inherited model; exact model identifier unavailable. Read-only review of the source patch over HEAD `a58b1f2b2c33eb68e69d2c15c5a89da4ccf9ffe4`. Verdict: **PASS within source-repair and bounded metric-control scope; full qualification HOLD / NOT_RUN**. No open P1/P2 found in this reviewed scope. This is not a full-cohort, teacher, performance, GPU or Isaac qualification.

## Prior findings

- **r0 obstacle-teleport P1 fixed.** `route_boxes()` clones box tensors and replaces only those copies with the full dynamic sweeps. `_init_routes` no longer mutates `MovingObstacles.centre`. Near and far obstacle controls retain their actual centres and pass the same complete geometry to the route target.
- **r0 placement/reset geometry P1 fixed.** Isaac `place()` applies `_clear` to `route_boxes` for hidden and in-view candidates; `_init_routes` uses the same builder. Sensing and LOS retain instantaneous boxes. The unsafe instantaneous-only candidate is rejected by full geometry while a clear candidate remains accepted.
- **Bench full-geometry P1 fixed.** Before accepting the dynamic obstacle positions, the bounded placement loop now tests the selected target against all static bars plus the same conservative .95m dynamic envelopes used by reset. Topology rejection resamples the dynamic positions, preserves both obstacles and leaves the already selected target unchanged. All accepted dynamic placements pass this final geometry check. `simulation_hook` runs after actual route initialization and exposes its actual target and dynamic objects.

The shared R4 room predicate remains a necessary start-topology filter, not proof of corner feasibility or indefinite route viability. Explicit failures remain failures. It does not relocate targets, relax acceleration/heading limits or add endpoint stationary fallback.

## Independent controls

- Four supplied full-geometry tests PASS,0 failures/errors. These cover unsafe/safe candidates, near/far obstacle-centre immutability, copied route geometry versus instantaneous sensing geometry, and the post-initialization hook with two actual moving obstacles.
- Additional independent bench control forces the first full-geometry topology verdict to reject, then requires a real eligible verdict after resampling. Two final-geometry calls occurred; dynamic centres changed, target stayed unchanged, both moving obstacles remained. This exercises the new retry branch with a positive acceptance control.
- Additional independent relative-sweep controls reject an endpoint-safe crossing and accept a separated crossing. Conservative near-tangent rejection and far-tangent acceptance exercise the sine/chord error allowance, `0.000046875m` at default dt. Both nonzero acceptance and rejection are established.
- Final metric runner normal control completes one environment ×4 steps, error null, static and dynamic swept unsafe counts0, velocity/displacement agreement≤1e-5, and nonzero static/dynamic positive and negative calibration counts.
- Final metric runner reset-failure and first-step-failure controls both preserve JSON and NPZ error receipts with0 completed steps. A separate injected metric exception after the third position append preserves its original error,2 fully measured steps and3 attempted steps; it does not lose the receipt to array-shape processing. The reviewed trim repair is effective.

Evidence: `checks.json`, `runner_checks_final.json`, `fault_check_final.json`, `fault_injected_final.json`, logs and scripts in this directory. Short runs used CPU10/nice10, CUDA hidden, one Torch/BLAS thread,8GiB virtual-memory cap and timeout120s. Kernel crash-pattern count0→0; pre-count source is the preceding r0 audit's recorded post-count, observed before these controls. No owned process remains running.

## Metric review and limits

The runner captures the actual post-reset `GTRouteTarget`, full planning boxes and two moving obstacles, then keeps every environment active. It independently differentiates recorded positions for velocity, vector acceleration and velocity-direction rate; recorded velocity includes the initial rest-to-motion acceleration, and displacement agreement must be enforced by the cohort driver. Heading is velocity direction, not target body yaw.

Static support-inflated continuous slab checks and strict admissible boundary checks cover every measured position chord. Dynamic checks use relative target/obstacle chords, rectangle half extents plus conservative target support, and the analytic sinusoid/chord deviation bound. `moving_obstacle_swept_checks` counts environment-step certificates, each the conjunction of both obstacle checks. Sampled support clearance uses conservative planning envelopes, not an omitted moving-obstacle geometry. NPZ now retains planning boxes, support, bounds, phases and dynamic half extents for independent data reanalysis.

Failure receipts are data records: the metric script can exit0 after writing an error record. The cohort driver must fail closed on `error`, incomplete steps, absent/nonfinite metrics, failed controls, source changes, nonzero unsafe/contact/zero-speed counts and violated motion bounds. This report does not certify a driver version or future prospective plan.

Position-derived acceleration excludes the first transition because no pre-initial position exists; the reported-velocity acceleration series includes it from the explicit initial zero velocity. The combination is meaningful when velocity/displacement agreement is checked. Slow intervals remain `NOT_CLASSIFIED`; no unnecessary-stop classification, motion diversity, actual straight-duration distribution, ETH match or TM-v2 adoption is established.

The new fixed ≥200 complete60s episodes at each20/205 static-bar density, with both moving obstacles, remains **NOT_RUN by this review**. A four-step positive control cannot establish those acceptance metrics. Old R3 passes remain separate failed-lineage evidence.

## Exact bindings and traceability

Final source and runner bindings, checked again after controls, are in `SOURCE_FINAL.json`:

- `moving_target.py`: `7298b5924d53e3959dc30bdb3dd8469ce03a7d385fdf4a58e000a2d636feb553`
- `bench.py`: `3c08a6d57bdcfe8c33db2ebf4c38b1340a040203e817d8791bffdb0855097046`
- `navrl_vnext.py`: `14d1cd27d54fc59c73299b685b56bac28e0d1f8cf10a34057dee29e2ce08fec3`
- `tests/test_vnext_full_route_geometry.py`: `a8d37d9462dbc1d80bdd3d35a3406be4cbd02e7fc2c89b319dda3b16b7888760`
- Final `measure_full_route.py`: `8cf9e842b97a6d0acc1ee68b9207f6cae3d09c11a45084d4f31c309f8b10e576`.

Source snapshots are byte-unchanged and still match the working production files. The earlier runner copy `4299e58e…` was superseded during review by additive metric/provenance fields; all receipt controls were repeated on the final runner above. Earlier copies and outputs remain preserved. Usage inherits the root's user-reported100% observation at `2026-12-02T04:57:04.596637+00:00`, LAST_OBSERVED_NOT_LIVE; no live quota or deadline was inferred.

**Git Traceability:** Branch `vnext/dev`; Base SHA `a58b1f2b2c33eb68e69d2c15c5a89da4ccf9ffe4`; New Commit SHA NONE; Changed Files only own external `review_source_r1/`. Tests/controls as above. Working Tree has root-owned bench/wrapper/new-test changes, not changed by reviewer. Remote Push NO; Main Merge NO. Raw/Checkpoint Integrity: no prior source/raw/checkpoint bytes edited; only private snapshots and new audit outputs created.
