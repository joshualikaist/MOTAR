# Teacher safety diagnosis: obstacle crashes and target collisions — 2026-12-04

DEV, read-only, descriptive. Existing traces only: no simulation, no rerun, no code change, no gate. This record has
not been independently reviewed. Usage: USAGE_UNKNOWN. Machine record: `SAFETY_DIAG_2026-12-04.json`.
The label plan was written before the analysis. It sits with the scripts, outputs and the input/output SHA-256
manifests (`INPUT_SHA256SUMS` sha256 1e04162a…3f86, `SHA256SUMS` 3a3cc433…b0) in `~/motar_tmp/vnext_safety_diag_20261204/`.
CPU only (`CUDA_VISIBLE_DEVICES=""`, nice 10, cores 0–1, `ulimit -v`, `timeout -k`). The `motar_vnext/` source on
vnext/dev is unchanged since 4df92164, the commit the cohorts ran (`git diff` empty). The final-diag branch adds opt-in
diagnosis emitters only.

## Catalogue

Every CRASH and TARGET_COLLISION in today's traces (69 rows; `CATALOGUE.json`) reduces to a few scenes. Once the target
is acquired, the arms differ only in SEARCH, so each scene repeats across arms with byte-identical trajectories.

| Case | Scene | Mode at the end | Seen in |
| --- | --- | --- | --- |
| O1 crash | 205 bars, seed 102, env 10, 22.3 s | RE_SEARCH (OBSERVE until 0.7 s before) | every s102 arm, cohort, final-diag and opt runs |
| O2 crash | 205 bars, seed 103, env 5, 45.6 s | FINAL → RE_SEARCH | ab/lf10/gt_search_s103 only |
| T1 target | 205 bars, seed 103, env 10, 11.0 s | FINAL → OBSERVE | every s103 205-bar arm |
| T2 target | 205 bars, seed 102, env 5, 15.9 s (CPU N=8 layout) | FINAL → OBSERVE | P1 probe, r0, blk0, unk0, opt off |
| T3 target | Level B, seed 101, env 57, 44.2 s | FINAL → OBSERVE | CPU and CUDA alike (decisions only) |
| T4 target | opt_search 205 bars s102 e63 and s103 e43; 20 bars s102 e23 and e60; normal 20 bars s103 e25 | SEARCH (e25: CONFIRM at the last step) | opt_search / opt_nola; normal (e25) |

## Obstacle crashes (O1, O2): the filter's braking model is too optimistic for slow plants

- **O1 time series** (JSON `series`). The teacher, in OBSERVE, lost confirmation at 20.3 s and chased the measured
  track. It requested 2.45 m/s; F capped this at 2.0, then from 20.8 s redirected to 1.5, 1.0, 0.5 and 0.3 m/s. The
  vehicle was moving at 1.6 m/s. NO_FEASIBLE fired at 21.5 s, when the clearance was 0.49 m and the speed 1.07 m/s.
  The vehicle then slid to a clearance of 0.177 m (crash radius 0.18) against static bar 128.
- **Plant.** Command delay k = 2 and τ_v fitted at 0.349 s (range 0.346–0.35) put this environment at the slow end of
  the randomised prior (τ 0.15–0.35 s).
- **Counterfactual.** I compared the R6 filter's own brake model (FilterConfig defaults: response τ 0.25 s, then a
  constant 2 m/s² deceleration) with the bench plant (first order, τ 0.35, a_max 6), for "brake from now". Straight
  rollouts; arcs are ignored.
  - At 21.3 s the model predicts a minimum clearance of 0.31 m; the plant reaches 0.17 m.
  - From 21.3 s on, a crash was unavoidable for the plant, while F still treated braking as safe.
- **Why.** A first-order plant stops in about v·τ, against v²/(2·2) in the model. With τ = 0.35 the plant needs more
  distance below 1.4 m/s: 0.11 m more at 0.5 m/s and 0.10 m more at 1.0 m/s (`brake_model_table`). The redirections
  to 0.3–1.0 m/s fall exactly in this band. The margin of HARD (0.22 m) over the crash radius (0.18 m) is 0.04 m.
- **O2** has the same mechanism in FINAL at 1.3–1.4 m/s: τ 0.339 s, k = 2, bar 50, final clearance 0.178 m.
- **Rejected candidates:**
  - **Moving obstacle:** rejected. Its clearance was ≥ 0.58 m (O1) and 22.9 m (O2).
  - **Bar never observed:** rejected on a proxy. The bar was inside the camera's field of view within 3.2 m from 5.2 s
    (O1) and 2.8 s (O2) before the crash, and F was redirecting. The map itself is NOT_RECORDED.
  - **Mismatch between F's output and the executed command:** rejected. The applied command equals F's output delayed
    by k steps, with a speed difference of 0.0.
  - **Mapping error:** not separable. It would only add to the overshoot.
  - **TF32 / numerics:** rejected. In float64 the exact clearance is 0.1874 / 0.1771 m at O1 and 0.1840 / 0.1780 m
    at O2 (the steps before and at the crash), matching the judge's flags. The runs had TF32 off.
