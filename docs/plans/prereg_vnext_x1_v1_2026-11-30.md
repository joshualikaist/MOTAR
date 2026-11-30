# X1 — local-map memory under VIO drift and jumps (preregistration draft v1, 2026-11-30)

- **Status: NOT_RUN; independent review pending.** Draft written before any preregistered measurement. Only
  development smokes on development seeds (69001+) have run (section 10). The free-sphere issue found by those smokes is
  resolved by the parent session's decision (option 3, section 12). Once committed, this file is frozen; any change is a
  new dated amendment.
- **Authorization:** user, 2026-11-30: "11번까지 승인하면서 진행해줘" ("proceed, approving up to item 11"), where item 4
  of the listed plan was "X1 사전등록(지도 기억 검증)" ("X1 preregistration (map memory verification)"). CPU only. No GPU,
  no training, no push, no merge.
- **Branch:** `vnext/dev`, drafted at HEAD `603efc8`; `local_map.py`, `scene.py` and `geometry.py` are unchanged through
  `b927bd5`. Unit folder `~/motar_tmp/vnext_20261130/x1/`.
- **Code:** `motar_vnext/x1_memory.py` (benchmark), `tools/vnext_x1_run.py` (runner), `tests/test_vnext_x1.py`
  (21 CPU tests, about 5 s). It reuses `scene.random_bar_scene` / `raycast`, `geometry.PinholeCamera` /
  `camera_pose_O` and `local_map.LocalMap` unchanged; it does not import `bench.py`, `planner_a.py`, `belief.py` or
  `safety_filter.py`.
- **Spec and review:** all spec citations refer to **spec at `b927bd5`** (`docs/plans/vnext_design_spec_2026-11-30.md`;
  the spec will be consolidated later with the same section numbers): §7 (7.7 candidates), §17 (X1 row), §20.5,
  §20.8 (memory gate), §21.2 (depth classes), §21.4, §22.1; review `docs/evidence/vnext_2026-11-30/REVIEW_r2.md` N-P2-10,
  N-P2-11 and the "X1 must contain" list (mapped in section 13).
- **Labels:** MEASURED (recorded data), DECLARED (stated by the vehicle team or the user, not measured by us),
  ESTIMATED (derived from their data by them), INFERRED (our arithmetic or reading), PROPOSED (a design choice here),
  IMPLEMENTED (in code).

## 1. Question

Which local-map configuration (voxel size and extent × trust time τ_trust × depth resolution) keeps the map's
false-free rate in the vehicle's reachable region at or below a preregistered threshold under realistic VIO drift, and
is frame-buffer re-pose needed under VIO jumps?

X1 is an open-loop module benchmark in the analytic bar scene. No planner, no policy, no target.

## 2. What may and may not be said

**May:** "In the analytic bar scene at 205 bars / 40 × 40 m, on 32 preregistered scripted episodes at ≤ 1 m/s, the
planner/filter grid of map configuration M with τ_trust and depth resolution D presented X % (95 % CI) of the
GT-occupied points within 1.5 m of the vehicle as traversable under the E1 drift model, with a 0.20 m free sphere", and
the Stage A / Stage B labels of section 6, with their scope. The ungated diagnostic cell may be quoted as "with the
0.60 m free sphere of the current R4/R5 filter and planner A, X % (95 % CI)"; it carries no verdict.

