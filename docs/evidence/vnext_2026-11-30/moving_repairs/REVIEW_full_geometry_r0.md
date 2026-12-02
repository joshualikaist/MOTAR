# Independent R4 source/placement review r0 — FAIL / HOLD qualification

Reviewer: delegated Codex `/root/r4_review_resume`; inherited model, exact model identifier unavailable. Read-only review of HEAD `a58b1f2b2c33eb68e69d2c15c5a89da4ccf9ffe4` source captured in this audit's `src/`. Moving-target SHA-256 `7298b5924d53e3959dc30bdb3dd8469ce03a7d385fdf4a58e000a2d636feb553`; bench `ed5670e1f9334c800bf437972cfe64123b41527f44db0098bb9b5c7fc6952d94`; wrapper `5a0b59949c9566cfa8aaef65b719ecc76f64c21783923f94ffd2ab4422d19cfe`. Exact complete bindings are in `SOURCE_BEFORE.json`.

## P1 — Isaac route initialization actually teleports nearby moving obstacles

`navrl_vnext.py:1307–1314` obtains `dc` from `MovingObstacles.route_geometry()`, which returns `self.centre` without cloning (`realism.py:104`). Assignment to `dc[ids]` at line1312 therefore overwrites the actual obstacle trajectory centres, moving any centre within2m of either target or robot to `[1000,1000]`. This removes the obstacle from sensing, collisions and route geometry together. It is not merely a conservative planner adjustment and violates obstacle preservation.

Independent exact-method fake-runtime control: target `[0,0,1.5]`, robot `[-10,-10,1.5]`, moving centre `[1.5,0]` becomes `[1000,1000]` after `_init_routes`. Paired far-centre `[5,5]` remains unchanged. The real `_init_routes` method and `MovingObstacles` implementation are exercised; only the route target reset is a recorder, so no Isaac/GPU is required. See `check.py`, `checks.json`.

Fix: never write through the returned centre alias; preserve actual obstacle positions/count. Use a shared immutable conservative route-geometry construction for placement and reset. A rejected start or inadequate geometry must stay an explicit rejection/failure, without remote relocation of obstacles.

## P1 — R4 placement and actual route initialization use different geometry

Bench: `_place_target` evaluates the new room predicate against static bars at `bench.py:289`. The two default moving obstacles are inserted later at345–363, then reset uses all bars at373–374. Dynamic placement checks only target/robot point separation. A later inserted obstacle can split or shrink the target's connected component even though that point remains clear. The R4 prefilter is thus not applied to the actual initialization geometry.

Isaac: `place` obtains `self.boxes(task)` (`1382`), whose dynamic rows are instantaneous phase boxes (`884–887`). `_clear` checks this geometry. `_init_routes` then replaces the dynamic rows with full swept boxes (`1305–1314`). A target accepted as route-safe/room-eligible during placement can be unsafe under the actual reset geometry.

Independent deterministic Isaac control that does not trigger the alias-mutation branch: moving centre `[1.75,1.1]` has Euclidean target distance >2m, phase π/2; target at `[0,0]`, support .15m, default .75m tracking margin, arena ±20m. Real `_clear` **accepts** the instantaneous box. The same `route_start_room_mask` **rejects** the full swept geometry captured from real `_init_routes`; the moving centre stays unchanged. This establishes the mismatch without attributing it to a specific random cohort failure.

Fix: apply the same full conservative static+dynamic geometry to candidate selection and route reset. For bench, after dynamic placement confirm the selected target is room-eligible under all final boxes, with bounded obstacle resampling that preserves counts and explicit failure; alternatively arrange candidate selection after final geometry. For Isaac, share a route-boxes builder between placement and reset, without mutation. Retain instantaneous geometry for sensing/collision if appropriate, distinctly from the conservative route boxes.

## R4 predicate and limits

The shared `start_has_route_room` itself is a conservative necessary topology prefilter: exact point/connector safety, same cached raster/component and free3×3 goal-anchor mask, at least the minimum cruise-leg distance. Placement uses the maximum configured speed; reset uses its sampled speed. The predicate consumes no scene RNG and does not relocate candidates. It truthfully does not certify actual corner feasibility or future continuation. Existing bounds, explicit sticky failures, vector acceleration and velocity-direction limits remain in execution checks; no source-level stationary endpoint fallback was found.

The new ≥200 complete60s episodes per20/205 static bars, including both moving obstacles, is **NOT_RUN** by this review. Old R3 passing episodes cannot qualify this source. Passing focused tests do not establish full geometry acceptance, no endpoint stops over60s, contact0 or route-failure0 for the full matrix. Driver correctness is a separate review scope. Overall verdict remains FAIL for the two source findings / HOLD qualification, with no GO, teacher, Isaac or performance claim.

## Validation and traceability

Independent controls PASS;13 focused tests PASS in32.557s,0 failures/errors. Kernel crash-pattern count0→0. Results are recorded in `checks.json`/`check.log`. Run cap: CPU10, nice10, CUDA hidden, one Torch/BLAS thread,8GiB virtual memory, timeout120s. Snapshot hashes before and after match; root concurrently repaired only working `bench.py` and `navrl_vnext.py` after this snapshot, recorded separately in `SOURCE_AFTER.json`. This report concerns the original snapshot, not that repair.

Usage: root's explicit renewed100% user report inherited; last observation is not live telemetry. No quota or deadline inferred from elapsed time.

**Git Traceability:** Branch `vnext/dev`; Base SHA and reviewed HEAD `a58b1f2b2c33eb68e69d2c15c5a89da4ccf9ffe4`; New Commit SHA NONE; Changed Files own external `review_source_r0/` only. Tests see machine-readable record. Working Tree initially clean, concurrent root bench/wrapper edits afterward. Remote Push NO; Main Merge NO. Raw/Checkpoint Integrity: existing source/raw/checkpoint bytes were not modified by reviewer. Source snapshots are private audit copies.
