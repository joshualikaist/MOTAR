**HOLD.** The supplied sources contain safety and replay defects that prevent acceptance of this repair unit.

Reviewer: Codex, GPT-6 family; exact serving model identifier unavailable. Root account usage: **USAGE_UNKNOWN**.

I inspected the supplied git diff and all 16 supplied full-source blocks directly. SHA256 values identify the supplied packet; I did not independently verify them. No tools, tests, GPU work, or source changes were performed. Checks below are proposed reproductions, not observed execution results.

1. **P1 — Static obstacles can lose their occupancy protection through target proximity.**
   **File/function:** `motar_vnext/pipeline.py`, `VNextPipeline.filter_classes`.

   Every voxel within 0.65 m of a recent track receives target association, including static-bar voxels. Subsequently, FREE classification, log odds ≤ −1.6, and sufficiently recent observations release its occupancy hold. Proximity does not establish that the previous obstacle was the target. This reopens the close-bar free-carving failure that the hold was introduced to prevent.

   **Reproduce:** Start with a held static-bar voxel; place an active, recent track within 0.65 m. Apply the existing close-bar erosion scenario until that voxel satisfies the FREE thresholds, within three seconds of association. Compare against the identical scenario with the track outside the footprint. The first case releases the hold despite unchanged GT bar geometry.

2. **P1 — Moving-obstacle collision judgement uses the preceding obstacle position.**
   **Files/functions:** `navrl_vnext.py`, `observe`, `command`, `judge`, `boxes`; `bench.py`, `run_batch`.

   The wrapper advances the target and vehicle through an interval, then judges obstacles using `self.t`, which advances only in the following observation. The bench similarly updates obstacles at interval start and uses that geometry for post-step collision judgement. Rendering and collision therefore refer to different physical instants. Neither path performs a swept vehicle–moving-obstacle collision check.

   **Reproduce:** At time zero, set obstacle phase to zero. Place a stationary vehicle 0.4875 m ahead of its centre along x, with matching y and flight altitude. With obstacle half-width 0.30 m, initial clearance is 0.1875 m. After 0.1 s, obstacle displacement is approximately 0.015 m and clearance becomes 0.1725 m—inside the wrapper’s 0.18 m crash radius. The current judgement still queries the earlier clearance.

3. **P2 — Target-association timestamps do not follow time rebasing or resets.**
   **File/functions:** `motar_vnext/pipeline.py`, `shift_time`, `reset`, `reset_map`, `filter_classes`.

   `target_assoc_t` is newly persistent state, but none of those lifecycle functions updates it. After the 600-second rebase, an old association can satisfy `t - target_assoc_t < 3` for hundreds of seconds because the difference is negative.

   **Reproduce:** Store association time 590, move the track away, and rebase by 600. At internal time 0.2, the association is actually 10.2 seconds old, but the expression evaluates as `0.2 - 590 < 3`. Supply an otherwise eligible FREE voxel and verify that its hold is incorrectly released.

4. **P2 — Detector width is calculated from LOS-shrunken corners.**
   **File/function:** `motar_vnext/detector_emulator.py`, `emulate`.

   The new oriented-box projection reuses corners multiplied by `corner_shrink=0.8`, which is intended for occlusion sampling. Consequently, the noiseless apparent frontal width is approximately 80% of the sampled physical width. This biases size-based range upward and changes detection probability and RGB-D association.

   **Reproduce:** Use an unobstructed, distant, frontal target of width 0.191 m, unit range scale, and zero box noise. Check `det.w * Z / fx`: it should approach 0.191 m but instead approaches 0.1528 m. Use unshrunk geometry for projection and retain shrunk corners for LOS sampling.

5. **P2 — The configured 5° value does not bound target tilt to 5°.**
   **File/function:** `motar_vnext/realism.py`, `target_attitude`.

   The function independently adds 5° roll and pitch oscillations to acceleration-derived attitude. Even at zero acceleration, simultaneous 5° roll and pitch produce approximately 7.1° total tilt. With 1 m/s² forward acceleration and both phases at π/2, pitch is approximately 10.8° and total tilt approximately 11.9°.

   **Reproduce:** Call with velocity `[1,0,0]`, acceleration `[1,0,0]`, time zero, both phases π/2, and `wobble_deg=5`; measure the angle between body z and world z. The supplied test verifies isolated oscillation amplitude, not a total-tilt limit. The required interpretation must be explicit before accepting the 5° criterion.