**May not:** anything about flight, Isaac Gym or Gazebo; speeds above 1.5 m/s (the reachable disc is derived for
1.5 m/s; spec §7's 2.5 m/s envelope of 2.06–2.31 m is not covered); GPU update time or VRAM (B0); a realistic jump
detector (the detector here is an idealisation, section 3.5); that REPOSE_EST works on a real VIO (its correction is
nearly exact here by construction); stereo artefacts beyond Gaussian z noise (section 3.3).

## 3. Design

### 3.1 Trajectories (open loop, scripted)

Altitude 1.5 m, 30 s per episode, dt 0.1 s (300 steps), 5 substeps. The scripted velocity command passes through a
first-order response (τ_v 0.25 s, |a| ≤ 6 m/s², bench.py priors: midpoint of 0.15–0.35 s, PROPOSED); roll and pitch
come from the acceleration as in `bench.py` (body-fixed camera follows them). Type = episode index mod 3:

| Type | Script | What it stresses |
| --- | --- | --- |
| FWD_TURN | forward 1.0 m/s along the heading for 5 s, then hover and yaw 90° at **90 deg/s** (1.0 s); repeat. Turn sign random per episode | heading = motion direction; revisits a ~5 m square loop |
| STRAFE | heading fixed; left 0.8 m/s for 4 s, then forward 0.8 m/s for 3 s; repeat | lateral motion out of the camera view |
| ORBIT_LOOK_IN | circle of radius 2.5 m at 0.8 m/s (direction random), camera facing the centre; radial correction 1.0 s⁻¹ keeps the lagged vehicle on the circle | sideways motion; the outward side is never seen |

The yaw rate is 90 deg/s, the vNext cap (D-2026-11-30-6). 60 deg/s was the CAM-S2b contract value and does not apply
to vNext. Each path is shifted so its bounding box is centred on the arena origin. Initial heading uniform.

### 3.2 Scenes

`scene.random_bar_scene`: 40 × 40 m, 205 bars (S3-W density, IMPLEMENTED), radius U[0.10, 0.15] m, height 3 m. Every bar
whose surface comes within **0.35 m** (vehicle radius 0.20 m + 0.15 m) of any substep position of the trajectory is
removed (radius set to 0), so the trajectory is collision-free but passes close to bars. The number removed per episode
is recorded. No target (placed at 10⁴ m).

### 3.3 Sensor model

As `bench.py` (rendering lines ~181–200), body-fixed camera, intrinsics `PinholeCamera()` (fx 473.8, cx 309.5,
cy 246.7 at 624 × 468, DECLARED) scaled by the downsample factor:
- **Mount:** (0.075, 0, 0.025) m (DECLARED, photo); pitch **1.7° up** (ESTIMATED by the vehicle team from two-IMU gravity,
  spec §22.1; not randomised in X1). In `geometry.PinholeCamera` positive pitch is nose-down, so the value is −1.7°;
  `test_mount_pitch_sign_upward` checks that the optical axis points 1.7° above the horizon.
- **Depth resolution (factor):** downsample 8 (78 × 58) and 4 (156 × 117).
- **Ray model:** exact cylinder and floor intersection (`scene.raycast`, k_near 64 nearest bars, max 20 m). A ray with no
  hit sees background at 30 m (FAR) when its direction has z < 0.17 (about 10° up), otherwise sky (invalid).
- **Invalid pixels:** the top 19/468 of the rows (MEASURED in all 4,685 field frames); random 64 × 64 full-resolution
  blocks with p = 0.10 per frame (bench prior; 8 × 8 pixels at downsample 8, 16 × 16 at 4, same block pattern at both
  resolutions); z < MinZ 0.315 m (DECLARED).
- **Stereo noise (included):** σ_z = z² σ_d / (f B) with f B = 29.88 px m (DECLARED) and σ_d = 0.1 px (PROPOSED; the Isaac
  depth model uses 0.125 px, IMPLEMENTED `navrl_depth_model.py`), Gaussian, per pixel and frame. σ_z = 0.013 m at 2 m,
  0.084 m at 5 m.
- **Depth classes (spec §21.2):** VALID 0.315 m ≤ z and Euclidean range ≤ 5.0 m: the end voxel is occupied, the path
  free; FAR (range > 5.0 m): free up to 5.0 m, no hit; INVALID: never clears space. The 5.0 m split is applied to the
  Euclidean range along the ray (`LocalMap.integrate(max_range_m=5.0)`), not to z; at the image edge (33° off axis) a
  pixel with z between 4.2 and 5.0 m is therefore FAR. This only removes hits and shortens free space.
- **Absent (stated, review r2 item 4):** see-through (a target phenomenon; no target here), false far/sky depth (field
  false values up to 59.8 m, DECLARED), false near returns, motion blur, rolling shutter, capture-to-pose latency
  (frames are integrated at the capture pose), velocity error (the maps use positions only; the jump detector uses the
  true velocity plus noise, review r2 P3-r2-12), dynamic objects.

### 3.4 Ego estimate (VIO error) arms

A rigid error transform about the episode start p0 (the VIO origin, spec §5.1):
`x_est = p0 + Rz(ψ_e)(x_true − p0) + δ`, `yaw_est = yaw_true + ψ_e`; the camera origin and ray directions are transformed
the same way before integration. The vehicle and the camera use the true pose; only the map sees the estimate.

| Arm | δ | ψ_e |
| --- | --- | --- |
| E0 | 0 | 0 |
| E1 drift | ρ × (distance travelled) along a per-episode random horizontal unit vector; ρ ~ U[0.2, 0.7] % per episode (DECLARED hand-held VIO 0.2–0.7 %) | random walk, σ 1°/√min (INFERRED) |
| E2 drift + jumps | E1 + jumps: Bernoulli per step with p = dt / 15 s (Poisson rate 1/15 s, PROPOSED; two jumps seen in hand-held outdoor tests, rate not measured), size U[0.7, 1.2] m (around the DECLARED 0.73 / 1.19 m), random horizontal direction, applied to δ (the estimate jumps and stays; the vehicle does not) | as E1 |

### 3.5 Jump handling (E2 only) and detector

- **Detector (bench idealisation):** `J_hat = (p_est(t) − p_est(t − dt)) − v_imu dt`, with `v_imu = Rz(ψ_e) × (step-mean
  true velocity) + N(0, 0.05 m/s)` per axis; detected if |J_hat| > 0.30 m (spec §21.3). In the dev smoke, 14 of 14 jumps
  were detected (smallest |J_hat| at a jump 0.739 m), with no false detection (largest |J_hat| without a jump 0.031 m).
  Under E1 the test suite finds no detection over 6 full episodes.
- **NONE:** no reaction.
- **STALE:** on a detection, every cell's last-observation time is set to −∞, so all evidence becomes STALE_OCCUPIED (still
  blocks) or STALE_FREE (blocks like unknown). Log-odds are kept.