- **Smallest fix (not implemented).** Make R6's brake and response segments conservative for the plant prior. For
  example, brake as a first-order decay with τ_max = 0.35 s (a = −v/τ_max, limited by a_max), or add the margin
  v·τ_max − v²/(2·brake). This changes a safety-filter setting, so it needs a user decision. A test must show that
  OFF reproduces the native run before ON is measured.

## Target collisions

- **T1, T2, T3 (target known, keep-out active, drone frozen).**
  - **T1.** Detected at 2.2 s at about 9 m; GT-known to the teacher; R6 target keep-out active with σ = 0. From 4.2 s to
    11.0 s the drone stood still at its start point with R6 at NO_FEASIBLE: 0 of 89 candidates were feasible.
  - **Why T1 froze.** From 4.2 s every moving candidate (88/88) was blocked by unknown space, on both the standard and
    the hold rollout. The unknown cells were never observed, 0.21–0.38 m from the vehicle: the annulus between the
    0.20 m free sphere and the camera's 0.315 m minimum range. From 7.0 s the target keep-out also blocked all 88.
  - **The teacher was not the cause.** It requested a retreat; the target then flew into the hovering drone at
    1.15 m/s (by TARGET, own closing speed 0).
  - **T2.** First detected at 8.0 s. NO_FEASIBLE for the last 3.5 s, with unknown 88/88 and target 88/88 from 12.4 s at
    4.5 m. The target closed at 1.35 m/s.
  - **T3.** Level B, seed 101, env 57. Detected 32 of the last 41 steps, FINAL, NO_FEASIBLE with a zero command for the
    last 2.3 s; the target closed at 0.97 m/s. Per-component data NOT_RECORDED (the .pt holds decisions only).
  - **The structural point.** In OBSERVE/FINAL the camera faces the target, so the only escape (backwards or sideways)
    leads into unseen space. R6 vetoes it, the keep-out can only block, and F's brake fallback leaves the drone parked
    in the target's path. The keep-out escape exception is also disabled in FINAL.
  - **Time to act.** A sidestep of 0.3–0.6 m from rest takes 0.52–0.78 s, including the 0.2 s delay (τ 0.15–0.35 s,
    2.0 m/s command). The time available was ≥ 2.3 s in each case, so the sidestep was kinematically feasible.
  - **Smallest fix (not implemented).** When the target keep-out is active and the target is closing, the target
    escape takes priority over SOFT unknown. That means admitting the candidate that increases separation from the
    target and stays clear of HARD occupied space (speed-limited inside unknown space), FINAL included. A second
    option is to stop the never-observable minimum-range annulus from counting as SOFT unknown; it touches the
    free-sphere decision D-2026-12-01-2.
- **T4 (target unknown).**
  - **opt_search cases.** The opt_search teacher had stood still with zero yaw rate for 10.3–47.5 s, the stall already
    recorded in the opt-belief cohort. Throughout the last 4 s the target approached at a bearing of 96–170°, outside
    the ±33.4° field of view: never visible to the camera, no track, keep-out inactive. The target flew into the drone
    (own closing speed 0).
  - **normal 20 bars, s103, env 25.** The drone flew forward at 1.2 m/s into a target crossing at a bearing of 46–68°,
    just outside the field of view. Detected 0.2 s before contact; by OWN.
  - **Feasibility.** No deployable information existed, so a keep-out could not act.
  - **Teacher option.** A GT keep-out in SEARCH would give labels the student cannot explain from its observations;
    the student never sees GT (observation contract).
  - **Smallest deployable fix (not implemented).** Do not hover blind: a stationary SEARCH keeps a yaw scan. For the
    opt arm, fix the stall itself. The crossing case has no camera-only remedy short of a wider field of view or
    slower search.

## Limits

- Kinematic counterfactuals use straight rollouts. τ_v is fitted from the recorded steps.
- Map contents are NOT_RECORDED, except where the final-diag unit's emitter recorded R6 components (T1, T2).
- One or two scenes per mechanism; no rate claims.
- The search-yaw cohort was still running and is not covered. Its finished 20-bar `yaw_scan_s102` result has no crash
  and no TARGET_COLLISION.