6. **P2 — Reward analysis unconditionally selects historical first-detection behavior.**
   **File/functions:** `tools/vnext_order_analyse.py`, `recompute_rewards`, `kb_table`, `analyse`.

   Runtime rewards enable `first_detect_aligned` for the moving task, while analysis always defaults it to `False`. Thus the analysis cannot reproduce logs exercising the new alignment gate. Historical replay is preserved only by applying the historical setting to every log.

   **Reproduce:** Construct a logged step with correct confirmed tracking, speed above 0.3 m/s, movement angle above 28°, and unpaid detection credit. Current runtime pays zero first-detection bonus; default analysis pays +2. V3 must fail. Record and select the reward contract per log, retaining an explicit historical fallback.

7. **P2 — FINAL placement still creates large, unchunked geometry tensors.**
   **File/functions:** `navrl_vnext.py`, `place`, `segment_blocked`, `_clear`.

   Increasing FINAL candidates from 128 to 1,024 multiplies these allocations eightfold. Chunking `segment_box_clearance_xy` does not bound the earlier LOS and clearance operations. At 128 environments and 207 obstacles, each LOS slab tensor `a` or `b` occupies approximately 310.5 MiB; both coexist with additional large intermediates. At 402 obstacles, each occupies approximately 603 MiB.

   **Reproduce:** Profile peak CPU RSS for FINAL placement at 128 environments with 205 and 400 static bars, including moving obstacles. Compare candidate counts 128 and 1,024. Chunk the candidate dimension throughout placement before claiming bounded temporary memory; no OOM was established by this review.

8. **P2 — Scene conversion silently discards the new target model.**
   **File/function:** `motar_vnext/scene.py`, `BarScene.to`.

   `.to()` does not propagate `target_q` or `target_quad`. A converted quad scene therefore becomes an axis-aligned solid-box target, changing rendering while preserving its other scene data.

   **Reproduce:** Set `target_quad=True` and a nonidentity quaternion, then call `.to("cpu")`. Verify that the returned scene has `target_quad=False` and `target_q=None`; compare raycasts through a quad gap before and after conversion.

9. **P2 — Bench placement can remove static bars instead of rejecting placement.**
   **File/functions:** `motar_vnext/bench.py`, `_place_target`, `run_batch`.

   `_place_target` returns an argmax candidate even when none is clear. `run_batch` then zeroes static-bar radii within 0.6 m of that target. This changes the obstacle layout to accommodate placement and violates static-bar preservation.

   **Reproduce:** Force all placement candidates to fail clearance, with the selected candidate overlapping a bar. Snapshot bar radii before placement and inspect them afterward. Placement should retry or fail explicitly while retaining the original bars.

The normal R5/R6 continuation repair is structurally sound on inspection: obstacle and CV-target checks are combined for the same brake or hold rollout, and the hold rollout shares yaw and queued-command chronology. R6 also now tests the escape continuation `pts_e` against the target. However, the supplied regressions do not directly exercise an obstacle-feasible escape whose escape continuation alone violates target keep-out; add that negative case and a target-displaced positive control.

Actual target velocity changes are explicitly bounded before displacement, and swept steps are checked against route geometry before commitment. The historical carrot-clearance proof no longer directly establishes safety after both smoothing and velocity projection, so dense-corner and route-transition checks must verify sustained motion, acceleration bounds, and absence of route-failure aborts.

The sky implementation preserves real hits and restricts false returns to no-hit upward rays. Its probability and range distribution are explicitly priors; the packet supplies no calibration evidence.

Vehicle/gain installation remains **unverified**: `navrl_vehicle_rand.py`, the controller implementation, and any independent gain installer were not supplied. The reviewed entry explicitly installs vehicle randomization but only validates and records gain settings. Installation receipts and CPU assertions against actual plant/controller parameters are needed to establish the requested installation criterion.

These findings support **HOLD for this packet**, with no runtime qualification or training-readiness acceptance.