- **REPOSE_EST** (NanoMap-style): a buffer of the last 30 frames (3 s; range, valid mask, estimated camera pose,
  estimated vehicle position). On a detection, the buffered poses are shifted by J_hat, the map is reset (epoch + 1)
  and the buffer is re-integrated at its own timestamps into the window centred on the current estimate. Older evidence
  is lost.
- **REPOSE_ORACLE:** the same, triggered by the true jump with the true jump vector. Oracle, reference only.
- Not modelled: §20.5's "re-pose only after the VIO has stabilised, STALE before that"; jumps that are VIO errors rather
  than corrections.

### 3.6 Map candidates and integration

| Candidate | Voxel | Dims | Horizontal window | Vertical band |
| --- | --- | --- | --- | --- |
| M-a | 0.10 m | 64 × 64 × 24 | ±3.2 m | 0–2.4 m |
| M-b | 0.15 m | 64 × 64 × 16 | ±4.8 m | 0–2.4 m |
| M-c | 0.20 m | 64 × 64 × 12 | ±6.4 m | 0–2.4 m |

τ_trust ∈ {5, 10, 20} s. All other `MapConfig` values are the IMPLEMENTED defaults (log-odds +0.85 / −0.4, clamp
[−2.0, 3.5], thresholds 0.85 / −0.4, ray step half a voxel). Each step: `recentre(p_est)`, `integrate(..., max_range_m=5.0)`,
`mark_self_free(p_est, 0.20 m)`. τ_trust only changes the class query, so cells differing only in τ_trust share one
integrated map. Results do not depend on the batch size (unit test) or on which cells share a pass (smoke4 reproduced
smoke2's E0 cell exactly in a different grouping).

**M-2.5D is out of scope for v1:** no 2.5D column map is implemented (`local_map.py` has the voxel map only). Adding it is
a separate unit.

### 3.7 Cells (24 gated + 1 ungated diagnostic; all paired on the same 32 episodes)

| Stage | Cells | Ego | Map | τ_trust | Resolution | Handling | Grid | Free sphere |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | 18 `A_M{a,b,c}_tau{5,10,20}_d{8,4}` | E1 | a, b, c | 5, 10, 20 | 78 × 58, 156 × 117 | NONE | unknown blocks | 0.20 m |
| control | `CONTROL_unknown_free` (known-bad, must fail) | E1 | a | 10 | 78 × 58 | NONE | **unknown = free** | — |
| reference | `E0_reference` | E0 | a | 10 | 78 × 58 | NONE | unknown blocks | 0.20 m |
| B | `B_NONE`, `B_STALE`, `B_REPOSE_EST`, `B_REPOSE_ORACLE` | E2 | a (fixed a priori, not the Stage A winner) | 10 | 78 × 58 | per arm | unknown blocks | 0.20 m |
| diagnostic (ungated) | `DIAG_E1_Ma_tau10_d8_fs60` | E1 | a | 10 | 78 × 58 | NONE | unknown blocks | **0.60 m** |

The diagnostic cell differs from `A_Ma_tau10_d8` only in the free-sphere radius (same integrated map). Its FFR is
reported but enters no verdict and no validity check (section 12).

Within an episode every cell sees the same layout, trajectory and depth images (sensor noise has its own per-episode
generators); E0, E1 and E2 differ only in the error transform; E2 uses E1's drift draws.

## 4. Metric contract (review r2 N-P2-10)

- **Evaluation times:** every 5th step from t = 3 s (54 evaluations per episode), after the frame of that step is
  integrated.
- **Reachable region (the envelope):** points of a vehicle-centred horizontal 0.05 m lattice within R_env = 1.5 m of the
  **true** vehicle position, at z offsets {−0.1, 0, +0.1} m, excluding the disc r ≤ 0.25 m (8,220 points, 2,740 per
  level). Derivation (INFERRED): stopping distance at 1.5 m/s with 0.2 s latency and 3 m/s² braking is
  0.30 + 0.375 = 0.675 m, + 0.3 m margin ≈ 1.0 m; 1.5 m adds memory of the surroundings, including out-of-view space.
- **GT occupancy:** a point is occupied if it is inside a bar cylinder (horizontal distance to the bar axis ≤ r and
  0 ≤ z ≤ 3 m). Exact geometry with exact difference norms, not voxelised. GT-free points with a horizontal clearance to
  every bar surface ≥ 0.30 m are the conservatism denominator.
- **Map decision:** the planner/filter grid `blocked_window(t, inflate_m=0.30, unknown_blocks=True,
  free_sphere_centre_O=p_est, free_sphere_r_m=0.20, inflate_z_m=0.10)` (inflation: IMPLEMENTED filter values,
  `safety_filter.FilterConfig` vehicle 0.20 + margin 0.10, inflate_z 0.10; free sphere 0.20 m = the vehicle's own
  radius, which the vehicle physically occupies and is therefore free; the diagnostic cell uses 0.60 m), looked up with
  `window_lookup` at the point's **estimated** coordinate `x_est` (current error). OCCUPIED and STALE_OCCUPIED block
  (dilated); UNKNOWN and STALE_FREE block (dilated) except inside the free sphere; FREE does not block. Outside the window
  counts as blocked (no point leaves the window: the transform is rigid and the window is centred on p_est).
- **Primary metric:** per episode, FFR = (# GT-occupied points the grid says not blocked) / (# GT-occupied points), summed
  over the 54 evaluations. Statistical unit = episode. Summary = mean over episodes (episodes with a zero denominator are
  excluded and counted) with a 95 % percentile cluster-bootstrap CI over episodes (2,000 resamples, torch generator
  seed 61000). Total denominators are reported.
- **Known-bad control:** the same grid with `unknown_blocks=False` (UNKNOWN and STALE_FREE are free), E1, M-a, τ 10,
  78 × 58.
- **Secondary (informative, no gate):**
  - conservatism = share of GT-free points (clearance ≥ 0.30 m) that the grid blocks (mean over episodes, same CI);
  - raw class of GT-occupied points without inflation (`query_points`): FREE share, FREE + STALE_FREE share, and the full
    class histogram, also for the false-free points;
  - out-of-view recall: share of GT-occupied points classified OCCUPIED or STALE_OCCUPIED, binned by the time since the
    point was last inside the true camera frustum (projects into the image with 0.315 ≤ z ≤ 5.0 m; occlusion ignored):
    0–2, 2–5, 5–10, 10–20, 20+ s and never (the 20+ bin is added for completeness);
  - false-free points within the cell's free sphere, and FFR outside the 0.60 m sphere zone (r > 0.60 m + half the voxel
    diagonal), for every cell: it separates what a 0.60 m sphere could hide from the rest;
  - map update wall time per step (CPU, informative only; the host is shared).

## 5. Threshold derivation

**FFR upper 95 % CI ≤ 1.0 %.** This is a design choice, not derived from a measured risk model: at most one
obstacle-occupied point in a hundred within the reachable disc may be presented as traversable. It is the example value
of spec §20.8. It does not bound a collision probability.

## 6. Decision rules (fixed before measurement)

- **Cell verdict (Stage A and B):** PASS if the FFR upper 95 % CI ≤ 1.0 %, else FAIL.
- **Stage A:** recommend up to two PASS cells with the lowest mean conservatism. Ranking key: conservatism rounded to
  0.1 percentage point, then the coarser voxel, then fewer depth pixels, then the shorter τ_trust. Label CANDIDATES (with
  the list) or NO_CANDIDATE if no cell passes.
- **Stage B** (in this order; REPOSE_ORACLE is reference only and never decides):
  1. NONE passes → HANDLING_NOT_NEEDED;
  2. NONE fails, STALE passes, and (REPOSE_EST fails or STALE conservatism ≤ REPOSE_EST conservatism + 10 pp) →
     STALE_SUFFICIENT;
  3. NONE fails, REPOSE_EST passes (and STALE fails or STALE conservatism > REPOSE_EST + 10 pp) → REPOSE_NEEDED;
  4. otherwise → NO_ARM_PASSES.
  The case "STALE passes, REPOSE_EST fails" was not covered by the parent design; rule 2 assigns it to STALE_SUFFICIENT.
- The diagnostic cell `DIAG_E1_Ma_tau10_d8_fs60` enters no verdict, no ranking and no validity check; its FFR, CI and
  conservatism are reported under `diagnostic_ungated`.
- Labels are computed by `x1_memory.verdicts()` (tested in `DecisionRuleTest`). Until an independent results review has
  finished, every label is reported as CONDITIONAL.

## 7. Validity (otherwise the whole X1 is INVALID and no label is interpreted)

Checks 3 and 4 apply to the 24 gated cells; the diagnostic cell is excluded.

1. The known-bad control's mean FFR ≥ 5 % (gate a known-bad control at claim scale).
2. E0_reference FFR upper CI ≤ 1.0 % (positive control: no ego error, 0.20 m free sphere).
3. Every cell's total denominator ≥ 2,000 GT-occupied points (coverage).
4. Exactness: per episode, the 64th-nearest active bar of the camera stays ≥ 8.8 m away (an upward ray leaves the 3 m
   bars within 8.7 m, so no relevant bar is skipped); the 32nd-nearest bar of the GT computation stays ≥ 1.8 m away
   (R_env + 0.30 m); the trajectory clearance to every remaining bar is ≥ 0.35 m.
5. Host: the kernel count of `Machine check|segfault|general protection` is unchanged over every group
   (VOID_HOST_FAULT otherwise, AGENTS.md); an unreadable kernel log gives LIMITED_VALIDITY.

## 8. Seeds and data split (spec §20.8)

- **Development:** seeds 69001–69999 (tests, smokes). Never reported as results.
- **Validation:** none. X1 tunes nothing; every parameter is fixed in this file.
- **Sealed test:** layout seeds **61001–61032** (32 episodes, types by index mod 3: 11 FWD_TURN, 11 STRAFE, 10 ORBIT),
  opened once by the preregistered run. The runner refuses these seeds unless `--envs 32 --seed-base 61001
  --episode-s 30` and the source files and this file are committed and unmodified. Later units must not reuse them.
- Per-episode streams: layout and trajectory = seed; ego = seed + 1,000,003; jumps = + 2,000,003; IMU = + 3,000,003;
  blob mask = + 4,000,003; stereo noise = + 5,000,003.

## 9. Procedure and compute

1. Independent review of this file and the three code files (Opus 5.5, fresh context; code and
   criteria, not conclusions); PUBLIC_CPU suite passes; commit code + this file + the `docs/EXPERIMENTS.md` vNext family
   entry as one unit.
2. Idle-ish host: no GPU job needed; the runner cores must not be shared with another compute job. Record the kernel count.
3. Run (resumable: an existing cell file is skipped, never overwritten; `summary.json` is written only when all 25 cells
   exist and is never overwritten):

   ```bash
   cd /home/fair/workspaces/aerial_gym_ws/src/MOTAR-vnext
   CUDA_VISIBLE_DEVICES="" OMP_NUM_THREADS=4 PYTHONNOUSERSITE=1 timeout -k 60 3h taskset -c 8-11 nice -n 10 \
     /home/fair/miniconda3/envs/aerialgym/bin/python -B tools/vnext_x1_run.py --stage all \
     --envs 32 --seed-base 61001 --out ~/motar_tmp/vnext_20261130/x1/prereg_v1_run1 \
     > ~/motar_tmp/vnext_20261130/x1/prereg_v1_run1.log 2>&1
   ```
4. Compute estimate (INFERRED from smoke3, 32 envs × 5 s, 4 threads on cores 8-11, per-step and per-evaluation costs
   scaled to 300 steps and 54 evaluations): E1 78 × 58 group (10 cells + the diagnostic, 3 maps) ≈ 6 min;
   E1 156 × 117 group (9 cells) ≈ 15.2 min; E0 ≈ 2.2 min; E2 Stage B (4 maps, about 64 re-poses per arm) ≈ 7.4 min;
   **total ≈ 31 min**, allow 45 min on a shared host (the 3 h timeout is a hang guard). Peak RSS 1.15 GB in smoke3.
   Output ≈ 0.6 MB (25 cell files of about 24 KB).
5. Record the kernel count after; write the WORKLOG entry; results review before any label is reported as final.

## 10. Development smokes (dev seeds; not results)

Outputs in `~/motar_tmp/vnext_20261130/x1/` (cells, logs, kernel counts before/after: 0 → 0 for every smoke).
**smoke1 to smoke4 ran before the option-3 decision: their gate cells used the 0.60 m free sphere.** smoke5 uses the
final cell set. smoke3's `summary.json` predates the runner's "DEV_RUN:" status prefix; a `DEV_RUN_NOTE.txt` beside it
says so (the file itself is not rewritten).

| Smoke | Settings | Purpose |
| --- | --- | --- |
| smoke1_4env_10s | 4 envs, 10 s, A_Ma_tau10_d8, A_Mc_tau10_d4, control | runtime, non-trivial denominators (1,155 per cell) |
| smoke2_6env_30s | 6 envs (2 per type), 30 s, A_Ma_tau10_d8, control, E0, B × 4 | full-length behaviour of the gates |
| smoke3_timing_32env_5s | 32 envs, 5 s, all 24 cells | per-step and per-evaluation cost at the preregistered batch (276 s wall) |
| smoke4_sphere_diag | 6 envs, 30 s, E0/E1 × M-a/M-c × free sphere 0.60/0.20 m (custom dev cells, `smoke4_sphere_diag.py`) | cause of the section 12 floor |
| smoke5_option3_6env_30s | 6 envs, 30 s, same seeds as smoke2 (69101-69106), final cells E0_reference, A_Ma_tau10_d8, control, diagnostic | the validity gates with the final design |

smoke5 (final design; 6 episodes, 9,102 GT-occupied points per cell; CIs over 6 episodes are wide):

| Cell | Free sphere | FFR mean | 95 % CI | Conservatism | FFR outside the 0.60 m zone |
| --- | --- | --- | --- | --- | --- |
| E0_reference | 0.20 m | 0.00 % (0 / 9,102) | 0.00–0.00 % | 0.507 | 0.00 % |
| A_Ma_tau10_d8 (E1) | 0.20 m | 0.00 % (0 / 9,102) | 0.00–0.00 % | 0.508 | 0.00 % |
| CONTROL_unknown_free | — | 44.9 % | 20.6–69.3 % | 0.011 | 43.6 % |
| DIAG_E1_Ma_tau10_d8_fs60 (ungated) | 0.60 m | 1.91 % (220 / 9,102) | 0.17–4.74 % | 0.437 | 0.00 % |

Both validity gates hold in this dev smoke (E0 upper CI 0.00 % ≤ 1.0 %; control mean 44.9 % ≥ 5 %). The diagnostic cell
reproduces smoke2's 0.60 m A_Ma_tau10_d8 cell exactly (220 / 9,102).

Earlier smokes (0.60 m gate sphere):

Measured costs in smoke3 (32 envs, per step unless stated): rendering 0.12 s (78 × 58) and 0.45 s (156 × 117); map
update (recentre + integrate + self-free) M-a / M-b / M-c 266 / 226 / 162 ms at 78 × 58 and 929 / 756 / 557 ms at
156 × 117; one evaluation of 10 cells 2.2 s; one re-pose of 30 frames about 0.17 s. Informative only (shared host).
smoke3 also exercised the summary path on all 24 cells (5 s episodes: every label is development output only). The
detector found 5 of 5 jumps there and 14 of 14 in smoke2, with no false detection.

smoke2 (6 episodes; every cell except the control used the 0.60 m sphere):

| Cell | FFR mean | 95 % CI | Denominator | Conservatism |
| --- | --- | --- | --- | --- |
| E0_reference | 1.80 % | 0.19–4.40 % | 9,102 | 0.437 |
| A_Ma_tau10_d8 (E1) | 1.91 % | 0.17–4.74 % | 9,102 | 0.437 |
| CONTROL_unknown_free | 44.9 % | 20.6–69.3 % | 9,102 | 0.011 |
| B_NONE | 2.71 % | 0.38–5.62 % | 9,102 | 0.438 |
| B_STALE | 1.97 % | 0.15–5.00 % | 9,102 | 0.490 |
| B_REPOSE_EST | 1.97 % | 0.15–5.00 % | 9,102 | 0.436 |
| B_REPOSE_ORACLE | 1.97 % | 0.15–5.00 % | 9,102 | 0.436 |

Raw FREE class among GT-occupied points (no inflation): 9.2 % (E0) to 15.0 % (B_NONE); inflation blocks all of them in
E0/E1. Out-of-view recall (E0, M-a): 64 % (0–2 s), 54 % (2–5 s), 1.5 % (5–10 s): M-a's ±3.2 m window clears cells the
vehicle leaves and later revisits.

## 11. Fixed constants and their status

| Constant | Value | Status |
| --- | --- | --- |
| Bars | 205 / 40 × 40 m, r 0.10–0.15 m, h 3 m | IMPLEMENTED (S3-W) |
| Trajectory clearance | 0.35 m (0.20 + 0.15) | PROPOSED |
| Speeds | 1.0 (FWD), 0.8 m/s (STRAFE, ORBIT) | PROPOSED |
| Yaw rate | 90 deg/s | DECLARED (user, D-2026-11-30-6) |
| τ_v, a_max | 0.25 s, 6 m/s² | PROPOSED (bench priors; vehicle response UNKNOWN) |
| Intrinsics | fx 473.8, 624 × 468 | DECLARED |
| Mount pitch | 1.7° up | ESTIMATED (vehicle team) |
| MinZ, f B | 0.315 m, 29.88 px m | DECLARED |
| σ_d | 0.1 px | PROPOSED |
| Top invalid rows | 19 / 468 | MEASURED (field) |
| Blob invalid | 64 × 64 px, p 0.10 | PROPOSED (bench prior; field median 6.2–36.9 % per scene, MEASURED) |
| Background / sky | 30 m FAR / invalid above ~10° | PROPOSED (bench) |
| FAR split | 5.0 m | PROPOSED (spec §21.2 initial value) |
| Drift ρ | U[0.2, 0.7] % of distance | DECLARED (hand-held) |
| Yaw drift | 1°/√min random walk | INFERRED |
| Jumps | rate 1/15 s; U[0.7, 1.2] m | rate PROPOSED; sizes around DECLARED 0.73 / 1.19 m |
| Detector | 0.30 m, IMU σ 0.05 m/s | 0.30 m spec §21.3 (PROPOSED); σ PROPOSED (idealisation) |
| Frame buffer | 30 frames = 3 s | PROPOSED (spec §21.4) |
| Inflation | 0.30 m horizontal, 0.10 m vertical | IMPLEMENTED (filter config) |
| Free sphere | 0.20 m in every gate cell; 0.60 m in the ungated diagnostic | 0.20 m = vehicle radius (IMPLEMENTED `FilterConfig.vehicle_r_m`); 0.60 m IMPLEMENTED (`FilterConfig.free_sphere_r_m`); decision: parent session, option 3 (section 12) |
| Self-free | 0.20 m | IMPLEMENTED (vehicle radius) |
| R_env | 1.5 m | INFERRED (section 4) |
| Threshold | FFR upper CI ≤ 1.0 % | PROPOSED (spec §20.8 example) |
| Control bar | mean FFR ≥ 5 % | PROPOSED |
| Denominator floor | 2,000 per cell | PROPOSED |

## 12. Free-sphere radius (dev-smoke finding; RESOLVED by the parent session, option 3, 2026-11-30)

**Finding (smoke2, smoke4; 0.60 m free sphere).** 0.60 m is the free-sphere radius that the R4/R5 filter
(`safety_filter.FilterConfig.free_sphere_r_m`, IMPLEMENTED) and planner A (set from that value by `bench.py`; planner
A's own default is 0.35 m) use today. With it, the E0 positive control failed the validity rule (FFR 1.80 %, upper CI
4.40 %). Every false-free point of E0 and E1 was **UNKNOWN** space inside the sphere zone (≤ 0.60 m plus half a voxel
diagonal; `blocked_window` tests voxel centres): never-seen bars 0.35–0.69 m beside lateral paths (STRAFE,
ORBIT_LOOK_IN), presented as free. FFR outside the zone was 0 in every E0/E1 cell. With a 0.20 m sphere, FFR was
0 / 9,102 for E0 and E1 with M-a and M-c. Unchanged, the rule would have made X1 INVALID and put a ≈ 2 % floor under
every cell, so X1 could not have answered its questions.

**Decision (parent session, option 3).** Every gated cell (Stage A, control, E0 reference, Stage B) uses a free sphere
of **0.20 m**: the vehicle's own radius, which the vehicle physically occupies, so it is free. It is below the 0.35 m
trajectory clearance, so X1 measures the map, not the free-sphere assumption. (Because `blocked_window` tests voxel
centres, the unblocked region reaches 0.20 m + half the voxel diagonal: 0.29 m for M-a, 0.33 m for M-b, 0.37 m for M-c;
only M-c can unblock a sliver of a never-seen bar at the 0.35 m clearance, and that would count as false-free.) One
**ungated** diagnostic cell (`DIAG_E1_Ma_tau10_d8_fs60`: E1, M-a, τ 10, 78 × 58, 0.60 m) is run in the same pass and
reported without a verdict. Through it, X1 also measures the 0.60 m risk on the sealed episodes, as an input to X2-F
(filter ladder) and review r2 N-P1b (free-sphere radius). The FFR outside the 0.60 m sphere zone stays a secondary
metric for every cell.

Options considered and not taken: keep 0.60 m everywhere (expected INVALID); a primary FFR outside the 0.60 m zone; the
radius as a Stage A factor.

## 13. Review r2 "X1 must contain" — where

| Item | Section |
| --- | --- |
| 1. Metric contract: envelope, GT rule, denominator, UNKNOWN/STALE handling, unit, threshold derivation, known-bad control | 4, 5, 7 |
| 2. Open-loop trajectories; depth resolution as a factor | 3.1, 3.3, 3.7 |
| 3. Drift and jump arms, estimated versus oracle re-pose | 3.4, 3.5 |
| 4. Stated sensor model (stereo noise, sky, see-through) | 3.3 |
| 5. Unit tests of the metric code | `tests/test_vnext_x1.py` (MetricTest, MapArmTest, JumpDetectorTest, DecisionRuleTest, RunnerTest) |
| 6. Dev / validation / sealed split | 8 |
