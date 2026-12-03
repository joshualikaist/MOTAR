# Experiments

Which experiments belong together, which file to read first for each, and which can be compared.

**Last verified:** 2026-12-04, on `vnext/dev` (base `44479d0c`): family membership re-checked by `tests/test_experiment_index.py`;
family *Status* wording not re-verified.

A **family** is one research question followed through its preregistrations, runs, reviews and
decisions. [`tests/test_experiment_index.py`](../tests/test_experiment_index.py) checks that every
record in its scope belongs to exactly one family. The scope is:
- each folder under `results/`, `docs/evidence/` and `docs/research/`, and each loose file there
  (except `results/MANIFEST.json`);
- each file under `docs/plans/`, `docs/specs/`, `docs/audits/`, `docs/results/` and
  `docs/external_baselines/`;
- each top-level `docs/*.md` whose name marks a preregistration, a result or a table.

Audits, protocols, freeze records and plans elsewhere in `docs/` are outside that scope. Examples
are `d8c_perception_path_audit_2026-09-24.md`, `renderer_track_v1_freeze_2026-09-14.md`,
`status/gt_browser_*_freeze_*.md` and `release_validation_2026-09-14/`. A family names them in
*Read first* or *Lineage* where they matter.

A record first committed on or after 2026-10-31 must be named literally in its family's *Members*;
a wildcard does not cover it. When a record joins a family, update that family's *Lineage* and *Status* as well.

This page is not a source of results. Its few result numbers are copied from
[`EVIDENCE.md`](EVIDENCE.md) and [`HISTORY.md`](HISTORY.md), which are tested against the records;
run conditions (seeds, densities, episode counts) are copied from the family's records. Milestones are in
`HISTORY.md` and current work in [`PROJECT_STATE.md`](PROJECT_STATE.md). A status below is copied
from the family's records. Where it and the newest record of the family disagree, that record is
right; report the conflict. [`SIMULATION_EXPERIMENT_MAP.md`](SIMULATION_EXPERIMENT_MAP.md) (2026-11-23)
collects every family's newest label, headline numbers and branch on one page for the paper draft.

## How to use this page

- **To understand a family:** open its *Read first* file. The *Lineage* line gives the order of the
  other records, and *Policy* says which checkpoint they ran on.
- **Before comparing two numbers:**
  - Check that both come from families listed together in [Comparable groups](#comparable-groups),
    and read that group's conditions.
  - Check the checkpoint SHA-256 in both receipts. A number is comparable only within a lineage
    ([`HISTORY.md`](HISTORY.md), *Lineage breaks*).
- **When starting a new experiment:** add it to an existing family, or add a family, in the same
  commit as its preregistration ([`AGENTS.md`](../AGENTS.md), *Recording work*).

## Comparable groups

### Policy F on the corrected geometry

Families: `safety-filter-attribution` (its Policy F grids only), `perception-pipeline` (P10),
`target-motion`, `kroc2027`, `occlusion-occ`, `environment-qualification`,
`sensor-fusion-corrections`, `h-r3`, `boia`, `b1r-classical-baseline`.

- **Shared:** Policy F (ep25000 + riskcap, SHA-256 `f7022139…`) on the corrected non-overlapping bar
  geometry of 2026-08-27 (`corrected-geometry`).
- **Check before comparing:**
  - **Checkpoint.** Not every record in these families is Policy F; each family's *Policy* line
    says which records are.
    - In `safety-filter-attribution`, only the 2026-09-02 stopcap screen, the D1p, L1, L1b, R1 and
      R3 grids and the 205-bar arc attribution (seed 49) record `f7022139…`.
    - In `perception-pipeline`, only the source arms of P10 and of its seed replication are Policy F
      (the −4.57 pp cost). Their adapted arms are descendants of F retrained under the error, so
      readaptation is not a frozen-policy result ([`EVIDENCE.md`](EVIDENCE.md)).
  - **Earlier Policy F records.** `policy-f` (from 2026-08-05), `latency-and-pose` and most of
    `learned-detector` also record Policy F, but they predate the 2026-08-27 geometry correction and
    are historical only ([`HISTORY.md`](HISTORY.md), *Lineage breaks*).
  - **Unit of inference.** P10 pools two evaluation seeds, safety geometry has three, the
    target-motion replication and B1-R have seven ([`EVIDENCE.md`](EVIDENCE.md)).
  - **Stopping window.** The original target-motion campaign (n = 3) used the legacy pooled window.
    The n = 7 replication used a bias-corrected per-environment quota, and the two are not pooled.
  - **TF32.** Historical moving-target cells are TF32-exposed (`kroc2027`; `motar-lp5.3`).
  - **Task path.** B1-R runs on the OCC-P2 task path, and its F shadow reproduces OCC-P2 exactly on
    28/28 cells (WORKLOG 2026-10-24, Stage A).
  - **Training contract.** The frozen training contract differs from current defaults in 14
    settings. Reproduce Policy F only through its recorded launcher environment
    ([contract audit](audits/frozen_policy_training_contract_2026-09-17.md)).

### Policy R and its descendants are not Policy F

Families: `policy-r-ref5in`, `dynamic-mesh`, `task-diagnostics`. Also the Policy R records of three
other families:
- `safety-filter-attribution`;
- `perception-pipeline` (the S1 shadow and the depth-noise order);
- `learned-detector` (the distractor envelope).

- Among the main results in [`EVIDENCE.md`](EVIDENCE.md), Policy R (ref5in D1 ep1900, `197ea269…`)
  carries only the observation contract (D8b). The records listed here ran on it as diagnostics.
- Much of the A-series safety diagnosis ran on Policy R or its retrained descendants: A3–A8
  (except the 205-bar A7 cell, seed 49), the contact-geometry and arc-attribution seeds 491–509,
  the D1, D4 and R0 grids, and the R-C replication. So the C3 withdrawal is a Policy R result.
- D8b in `dynamic-mesh` uses a ref5in checkpoint, not ep25000 ([`HISTORY.md`](HISTORY.md)).

### Speed filter: riskcap → arc clearance → classical baselines

Families: `policy-f` → `safety-filter-attribution` → `b1r-classical-baseline`.

- riskcap became part of Policy F on 2026-08-05.
- The 2026-09-02 stopcap screen and the A-series compare other speed laws with riskcap. Much of the
  A-series ran on Policy R (see above).
- The headline safety-geometry result, arc clearance − riskcap, is a contrast on Policy F
  ([`EVIDENCE.md`](EVIDENCE.md)).
- B1-R's baselines share the riskcap governor contract with F ([`EVIDENCE.md`](EVIDENCE.md), B1-R
  row).
- Every `policy-f` run predates the 2026-08-27 geometry correction, so its riskcap numbers do not
  compare with the later families' ([`HISTORY.md`](HISTORY.md), *Lineage breaks*).

### Perception error: injected versus measured

Families: `learned-detector`, `perception-pipeline`, `eth-ds5`.

- P10 injects the measured detector error into Policy F.
- ETH ds5 E3-S measures an image-size range proxy on one real flight.
- The ETH range proxy is not the injected error ([`HISTORY.md`](HISTORY.md), 2026-09-26), so the
  two numbers do not chain into one estimate.
- `learned-detector` evaluates earlier detectors (offline gates v2 to v7), mostly before the
  2026-08-27 geometry correction.

### Occlusion, re-observation and reacquisition

Families, in date order: `occlusion-occ` → `h-r3` → `boia` → `q02-reacquisition`, then the
C-Planner P0 package ([Not yet in the repository](#not-yet-in-the-repository)).

- These are studies of the same occlusion problem.
- None of them changes Policy F; each later study adds an opt-in layer or an offline module.
- None of them has a qualified online system yet:
  - BOIA is on G5 HOLD;
  - H-R3 is PROVISIONAL;
  - Q02-B/Q03 is on HOLD;
  - OCC is an observation study.
- B1-R uses the OCC-P2 task path (see the first group).

### Sensor-fusion correction lineages

Family: `sensor-fusion-corrections` (S-L1A, S-L1B, S-L1C with C-v2, S-L1D).

- Each lineage is an opt-in switch, default OFF.
- Each lineage has its own preregistration, float64 oracle and GPU qualification.
  - S-L1B, S-L1C, S-L1D (C01 and C02) and C-v2 also have an independent review record.
  - S-L1A has none in the repository: it is `S-L1A_QUALIFIED` and was accepted by the user
    (`aed6aff`).
- Compare them through their own qualification records, not through one another's numbers.

### Physical target and the geometry correction

Families: `physical-target-routing`, `corrected-geometry`.

- The routing gates span the 2026-08-27 geometry correction.
- Pre-correction results are historical only ([`HISTORY.md`](HISTORY.md), *Lineage breaks*).

## Families

Newest last. *Lineage* lists the main records in order; *Members* lists every record of the
family that is in the test's scope.

### `policy-f` — Policy F: training, speed screens and limits

- **Period:** 2026-07 – 2026-08; contract audit 2026-09-17.
- **Question:** Can a learned policy reach a moving target in a dense bar field from vision and
  LiDAR? Which speed filter makes it safe enough to freeze?
- **Policy:**
  - ep24000 (`82f7978b…`), earlier checkpoints and two ep25000 TTC-branch checkpoints
    (`169ddcdd…`, `14e4c72a…`), then Policy F (`f7022139…`) from 2026-08-05.
  - The verification-5A smoke (2026-08-12) trains a fresh legacy-vehicle policy (`f53489aa…`). It
    is not part of the ref5in lineage (`WORKLOG.md` 2026-08-13; [`HISTORY.md`](HISTORY.md), 08-13).
- **Status:**
  - ep25000 + riskcap was frozen on 2026-08-05 as Policy F.
  - It has been the only learned policy since D-2026-10-14-0.
- **Read first:** [`results/navrl_v2_riskcap_postadapt/summary.md`](../results/navrl_v2_riskcap_postadapt/summary.md)
- **Lineage:**
  - `results/navrl_v2_ep24000_heldout/`
  - → `results/navrl_v2_ep24000_causal_1to3/`
  - → speed screens (`results/navrl_v2_ep24000_speed_governor_screen/`)
  - → `results/navrl_v2_riskcap_postadapt/`
  - → `docs/audits/frozen_policy_training_contract_2026-09-17.md` (reproduction audit)
- **Compare with:** `safety-filter-attribution`, `latency-and-pose`, `corrected-geometry`
- **Members:** `results/altitude_pi_speed_axis.csv`, `results/baseline_speed_axis_peak986.csv`, `results/corrected_chirality_density_curve.csv`, `results/density_speed_map_cluster_sector.csv`, `results/general_*.csv`, `results/vision_density_curve.csv`, `results/v2_ttc_ab_1650ti.csv`, `results/navrl_v2_geometry_*.csv`, `results/navrl_v2_ep24000_*`, `results/navrl_v2_ep19100_vs_ep24000_forgetting/`, `results/navrl_v2_riskcap_postadapt/`, `results/navrl_v2_density_curve_riskcap/`, `results/navrl_v2_density_speed_map/`, `results/navrl_v2_bar_ceiling*`, `results/navrl_v2_speed_*`, `results/navrl_v2_joint_speed_allocation_seed379/`, `results/void_navrl_v2_joint_speed_allocation_*`, `results/navrl_v2_governor_adaptation_abc_seed53_schema2/`, `results/navrl_v2_v5a_semantics_smoke_seed197/`, `docs/navrl_joint_speed_preregistration_2026-08-21.md`, `docs/audits/frozen_policy_training_contract_2026-09-17.md`, `docs/audits/current_runtime_contract_2026-09-17.json`, `docs/audits/training_contract_vs_current_runtime_2026-09-17.json`

### `latency-and-pose` — Latency, clock and pose premises

- **Period:** 2026-08-06 – 2026-08-22.
- **Question:** How much capture is lost to latency and to imperfect clock or pose, and what
  corrects it?
- **Policy:** Policy F.
- **Status:**
  - Most of the latency loss was uncompensated ego-motion, and ego-motion correction was adopted
    ([`HISTORY.md`](HISTORY.md), 08-06).
  - Latency compensation: GO in the registered contract; real-world latency is not solved
    ([`EVIDENCE.md`](EVIDENCE.md)).
- **Read first:** [`results/navrl_v2_latency_ego_motion/summary.md`](../results/navrl_v2_latency_ego_motion/summary.md)
- **Lineage:**
  - `results/navrl_v2_detector_robustness/` (R3 screen, in `learned-detector`)
  - → `results/navrl_v2_latency_compensate/` → `results/navrl_v2_latency_obstacle_fix/`
  - → `results/navrl_v2_latency_ego_motion/`
  - → `results/navrl_v2_latency_budget/` (measured with the ego-motion fix on)
  - → `results/navrl_v2_pose_premise_seed163/`
- **Compare with:** `policy-f`, `learned-detector`
- **Members:** `results/navrl_v2_latency_*`, `results/navrl_v2_pose_*`

### `learned-detector` — Learned target detector in the navigation loop

- **Period:** 2026-08-05 – 2026-09-02.
- **Question:**
  - Does a learned detector keep navigation performance?
  - Does detector robustness carry into system robustness?
  - Through which channel does detection dropout cost capture?
- **Policy:** Policy F, except the distractor envelope (Policy R).
- **Status:**
  - Navigation non-inferiority PASS, replicated on fresh seeds (08-11 → 12).
  - Detector robustness did not become system robustness: NEGATIVE.
  - Colour shortcut with distractors: COLOR_SHORTCUT_CONFIRMED (09-02).
- **Read first:** [`results/navrl_v2_detector_navigation_ab_replication_seed97_101_schema2/summary.md`](../results/navrl_v2_detector_navigation_ab_replication_seed97_101_schema2/summary.md)
- **Lineage:**
  - `results/navrl_v2_detector_robustness/`
  - → `results/navrl_detector_offline_gate_v2/`
  - → `results/navrl_v2_detector_navigation_ab_seed83_89_schema2/`
  - → `results/navrl_v2_detector_navigation_ab_replication_seed97_101_schema2/`
  - → `results/navrl_detector_offline_gate_v7_confirmatory/`
  - → `results/navrl_v2_appearance_navigation_ab_seed151_157/`
  - → `results/navrl_detector_distractor_envelope_seed479/`
- **Compare with:** `perception-pipeline`, `latency-and-pose`, `renderer`
- **Members:** `results/navrl_v2_detector_*`, `results/navrl_detector_*`, `results/navrl_v2_lidar_*`, `results/navrl_v2_target_mask_backfill*`, `results/navrl_v2_appearance_navigation_ab_seed151_157/`, `docs/prereg_2026-08-13_detector_coupling.md`, `docs/prereg_2026-09-01_distractor_envelope.md`

### `policy-r-ref5in` — ref5in reference platform and Policy R

- **Period:** 2026-08-13 – 2026-09-03.
- **Question:** Does the policy adapt to the 1.2 kg ref5in platform? What limits first acquisition
  and sensing on it?
- **Policy:**
  - Policy R (ref5in D1 ep1900, `197ea269…`).
  - The P2 and outcome-diagnostic runs, detection range stage 1, the geofence and the ref5in smoke
    use other ref5in training checkpoints.
- **Status:**
  - ref5in P2 held-out and D1 adaptation gates FAIL; P3 full budget BLOCKED.
  - First acquisition was identified as a failure mode (08-14 → 20).
  - Detection-range stage 1: RANGE_INCONCLUSIVE_AT_THIS_BUDGET.
- **Read first:** [`results/navrl_ref5in_d1_eval_seed331/summary.md`](../results/navrl_ref5in_d1_eval_seed331/summary.md)
- **Lineage:**
  - `results/navrl_ref_platform_verification/`
  - → `results/navrl_ref5in_p2_seed313/`
  - → `results/navrl_ref5in_d1_eval_seed331/`
  - → `results/navrl_ref5in_camera_range_control_seed367/`
  - → `results/navrl_ref5in_detection_range_stage1_s457/`
  - The S1 blind-search preregistration (`docs/preregistration_s1_blind_search_state_2026-09-03.md`)
    takes its brief from `docs/plans/target_search_and_adversarial_evader.md` in `target-motion`.
- **Compare with:** `dynamic-mesh`, `task-diagnostics`, `target-motion`
- **Members:** `results/navrl_ref5in_*`, `results/navrl_ref_platform_verification*`, `results/navrl_sim2real_software_preflight_2026-08-24/`, `results/VOID_20260823_*`, `docs/prereg_2026-08-21_n1_real_frame_reflection_audit.md`, `docs/prereg_2026-08-22_*`, `docs/prereg_2026-08-24_distance_fidelity.md`, `docs/preregistration_active_search_geofence_2026-08-21.md`, `docs/preregistration_s1_blind_search_state_2026-09-03.md`

### `physical-target-routing` — Physical target, routing and braking

- **Period:** 2026-08-22 – 2026-09-02.
- **Question:** Can a physically simulated target follow a route through the bar field without
  invalid motion?
- **Policy:**
  - No Policy F or R checkpoint is recorded.
  - The physical-off runs use their own trained checkpoints (`541b36bd…`, `b2b8ece3…`).
- **Status:**
  - The routed physical-target gates FAIL over four rounds: FAIL_ROUTE_MECHANISM.
  - Braking-v3: FAIL_BLOCKS_CONFIRMATORY. It closes the physical-target GPU authority
    (09-01 → 02).
- **Read first:** [`docs/braking_aware_route_v3_lower1p25_matched_spawn_result_2026-09-01.md`](braking_aware_route_v3_lower1p25_matched_spawn_result_2026-09-01.md)
- **Lineage:**
  - `docs/preregistration_navrl_physical_target_braking_2026-08-25.md`
  - → `results/navrl_physical_target_routed_gate_seed827/`
  - → `docs/physical_target_recovery_v2_lower1p25_result_2026-08-26.md`
  - → `docs/research_authority_2026-08-26.json` (the research authority freeze)
  - → `docs/corrected_nonoverlap_route_gate_r2_result_2026-08-31.md`
  - → `docs/braking_aware_route_v3_lower1p25_matched_spawn_result_2026-09-01.md`
  - → `results/navrl_corrected_nonoverlap_physical_off_heldout_seed313/` (route off)
- **Compare with:** `corrected-geometry`
- **Members:** `results/navrl_physical_target_*`, `results/navrl_braking_route_v3_*`, `results/navrl_corrected_nonoverlap_*`, `results/navrl_target_route_cpu_benchmark_seed825/`, `docs/preregistration_physical_target_*`, `docs/preregistration_navrl_physical_target_*`, `docs/preregistration_braking_aware_*`, `docs/preregistration_corrected_nonoverlap_*`, `docs/prereg_2026-08-24_physical_target_speed_envelope.md`, `docs/physical_target_*_result_*.md`, `docs/braking_aware_*_result_*.md`, `docs/corrected_nonoverlap_*_result_*.md`

### `corrected-geometry` — Corrected bar geometry (lineage break)

- **Period:** 2026-08-27.
- **Question:** Do the bars overlap, and which densities does a non-overlapping layout support?
- **Policy:** none (a geometry audit).
- **Status:**
  - Lineage break: non-overlapping bars, densities 70–205.
  - Pre-correction results are historical only.
- **Read first:** [`results/navrl_v2_density_geometry_audit_2026-08-27/summary.md`](../results/navrl_v2_density_geometry_audit_2026-08-27/summary.md)
- **Lineage:**
  - `docs/preregistration_navrl_v2_corrected_density_geometry_2026-08-27.md`
  - → `results/navrl_v2_density_geometry_audit_2026-08-27/`
- **Compare with:** `policy-f`, `physical-target-routing`
- **Members:** `results/navrl_v2_density_geometry_audit_2026-08-27/`, `docs/preregistration_navrl_v2_corrected_density_geometry_2026-08-27.md`

### `safety-filter-attribution` — Safety-filter attribution (stopcap, A1–A8, grid, R-C)

- **Period:** 2026-09-02 – 2026-09-09.
- **Question:** Where do the remaining crashes come from? Does measuring clearance along the
  turning arc lower them relative to riskcap?
- **Policy:**
  - Mixed. The D1p, L1, L1b, R1 and R3 grids, the 205-bar arc attribution (seed 49) and the
    stopcap screen are Policy F.
  - A3–A8 (except the 205-bar A7 cell, seed 49), the contact geometry, arc-attribution seeds 491
    and 509, the D1, D4 and R0 grids and R-C are Policy R or its retrained descendants.
- **Status:**
  - Arc clearance − riskcap crash −1.4903 pp, independently re-computed (09-07).
  - The C3 "co-adaptation decides the law" explanation was WITHDRAWN (R-C: 0/2 training seeds of
    Policy R descendants, 09-09).
  - Five runs are VOID: four for source, source-bundle or HEAD drift, and one for a search-state
    restore defect.
- **Read first:** [`results/independent_verification_2026-09-07/README.md`](../results/independent_verification_2026-09-07/README.md)
- **Lineage:**
  - `docs/prereg_2026-09-02_speed_governor_stopcap_screen.md`
  - → `docs/plans/diagnostic_paper_plan_2026-09-05.md`
  - → `docs/prereg_2026-09-05_a7_arc_attribution.md`
  - → `docs/a7_arc_attribution_table.md`
  - → `docs/plans/confirmation_phase_plan_2026-09-06.md`
  - → `results/independent_verification_2026-09-07/`
  - → `results/navrl_grid_r2_d4_trainseed_rep/` (R-C, planned in
    `docs/plans/perception_s4_rc_execution_2026-09-09.md`)
- **Compare with:** `policy-f`, `policy-r-ref5in`, `b1r-classical-baseline`
- **Members:** `results/navrl_v2_ep25000_stopcap_seed49_screen/`, `results/navrl_contact_geometry_*`, `results/navrl_arc_attribution_*`, `results/navrl_a8_readaptation_*`, `results/VOID_20260905_*`, `results/VOID_20260906_*`, `results/navrl_grid_d*`, `results/navrl_grid_l1*`, `results/navrl_grid_r*`, `results/rc_replication_2026-09-09/`, `results/independent_verification_*`, `results/verification_export_*`, `docs/prereg_2026-09-02_speed_governor_stopcap_screen.md`, `docs/prereg_2026-09-04_contact_corridor_forensics.md`, `docs/prereg_2026-09-05_*`, `docs/a*_table.md`, `docs/plans/diagnostic_paper_plan_2026-09-05.md`, `docs/plans/lateral_contact_density_plan_2026-09-05.md`, `docs/plans/confirmation_phase_plan_2026-09-06.md`, `docs/specs/grid_d*`, `docs/specs/grid_l1*`, `docs/specs/grid_r*`

### `perception-pipeline` — Perception pipeline and its cost to Policy F (S0–S4, P3–P10)

- **Period:** 2026-09-03 – 2026-09-11.
- **Question:** What does the measured perception error cost Policy F? Does retraining under that
  error recover it?
- **Policy:**
  - P10 and its empirical grids evaluate Policy F (source arms) and one descendant of F retrained
    for 1,000 epochs under the P9 error (`db6d9f05…`, adapted arms).
  - The P10 seed replication trains three more descendants of F.
  - The S1 shadow and the depth-noise order runs are Policy R.
  - The other runs record detector checkpoints only.
- **Status:**
  - P10: −4.57 pp capture.
  - P10 seed replication (readaptation): +0.73 pp, INCONCLUSIVE ([`EVIDENCE.md`](EVIDENCE.md)).
  - S1 shadow: RECOGNITION_DOMINANT. Depth-noise order: VARIANCE_INSENSITIVE.
- **Read first:** [`results/perception_p10_seed_replication_2026-09-10/README.md`](../results/perception_p10_seed_replication_2026-09-10/README.md)
- **Lineage:**
  - `docs/plans/perception_shape_temporal_redesign_2026-09-03.md`
  - → `results/navrl_camera_cost/` (S0)
  - → `results/navrl_s1_shadow_seed481/` (S1)
  - → `results/navrl_depth_noise_order_seed487/`
  - → `results/air2air_zeroshot/`
  - → `docs/plans/perception_final_implementation_plan_2026-09-07.md`
  - → `results/perception_joint_detector_p4_p5_2026-09-08/`
  - → `results/perception_temporal_p6_p7_2026-09-08/`
  - → `results/perception_p10_2026-09-09/`
  - → `results/perception_p10_seed_replication_2026-09-10/`
- **Compare with:** `learned-detector`, `eth-ds5`, `policy-r-ref5in`
- **Members:** `results/perception_*`, `results/navrl_camera_cost/`, `results/navrl_s1_shadow_seed481/`, `results/navrl_depth_noise_order_seed487/`, `results/air2air_zeroshot/`, `results/navrl_grid_p10_empirical_*`, `docs/specs/grid_p10_empirical_*`, `docs/specs/perception_*`, `docs/specs/motar_perception_candidates_v1.schema.json`, `docs/plans/perception_*`, `docs/plans/master_plan_2026-09-07.md` (programme plan across tracks), `docs/plans/prereg_2026-09-09_range_error_proxy.md`, `docs/prereg_2026-09-03_s1_structure_fix_shadow.md`, `docs/prereg_2026-09-04_depth_noise_model_order.md`, `docs/preregistration_sam_instance_adapter_offline_2026-09-03.md`, `docs/preregistration_p10_seed_replication_2026-09-10.md`

### `eth-ds5` — Range proxy on real footage (ETH ds5)

- **Period:** 2026-09-10.
- **Question:** Is an image-size range proxy usable on real UAV footage?
- **Policy:** none (offline analysis of recorded footage).
- **Status:**
  - E3-S: 6.2 % median range-proxy error, SIZE_RANGE_USABLE.
  - E3-P attitude decomposition: ATTITUDE_NOT_RELIABLE → BLOCKED.
- **Read first:** [`results/eth_ds5_e3s_2026-09-10/README.md`](../results/eth_ds5_e3s_2026-09-10/README.md)
- **Lineage:**
  - `docs/plans/eth_ds5_e3_2026-09-10.md`
  - → `results/eth_ds5_intake_2026-09-10/`
  - → `results/eth_ds5_e3s_2026-09-10/`
  - → `results/eth_ds5_e3p_gate_2026-09-10/`
- **Compare with:** `perception-pipeline`
- **Members:** `results/eth_ds5_*`, `docs/plans/eth_ds5_*`

### `renderer` — Independent renderer track (R1–R5, follow-up)

- **Period:** 2026-09-11 – 2026-09-14.
- **Question:** Can an independent renderer reproduce the simulator's camera images within stated
  tolerances?
- **Policy:** none recorded (renderer measurements).
- **Status:**
  - `RENDERER_CONTRACT_V1_COMPLETE`: the preregistered v1 questions were answered. It is not a
    blanket PASS.
  - Area control NOT ADOPTED.
  - Normal representation N0 ONLY (the N1 and N2 arms are UNSUPPORTED by the asset).
  - R4 and R4b criterion C FAIL.
- **Read first:** [`docs/renderer_track_v1_freeze_2026-09-14.md`](renderer_track_v1_freeze_2026-09-14.md)
- **Lineage:**
  - `docs/preregistration_renderer_r3_2026-09-11.md`
  - → `docs/renderer_r3_r5_results_2026-09-11.md`
  - → `results/renderer_characterization_2026-09-13/`
  - → `docs/preregistration_renderer_followup_2026-09-14.md`
  - → `docs/renderer_track_v1_freeze_2026-09-14.md`
- **Compare with:** `dynamic-mesh`, `learned-detector`
- **Members:** `results/renderer_*`, `results/v1_shared_airframe_2026-09-11/`, `results/target_appearance_in_sim_2026-09-12/`, `docs/preregistration_renderer_*`, `docs/renderer_r3_r5_results_2026-09-11.md`

### `dynamic-mesh` — Dynamic target mesh and policy sensitivity (D6–D8)

- **Period:** 2026-09-12 – 2026-09-24.
- **Question:** Does a moving target mesh change the detector, and does that cost Policy R, the
  ref5in D1 ep1900 checkpoint that D8b measured?
- **Policy:** D8b is Policy R.
- **Status:**
  - D6 standalone mesh cost: INCONCLUSIVE.
  - D7 integrated cost: GO.
  - D8b: MATERIAL_LOSS −48.967 pp, causality NOT_TESTED.
  - D8c audit (2026-09-24) records the user's decision `NO_RETRAINING_REQUIRED_FOR_CURRENT_CLAIM`.
- **Read first:** [`results/dynamic_mesh_policy_sensitivity_d8b_2026-09-13/README.md`](../results/dynamic_mesh_policy_sensitivity_d8b_2026-09-13/README.md)
- **Lineage:**
  - `results/dynamic_mesh_raycast_feasibility_2026-09-12/`
  - → `results/dynamic_mesh_integrated_cost_2026-09-12/`
  - → `docs/preregistration_dynamic_mesh_detector_d8_2026-09-13.md`
  - → `results/dynamic_mesh_policy_sensitivity_d8b_2026-09-13/`
  - → `docs/d8c_perception_path_audit_2026-09-24.md`
- **Compare with:** `renderer`, `policy-r-ref5in`
- **Members:** `results/dynamic_mesh_*`, `docs/preregistration_dynamic_mesh_*`

### `public-release-records` — Public release and record envelope

- **Period:** 2026-09-12 – 2026-09-14.
- **Question:** Can the public snapshot and its records be checked by someone outside the project?
- **Policy:** none.
- **Status:**
  - Release layer in place: licences, citation, CPU quick start, public snapshot (09-12 → 15).
  - Dataset reachability in Git history: OPEN. Several provenance items are NEEDS_CONFIRMATION.
  - Record envelope v2: `LIVE_GENERIC_VALIDATION_NOT_APPLICABLE`. The historical artifact keeps
    `MATCH` (bytes) and `INVALID_FOR_DECLARED_CONTRACT` (metadata).
- **Read first:** [`docs/public_release_status_2026-09-14.md`](public_release_status_2026-09-14.md)
- **Lineage:**
  - `results/public_release_2026-09-12/`
  - → `results/record_envelope_v2_live_2026-09-14/`
  - → `results/record_integrity_review_2026-09-14/`
- **Compare with:** none
- **Members:** `results/public_release_2026-09-12/`, `results/public_site_*`, `results/record_envelope_v2_live_2026-09-14/`, `results/record_integrity_review_2026-09-14/`, `docs/evidence/website_figure_rebuild_2026-10-22/`, `docs/research/figure-redesign-2026-10-22.md`

### `task-diagnostics` — Task diagnostics instrumentation (T1, T2)

- **Period:** 2026-09-14.
- **Question:** Does the task-diagnostics instrumentation leave episode behaviour unchanged?
- **Policy:** Policy R (ep1900).
- **Status:**
  - Instrumentation invariance: `TRAJECTORY_INVARIANT` (70 bars, seed 593, 128 episodes per arm,
    Policy R ep1900).
  - The preregistered TD-T1 and TD-T2 results have not been run.
- **Read first:** [`results/task_diagnostics_invariance_2026-09-14/README.md`](../results/task_diagnostics_invariance_2026-09-14/README.md)
- **Lineage:**
  - `docs/preregistration_task_diagnostics_t1_2026-09-14.md`
  - → `docs/preregistration_task_diagnostics_t2_2026-09-14.md`
  - → `results/task_diagnostics_invariance_2026-09-14/`
- **Compare with:** `policy-r-ref5in`
- **Members:** `results/task_diagnostics_invariance_2026-09-14/`, `docs/preregistration_task_diagnostics_*`

### `browser-preview` — Browser ground-truth preview

- **Period:** 2026-09-17 – 2026-09-18.
- **Question:** Does the browser preview reproduce the ground-truth tracking and interception
  episodes?
- **Policy:** none recorded.
- **Status:** Frozen as GT_BROWSER_V1, then GT_BROWSER_EPISODE_V1.
- **Read first:** [`docs/status/gt_browser_episode_v1_freeze_2026-09-18.md`](status/gt_browser_episode_v1_freeze_2026-09-18.md)
- **Lineage:**
  - `docs/status/gt_browser_v1_freeze_2026-09-17.md`
  - → `results/browser_gt_tracking_validation_2026-09-17/`
  - → `results/browser_interception_v1_2026-09-18/`
  - → `docs/status/gt_browser_episode_v1_freeze_2026-09-18.md`
- **Compare with:** none
- **Members:** `results/browser_*`

### `target-motion` — Target-motion generalisation and its replication

- **Period:** 2026-09-03 (plans) – 2026-09-26.
- **Question:** How does Policy F's capture change when the target moves differently from training
  (E0 static, E1, E2 obstacle-aware)?
- **Policy:** Policy F.
- **Status:**
  - The n = 7 replication is current: E0 −5.37, E1 −3.45, E2 +1.35 pp versus H, all three
    replicated.
  - The verdict `NO_RETRAIN_NEEDED` was WITHDRAWN.
  - The TF32 caveat is not yet in the public claims (`motar-lp5.3`).
- **Read first:** [`results/target_motion_replication_7seed/README.md`](../results/target_motion_replication_7seed/README.md)
- **Lineage:**
  - `docs/plans/target_search_and_adversarial_evader.md` (source brief, also of the S1 blind-search
    preregistration in `policy-r-ref5in`)
  - → `docs/audits/retraining_readiness_audit_2026-09-17.md`
  - → `docs/prereg_2026-09-17_target_motion_complexity_e0_e1_e2.md`
  - → `results/target_motion_e0_e2_evaluation_2026-09-18/`
  - → `docs/results/target_motion_generalization_2026-09-19.md`
  - → `docs/audits/target_motion_protocol_deviations_2026-09-19.md`
  - → `docs/prereg_2026-09-24_target_motion_replication_7seed.md`
  - → `results/target_motion_replication_7seed/`
- **Compare with:** `kroc2027`, `policy-f`, `policy-r-ref5in`
- **Members:** `results/target_motion_*`, `docs/results/target_motion_*`, `docs/prereg_2026-09-17_target_motion_*`, `docs/prereg_2026-09-24_target_motion_*`, `docs/audits/target_motion_*`, `docs/audits/retraining_readiness_*`, `docs/plans/target_search_and_adversarial_evader.md`, `docs/plans/moving_target_rendezvous_master_plan_2026-09-12.md` (programme roadmap)

### `external-baseline` — External matched baseline (Elastic Tracker)

- **Period:** 2026-09-18 – 2026-09-21.
- **Question:** Can a published tracker be reproduced and run on the MOTAR task for a matched
  comparison?
- **Policy:** none (an external tracker).
- **Status:**
  - Elastic Tracker B0: UPSTREAM_REPRODUCTION_FAIL.
  - Class A matched comparisons = 0.
- **Read first:** [`docs/external_baselines/elastic_tracker_b0_upstream_reproduction_2026-09-20.md`](external_baselines/elastic_tracker_b0_upstream_reproduction_2026-09-20.md)
- **Lineage:**
  - `docs/external_baseline_selection_2026-09-19.md`
  - → `docs/preregistration_external_matched_baseline_draft_2026-09-19.md`
  - → `docs/external_baselines/elastic_tracker_b0_upstream_reproduction_2026-09-20.md`
- **Compare with:** `b1r-classical-baseline`
- **Members:** `docs/external_baselines/*`, `docs/preregistration_external_matched_baseline_draft_2026-09-19.md`

### `kroc2027` — KROC2027 initial-view study and MT precision

- **Period:** 2026-10-14 – 2026-10-16.
- **Question:**
  - Does the pursuer's initial view of the target change Policy F's capture, and does that effect
    differ between a static and a moving target (Experiment A)?
  - Does a conditional search supervisor around the unchanged Policy F help on out-of-view starts
    (Experiment B)?
  - Are the historical moving-target counterexamples real?
- **Policy:** Policy F.
- **Status:**
  - H-A (Delta_A) SUPPORTED; H-A2 (I_A) INCONCLUSIVE. Neither contrast clears the preregistered
    3 pp practical threshold.
  - H-B INCONCLUSIVE, so B1 was not adopted.
  - The E1/E2 160-bar collision counterexamples came from a TF32 `torch.cdist` (H-MT1 rejected).
- **Read first:** [`docs/evidence/mt_precision_review_2026-10-16/README.md`](evidence/mt_precision_review_2026-10-16/README.md)
- **Lineage:**
  - `docs/plans/kroc2027_protocol_v1.json`
  - → `docs/plans/prereg_kroc2027_A_v1.md`
  - → `results/kroc2027_A_v1/`
  - → `docs/plans/prereg_kroc2027_B_v1.md`
  - → `results/kroc2027_B_v1/`
  - → `docs/audits/moving_target_tf32_readonly_2026-10-16.md`
  - → `docs/plans/mt_p1_precision_v1.md`
  - → `docs/evidence/mt_precision_review_2026-10-16/`
- **Compare with:** `target-motion`, `occlusion-occ`
- **Members:** `results/kroc2027_*`, `docs/plans/kroc2027_*`, `docs/plans/prereg_kroc2027_*`, `docs/plans/mt_p1_*`, `docs/evidence/mt_precision_review_2026-10-16/`, `docs/audits/moving_target_tf32_readonly_2026-10-16.*`, `docs/audits/mt_precision_governance_addendum_2026-10-16.md`

### `occlusion-occ` — Natural occlusion and recovery observation (R-P1a, OCC)

- **Period:** 2026-10-16 – 2026-10-17.
- **Question:** How often, and for how long, is the target occluded? How does that change with
  density and with target motion?
- **Policy:** Policy F.
- **Status:**
  - OCC-P2 independent confirmation complete: RQ1 and RQ3 SUPPORTED.
  - RQ2: INCONCLUSIVE_EQUIVALENCE_NOT_TESTED.
  - These are closed-loop whole-system effects, not isolated causal effects of target speed.
- **Read first:** [`docs/evidence/occ_p2_confirmatory_2026-10-17/REPORT.md`](evidence/occ_p2_confirmatory_2026-10-17/REPORT.md)
- **Lineage:**
  - `docs/plans/r_p1a_observability_v1.md`
  - → `docs/evidence/r_p1a_v2_cpu_2026-10-16/`
  - → `docs/plans/occlusion_pilot_v2.md`
  - → `docs/plans/prereg_occlusion_confirmatory_v1.md`
  - → `docs/evidence/occ_p2_confirmatory_2026-10-17/`
- **Compare with:** `h-r3`, `boia`, `b1r-classical-baseline`
- **Members:** `docs/evidence/r_p1a_*`, `docs/evidence/occ_p2_*`, `docs/plans/occlusion_pilot_*`, `docs/plans/prereg_occlusion_confirmatory_v1.*`, `docs/plans/r_p1a_observability_v1*`, `docs/audits/r_p1a_implementation_2026-10-16.md`

### `environment-qualification` — Environment qualification (EQ-0, EQ-1, EQ-1D, E-L0)

- **Period:** 2026-10-17 – 2026-10-18.
- **Question:** Is the simulation environment fit for the claims made on it?
- **Policy:** Policy F.
- **Status:**
  - EQ-0 → EQ-1D → E-L0 complete.
  - The environment verdict is LIMITED_VALIDITY.
  - E-L0: all 14 gates PASS, environment unchanged.
- **Read first:** [`docs/evidence/eq1d_qualification_2026-10-18/REPORT.md`](evidence/eq1d_qualification_2026-10-18/REPORT.md)
- **Lineage:**
  - `docs/evidence/eq0_environment_audit_2026-10-17/`
  - → `docs/evidence/eq1_validation_2026-10-18/`
  - → `docs/plans/eq1d_qualification_v1.md`
  - → `docs/evidence/eq1d_qualification_2026-10-18/`
  - → `docs/plans/e_l0_evaluation_lineage_v1.md`
  - → `docs/evidence/e_l0_evaluation_2026-10-18/`
- **Compare with:** `sensor-fusion-corrections`
- **Members:** `docs/evidence/eq0_*`, `docs/evidence/eq1_*`, `docs/evidence/eq1d_*`, `docs/evidence/e_l0_*`, `docs/plans/eq1d_*`, `docs/plans/e_l0_*`

### `sensor-fusion-corrections` — Sensor-fusion correction lineages (S-L1A–D)

- **Period:** 2026-10-18.
- **Question:** Which camera–LiDAR fusion defects can be corrected behind opt-in switches without
  changing Policy F?
- **Policy:** Policy F, with each correction OFF by default.
- **Status:**
  - S-L1A QUALIFIED and accepted; S-L1B, S-L1C and S-L1D v1 GO (S-L1D via SL1D-C02).
  - C-v2 GO in a limited scope.
- **Read first:** [`docs/SENSOR_CONTRACT.md`](SENSOR_CONTRACT.md)
- **Lineage:**
  - `docs/plans/sensor_contract_amendment_2026-10-18.md`
  - → `docs/plans/s_l1a_v1.md` → `docs/evidence/s_l1a_2026-10-18/`
  - → `docs/plans/s_l1b_v1.md` → `docs/evidence/s_l1b_2026-10-18/`
  - → `docs/plans/s_l1c_v1.md` → `docs/evidence/s_l1c_2026-10-18/`
  - → `docs/plans/s_l1d_v1.md` → `docs/evidence/s_l1d_2026-10-18/`
  - → `docs/plans/s_l1c_v2.md` → `docs/evidence/s_l1c_v2_2026-10-18/`
  - The original approval boundary is `docs/plans/correction_lineages_plan_v2.md`.
- **Compare with:** `environment-qualification`
- **Members:** `docs/evidence/s_l1*`, `docs/plans/s_l1*`, `docs/plans/correction_lineages_plan_*`, `docs/plans/post_s_l1c_v2_validation_design.md`, `docs/plans/sensor_contract_amendment_2026-10-18.*`

### `h-r3` — H-R3 re-observation by translation

- **Period:** 2026-10-18 – 2026-10-19.
- **Question:** Does translating, rather than only yawing, help the pursuer re-observe a target it
  has lost?
- **Policy:** Policy F.
- **Status:**
  - H-R3 remains PROVISIONAL / CONFIRMATION HOLD until the estimand is chosen (`motar-6nn.1`).
  - The P01 pilot is exploratory. P02: INTEGRITY FAIL, confirmation NO-GO.
  - Environment isolation ISO-Q02: mechanics GO.
  - P03-Q01: GO for qualification only, a one-seed engineering qualification.
  - Viewpoint attribution INCONCLUSIVE.
- **Read first:** [`docs/evidence/h_r3_p03_preparation_2026-10-19/REPORT.md`](evidence/h_r3_p03_preparation_2026-10-19/REPORT.md)
- **Lineage:**
  - `docs/plans/h_r3_pilot_v1.md` → `docs/evidence/h_r3_pilot_2026-10-18/`
  - → `docs/plans/h_r3_p02.md` → `docs/evidence/h_r3_p02_2026-10-18/`
  - → `docs/plans/h_r3_env_isolation_v1.md` → `docs/evidence/h_r3_env_isolation_2026-10-18/`
  - → `docs/plans/h_r3_p03_qualification_v1.md` → `docs/evidence/h_r3_p03_preparation_2026-10-19/`
- **Compare with:** `occlusion-occ`, `boia`
- **Members:** `docs/evidence/h_r3_*`, `docs/plans/h_r3_*`

### `boia` — Occlusion-handling algorithm (BOIA)

- **Period:** 2026-10-19 – 2026-10-21.
- **Question:** Can an occlusion-aware layer around Policy F be designed and qualified, starting
  from a passive observer?
- **Policy:** Policy F.
- **Status:**
  - The BOIA-SHADOW-Q01-V2 GPU run of 2026-10-21 gave
    `PASS_EXACT_NATIVE_OFF_ON_PARITY_WITH_REPLAY_CONTROL`. It is a passive observer only.
  - No online integration; G5 HOLD.
  - The Master Plan and `PROJECT_STATE.md` still say GPU NOT_RUN; the run report is newer
    (`motar-lp5.4`).
- **Read first:** [`docs/research/occlusion_algorithm_v1/BOIA_RESEARCH_MASTER_PLAN.md`](research/occlusion_algorithm_v1/BOIA_RESEARCH_MASTER_PLAN.md),
  then the run report [`docs/evidence/boia_shadow_q01_v2_run_2026-10-21/REPORT.md`](evidence/boia_shadow_q01_v2_run_2026-10-21/REPORT.md)
- **Lineage:**
  - `docs/research/occlusion_algorithm_v1/`
  - → `docs/evidence/boia_g4_p0_2026-10-20/`
  - → `docs/evidence/boia_g4r_2026-10-20/`
  - → `docs/evidence/boia_g4r5_2026-10-21/`
  - → `docs/evidence/boia_g4r6_shadow_preflight_2026-10-21/`
  - → `docs/evidence/boia_g4r7_shadow_v2_preflight_2026-10-21/`
  - → `docs/plans/boia_shadow_q01_v2.md`
  - → `docs/evidence/boia_shadow_q01_v2_run_2026-10-21/`
- **Compare with:** `occlusion-occ`, `h-r3`, `q02-reacquisition`
- **Members:** `docs/research/occlusion_algorithm_v1/`, `docs/evidence/boia_*`, `docs/plans/boia_shadow_*`, `docs/evidence/website_boia_progress_2026-10-22/`, `docs/research/boia-progress.md`

### `q02-reacquisition` — Evidence-aware reacquisition (Q02-A, Q02-B, Q03)

- **Period:** 2026-10-21 – 2026-10-22.
- **Question:** Can the target be re-identified from sensor evidence after occlusion? Can a local
  planner choose where to look?
- **Policy:** none run (CPU modules).
- **Status:**
  - Q02-A v2.6: PASS_WITH_EXPLICIT_IDENTITY_LIMITATIONS, after seven repair and review rounds.
  - The Q02-B/Q03 package review: FAIL (two P1), so the package is on HOLD.
- **Read first:** [`docs/evidence/q02b_q03_opus_review_2026-10-22/REVIEW.md`](evidence/q02b_q03_opus_review_2026-10-22/REVIEW.md)
- **Lineage:**
  - `docs/evidence/q02a_cpu_2026-10-21/`
  - → `docs/evidence/q02a_fable_review_2026-10-21/`
  - → repair and review rounds v2 to v2.6 (`docs/evidence/q02a_v2_repair_2026-10-21/` …
    `docs/evidence/q02a_v26_opus_review_2026-10-22/`)
  - → `docs/evidence/q02b_q03_cpu_package_2026-10-22/`
  - → `docs/evidence/q02b_q03_opus_review_2026-10-22/`
- **Compare with:** `boia`
- **Members:** `docs/evidence/q02*`, `docs/research/q02_evidence_aware_reacquisition/`

### `b1r-classical-baseline` — Classical sensor-based baselines (B1-R)

- **Period:** 2026-10-23 – 2026-10-24.
- **Question:** On the same task path, does Policy F beat classical controllers that steer on the
  same tracker belief?
- **Policy:** Policy F against two classical controllers.
- **Status:**
  - COMPLETE: C1 and C2 SUPERIOR.
  - F is +8.87 pp over pure pursuit and +30.38 pp over proportional navigation
    ([`EVIDENCE.md`](EVIDENCE.md)).
- **Read first:** [`docs/evidence/b1r_v1_audit/AUDIT_REPORT.md`](evidence/b1r_v1_audit/AUDIT_REPORT.md)
- **Lineage:**
  - `docs/plans/b1r_classical_baseline_prereg_DRAFT_2026-10-23.md`
  - → `docs/plans/prereg_b1r_classical_baseline_v1.md`
  - → `docs/evidence/b1r_v1/`
  - → `docs/evidence/b1r_v1_audit/`
- **Compare with:** `occlusion-occ`, `safety-filter-attribution`, `external-baseline`
- **Members:** `docs/evidence/b1r_*`, `docs/plans/*b1r*`, `docs/plans/b1r_classical_baseline_prereg_DRAFT_2026-10-23.md`

### `gain-randomization` — Policy F under randomized controller gains (GR)

- **Period:** 2026-11-04 –.
- **Question:** Policy F was trained and evaluated on one airframe with fixed Lee-controller gains. How much do its
  capture and crash rates change when the gains vary per episode? Does that motivate training with gain
  randomization?
- **Policy:** Frozen Policy F, unchanged; gain randomization is an opt-in switch with default OFF. Any newly trained
  checkpoint (GR-1, not yet preregistered) would be a new policy compared with F (D-2026-11-04-1).
- **Status:** identity_01 IDENTITY_FAIL (runner placement, no comparison made); amendment 1 (A3 placement);
  identity_02 IDENTITY_PASS. GR-0 COMPLETE and independently reviewed (PASS): S20 GAIN_ROBUST, S40
  GAIN_SENSITIVE (crash +3.69 pp). GR-1: both arms TRAINED on `8f64631`; amendment 1 (bindings, claim, controls)
  after the design review AMEND_FIRST; evaluation not run. Compare with `policy-r-ref5in`
  (the failed 2026-08 airframe adaptation) and `b1r-classical-baseline` (the F condition GR-0's S00 mirrors).
- **Read first:** [`docs/evidence/gain_randomization_2026-11-04/README.md`](evidence/gain_randomization_2026-11-04/README.md)
- **Lineage:**
  - D-2026-11-04-1 (new PPO allowed again)
  - → `docs/plans/prereg_gain_randomization_gr0_v1.md`
  - → `docs/plans/prereg_gain_randomization_gr0_v1_amendment1_2026-11-04.md` (A3 placement after identity_01)
  - → `docs/evidence/gain_randomization_2026-11-04/`
  - → `docs/plans/prereg_gain_randomization_gr1_v1.md` (GR-1 training, after GR-0 GAIN_SENSITIVE)
  - → `docs/plans/prereg_gain_randomization_gr1_v1_amendment1_2026-11-04.md` (after both trainings, before evaluation)
- **Compare with:** `policy-r-ref5in`, `b1r-classical-baseline`
- **Members:** `docs/plans/prereg_gain_randomization_gr0_v1.md`,
  `docs/plans/prereg_gain_randomization_gr0_v1_amendment1_2026-11-04.md`, `docs/evidence/gain_randomization_2026-11-04/`,
  `docs/plans/prereg_gain_randomization_gr1_v1.md`, `docs/plans/prereg_gain_randomization_gr1_v1_amendment1_2026-11-04.md`

### `camera-only` — Camera-only vs camera + LiDAR: what the LiDAR contributes

- **Period:** 2026-11-04 –.
- **Question:** What difference appears when the LiDAR is not used? How much of the LiDAR's value comes from
  coverage outside the camera's field of view, and how much from correcting the camera inside it?
- **Policy:** Frozen Policy F, unchanged. The LiDAR is removed only in opt-in conditions selected through the
  study's own entry point (D-2026-11-04-3); the official RGB-D + LiDAR contract is unchanged. A later camera-only
  continuation (C3) would be a new policy compared with F.
- **Status:** plan v1.
  - C0 gate_01 C0_CONDITIONAL_PASS. Independent review r1 FAIL (B1: a vacuous association-leak check,
    test-only).
  - The repairs: association scenes, the governor elevation fix, the condition `no_lidar_in_fov_obs_only` and
    PATH. Then gate_02 C0_CONDITIONAL_PASS, and independent review r2 (Opus 5.5) **PASS**, so **C0 is PASS**.
  - M-r2-1 and M-r2-2 answered (tests and plan). C1/C2 preregistered; GPU approved by the user.
  - C1 on `1908fd8`: C1_IDENTITY_PASS. Design review AMEND_FIRST, answered by amendment 1, so C1 is rerun on the
    amendment commit.
  - C1 on `5522be0`: C1_IDENTITY_PASS. C2 ran there to COMPLETE (60 cells, host faults 0), reading REPORTED.
    Independent results review r1 (Opus 5.5): **PASS_WITH_LIMITS**.
    - MAJOR M-1: the author's CPU sensor check ran alongside two C2 cells, disclosed as a deviation.
    - Six MINOR: wording and record.
  - C2 (zero-shot, Frozen Policy F, this grid), crash:
    - removing all LiDAR: +39.95 pp (OOD, includes K2);
    - removing only the out-of-FOV LiDAR: +39.25 pp (OOD, includes K2);
    - removing only the in-FOV LiDAR: −0.69 pp, a detected change below the 2 pp band.
  - Read these with the limits and the claim scope in `docs/evidence/camonly_2026-11-04/README.md`.
  - Found afterwards: 8 of the 12 GR-0 S00 cells used as condition A also ran alongside the author's CPU jobs
    (`gainrand/dev` `352b919`, `load_overlap/`). An idle-host byte-compare rerun awaits the user.
  - Sensor-level CPU check (exploratory, not a gate): `docs/evidence/camonly_2026-11-04/sensor/`.
  - Crash mechanism (CPU, exploratory, post hoc; user request 2026-11-05): `docs/evidence/camonly_2026-11-04/mechanism/`.
    - With the full LiDAR, F flies diagonally forward-left, outside the camera FOV in 51.8 % of moving frames.
      52.0 % of its imminent bars lie outside the FOV.
    - Without the out-of-FOV LiDAR, its lateral reversals fall from 2.07 % to 0.15 % of steps.
    - 38.5 % of the paired first episodes that A captured crash in C.
    - Consistent with blind-side contacts; the contact bearing in C is NOT_MEASURED.
  - G3 (`prereg_camonly_c2trace_v1.md`; run 2026-11-05 on `c4bc416`, 12 traced C2 cells, host faults 0):
    NONINTERFERENCE_PASS. Reading **BLIND_SIDE_SUPPORTED**.
    - out_last: the contact bar is outside the FOV in A 48.8 %, B_out 72.1 % and C 72.9 % of crashes.
    - C − A is +24.0 pp, CI [19.3, 28.7]. 93 % of C's contact bars are on the left.
    - Independent review r1 (Opus 5.5): PASS_WITH_LIMITS. Two MINOR findings: per-density counts added from the
      review; bearings from the vehicle centre, not the camera eye, where C − A is +21.3 pp.
    - Consistent with blind-side contacts; not a causal test. `docs/evidence/camonly_2026-11-04/c2trace/`.
  - **CAM-K1 v1 (preregistered 2026-11-06, approved 2026-11-07; ran 2026-11-07, both seeds TRAINED):** the user
    decided the real vehicle has no LiDAR (D-2026-11-06-1). Its camera is a Luxonis OAK-D Pro (autofocus RGB
    66° × 54°).
    - This is a new policy lineage, a camera-only continuation of Frozen F (F stays frozen): `no_lidar`, camera FOV
      66° × 54°, `yaw_align_weight` 0.6 (F 0.3), `visibility_bonus` 0.03 (F 0.02), 3,000 epochs.
    - A 2-epoch development smoke runs first, then seed 1 and seed 2.
    - Training only; the evaluation needs its own preregistration. `docs/evidence/camonly_2026-11-04/camk1/`.
    - Training rollouts (under exploration noise; not an evaluation): capture rose from about 8 % to 26.3 % (seed 1)
      and 25.6 % (seed 2) over the 3,000 epochs, and crash fell from about 92 % to 74 %. GR-1 `ctrl`, with the
      LiDAR, stayed near 80 % capture.
  - **CAM-K1-E v1 (ran 2026-11-08 at `971ae67`; gate R MATERIAL_RECOVERY and gate P MATERIAL_LOSS for both seeds;
    results review r1 PASS_WITH_LIMITS):** both CAM-K1 seeds against camera-only F at the same 66°
    camera (gate R, crash, −10 pp) and against F with camera + LiDAR (gate P, crash, +10 pp), on GR-0's S00 grid.
    - An identity control runs first; C2's camera-only F at 87° is the known-bad control of gate P.
    - Pooled crash: F66 53.9 %, K1s1 16.2 %, K1s2 17.1 %, A 4.5 %. R: −37.7 / −36.7 pp; P: +11.8 / +12.7 pp.
      Training-rollout rates are not comparable.
    - `docs/evidence/camonly_2026-11-04/camk1e/`.
  - **CAM-K2 v1 (preregistered 2026-11-08; WITHDRAWN_BEFORE_RUN the same day, when the user's real-vehicle specs
    arrived, D-2026-11-08-1):** each CAM-K1
    seed continued for 1,000 epochs on navrl_quad with three run-time treatments:
    - a per-motor thrust cap at thrust-to-weight 2.25, dynamically equal to the 0.5 kg same-geometry placeholder
      (Option A);
    - thrust ±15 %, motor imbalance ±5 % and motor τ 0.03–0.06 s randomized;
    - an OAK-D Pro stereo depth model: 800P with extended disparity, MinZ 0.4 m, z² noise, holes.
    - The robot lineage is unchanged. Training only. `docs/evidence/camonly_2026-11-04/camk2/`.
  - **CAM-K2 v2 (preregistered 2026-11-08, reviews r1 AMEND_FIRST repaired / r2 PASS_WITH_LIMITS; ran 2026-11-08, both
    seeds TRAINED; the raised limit was used by 5.95 / 5.25 % of motor commands):**
    each CAM-K1 seed continued for 1,000 epochs on navrl_quad.
    - Its per-motor limit is raised at run time to T/W 4.0 (INFERRED), for the 1.1 kg vehicle of D-2026-11-08-1.
    - Randomized: thrust ±15 %, motor imbalance ±5 % and τ 0.02–0.04 s.
    - The OAK-D Pro depth model is as in v1.
    - Translational capacity matches; roll capacity is 1.1–2.6× the real vehicle's (INFERRED inertia).
  - **CAM-K2-E v1 (preregistered 2026-11-08; ran 2026-11-08/09 at `1237f9f`; results review r1 PASS):** CAM-K2 v2
    against CAM-K1 under the v2 treatments. Gate A SMALL_ADAPTATION (−3.80 / −4.74 pp, read as lower crash under the
    treatments), gate N NO_MATERIAL_LOSS (−2.99 / −4.18 pp), gate I SEEDS_DISAGREE; `adaptation_supported` false.
    - Gate A: crash, −5 pp. Gate N: nominal, +3 pp. Gate I: interaction. "Adaptation" only when A and I both hold.
    - Before launch, a CPU depth probe found that v2's MinZ + no-return convention erases near bars in about the last
      0.26 m. `docs/evidence/camonly_2026-11-04/camk2e/`.
  - **CAM-K2 v3 (preregistered 2026-11-09 at `d85589d`; both seeds TRAINED):** v2 retrained with a depth-validity
    rule (dense invalid blob → surface at MinZ). The training diagnostic read DIAG_OK (hit_token 0.70 / 0.69 vs v2's
    0.17 / 0.19). CAM-K2-E3 evaluated it; gate D NO_DETECTED_CHANGE (results review r1 PASS).
    Sim-to-real validity of the rule is NOT_TESTED.
  - **CAM-K2-E3 v1 (ran 2026-11-10 at `aaca40e`; identity IDENTITY_PASS, 48 cells COMPLETE; results review r1 PASS):** v3 with the rule and v2 with the rule added at evaluation, against CAM-K2-E's
    v2 cells under the v2 treatments. Gate D NO_DETECTED_CHANGE: −1.50 / −1.15 pp, below the 2 pp floor despite
    intervals excluding zero. R and T SEEDS_DISAGREE.
    `docs/evidence/camonly_2026-11-04/camk2e/RESULTS_v3e_2026-11-10.md`.
  - **CAM-S2a run 1 (preregistered 2026-11-23 at `aafcb21`, amendment 1 `22ed16f`; trained 2026-11-23/24):**
    COMPLETED_PROCESS, 12,000 epochs, final density 175 bars (curriculum slower than preregistered), host faults
    1 → 1. Code review r1 PASS_WITH_LIMITS (P1 F1 previous-action mix, F2 runtime lacks the CAM-S2a settings).
    Training statistics only; evaluation NOT_TESTED. `docs/evidence/camonly_2026-11-04/cams2a/REVIEW_r1.md`.
  - **CAM-S3-E (CAM-REF stage 3; ran 2026-11-27/28 at `e73c573`; SMOKE_OK, IDENTITY_PASS, eval COMPLETE, 12 cells,
    host faults 0 → 0; reading READ, pointer STRUCTURAL_NEXT):** S3-W against S2b-FT at P_S, 205 bars x 3 seeds.
    - W crash 25.4 % (Wilson ABOVE_20; bar contacts 15.7 %, BELOW_20), capture 72.6 %: BAR_NOT_MET_POINT.
    - W − S0 and W − S0M NO_IMPROVEMENT (crash −3.1 / −3.7 pp SMALL; bar contacts −6.6 / −7.9 pp MATERIAL, offset
      by target contacts +3.4 / +4.3 pp). WT − S0T IMPROVES (crash −5.5 pp, capture +5.1 pp, both MATERIAL).
    - Results review r1 (Opus 5.5) PASS_WITH_LIMITS: numbers, labels and pointer recomputed from the episodes; P2-1
      the W − S0 capture label depends on the interpreter's numpy (SMALL system python, NO_DETECTED_CHANGE aerialgym;
      no status or pointer change). `docs/evidence/camonly_2026-11-04/cams3/eval_analysis.json`,
      `eval_analysis_aerialgym.json`, `REVIEW_E_results_r1.md`.
  - **RT-S3W (2026-11-28, CPU only, user approval "두번째거 승인."; review pending):** the camera flight runtime runs
    S3-W as variant CAM-S3W of the CAM-S2 contract: sector rule k 24 installed as in training, measured depth
    training-only (refused on the vehicle), yaw scale 1.5708 rad/s. CPU parity on an analytic scene max |Δobs|
    5.1e-7; the S2b-FT column rule differs (control). Host step time only; Orin NX NOT_MEASURED; flight not approved.
    `docs/evidence/camonly_2026-11-04/rt_s3w/`. Review r1 (Opus 5.5): GO for a desk / hand-held shadow test only
    (`REVIEW_r1.md`).
  - **Outdoor hand-held depth (2026-11-26 recordings, analysed 2026-11-27, offline CPU):** ground read as near
    obstacles depends strongly on the assumed camera height; sky false-near returns are a few percent of frame-bins.
    `docs/evidence/camonly_2026-11-04/outdoor_1126/` (committed 2026-11-28 with unit PUB). Public summary:
    `docs/status/data/camonly-status.json`.
- **Read first:** [`docs/plans/camonly_study_plan_v1.md`](plans/camonly_study_plan_v1.md)
- **Lineage:**
  - D-2026-11-04-3 (camera-only comparison allowed in opt-in conditions)
  - → `docs/plans/camonly_study_plan_v1.md`
  - → `docs/evidence/camonly_2026-11-04/` (C0 gate and reviews)
  - → `docs/plans/prereg_camonly_c1c2_v1.md` (GPU: C1 identity, C2 five zero-shot conditions; user approval 2026-11-04)
  - → `docs/plans/prereg_camonly_c1c2_v1_amendment1_2026-11-04.md` (after the design review AMEND_FIRST; before C2)
  - → `docs/evidence/camonly_2026-11-04/c1c2/` (C1 rerun, C2 results, results review r1)
  - → `docs/evidence/camonly_2026-11-04/mechanism/` (CPU, exploratory: why C crashes)
  - → `docs/plans/prereg_camonly_c2trace_v1.md` (G3: which bar camera-only F hits; GPU session approval 2026-11-05)
  - → `docs/evidence/camonly_2026-11-04/c2trace/` (G3 results, review r1)
  - → `docs/plans/prereg_camonly_k1_train_v1_2026-11-06.md` (CAM-K1: camera-only continuation training, OAK-D Pro RGB FOV, FOV-keeping reward weights, two seeds)
  - → `docs/plans/prereg_camonly_k1_eval_v1_2026-11-08.md` (CAM-K1-E: matched evaluation against camera-only F at 66° and F with LiDAR)
  - → `docs/plans/prereg_camonly_k2_train_v1_2026-11-08.md` (CAM-K2: T/W 2.25 thrust cap, motor randomization, OAK-D depth model, two seeds)
  - → `docs/plans/prereg_camonly_k2_train_v2_2026-11-08.md` (CAM-K2 v2: the real 1.1 kg vehicle's T/W 4.0 by a raised limit; v1 withdrawn before running)
  - → `docs/plans/prereg_camonly_k2_eval_v1_2026-11-08.md` (CAM-K2-E: matched evaluation of CAM-K2 v2 against CAM-K1 under the treatments and nominally)
  - → `docs/plans/prereg_camonly_k2_train_v3_2026-11-08.md` (CAM-K2 v3: v2 retrained with an invalid-depth validity rule)
  - → `docs/plans/prereg_camonly_k2_eval_v3_2026-11-10.md` (CAM-K2-E3: matched evaluation of CAM-K2 v3 against CAM-K2 v2)
  - → `docs/evidence/camonly_2026-11-04/camk2e/RESULTS_v3e_2026-11-10.md` (E3 result record and independent review)
  - → `docs/plans/prereg_camonly_s1_scratch_2026-11-23.md` (CAM-S1: camera-only policy trained from scratch, blind-direction cap, 4 m static-safety range, calibrated gates; training only; design review r1 AMEND_FIRST and reward review r1 SOUND_WITH_CHANGES answered in the preregistration; `docs/evidence/camonly_2026-11-04/cams1/`)
  - → `docs/plans/prereg_camonly_s1_scratch_2026-11-23_amendment1.md` (smoke01 failed at the trainer's final save with no finished episode; report stream bound; smoke02 at 25 epochs; run settings unchanged)
  - CAM-S1 run 1 (2026-11-23 19:16-20:04; records outside the repository in ~/motar_tmp/cams1_20261123/train_s1/): **ABORTED_BY_USER** at epoch 849 of 12,000 (70 bars) after the vehicle-side measurements showed the training's depth and camera assumptions do not match the real OAK-D-PRO-FF stream (D-2026-11-23-2); no result, the next run waits for the full vehicle information
  - → `docs/plans/prereg_camonly_s2a_2026-11-23.md` (CAM-S2a: from scratch against the quadrotor-mesh target, measured vehicle values, 1-2 step action delay, capture <= 1.0 m and <= 1.0 m/s and detected, altitude 1.5 m; training only)
  - → `docs/plans/prereg_camonly_s2a_2026-11-23_amendment1.md` (smoke 1 refused at task build: D8 needs detection = render resolution; both set to 312 x 234, 4:3; 624 x 468 deferred)
  - CAM-S2a run 1 (2026-11-23 22:13 to 2026-11-24 11:20; records outside the repository in ~/motar_tmp/cams2a_20261123/train_s1/): **COMPLETED_PROCESS** at 12,000 epochs, 175 bars → `docs/evidence/camonly_2026-11-04/cams2a/REVIEW_r1.md` (code review r1 PASS_WITH_LIMITS)
  - → `docs/plans/prereg_camonly_s2a_eval_2026-11-24.md` (CAM-S2a-E v1: ep1000/3000/6000/12000 and a 1.047 rad/s yaw-clip arm in the training environment at 115/175/205 bars, staged A/B/C; gates L and Y; design reviews r1/r2 GO_WITH_FIXES, fixed in r3)
  - CAM-S2a-E identity_01 (2026-11-24 13:01-13:19 at `ab03ab0`; records in ~/motar_tmp/cams2a_eval_20261124/raw/identity_01/): **IDENTITY_FAIL**, every cell stopped at the result export (cams2 target contacts carry no crash-cause code); host faults 1 → 1
  - → `docs/plans/prereg_camonly_s2a_eval_2026-11-24_amendment1.md` (always-on crash-cause code for cams2 target contacts, GPU smoke stage before identity, new output parent raw_a1/)
  - CAM-S2a-E eval_01 under amendment 1 (`3a453e6`, 2026-11-24 16:35-21:18; records ~/motar_tmp/cams2a_eval_20261124/raw_a1/, analysis_a1_01.json): **COMPLETE**, stages A+B+C, host faults 1 → 1; gate L **LEARNING_SUPPORTED** (crash −23.0 pp, t95 [−24.6, −21.3]; capture HIGHER), gate Y **YAWCLIP_SENSITIVE** (crash +13.7 pp, t95 [+12.6, +14.9]; capture LOWER); every binding true
  - → `docs/plans/prereg_camonly_s2b_2026-11-24.md` (CAM-S2b: yaw cap 60 deg/s (1.0472 rad/s) for the real vehicle; S2b-FT warm start from CAM-S2a ep12000 for 3,000 epochs at 175 -> 205 bars, then S2b-SCR from scratch for 12,000 epochs with the curriculum fix; review r1 PASS_WITH_LIMITS `docs/evidence/camonly_2026-11-04/cams2b/REVIEW_r1.md`)
  - → `docs/plans/prereg_camonly_s2b_ft_eval_2026-11-24.md` (CAM-S2b-FT-E: FT vs CAM-S2a with a 60 deg/s clip (G1, reusing CAM-S2a-E's YC12k cells after an exact reproduction) and FT with a 45 deg/s clip (G2), 175/205 bars x 3 seeds; reviews r1 GO_WITH_FIXES, r2 GO)
  - CAM-S2b-FT run (2026-11-25 13:44-17:08 at `335a1fa`; records ~/motar_tmp/cams2b_20261124/train_ft/): **TRAINED**, 15,000 epochs, 205 bars, host faults 1 → 1; final training rollout about 0.51 capture / 0.40 crash (not an evaluation). S2b-FT-E and S2b-SCR not run (user 2026-11-25: 30-40 % crash is not flyable; bar ≤ 20 %)
  - CAM-M1 DRAFT (2026-11-25, outside the repository until reviewed: ~/motar_tmp/camm1_20261125/draft/prereg_camonly_m1_memscan_2026-11-25.md): pose-compensated 360° memory scan ("virtual LiDAR"), known-clearance speed rule, in-view start; gate crash ≤ 20 % at 205 bars; not approved, no GPU
  - → `docs/plans/prereg_camonly_dx1_capture_diag_2026-11-25.md` (CAM-DX1: 2 x 2 diagnostic of S2b-FT at 205 bars x 3 seeds, start random vs visible (6-12 m, bearing within ±28.35°) x detection 312 x 234 vs 624 x 468; readings START / DET / interaction, descriptive, not a gate; package tools/camdx1_eval_run.py, tools/camdx1_eval_analyse.py and navrl_inview_start.py; records ~/motar_tmp/camdx1_20261125/; not run)
  - CAM-DX1 smoke 1 (2026-11-25 20:26-20:33 at `b759b47`; ~/motar_tmp/camdx1_20261125/raw/): **SMOKE_FAIL**, R312 OK, V624 CUDA out-of-memory at 128 envs then cuDNN CUDNN_STATUS_INTERNAL_ERROR at 64 envs; host faults 1 → 1
  - → `docs/plans/prereg_camonly_dx1_capture_diag_2026-11-25_amendment1.md` (a cuDNN internal/alloc error at the 64-env fallback counts as the second out-of-memory, so the 624 arms read NOT_RUN_OOM as prereg lines 40-41 intend; smoke repeated in raw_a1/)
  - CAM-DX1 under amendment 1 (`f8cffc4`, 2026-11-25 20:35-21:35; records ~/motar_tmp/camdx1_20261125/a1/{raw,identity,eval}, analysis `docs/evidence/camonly_2026-11-04/camdx1/analysis_a1.json`): smoke SMOKE_OK (624 NOT_RUN_OOM), identity IDENTITY_PASS, eval **COMPLETE_624_NOT_RUN_OOM**, host faults 1 → 1. START (visible start + 6-12 m) capture **+19.8 pp** [17.4, 22.2] MATERIAL_GAIN, crash −13.1 pp MATERIAL_GAIN; START_6_12 capture +5.2 pp [1.3, 9.0] MATERIAL_GAIN, crash −4.5 pp SMALL; DET NOT_RUN_OOM. V312: capture 0.704 / crash 0.285 / timeout 0.011 (user bar: capture met, crash not)
  - → `docs/plans/prereg_camonly_ref_matched_protocol_2026-11-26.md` (CAM-REF: F, CAM-K1 and S2b-FT on one protocol ladder at 205 bars; stage 1 = identities F0ID/K1ID/S0ID + F3, F4, F8, S3, S6, K1T, K1S x 3 seeds; readings R1 protocol share, R2 policy gap at P_K/P_T/P_S, R3 crash vs 20 % with 360-deg ranging; package tools/camref_*.py, navrl_camref_rules.py; records ~/motar_tmp/camref_20261126/; not run)
  - CAM-REF stage 1 (`358c363`, 2026-11-26 06:33-; records ~/motar_tmp/camref_20261126/gpu1/, analysis `docs/evidence/camonly_2026-11-04/camref/analysis_gpu1.json`): smoke OK, identity PASS, eval COMPLETE, host faults 1 → 1. S2b-FT bar crash 21-22 % at P_K/P_T/P_S; F bar crash 9.0 % at P_T (BELOW_20) but 22.6 % at P_S (ABOVE_20, zero-shot); R1 crash +7.2 pp MATERIAL (target-contact rule + start)
  - → `docs/plans/prereg_camonly_ref_stage2_2026-11-26.md` (CAM-REF stage 2: F4 + one P_T→P_S factor each — F4D delay, F4R vehicle/gain randomisation, F4Y yaw clip 60°/s, F4V FREE 2.5, F4A altitude/mount — x 3 seeds, identities F4ID/F8ID vs stage-1 cells; Q1 factor effects, Q2 F8−F4 and interaction; package tools/camref_stage2_*.py; review `docs/evidence/camonly_2026-11-04/camref/REVIEW_stage2_r1.md`; records ~/motar_tmp/camref2_20261126/)
  - CAM-REF stage 2 (`f2fa049`, 2026-11-26 14:37-15:45; records ~/motar_tmp/camref2_20261126/gpu1/, analysis `docs/evidence/camonly_2026-11-04/camref/analysis_stage2_gpu1.json`): smoke OK, identity PASS, eval COMPLETE, host faults 1 → 1. F bar crash vs F4 9.0 %: delay +9.9 pp MATERIAL, yaw clip 60°/s +5.2 pp MATERIAL, randomisation / FREE 2.5 / altitude no detected change; F8 − F4 +13.6 pp, interaction −1.3 (CI includes 0)
  - → `docs/plans/prereg_camonly_s3w_2026-11-27.md` (CAM-S3 S3-W: S2b-FT ep15000 continued 3,000 epochs with yaw 90 deg/s, bars_h3_thin (26 % thin 0.20-0.30 m bars), measured OAK-D invalid masks + top band replacing iid holes (false near implemented, OFF after review r1 P1-1; accepted by the user 2026-11-27 ("오측정 없이 S3-W 진행"); ran 2026-11-27 17:46-21:18: TRAINED, 18,000 epochs, host faults 0 -> 0, training-rollout rates flat at capture 0.61 / crash 0.29-0.30 / timeout 0.09-0.11 in every 500-epoch window (training statistics only, evaluation NOT_TESTED; `docs/evidence/camonly_2026-11-04/cams3/train_w_run_report.json`, `train_w_windows.json`)), and the camera sector reduction k=24 (`navrl_cams3.py`); conditional GPU approval 2026-11-27; package tools/cams3_*.py, train_navrl_cams3.sh, tests/test_cams3.py; records ~/motar_tmp/cams3_20261127/)
  - → `docs/plans/prereg_camonly_s3w_eval_2026-11-27.md` (CAM-S3-E, CAM-REF stage 3: S3-W ep18000 (W, WT) against S2b-FT (S0 = CAM-DX1 V312; S0T thin arena; S0M measured masks) at P_S, each in its own runtime, 205 bars x 4501-4503; Q1 W against the user's bar (BAR_MET / BAR_NOT_MET), Q2 W - S0 and WT - S0T; package tools/camref_stage3_run.py, tools/camref_stage3_analyse.py, eval_navrl_cams3e_arms.sh, tests/test_cams3_eval.py; ran 2026-11-27/28 at e73c573 under amendment 1: COMPLETE, pointer STRUCTURAL_NEXT (`docs/evidence/camonly_2026-11-04/cams3/eval_analysis.json`); records ~/motar_tmp/cams3e_20261127/)
  - → `docs/plans/prereg_camonly_s3w_eval_2026-11-27_amendment1.md` (CAM-S3-E amendment 1 after review r1 NO_GO on authorization only: W - S0M co-primary, crash-with-capture-loss is not an improvement, BAR_MET_POINT with stage 1's Wilson label and a qualified runtime pointer, unit-wide 2.4 h GPU ledger and rerun rule, P3 fixes; GPU pending the user's explicit approval of the new scope; review copy `docs/evidence/camonly_2026-11-04/cams3/REVIEW_E_r1.md`)
  - RT-S3W (2026-11-28, runtime unit, no preregistration: no GPU or flight): `docs/evidence/camonly_2026-11-04/rt_s3w/` (S3-W contract on this host, handoff manifest, approval); code tools/camera_policy_contract_cams2.py (variant CAM-S3W, cams3 block), tools/camera_policy_runtime.py (_setup_cams3), tools/camera_policy_export_obs_norm.py, tests/test_camera_runtime_cams3w.py; bundle ~/motar_tmp/jetson_handoff_s3w_20261128/
- **Compare with:** `gain-randomization`
- **Members:** `docs/plans/camonly_study_plan_v1.md`, `docs/plans/prereg_camonly_c1c2_v1.md`,
  `docs/plans/prereg_camonly_c1c2_v1_amendment1_2026-11-04.md`, `docs/evidence/camonly_2026-11-04/`,
  `docs/plans/prereg_camonly_c2trace_v1.md`, `docs/plans/prereg_camonly_k1_train_v1_2026-11-06.md`,
  `docs/plans/prereg_camonly_k1_eval_v1_2026-11-08.md`, `docs/plans/prereg_camonly_k2_train_v1_2026-11-08.md`,
  `docs/plans/prereg_camonly_k2_train_v2_2026-11-08.md`, `docs/plans/prereg_camonly_k2_eval_v1_2026-11-08.md`,
  `docs/plans/prereg_camonly_k2_train_v3_2026-11-08.md`, `docs/plans/prereg_camonly_k2_eval_v3_2026-11-10.md`,
  `docs/plans/prereg_camonly_s1_scratch_2026-11-23.md`, `docs/plans/prereg_camonly_s1_scratch_2026-11-23_amendment1.md`,
  `docs/plans/prereg_camonly_s2a_2026-11-23.md`, `docs/plans/prereg_camonly_s2a_2026-11-23_amendment1.md`,
  `docs/plans/prereg_camonly_s2a_eval_2026-11-24.md`, `docs/plans/prereg_camonly_s2a_eval_2026-11-24_amendment1.md`,
  `docs/plans/prereg_camonly_s2b_2026-11-24.md`, `docs/plans/prereg_camonly_s2b_ft_eval_2026-11-24.md`,
  `docs/plans/prereg_camonly_dx1_capture_diag_2026-11-25.md`,
  `docs/plans/prereg_camonly_dx1_capture_diag_2026-11-25_amendment1.md`, `docs/plans/prereg_camonly_ref_matched_protocol_2026-11-26.md`, `docs/plans/prereg_camonly_ref_stage2_2026-11-26.md`,
  `docs/plans/prereg_camonly_s3w_2026-11-27.md`, `docs/plans/prereg_camonly_s3w_eval_2026-11-27.md`,
  `docs/plans/prereg_camonly_s3w_eval_2026-11-27_amendment1.md`

### `load-invariance` — Does concurrent CPU work change a GPU evaluation? (T-LOAD)

- **Period:** 2026-11-05 –.
- **Question:** Can CPU or disk load from another process change the per-episode outcome files of an evaluation
  cell? Its reading decides whether CPU work may run during evaluations (D-2026-11-05-1).
- **Policy:** Frozen Policy F, unchanged, through the camera-only cell path (`full` and `no_lidar` conditions).
- **Status:** ran 2026-11-05 on `812f6b1`, 15 of 15 runs OK, host faults 0. **LOAD_INVARIANT**: every load arm is
  byte-identical to idle in all three cells, with L2 lengthening the cells by 57-72 %. Independent review r1 PASS_WITH_LIMITS. MAJOR-1 narrowed the rule:
  timing results, real-time SITL and untested CPU-side paths keep an idle host.
  - The loaded GR-0 cells of 2026-11-04 (205/4501 and 70/4501) equal the idle runs.
  - CPU compute is allowed during Isaac Gym evaluation cells (D-2026-11-05-1, narrowed).
- **Read first:** [`docs/plans/prereg_tload_v1.md`](plans/prereg_tload_v1.md)
- **Lineage:**
  - 2026-09-05 A8 `S_off` difference under load (WORKLOG)
  - → the 2026-11-04 overlaps and twins (recorded on branch gainrand/dev at 352b919, folder load_overlap)
  - → D-2026-11-05-1 (definition of concurrent work)
  - → `docs/plans/prereg_tload_v1.md`
  - → `docs/evidence/tload_2026-11-05/` (results)
- **Compare with:** `camera-only`, `gain-randomization`
- **Members:** `docs/plans/prereg_tload_v1.md`, `docs/evidence/tload_2026-11-05/`

### `sitl-transfer` — Gazebo/PX4 SITL before real flight: can Policy F fly a PX4 vehicle?

- **Period:** 2026-11-05 –.
- **Question:** Before real-vehicle flight (the user's goal), can MOTAR's Policy F close the loop through a real
  autopilot stack (PX4 v1.14.3 SITL + Gazebo Classic 11): its estimator, controllers, offboard setpoints and
  latency? And what dynamics and sensor gaps must be closed first?
- **Policy:** Frozen Policy F, unchanged. The vehicle is MOTAR's training-spec navrl_quad as a PX4 airframe, with
  PX4's default iris as the comparison.
- **Status:** plan v1. System, build and boot checks done. S1 (iris) and S2 (navrl_quad) offboard tests are
  exploratory.
  - Found and fixed: ODE per-step damping, the thrust model, PX4's norm speed limit.
  - The velocity loop is still to be matched to G9.
  - G8 r2 (2026-11-05) read TARGET_DEPENDS_ON_PURSUER, consistent with global-RNG coupling across envs.
  - G9 attempt 1 lost its report to a locale bug; attempt 2 was contaminated by random placement and an
    unverified raw asset count. The additive v2 one-bar correction produced four contact-free responses in
    attempt 3, but its systemd memory cap was unenforced. Amendment 4 fixes the RSS watchdog.
    G9 attempt4 is recorded with independent review LIMITED_VALIDITY for descriptive response use (REPORTED ONLY);
    no transfer or real-flight acceptance follows.
  - G7 completed7/7 cells at06383eb with byte identity. Opus5.5 independently reproduces k2d0 INCONCLUSIVE,
    k4d0 HARMFUL and k1d1 TOLERANT under the fixed pooled crash rules. One seed/two densities; TOLERANT permits
    bounded harm and is not a PX4/real-flight latency guarantee. No chunked training or later gate was started.
  - The bridge is built.
    - S3a reads NOT_EQUIVALENT. The bridge had dropped F's lateral mu scale (fixed; action error 0.388 → 1.7e-3),
      and a target-slice error is still open.
    - S3b dev01-dev06 are confounded: the mu-scale bug, PX4's EKF diverging under ODE iters 10 (fixed with 100) and
      the GPS height drift (fixed with a rangefinder).
    - **dev07** (development, not acceptance; first 10 envs of seed 4501 at 70 and 205 bars): the SITL outcome
      equals Isaac's in 20 of 20 episodes (19 captures, 1 crash in both). Capture takes a median of 2 steps longer.
      The PX4 velocity loop is not yet matched to MOTAR's.
    - **dev08 preparation:** additive static native/candidate configuration and protocol only;
      runtime NOT_IMPLEMENTED, measurement NOT_RUN. Fixed first-ten cohort execution is blocked:
      zero-action70bars/env5 has208 target frames, not600. Historical dev07 captured at35, before
      exhaustion; its result is preserved. No SITL/GPU run, later gate or flight acceptance follows.
    - **dev08 amendment1 design:** a separate observed-prefix diagnostic preserves the20 scenes;
      records end at checkpoint207/599 with explicit censoring when no physical terminal occurs.
      Offline input/checkpoint/ledger contracts are implemented; live runtime remains NOT_IMPLEMENTED.
      The strict600 parent remains BLOCKED; no prefix measurement or formal stage advancement.
    - Local historical-asset availability is repaired with hash-matched copies of absent files;
      shared PUBLIC_CPU is PASS. This is local validation, not a SITL/flight result.
    - **dev08 runtime stack (motar-5md, CPU preparation record):** the owned session, parameter/telemetry guards,
      prefix step, attempt recorder and guarded runner were implemented with CPU fixtures. No simulator ran
      during that preparation unit; its live status was NOT_VERIFIED and measurement NOT_RUN. Later execution follows below.
      - Native prefix identity with the historical loop holds on the CPU with the real bridge and Policy F.
      - Amendment2, corrected by amendments3/4, proposes the bounded 42-member execution. The user fixed
        `skip_max_s = 0.15` s in [D-2026-11-05-2](DECISIONS.md#d-2026-11-05-2--dev08-skiplate-tolerance-fixed-at-015-s).
        This is the tolerance decision only. Independent r7 review of `821706d` and the small earlier owned/link
        repairs is PASS_WITH_LIMITS; `motar-5md` CPU/runtime acceptance is complete. Permanent-test and inherited
        limits continue in `motar-bmg`; guarded CLI and execution are `motar-1ab`. No formal stage advancement follows.
      - The user subsequently authorized completion through the two smoke and40main members in a new five-hour
        session ([D-2026-11-05-3](DECISIONS.md#d-2026-11-05-3--complete-dev08-through-main-measurement-in-a-new-five-hour-session)).
        Amendment5 adds the guarded CLI, numeric ledger handling and pre-main smoke timing checks;
        the original42-member schedule is retained. Source and launcher reviews are PASS_WITH_LIMITS; the
        reviewed source was committed as `d8f9bc6` before launch.
      - **Dev08 execution COMPLETE:** all42 members (two excluded smoke +40main) recorded, no unrun, host faults0→0.
        Native18capture/2crash versus candidate19capture/1crash, no censoring. At70bars both10/0; at205bars native8/2,
        candidate9/1. Paired transitions18capture→capture,1crash→crash,1crash→capture; jointly captured18pairs have
        candidate-minus-native nominal checkpoint-time median0.0s (min−0.9,max+1.3).
      - Independent result review is **LIMITED_VALIDITY**, acceptable for the preregistered observed-prefix
        descriptive record; integrity/recomputation checks PASS. Exact packet/stream phase/send-receive evidence
        is NOT_RECORDED. No gain choice, complete60s claim or formal stage advancement. Read
        `docs/evidence/sitl_2026-11-05/dev08/execution/analysis.json` and the result review there.
        `motar-1ab` is complete; `motar-agq` follows the shared205/env2 bar failure and differing205/env5 outcomes
        using existing traces/ULogs first. Minor coverage limits remain `motar-bmg`.
      - **AGQ follow-up:** existing four ULogs distinguish pre-contact-proxy tracking differences from later
        angular disturbances, altitude loss and growing position discrepancy. Actual contacts are NOT_RECORDED;
        the diagnosis does not establish causality or select gains. An additive opt-in SDF correction removes
        four extra rotor colliders while preserving the training base box and every dynamics/sensor byte.
        Source review r1 FAIL is retained; repaired source review r2 PASS_WITH_LIMITS covers offline preparation.
        New model live response remains NOT_TESTED. S3a and complete601-state inputs still block formal validation;
        the new structural readiness audit cannot authorize a gate. Read `dev08/agq/README.md` in the evidence folder.
      - **AGQ geometry-v1 (attempt01 ran 2026-11-06; both pairs INCONCLUSIVE_NOT_REPRODUCED):** four fixed
        development members (205/env5 native gains native→training-box collision; 205/env2 candidate gains
        training-box→native) with evaluation-only Gazebo contact, MAVLink send/arrival and snapshot recording, a
        pre-takeoff floor-contact positive control and a fixed pair reading.
        - The unit read COMPLETE and VALID, with faults 0→0. All four members captured. No native member had a
          rotor contact followed by a rate excursion, so neither pair is read further.
        - The members also did not repeat their historical dev08 counterparts; this is descriptive. Their start
          offsets and divergence are in `dev08/agq/geometry_v1/`.
        - No geometry effect follows.
      - **S3a-P1 policy precision (gpu_run01 ran 2026-11-06; TF32_EXPLAINS_POLICY_RESIDUAL):** Frozen F on the stored
        G8 r2 observations, CPU versus GPU with TF32 ON and OFF set after player construction, one 128-environment
        batch per call as recorded.
        - GPU_ON reproduces the recorded actions exactly.
        - GPU_OFF matches the CPU within S3a's action tolerance. The values are in `dev08/agq/s3a_p1/`.
        - Policy precision only: no sensing result, no S3a verdict change and no new tolerance.
  - **S3b formal v1 (attempt01 ran 2026-11-06; FEASIBLE_IN_SITL; results review r1 PASS_WITH_LIMITS):**
    Frozen F through PX4 SITL on the G8 r2 scenes whose zero-action target ran all 600 actions.
    - Block A, the plan's rule at 70 bars: SITL captured 122 of 122 scenes against Isaac's 121, so Δcrash is
      −0.82 pp against the +5 pp margin.
    - Block B, 205 bars, reported: SITL 27 captures and 3 crashes against Isaac's 26 and 4.
    - Block C: 10 of 10 second boots repeated their block-A outcome.
    - All 162 episodes VALID; faults 0→0; identical runtime binding. The numbers are in
      `docs/evidence/sitl_2026-11-05/s3b_formal/`.
    - The user entered S3b while S3a reads NOT_EQUIVALENT. No real-flight or 205-bar claim follows.
    - Disclosed: rotor-bar contacts the 0.14 m crash rule may not count. Counting the two block-A suspects gives
      Δ +0.82 pp, still within the margin.
  - **S3c v1 (attempt01 ran 2026-11-07; reported only, no label; results review r1 PASS_WITH_LIMITS):** the S3b
    episode on PX4's iris (1.5 kg, T/W about 1.9) and on navrl_quad with every command one 0.1 s step late, 40
    matched 70-bar scenes per arm.
    - `iris`: 40 of 40 captured, as in Isaac and S3b.
    - `delay1`: 37 captures and 3 crashes (+7.5 pp; 95 % CI of the crash rate 1.6–20.4 %). One of them is an
      altitude crash after a 0.146 m bar pass and EKF divergence, consistent with an uncounted rotor contact
      (inferred).
    - Iris's rotor discs reach about 0.384 m; 4 iris captures came that close (inferred contact risk).
    - 80/80 VALID; faults 0→0. The numbers are in `docs/evidence/sitl_2026-11-05/s3c_s4/`.
  - **S4 v1 (attempt01 ran 2026-11-07; reported only, no label; results review r1 PASS_WITH_LIMITS, its MAJOR-1/-2
    repaired):** the S3b episode with Gazebo's own gpu_ray LiDAR, RGB and depth (body-fixed, lit, with a ground
    plane) in place of MOTAR's ray casts.
    - `ground` (preregistered 0.10 m ground filter applied): 20 captures, 17 crashes and 2 timeouts of 39 VALID,
      against Isaac and S3b's 39 captures.
    - `raw`: 5 captures, 11 crashes and 3 timeouts of 19 VALID.
    - On the 19 scenes VALID in both arms: `ground` 11 captures, `raw` 5.
    - Camera recall in Gazebo: 0.634 and 0.479. One LATE episode per arm; faults 0→0.
    - The filter left some ground returns: 11 of 39 at hover (inferred).
    - Several sensor factors change together. Only the ground is separated, so the cause of the remaining loss is not
      identified.
    - Candidate, NOT_TESTED: the colour rule blanks only about 5 of 26 target pixels, so the rest may enter the
      obstacle scan.
  - **S4F-1 v1 (ran 2026-11-08, REPORTED, neither primary contrast reached after Holm; results review r1
    PASS_WITH_LIMITS):** S4's `ground` arm as a 2×2 of target appearance {lit, emissive} × ground {rendered, unrendered}
    on S4's 40 scenes, in a Williams Latin-square order.
    - Primary: the main effects of appearance and of ground on capture, Holm over the two.
    - Capture: lit/rendered 55 %, emissive/rendered 60 %, lit/unrendered 67.5 %, emissive/unrendered 75 % (n = 40 each).
      Ground +13.75 pp (Holm p 0.069), appearance +6.25 pp (p 0.44).
    - Scene outcomes do not repeat across runs (κ ≈ 0 against S4), so per-scene tables cannot be read scene by scene.
    - Found while designing it: S4's 0.10 m ground filter is measured from world z = 0, while the rendered floor's
      top is at 0.05 m, so its margin was 0.05 m.
    - `docs/evidence/sitl_2026-11-05/s4f1/`.
  - **Existing-data utility audit r1 (2026-11-10, CPU, descriptive; independent review r1 PASS_WITH_LIMITS):**
    - All four historical manifests match, CAM quota rows are complete, and the SITL ledgers, steps and 462 ULogs have
      their intended coverage.
    - Not recorded: raw frames, actor observations, the send/receive timeline and contacts.
    - Recommendation: a bounded repeatability diagnostic, S4R-1.
    - `docs/evidence/sitl_2026-11-05/data_utility/`, with `ADDENDUM_r1a.md`.
  - **S5 safety v2 amendment2 (2026-11-10 UTC; attempt01 COMPLETE/PASS_SITL, results review PASS_WITH_LIMITS):**
    smoke03 nulls3/3 and all ten fixed scenarios valid/passed; stable v10/v20 source binding. Stand-in PX4v1.14.3 /
    navrl_quad only; live discrimination NOT_TESTED, no hardware/flight qualification. N0 gzserver shutdown returncode
    -6 and untimestamped boost exception are preserved as a limitation. Original smoke01/02 stay ABORTED.
    `docs/evidence/sitl_2026-11-05/s5_safety_v2/attempt01_reading.json`.
  - **S4R-1 v1 amendment2 (2026-11-10 UTC; attempt02 COMPLETE/REPORTED_DESCRIPTIVE, results review PASS_WITH_LIMITS):**
    smoke03 and all twelve fresh boots valid under unchanged 0.15 s bound (maximum 0.128 s). All same-scene pairs
    already differ at all seven stages at k=0; stage order/causal initiator cannot be identified. The two scenes have
    9/9 and 8/9 between pairs inside their pooled within ranges; no equivalence or causal subscriber conclusion.
    Original attempt01 remains ABORTED/INCOMPLETE_INVALID. `docs/evidence/sitl_2026-11-05/s4r1/attempt02_reading.json`.
  - **Camera-only runtime preparation (2026-11-11, CPU source only):** explicit RGB-D startup/model without LiDAR,
    pinned trained CAM-K2-v3 CPU policy, measured-depth validity, estimator-only control and optional OAK input.
    ROS2 follow-up adds acquisition/frame conversion, asynchronous policy proposals, an explicit-source ament
    package and a separate default-observation PX4 gateway. Actual ROS graph/DDS/localization/flight remain NOT_TESTED.
    Independent review PASS_WITH_LIMITS; no simulator/hardware/flight qualification, S3a-R remains HOLD.
    [Runtime record](evidence/sitl_2026-11-05/camera_runtime/README.md).
  - **Camera-runtime deployment fixes (2026-11-12/13, CPU source only):** floor/ceiling plane rule bounded to
    [MinZ, MaxZ], invalid-depth kinds, pose interpolation, directional geofence clamp with a latched breach hold,
    altitude gating and an explicit estimator-height assertion. Independent review r1 PASS_WITH_FIXES; repair r1
    (F1-F10) not separately re-reviewed. ROS graph, PX4 and camera NOT_TESTED.
    [Fix r1](evidence/sitl_2026-11-05/camera_runtime/ROS2_FIX_r1.md),
    [review r1](evidence/sitl_2026-11-05/camera_runtime/ROS2_FIX_REVIEW_r1.md),
    [repair r1](evidence/sitl_2026-11-05/camera_runtime/ROS2_FIX_REPAIR_r1.md).
  - **Outdoor camera-only profile (2026-11-13/15, CPU synthetic only; opt-in, indoor byte-identical):** sky rule,
    camera ground plane cross-checked with PX4 (refusal → zero hold), 3 m virtual ceiling. Reviews r1-r3 **FAIL** on
    criterion 2 (near obstacles with no valid edge in view are missed; a near trunk walls most bearings). Synthetic
    patching stopped by the user (D-2026-11-15-1); next are real OAK-D recordings. **No outdoor GO.**
    [Report](evidence/sitl_2026-11-05/camera_runtime/OUTDOOR_r1.md),
    [review r3](evidence/sitl_2026-11-05/camera_runtime/OUTDOOR_REVIEW_r3.md).
  - **Unit B (2026-11-18, CPU only):** PX4 vertical fields forwarded from the gateway to the policy node
    (`motar-px4-vertical-v1`, explicit binding declaration) and a PROVISIONAL 3.0 s refusal-hold bound with a latched
    fault. Independent review PASS_WITH_LIMITS (P0/P1 0; P2-1 sparse-refusal pattern OPEN as design). rclpy/DDS/PX4
    NOT_TESTED. [Report](evidence/sitl_2026-11-05/camera_runtime/OUTDOOR_UNIT_B_r1.md),
    [review](evidence/sitl_2026-11-05/camera_runtime/OUTDOOR_UNIT_B_REVIEW_r1.md).
  - **Unit C, OAK-D field recorder (2026-11-18, CPU only, no device):** a single-file recorder for the vehicle's
    Orin (`tools/oakd_field_recorder.py`), a PC converter into the replay format
    (`tools/oakd_recording_convert.py`, OAK-D Pro and Pro W presets) and the Korean field protocol
    (`ros2/motar_camera_policy/FIELD_RECORDING_KO.md`). Real camera, Orin and calibration NOT_TESTED. Reviews r1
    and r2 FAIL, r3 PASS_WITH_LIMITS (P0/P1/P2 0). The depth-coordinate model is an open hypothesis to settle on
    the first flat-ground recording.
    [Report](evidence/sitl_2026-11-05/camera_runtime/OAKD_RECORDER_r1.md),
    [review r3](evidence/sitl_2026-11-05/camera_runtime/OAKD_RECORDER_REVIEW_r3.md).
  - **Unit C, preflight r4 and repair r3 (2026-11-21, CPU only, no device):** the recorder checked against the
    real DepthAI 2.29.0.0 module, Luxonis' own sources and a literal run of the protocol before its first device
    run. Changed: Sync threshold 10 → 60 ms, IMX378 ISP 1/4 → 4/13 (aligned depth width must be a multiple of 16),
    warm-up from the first frame, argument checks before the SDK import (a fast refusal aborted with exit 134),
    every accelerometer sample kept in `imu.npz`, a required desk test in the protocol. Reviews r4, r4b and r4c
    PASS_WITH_LIMITS (P0/P1/P2 0; P3 open: F12, N6, R1-R3). Device, Orin and firmware still NOT_TESTED.
    [Report](evidence/sitl_2026-11-05/camera_runtime/OAKD_RECORDER_REPAIR_r3.md),
    [review r4](evidence/sitl_2026-11-05/camera_runtime/OAKD_RECORDER_REVIEW_r4.md),
    [r4b](evidence/sitl_2026-11-05/camera_runtime/OAKD_RECORDER_REVIEW_r4b.md),
    [r4c](evidence/sitl_2026-11-05/camera_runtime/OAKD_RECORDER_REVIEW_r4c.md).
- **Read first:** [`docs/plans/sitl_validation_plan_v1.md`](plans/sitl_validation_plan_v1.md)
- **Lineage:**
  - user direction 2026-11-05 (real flight, SITL check first)
  - → `docs/plans/sitl_validation_plan_v1.md`
  - → `docs/evidence/sitl_2026-11-05/` (S1/S2 offboard tests, vehicle files)
  - → `docs/plans/prereg_sitl_reference_g8g9_v1.md` (G8 reference dump, G9 Isaac velocity response)
  - → `docs/plans/prereg_sitl_reference_g8g9_v1_amendment1_2026-11-05.md` (G8 adds a state recorder; before any run)
  - → `docs/plans/prereg_sitl_reference_g8g9_v1_amendment2_2026-11-05.md` (G8 adds zero-action cells: full target trajectories)
  - → `docs/plans/prereg_sitl_reference_g8g9_v1_amendment3_2026-11-05.md` (G9 additive one-bar correction before attempt 3)
  - → `docs/plans/prereg_sitl_reference_g8g9_v1_amendment4_2026-11-05.md` (retain attempt 3's resource deviation; enforce RSS watchdog for confirmation/G7)
  - → `docs/plans/prereg_actionhold_g7_v1.md` (G7: F under held / delayed actions; chunking premise and latency budget)
  - → `docs/evidence/sitl_2026-11-05/g9/attempt4_report.json` (four-env one-bar response; descriptive LIMITED_VALIDITY)
  - → `docs/evidence/sitl_2026-11-05/g7/analysis.json` (fixed G7 readings, actual Opus5.5 independent verification)
  - → `docs/plans/prereg_sitl_dev08_candidate_gains_v1.md` (configuration preparation, incomplete target input blocker)
  - → `docs/evidence/sitl_2026-11-05/dev08/` (source/input audit, CPU preparation checks; measurement NOT_RUN)
  - → `docs/plans/prereg_sitl_dev08_candidate_gains_v1_amendment1_2026-11-05.md` (observed-prefix input/runtime design)
  - → `docs/evidence/sitl_2026-11-05/dev08/local_availability/` (canonical local asset copies and full CPU validation)
  - → `docs/evidence/sitl_2026-11-05/dev08/runtime_stack/` (runtime stack CPU implementation, reviews, identity evidence)
  - → `docs/plans/prereg_sitl_dev08_candidate_gains_v1_amendment2_2026-11-05.md` (runtime facts, bounded execution proposal)
  - → `docs/plans/prereg_sitl_dev08_candidate_gains_v1_amendment3_2026-11-05.md` (review r5 corrections: held signals, outer timeout, stop list)
  - → `docs/plans/prereg_sitl_dev08_candidate_gains_v1_amendment4_2026-11-05.md` (one compute thread; timing basis for skip_max_s)
  - → `docs/plans/prereg_sitl_dev08_candidate_gains_v1_amendment5_2026-11-05.md` (authorized CLI, numeric records, pre-main smoke timing)
  - → `docs/evidence/sitl_2026-11-05/dev08/execution/` (authorized execution preparation, source/result reviews and records)
  - → `docs/evidence/sitl_2026-11-05/dev08/agq/` (existing-log mechanism diagnosis and additive CPU preparation)
  - → `docs/plans/sitl_agq_followup_v1_2026-11-06.md` (geometry-only intervention, S3a precision controls and new input lineage proposal)
  - → `docs/plans/prereg_sitl_agq_geometry_v1_2026-11-06.md` (four-member geometry diagnostic: recording, stop rules, fixed reading; attempt01 2026-11-06: INCONCLUSIVE_NOT_REPRODUCED)
  - → `docs/plans/prereg_sitl_s3a_policy_precision_v1_2026-11-06.md` (S3a-P1: stored-observation CPU/GPU TF32 control; gpu_run01 2026-11-06: TF32_EXPLAINS_POLICY_RESIDUAL)
  - → `docs/plans/prereg_sitl_s3b_formal_v1_2026-11-06.md` (S3b formal v1: 70-bar crash-margin rule on 122 G8 r2 scenes, 205-bar and repeat blocks reported)
  - → `docs/plans/prereg_sitl_s3c_v1_2026-11-06.md` (S3c v1: iris and one-step command delay, 40 matched scenes each, reported)
  - → `docs/plans/prereg_sitl_s4_v1_2026-11-06.md` (S4 v1: Gazebo sensors, ground-filtered and raw arms, detector recall, reported)
  - → `docs/plans/prereg_sitl_s3c_s4_amendment1_2026-11-07.md` (before either ran: PX4 dataman removed after each episode for disk; RustDesk allowed in S4's GPU check)
  - → `docs/plans/prereg_sitl_s4f1_v1_2026-11-08.md` (S4F-1 v1: 2×2 target appearance × ground on S4's ground arm, reported)
  - → `docs/plans/prereg_sitl_s5_safety_v2_2026-11-10.md` (S5 safety v2: ten failsafe scenarios, phase-bounded data contract; NOT_RUN)
  - → `docs/plans/prereg_sitl_s4r1_v1_2026-11-10.md` (S4R-1: Gazebo sensor repeatability diagnostic; NOT_RUN)
  - → `docs/evidence/sitl_2026-11-05/s5_safety_v2/` and `docs/evidence/sitl_2026-11-05/s4r1/` smoke01 records (2026-11-10: both development smokes ABORTED on harness defects; attempts refused)
  - → `docs/plans/prereg_sitl_s5_safety_v2_amendment1_2026-11-10.md` (S5 v2 amendment 1: autopilot pinned from the PX4 heartbeat, bytes as hex, exit codes, smoke02)
  - → `docs/plans/prereg_sitl_s5_safety_v2_amendment2_2026-11-10.md` (after smoke02 ABORTED at N0R: bind both MAVLink decoder sources, new smoke03; NOT_RUN)
  - → `docs/evidence/sitl_2026-11-05/s5_safety_v2/attempt01_reading.json` (amendment2 at d6e8312: smoke3/3 and attempt10/10, PASS_SITL; independent review PASS_WITH_LIMITS, shutdown exception retained)
  - → `docs/plans/prereg_sitl_s4r1_v1_amendment1_2026-11-10.md` (S4R-1 amendment 1: bytes as hex, contact late-arrival rule, exit codes, smoke02)
  - → `docs/plans/prereg_sitl_s4r1_v1_amendment2_2026-11-10.md` (after attempt01 INCOMPLETE_INVALID: same 0.15 s bound, fresh smoke03 and attempt02; NOT_RUN)
  - → `docs/evidence/sitl_2026-11-05/s4r1/attempt02_reading.json` (amendment2 at d6e8312: 12 valid boots, REPORTED_DESCRIPTIVE; independent results review PASS_WITH_LIMITS)
- **Compare with:** `camera-only`, `gain-randomization`
- **Members:** `docs/plans/sitl_validation_plan_v1.md`, `docs/evidence/sitl_2026-11-05/`,
  `docs/plans/prereg_sitl_reference_g8g9_v1.md`, `docs/plans/prereg_sitl_reference_g8g9_v1_amendment1_2026-11-05.md`,
  `docs/plans/prereg_sitl_reference_g8g9_v1_amendment2_2026-11-05.md`,
  `docs/plans/prereg_sitl_reference_g8g9_v1_amendment3_2026-11-05.md`,
  `docs/plans/prereg_sitl_reference_g8g9_v1_amendment4_2026-11-05.md`,
  `docs/plans/prereg_actionhold_g7_v1.md`, `docs/plans/prereg_sitl_dev08_candidate_gains_v1.md`,
  `docs/plans/prereg_sitl_dev08_candidate_gains_v1_amendment1_2026-11-05.md`,
  `docs/plans/prereg_sitl_dev08_candidate_gains_v1_amendment2_2026-11-05.md`,
  `docs/plans/prereg_sitl_dev08_candidate_gains_v1_amendment3_2026-11-05.md`,
  `docs/plans/prereg_sitl_dev08_candidate_gains_v1_amendment4_2026-11-05.md`,
  `docs/plans/prereg_sitl_dev08_candidate_gains_v1_amendment5_2026-11-05.md`,
  `docs/plans/sitl_agq_followup_v1_2026-11-06.md`, `docs/plans/prereg_sitl_agq_geometry_v1_2026-11-06.md`,
  `docs/plans/prereg_sitl_s3a_policy_precision_v1_2026-11-06.md`,
  `docs/plans/prereg_sitl_s3b_formal_v1_2026-11-06.md`, `docs/plans/prereg_sitl_s3c_v1_2026-11-06.md`,
  `docs/plans/prereg_sitl_s4_v1_2026-11-06.md`, `docs/plans/prereg_sitl_s3c_s4_amendment1_2026-11-07.md`,
  `docs/plans/prereg_sitl_s4f1_v1_2026-11-08.md`, `docs/plans/prereg_sitl_s5_safety_v2_2026-11-10.md`, `docs/plans/prereg_sitl_s4r1_v1_2026-11-10.md`, `docs/plans/prereg_sitl_s5_safety_v2_amendment1_2026-11-10.md`, `docs/plans/prereg_sitl_s4r1_v1_amendment1_2026-11-10.md`,
  `docs/plans/prereg_sitl_s5_safety_v2_amendment2_2026-11-10.md`,
  `docs/plans/prereg_sitl_s4r1_v1_amendment2_2026-11-10.md`

### `vnext` — MOTAR vNext: hidden-drone search and non-contact observation with an explicit local 3D memory

- **Period:** 2026-11-30 –.
- **Question:** With an OAK-D RGB-D camera and VIO only, can a drone hidden behind obstacles be found, observed at a
  standoff without contact, and finally followed for one second after rule-stop entry within 0.60 m, maintaining
  (0.40,0.70] m (D-2026-12-01-5, D-2026-12-02-2; obstacles always avoided)? Can joint hidden occupancy/target-motion
  prediction improve first acquisition and re-acquisition, with safety decisions restricted to the measured map?
- **Policy:** new lineage (D-2026-11-30-1). It does not replace Frozen Policy F, and S3-W is a historical reference only.
- **Status:** X1 sealed run 2026-11-30: **PASS_WITH_LIMITS** (results review r1; read 08 with addendum 09); Stage B NOT_INFORMATIVE (LOW_POWER). B0 GPU smoke: **B0_PASS_O_REVIEW** on the Warp path, results review **PASS_WITH_LIMITS** (read `REVIEW_b0_results_r1.md` and `b0_run1/summary.json`). Option-A filter correction committed; X2-F descriptive CPU validation completed (68 cells, no adoption GO). Isaac ordering v1 Stage0 **EXITED_1** on post-simulation kernel-log decoding before serialization; interpreted Stage1 gate **NOT_RUN**. Isaac ordering v2 (run2, seeds 63001-63003/63011) executed 2026-12-01: **ORDER_INVALID** (V4: FINAL_075 0/122 SAFE_MISS, braking overshoot), CONDITIONAL label confirmed by results review r1 **PASS_WITH_LIMITS**; no item interpreted; C1 **NO-GO** with this reward until a v3 fix-and-rerun (seeds 63101-63103/63111, new approval). v3 run3 Stage 0 (2026-12-01): **STAGE0_STOP_RULE_REFUSED**, interpreted stage NOT_RUN (8 S_F envs with obstructed straight paths crashed); v4 DEV run (D-2026-12-01-4) executed: controls realised, planner-A fix too conservative, I4 reward issue open (DEV only). Full PUBLIC_CPU **FAIL** remains classified; new C1 fixture failures repaired. C1 is **DRAFT_NOT_RUN / NOT_READY** and GPU unapproved.
- **Read first:** [`docs/plans/vnext_design_spec_2026-11-30.md`](plans/vnext_design_spec_2026-11-30.md)
- **Current moving-task scope (2026-12-02):** schema-v2, target cruise 1.0–1.5 m/s, ego 2.0 m/s, C1′ BC→DAgger→PPO.
  Historical B0/ordering/X2 target-dependent results are static-only. Moving teacher qualification, common obstacle/
  target keep-out trajectories and additional realism remain open; C1′ **NOT_READY / NOT_RUN**, GPU unapproved.
  CPU contract repair and fresh reviews: `docs/evidence/vnext_2026-11-30/moving_contracts/RESULT.md`.
  Follow-on CPU implementation candidate (common continuation, randomization, realism, I4/placement and D5):
  `docs/evidence/vnext_2026-11-30/moving_repairs/RESULT.md`; **HOLD_QUALIFICATION**, dense D5 test TIMEOUT,
  sensor-only A NOT_QUALIFIED, final repair re-review and Isaac checks pending.
- **Lineage:**
  - `docs/evidence/vnext_2026-11-30/` (read-only audit: documents, hardware, pipeline, simulation infrastructure,
    memory literature)
  - → `docs/plans/vnext_design_spec_2026-11-30.md`
  - → `docs/plans/prereg_vnext_x1_v1_2026-11-30.md` (X1 memory benchmark, NOT_RUN at commit; review pending)
  - → `docs/plans/prereg_vnext_x1_v1_amendment1_2026-11-30.md` (answers pre-run review r1 GO_WITH_FIXES)
  - → `docs/plans/prereg_vnext_x1_v1_amendment2_2026-11-30.md` (text only; answers pre-run review r2 GO_WITH_FIXES, no P1)
  - → `docs/plans/prereg_vnext_b0_v1_2026-12-01.md` (B0 Isaac Gym feasibility smoke: VRAM, step time, Warp on CUDA,
    T-GT3; NOT_RUN at commit)
  - → `docs/evidence/vnext_2026-11-30/c1_readiness/REVIEW_implementation_2026-12-01.md` (current C1 implementation versus the original working draft; FAIL_CURRENT_DRAFT_NOT_FINALIZABLE, not a training result)
  - → `docs/plans/prereg_vnext_isaac_order_v1_2026-12-01.md` (Isaac scripted reward ordering, NOT_RUN; Codex independent preparation review, clean-clone execution still pending)
  - → `docs/evidence/vnext_2026-11-30/isaac_order_prepare/REVIEW_prerun_r1.md` (CONDITIONAL_PREPARATION_REVIEW / HOLD_LAUNCH; source pins, CPU controls and development smoke; no GPU result)
  - → `docs/evidence/vnext_2026-11-30/isaac_order_prepare/clone_preflight_2026-12-01.json` (4,946-test full PUBLIC_CPU FAIL classified; C1 fixture repair, 27 targeted tests PASS, X2-F validation closure; no GPU result)
  - → `docs/evidence/vnext_2026-11-30/isaac_order_prepare/REVIEW_clone_release_2026-12-01.md` (independent fixture repair/release review; full-suite FAIL preserved and dynamic launch conditions separate)
  - → `docs/evidence/vnext_2026-11-30/isaac_order_run1/REVIEW_attempt1.md` (independent actual-attempt audit: failed development Stage0, no interpreted gate; raw/source preserved)
  - → `docs/plans/prereg_vnext_isaac_order_v2_2026-12-01.md` (locale-safe host-log infrastructure repair; new unit/output, disclosed dev-seed reuse, original unmeasured gate seeds; renewed GPU approval required)
  - → `docs/evidence/vnext_2026-11-30/isaac_order_prepare/encoding_fix_2026-12-01.json` (31 CPU tests and all12 current-source development behaviors, no v2 GPU run)
  - → `docs/evidence/vnext_2026-11-30/isaac_order_prepare/REVIEW_encoding_fix_2026-12-01.md` (independent repair/preregistration review; no new GPU authorization)
  - → `docs/evidence/vnext_2026-11-30/isaac_order_run2/RESULT.md` (v2 executed: ORDER_INVALID on V4, FINAL_075 0/122 SAFE_MISS from braking overshoot; read with `REVIEW_results_r1.md`, PASS_WITH_LIMITS; no item interpreted)
  - → `docs/plans/prereg_vnext_isaac_order_v3_2026-12-01.md` (v2 §9 fix-and-rerun: closed-loop FINAL controls, Stage 0 V4 stop rule at ≥95 %, in-runner cool-down and compute rule, I6 max(0,·); seeds 63101-63103/63111; NOT_RUN, renewed GPU approval required)
  - → `docs/evidence/vnext_2026-11-30/isaac_order_v3_prep/REVIEW_prerun_r2.md` (independent pre-run review: r1 GO_WITH_FIXES, r2 GO; no GPU result)
  - → `docs/evidence/vnext_2026-11-30/isaac_order_run3/RESULT.md` (v3 Stage 0: stop rule refused the interpreted stage, 93.5 % < 95 % from 8 obstructed-path S_F crashes; hold law realised 115/115 non-crash; seeds 63101-63103/63111 unspent)
  - → `docs/evidence/vnext_2026-11-30/isaac_order_dev4/RESULT.md` (v4 DEV run under D-2026-12-01-4: FINAL controls 116/116 realised; planner-A fix removes <0.50 m holds but stops early (SAFE_MISS 14.9 %); I4 fails; placement 114-116/128 < 120; DEV_NOT_INTERPRETED)
  - → `docs/evidence/vnext_2026-11-30/moving_contracts/RESULT.md` (Dec2 moving success/belief/route-abort and measured-display projection CPU repairs; fresh source reviews and validation; no moving-task GPU qualification)
  - → `docs/evidence/vnext_2026-11-30/open_issues/ISSUE_target_corner_pivot_2026-12-02.md` (OPEN: simulated target nearly stops and pivots at tight corners, 7–17 % of time below 0.3 m/s in WM-0A; mechanism, options and acceptance for discussion)
  - → `docs/evidence/vnext_2026-11-30/open_issues/ISSUE_target_generator_feasibility_2026-12-03.md` (v2/v3/v4 summary; no-stop + 45 °/s + clearance cannot keep dense corr=C goals, v4 retention 0.616 vs bar 0.90; RESOLVED-BY-DECISION (b) 2026-12-04, D-2026-12-04-1, pending the v5 review; dated correction appended)
  - → `docs/evidence/vnext_2026-11-30/moving_repairs/RESULT.md` (Dec2 follow-on candidate; 31 closeout contract tests PASS, D5 dense/integrated timeouts retained; read VALIDATION.json and REVIEW_r1.md through REVIEW_r3.md; no C1 readiness GO)
- **Compare with:** `camera-only`, `sitl-transfer`, `boia`, `q02-reacquisition`
- **Members:** `docs/plans/vnext_design_spec_2026-11-30.md`, `docs/evidence/vnext_2026-11-30/`,
  `docs/plans/prereg_vnext_x1_v1_2026-11-30.md`, `docs/plans/prereg_vnext_x1_v1_amendment1_2026-11-30.md`,
  `docs/plans/prereg_vnext_x1_v1_amendment2_2026-11-30.md`, `docs/plans/prereg_vnext_b0_v1_2026-12-01.md`, `docs/plans/prereg_vnext_b0_v1_amendment1_2026-12-01.md`,
  `docs/plans/prereg_vnext_isaac_order_v1_2026-12-01.md`, `docs/plans/prereg_vnext_isaac_order_v2_2026-12-01.md`,
  `docs/plans/prereg_vnext_isaac_order_v3_2026-12-01.md`
  `docs/plans/prereg_vnext_route_cpu_v1_2026-12-02.md`,
  `docs/plans/prereg_vnext_route_cpu_v1_amendment1_2026-12-02.md`

## Not yet in the repository

- **C-Planner P0** (2026-10-29 →): its task did not allow commits, so the repository holds no record
  of it yet, not even a WORKLOG entry.
  - Its records are outside the repository, in `~/motar_tmp/` ([`AGENTS.md`](../AGENTS.md),
    *Work and evidence outside the repository*): `p0_v6_20261029/`, `p0_v7_20261029/`,
    `p0r_20261029/` and their `*_independent_*` reviews.
  - State: v7 FAIL. In the P0-R redesign, R2 attempt 1 was aborted by host hardware faults.
  - It joins the occlusion group when its first record is committed.
- **Merging `origin/main`:** its three publication commits add
  `docs/evidence/website_boia_progress_2026-10-22/`, `docs/evidence/website_figure_rebuild_2026-10-22/`,
  `docs/research/boia-progress.md` and `docs/research/figure-redesign-2026-10-22.md`. The merge
  commit must add them to a family here, or the test fails (`motar-lp5.2`).

## What this page does not cover

Contracts, paper drafts, public-release audits and other reference documents at the top of `docs/`
are outside the test's scope (see the top of this page). Some of them are research records, such as
the D8c audit and the renderer freeze; the family they belong to names them. Find the rest through
[`README.md`](README.md).

## 2026-12-02 — vnext engineering lineage addendum

- Family: `vnext`; existing exact member `docs/evidence/vnext_2026-11-30/` also contains
  `docs/evidence/vnext_2026-11-30/imitation_engineering/RESULT.md` and `VALIDATION.json`, with numbered independent
  reviews. This extends the preserved moving-contract and moving-repair lineage; it does not replace their results.
- Status: C1′ HOLD / NOT_READY / NOT_RUN. Canonical BC/DAgger and checkpoint engineering are distinct from
  teacher-performance qualification. The new observed-map R6 teacher cannot inherit the old oracle result.
- Read alongside: `docs/plans/vnext_design_spec_2026-11-30.md` §23 and the new result above. The updated C1′ draft
  stays outside Git at `/home/fair/motar_tmp/vnext_engineering_20261202/c1prime/` and is not a frozen preregistration.


## 2026-12-02 — vnext teacher cohort completion addendum

- Family: `vnext`; dated follow-up in the existing exact member `docs/evidence/vnext_2026-11-30/`:
  `docs/evidence/vnext_2026-11-30/imitation_engineering/COMPLETION_2026-12-02.md` and
  `COMPLETION_2026-12-02.json`. Original partial records remain unchanged.
- Status: complete original64-episode20-bar DEV cohort **NOT_QUALIFIED**; C1′ **NOT_READY / NOT_RUN**.
  Old-motion observed-map R6 lineage only; repaired-motion and205-bar qualification remain separate.


## 2026-12-02 — vnext teacher completion review

- Family `vnext`, existing exact member `docs/evidence/vnext_2026-11-30/`: independent
  `imitation_engineering/REVIEW_completion_2026-12-02.md` and `.json` verify the completed64-episode
  record's arithmetic, raw hashes and27-entry source manifest. Audit PASS; teacher remains NOT_QUALIFIED,
  C1′ NOT_READY / NOT_RUN. No performance or readiness GO is granted.


## 2026-12-02 — vnext prospective M1 factorial engineering

- Family `vnext`; existing exact member `docs/evidence/vnext_2026-11-30/` gains
  `wm_factorial/ANALYSIS_PREPARATION_2026-12-02.md` and `ANALYSIS_TOOL_VALIDATION_2026-12-02.json`.
- Status: analysis tool's six synthetic tests PASS; sampler review and factorial measurement NOT_RUN.
  Read first: the preparation record. Historical WM-0/WM-0A remains TM-v1 and is preserved separately;
  no measured information effect, TM-v2 adoption or development-value GO is claimed.


## 2026-12-02 — vnext factorial analyzer source review

- Family `vnext`, `docs/evidence/vnext_2026-11-30/wm_factorial/`: `REVIEW_r1.md`, `REVIEW_r2.md` and
  `ANALYSIS_TOOL_REVIEWED_2026-12-02.json` extend the preparation record. Paired benefit-ratio inference and
  input-freeze controls are reviewed; analysis engineering PASS. Sampler/study remain NOT_READY / NOT_RUN.


## 2026-12-02 — vnext route R4 closeout candidate

- Family `vnext`, existing member `docs/evidence/vnext_2026-11-30/`: `moving_repairs/ROUTE_FIX_2026-12-02.md`,
  `ROUTE_FIX_VALIDATION_2026-12-02.json`, `REVIEW_route_r0.md`, `REVIEW_route_r1.md`.
- Status: R3 broad cohort FAIL preserved; R4 focused engineering PASS, full qualification HOLD/NOT_RUN.
  Placement eligibility changes form a new repaired-motion lineage; no teacher, WM or TM-v2 adoption GO.


## 2026-12-02 — vnext takeover closeout inventory

- Family `vnext`, `docs/evidence/vnext_2026-11-30/wm_factorial/`: `TAKEOVER_INVENTORY_2026-12-02.json`
  and `CLOSEOUT_BINDINGS_2026-12-02.json` bind final WM0A raw counts/hashes, negative prototype timeout,
  publication-check failure and exact external continuation artifacts. Inventory is not a new effect analysis.


## 2026-12-02 — vnext WM0A completed-family descriptive follow-up

- Family `vnext`, exact member `docs/evidence/vnext_2026-11-30/`: `wm0a_followup/RESULT_2026-12-02.md`,
  `TABLES_2026-12-02.md`, `SUMMARY_2026-12-02.json`, `SOURCE_AND_RAW_MANIFEST_2026-12-02.json`.
- Status: TM-v1 complete-case descriptive analysis complete; patrol intended sample INCOMPLETE (11 errors).
  No consistent M1 benefit, no pure information effect, no R4/TM-v2 or safety GO. Original outputs remain unchanged.


## 2026-12-02 — vnext full-geometry route validation v1 preparation

- Family `vnext`: exact new plan `docs/plans/prereg_vnext_route_cpu_v1_2026-12-02.md`; existing evidence member
  `docs/evidence/vnext_2026-11-30/` adds `moving_repairs/FULL_GEOMETRY_PREPARATION_2026-12-02.json`,
  `REVIEW_full_geometry_r0.md`, `REVIEW_full_geometry_r1.md`.
- Status: two geometry P1 findings repaired, independent source/control review PASS; full448-episode CPU
  matrix NOT_RUN at commitment and independent driver review required. No TM-v2/teacher/C1′ GO.


### 2026-12-02 full-route preflight follow-up

- Family `vnext`, existing evidence member `docs/evidence/vnext_2026-11-30/`: exact additions
  `moving_repairs/FULL_GEOMETRY_PREFLIGHT_2026-12-02.json`, `moving_repairs/REVIEW_driver_r0.md`,
  `moving_repairs/REVIEW_driver_r1.md`. Source and driver reviews PASS within their scopes; fixed448episode cohort
  NOT_RUN at preflight commit. Prior failed route attempts remain unchanged; no teacher orC1prime qualification.


### 2026-12-02 full-route measured v1 failure

- Family `vnext`, existing evidence member `docs/evidence/vnext_2026-11-30/`: exact additions
  `moving_repairs/FULL_GEOMETRY_RESULT_v1_2026-12-02.md`, `moving_repairs/FULL_GEOMETRY_RESULT_v1_2026-12-02.json`,
  `moving_repairs/FULL_GEOMETRY_RAW_BINDINGS_v1_2026-12-02.json`, `moving_repairs/REVIEW_full_geometry_results_r0.md`.
- Status: FAIL/INCOMPLETE, independent audit PASS confirms it.160/224dense complete,0/224sparse; dense203route-end
  failure stops8queued cells. Recorded-prefix geometry/physical checks pass; they do not qualify the failed matrix.


### 2026-12-02 dense203 diagnosis and bounded cycle repair

- Family `vnext`, existing evidence member `docs/evidence/vnext_2026-11-30/`: exact additions
  `moving_repairs/CYCLE_REPAIR_2026-12-02.md`, `moving_repairs/CYCLE_REPAIR_VALIDATION_2026-12-02.json`,
  `moving_repairs/DIAGNOSIS_dense203_2026-12-02.md`, `moving_repairs/REVIEW_cycle_source_r0.md`.
- Status: source/control review PASS only; original fullgate FAIL/INCOMPLETE,DEVvariant388-step routeFAIL,
  normalizedfinalvariant newfullcohort NOT_RUN. No teacher/C1prime/main/TMv2 GO.


### 2026-12-02 revalidation closeout

- Family `vnext`, existing evidence member `docs/evidence/vnext_2026-11-30/`: exact addition
  `moving_repairs/REVALIDATION_CLOSEOUT_2026-12-02.json`. User1% STOP; no jobs remain. GateFAIL/INCOMPLETE and
  normalizedcandidateNOT_RUN remain unchanged; continuation repair, teacher/C1/M1 andmainpublication remain open.


### 2026-12-02 transactional continuation amendment

- Family `vnext`: exact new member `docs/plans/prereg_vnext_route_cpu_v1_amendment1_2026-12-02.md`; existing
  evidence member `docs/evidence/vnext_2026-11-30/` adds `moving_repairs/TRANSACTION_PREPARATION_2026-12-02.json`,
  `moving_repairs/REVIEW_transaction_source_r0.md`, `moving_repairs/REVIEW_transaction_source_r1.md`.
- Status: source/controlreviewPASS,DEV20332x600complete; amendedfull14cellmatrixNOT_RUNatcommit. PriorFAILs
  andintermediate180sTIMEOUTretained; no teacher/C1/GPU/TMv2qualification.


2026-12-02 transactional continuation amendment: fixed CPU route gate PASS, full448episodes/224perdensity;
fresh raw reviewPASS. Read `moving_repairs/TRANSACTION_RESULT_v2_2026-12-02.json` and
`moving_repairs/REVIEW_transaction_results_r0.md` under the vNext evidence folder. Original fullv1FAIL unchanged;
no teacher/C1/GPU qualification or DEV pooling.


2026-12-02 teacher trailing approach DEV: existing vnext evidence member adds
`imitation_engineering/TRAILING_DEV_2026-12-02.json`, paired reviews andbindings. Exploratory8episode
1success1contact→4success0contact; no qualification, old64negative retained. Integratedsource replay pending.


2026-12-02 teacher diagnostic timing correction: existing vnext evidence member adds
`imitation_engineering/BENCH_TIME_FIX_2026-12-02.json` and`REVIEW_bench_time_r0.md`. Futureterminaltimestamps
retainfractions forintegerepisode_s; nohistoricalrawchanges orqualificationupgrade.


2026-12-02 user0% closeout: vnext existing evidence member adds
`imitation_engineering/TRAILING_CLOSEOUT_2026-12-02.json`. Integratedcanonical8episodeDEV completed
4success0contact4timeout; independentR3auditNOT_RUN, no qualification. Allownedjobsended.


2026-12-02 hybrid NMF execution repair: family `vnext`, existing evidence member
`docs/evidence/vnext_2026-11-30/` adds `hybrid_nmf_runtime/RESULT_2026-12-02.md`,
`hybrid_nmf_runtime/RESULT_2026-12-02.json`, `hybrid_nmf_runtime/SOURCE_BINDINGS_2026-12-02.json`,
`hybrid_nmf_runtime/RUNTIME_REPAIR_r1.patch`, `hybrid_nmf_runtime/REVIEW_r0.md` and
`hybrid_nmf_runtime/REVIEW_r1.md`. Original scientific attempt INCOMPLETE_EXECUTION_FAILURE;
synthetic runtime repair and fresh independent review PASS. No new scientific training/evaluation,
method verdict, expert qualification or GPU result. External successor package remains outside the
repository import tree; patch reconstruction and original-artifact bindings are recorded.

2026-12-03 NMF recovery proposal: family `vnext`, existing evidence member
`docs/evidence/vnext_2026-11-30/` adds `hybrid_nmf_runtime/RECOVERY_PLAN_2026-12-03.md`,
`hybrid_nmf_runtime/RECOVERY_PLAN_2026-12-03.json` and `hybrid_nmf_runtime/RECOVERY_BINDINGS_2026-12-03.json`.
Status DRAFT_NOT_AUTHORIZED_NOT_RUN; proposed CPU DEV timing calibration then a complete fresh six-arm
epoch and evaluation, with a separate approval boundary. Original criteria preserved; collision
interpretation unresolved before held-out inspection. No new scientific result or qualification.

2026-12-03 NMF recovery preparation: family `vnext`, existing evidence member
`docs/evidence/vnext_2026-11-30/` adds `hybrid_nmf_runtime/PREPARATION_2026-12-03.md`,
`hybrid_nmf_runtime/PREPARATION_BINDINGS_2026-12-03.json` and `hybrid_nmf_runtime/RUNNER_REVIEW_r1.md`,
`hybrid_nmf_runtime/RUNNER_REVIEW_r2.md`, `hybrid_nmf_runtime/RUNNER_REVIEW_r3.md`. Phase-1 calibration data
generated, training READY_FOR_APPROVAL NOT_RUN; phase 2 BLOCKED (deterministic train seed 101279 WM-0 route error,
SMT pair decision). No training, evaluation or performance result.

2026-12-03 NMF recovery WM-0 v2 and runner r3: family `vnext`, existing evidence member
`docs/evidence/vnext_2026-11-30/` adds `hybrid_nmf_runtime/WM0V2_RUNNER_R3_2026-12-03.md`,
`hybrid_nmf_runtime/WM0V2_RUNNER_R3_BINDINGS_2026-12-03.json`, `hybrid_nmf_runtime/RUNNER_R3_REVIEW_r1.md` and
`hybrid_nmf_runtime/RUNNER_R3_REVIEW_r2.md`. New generator lineage TM-v1 -> WM-0 v2 (patrol fallback fix): seed scan
of 2052 planned seeds, v1 1 failing (101279), v2 0, 2051/2051 identical; runner r3 (CPU12/14, 12 GiB, amendment A1)
PASS_WITH_LIMITS. Phase 1 on v2 prepared NOT_RUN; phase 2 NOT_RUN. No training, evaluation or performance result.

2026-12-03 NMF recovery amendment A2 and runner r4: family `vnext`, existing evidence member
`docs/evidence/vnext_2026-11-30/` adds `hybrid_nmf_runtime/WM0V2_RUNNER_R4_PREPARE_2026-12-03.md`,
`hybrid_nmf_runtime/WM0V2_RUNNER_R4_BINDINGS_2026-12-03.json`, `hybrid_nmf_runtime/RUNNER_R4_REVIEW_r1.md` and
`hybrid_nmf_runtime/RUNNER_R4_REVIEW_r2.md`. Phase-1 calibration on WM-0 v2 completed (timing only); r3 phase-2 prepare
BUDGET_EXCEEDS_CEILING (hyb_mod 15152 s > 14400 s); user-decided amendment A2 raises the per-arm ceiling to 16200 s;
runner r4 PASS_WITH_LIMITS; phase-2 prepare AWAITING_APPROVAL; phase-2 execute NOT_RUN. No training result,
evaluation or performance result.

2026-12-03 NMF collision criterion amendment A3: family `vnext`, existing evidence member
`docs/evidence/vnext_2026-11-30/` adds `hybrid_nmf_runtime/NMF_COLLISION_CRITERION_A3_2026-12-03.md`,
`hybrid_nmf_runtime/NMF_COLLISION_CRITERION_A3_2026-12-03.json` and `hybrid_nmf_runtime/COLLISION_A3_REVIEW_r1.md`,
`hybrid_nmf_runtime/COLLISION_A3_REVIEW_r2.md`. Fixes, before any phase-2 output, the gate hyb total test_ho
collisions (M1 + M2 LOST) = 0; final verdict = frozen analyzer claim.verdict AND gate; checker
`tools/vnext_nmf_collision_gate.py`. Sanity check of the shared searcher, not a research result. No training,
evaluation or performance result.

2026-12-03 target-motion lineage TM-v2 (WM-0 v3, corner near-stop fix): family `vnext`, existing evidence member
`docs/evidence/vnext_2026-11-30/` adds `hybrid_nmf_runtime/TMV2_WM0V3_CORNER_FIX_2026-12-03.md`,
`hybrid_nmf_runtime/TMV2_WM0V3_ACCEPTANCE_PLAN_2026-12-03.md`, `hybrid_nmf_runtime/TMV2_WM0V3_BINDINGS_2026-12-03.json`
and `hybrid_nmf_runtime/TMV2_WM0V3_REVIEW_r1.md`. Curvature-bounded lattice planner plus recurrent-set goal filter:
0/4104 trajectories below 1.0 m/s (v2: 4027/4104 below 0.3 m/s), limits and 0.20 m clearance hold, 0 failing seeds of
2052; plan label TM2_REJECT (H9 eth jerk p99 3.4 -> 3.7, H10 relocations 3.1 %), review r1 PASS_WITH_LIMITS with 2 P1
open. Not adopted; the NMF runner stays on WM-0 v2. No training, evaluation or performance result.

2026-12-03 target-motion lineage TM-v3 (WM-0 v4, slow-down only near dense goals): family `vnext`, existing evidence
member `docs/evidence/vnext_2026-11-30/` adds `hybrid_nmf_runtime/TMV3_WM0V4_RESULT_2026-12-03.md`,
`hybrid_nmf_runtime/TMV3_WM0V4_ACCEPTANCE_PLAN_2026-12-03.md`, `hybrid_nmf_runtime/TMV3_WM0V4_BINDINGS_2026-12-03.json`
and `hybrid_nmf_runtime/TMV3_WM0V4_REVIEW_r1.md`. Clothoid turns, 0.5 m/s slow zones only around dense endpoints,
rule-preserving start redraw: jerk p99 2.8 m/s^3 in every family (v2 3.4-4.5), 0 start-rule violations, slow share
0.1-4.1 %; plan label TM3_REJECT (H1: 3 start-rule-B seeds fail closed in the consumer; H11 corr=C goal mass 0.616 <
0.90, review upper bound 0.69). Review r1 PASS_WITH_LIMITS, 2 P1 open. Not adopted; the NMF runner stays on WM-0 v2.
No training, evaluation or performance result.

2026-12-03 NMF GPU port r1: family `vnext`, existing evidence member `docs/evidence/vnext_2026-11-30/` adds
`hybrid_nmf_runtime/GPU_PORT_2026-12-03.md`, `hybrid_nmf_runtime/GPU_PORT_2026-12-03.json`,
`hybrid_nmf_runtime/GPU_PORT_r1.patch` and `hybrid_nmf_runtime/GPU_PORT_REVIEW_r1.md`. Device-agnostic copy of the
frozen NMF source (torch SoftVI twin, `--device`): CPU bitwise equal to the frozen source for all six arms; CUDA within
tolerance v3 (log p 9.5e-7, gradient 4.6e-6 rel); VI arms 5.5-7.4x faster per training episode, hyb_conv slower on
GPU; review r1 PASS_WITH_LIMITS (P2-2 Adam trajectory divergence open). DEV engineering; no training, evaluation or
performance result.

2026-12-03 teacher search-failure classification and GT-search upper bound: family `vnext`, existing evidence member
`docs/evidence/vnext_2026-11-30/` adds `imitation_engineering/PLAN_SEARCH_FAILURE_2026-12-03.md`,
`imitation_engineering/SEARCH_FAILURE_2026-12-03.md`, `imitation_engineering/SEARCH_FAILURE_2026-12-03.json` and
`imitation_engineering/REVIEW_search_failure_r1_2026-12-03.md`. DEV, CPU, 20 bars, seeds 102-109 (64 per arm):
normal teacher 43/64 success, teacher with GT target in SEARCH 62/64 (paired 19/0); 21 failures: B 0, A 6,
C_exec 13 (near-uniform belief, label weak), C_post 2. Review r1 PASS_WITH_LIMITS. No qualification; not comparable
with the historical teacher64.

2026-12-03 P2-2 completed-artifact audit: family `vnext`, existing evidence member
`docs/evidence/vnext_2026-11-30/` adds `hybrid_nmf_runtime/P22_RESULT_2026-12-03.json`,
`hybrid_nmf_runtime/P22_PLAN_2026-12-03.md`, `hybrid_nmf_runtime/P22_AUDIT_2026-12-03.json`,
`hybrid_nmf_runtime/P22_BINDINGS_2026-12-03.json` and `hybrid_nmf_runtime/REVIEW_P22_r1_2026-12-03.md`.
All three arms satisfy the fixed150-step DEV tolerance; independent audit LIMITED_VALIDITY for historical
launch provenance/scored-count/exit-status gaps. No speed, statistical equivalence or full-training claim.

2026-12-03 stopped NMF adapter repair: family `vnext`, existing evidence member
`docs/evidence/vnext_2026-11-30/` adds `imitation_engineering/NMF_SEARCH_ADAPTER_2026-12-03.md`,
`imitation_engineering/NMF_SEARCH_ADAPTER_2026-12-03.json`,
`imitation_engineering/REVIEW_NMF_SEARCH_ADAPTER_r0_2026-12-03.md` and
`imitation_engineering/REVIEW_NMF_SEARCH_ADAPTER_r1_2026-12-03.md`.
Guarded DEV preparation source PASS_WITH_LIMITS; default OFF, current bench OOD rejected, learned
integration/qualification NOT_RUN. Broader imitation timeout retained; no full-suite claim.

2026-12-03 stopped experience-memory converter repair: family `vnext`, existing evidence member
`docs/evidence/vnext_2026-11-30/` adds `hybrid_nmf_runtime/EXPERIENCE_MEMORY_PLAN_2026-12-03.md`,
`hybrid_nmf_runtime/EXPERIENCE_MEMORY_2026-12-03.json`, `hybrid_nmf_runtime/EXPERIENCE_MEMORY_SRC_r2.patch`,
`hybrid_nmf_runtime/REVIEW_EXPERIENCE_MEMORY_r1_2026-12-03.md` and
`hybrid_nmf_runtime/REVIEW_EXPERIENCE_MEMORY_r2_2026-12-03.md`. Fresh r1 FAIL retained; corrected r2 source
preparation PASS with24 synthetic tests and separate controls. Actual data/shard acceptance and training
BLOCKED/NOT_RUN; true-pose/static-GT synthetic re-sensing disclosed, no measured-online fidelity claim.

2026-12-03 v4 H1 data-only staging: family `vnext`, existing evidence member
`docs/evidence/vnext_2026-11-30/` adds `hybrid_nmf_runtime/H1_DATA_REPAIR_2026-12-03.json`,
`hybrid_nmf_runtime/H1_DATA_REPAIR_r1.patch` and
`hybrid_nmf_runtime/H1_SOURCE_COMPATIBILITY_REVIEW_2026-12-03.json`.
Only NMF data.py rule-B sampler/metadata changes; source compatibility PASS_WITH_LIMITS with8 synthetic
tests and own controls. Real three-seed regeneration/full2052scan NOT_RUN; v4 remains TM3_REJECT on H11,
unknown aggregate counters are not zero, v5 NOT_STARTED and no generator adoption.

2026-12-04 PUBLIC_CPU audit/checkpoint CLI repair: family `vnext`, existing evidence member
`docs/evidence/vnext_2026-11-30/` adds `imitation_engineering/PUBLIC_CPU_VALIDATION_2026-12-04.json`,
`imitation_engineering/PUBLIC_CPU_CLASSIFICATION_2026-12-04.json` and
`imitation_engineering/REVIEW_PUBLIC_CPU_2026-12-04.md`. Full5157test FAIL27F9E remains; independent24test
ordered CLI/adapter regression PASS with kernel0→0. Legacy fixture/contract and harness-cap follow-up .38;
no full baseline/repaired-suite PASS or scientific qualification.

2026-12-04 runner r5 completed preparation: family `vnext`, existing evidence member
`docs/evidence/vnext_2026-11-30/` adds `hybrid_nmf_runtime/RUNNER_R5_2026-12-04.json`,
`hybrid_nmf_runtime/RUNNER_R5_REBIND_2026-12-04.md`, `hybrid_nmf_runtime/RUNNER_R5_SOURCE_r3.patch` and
`hybrid_nmf_runtime/REVIEW_RUNNER_R5_r1_2026-12-04.md`, `hybrid_nmf_runtime/REVIEW_RUNNER_R5_r2_2026-12-04.md`,
`hybrid_nmf_runtime/REVIEW_RUNNER_R5_r3_2026-12-04.md`. Independent r1/r2 FAIL preserved, corrected r3
engineering PASS:106PASS1SKIP plus17controls and independently audited actual CPU import/probe. Exact16file
source reconstruction; placeholder stays, no accepted generator/scientific run/CUDA qualification/v5/adoption.

2026-12-04 completed stopped search experiments: family `vnext`, existing evidence member
`docs/evidence/vnext_2026-11-30/` adds `imitation_engineering/SEARCH_SPEED_COVERAGE_2026-12-04.json`,
`imitation_engineering/REVIEW_SEARCH_SPEED_COVERAGE_2026-12-04.md`,
`imitation_engineering/SEARCH_COMPLETION_2026-12-04.json`,
`imitation_engineering/REVIEW_SEARCH_COMPLETION_2026-12-04.md` and `imitation_engineering/SEARCH_BINDINGS_2026-12-04.json`.
49new outputs/65decoded runs,52exact baseline fields/7bookkeeping arrays/672scene checks and910final metric checks
PASS; complete density-separated64pairs. Overall LIMITED_VALIDITY original concurrent-host DEV, no qualification,
no independent205 geometry reimplementation, no causal q-ranking claim; dense post-acquisition follow-up .39.

2026-12-04 H1 selected real cases: family `vnext`, existing evidence member
`docs/evidence/vnext_2026-11-30/` adds `hybrid_nmf_runtime/H1_REAL_SEEDS_2026-12-04.json` and
`hybrid_nmf_runtime/REVIEW_H1_REAL_SEEDS_2026-12-04.md`. Three original actual failures reproduced, six repaired
real constructions PASS via hash-verified compiled source, deterministic/M1 metadata/M2/support checks and
kernel0→0. Earlier negative/limited attempts preserved; full2052scan NOT_RUN, v4 TM3_REJECT/H11 unchanged,
no adoption/v5/training qualification; new aggregate counts explicitly unknown, not zero.

2026-12-04 dense post-acquisition failure decomposition (motar-5la.39): family `vnext`, existing evidence member
`docs/evidence/vnext_2026-11-30/` adds `imitation_engineering/PLAN_POST_ACQUISITION_2026-12-04.md` (taxonomy fixed
before classifying the existing 205-bar search-cohort archives), then
`imitation_engineering/POST_ACQUISITION_DECOMPOSITION_2026-12-04.md` and
`imitation_engineering/POST_ACQUISITION_DECOMPOSITION_2026-12-04.json`. DEV, read-only, no new run. Normal C_post 28:
16 FINAL never closed to 0.60 m, 7 hold broken by relative speed, 1 track lost, 1 contact, 3 other; GT-search 31
timeouts the same pattern (18/7). Exploratory: filter cuts closing on 26 % of failing FINAL steps vs 8 % in successes.
3 distinct contact scenes, target moving into a stopped or late-detecting drone. Not independently reviewed.

2026-12-04 target-motion lineage TM-v4 (WM-0 v5, scope-limited acceptance, D-2026-12-04-1): family `vnext`, existing
evidence member `docs/evidence/vnext_2026-11-30/` adds `hybrid_nmf_runtime/TMV4_WM0V5_ACCEPTANCE_PLAN_2026-12-04.md`
(fixed before any v5 scan). v5 = WM-0 v4 unchanged + reviewed H1 data.py repair; TM-v3 hard criteria, H1 2052/2052,
unknown counters never 0, H11 a disclosed limit, descriptive excluded-goal characterisation. v4 stays TM3_REJECT.

2026-12-04 TM-v4 (WM-0 v5) scan result: family `vnext`, existing evidence member `docs/evidence/vnext_2026-11-30/`
adds `hybrid_nmf_runtime/TMV4_WM0V5_RESULT_2026-12-04.md` and `hybrid_nmf_runtime/TMV4_WM0V5_BINDINGS_2026-12-04.json`
and appends a dated correction to `open_issues/ISSUE_target_generator_feasibility_2026-12-03.md`. All hard criteria
pass on 2052/2052 seeds; plan label ACCEPT_WITH_LIMITS, CONDITIONAL pending independent review (H11 disclosed limit
corr=C 0.615 / corr=I 0.847; D2 eth, D3 by spec and ETH KS fail). Excluded corr=C mass sits in narrow (~1.5 m),
enclosed pockets ~2 m off the circulating space. Not adopted; no rebind, GPU, training or evaluation.

2026-12-04 TM-v4 (WM-0 v5) review r1 and adoption Phase A: family `vnext`, existing evidence member
`docs/evidence/vnext_2026-11-30/` adds `hybrid_nmf_runtime/TMV4_WM0V5_REVIEW_r1.md` (verbatim copy of the independent
scan review, PASS_WITH_LIMITS, no P0/P1), `hybrid_nmf_runtime/TMV4_WM0V5_AMENDMENT_2026-12-04.md` (dated
amendment: generator-relative scope, selective cut with C − I density contrast −29 %, inherited open v4 findings,
P3 wording corrections) and `hybrid_nmf_runtime/TMV4_WM0V5_ACCEPTANCE_2026-12-04.json` (runner acceptance,
ACCEPT_WITH_LIMITS, context from runner r5_r3 read-only). Review and adoption JSONs, rebind, GPU, training and
evaluation not done.

2026-12-04 TM-v4 (WM-0 v5) adoption Phase B and runner rebind (D-2026-12-04-2): family `vnext`, existing evidence
member `docs/evidence/vnext_2026-11-30/` adds `hybrid_nmf_runtime/TMV4_WM0V5_ADOPTION_2026-12-04.json` (adoption JSON,
NMF_GENERATOR_ONLY, byte copy) and `hybrid_nmf_runtime/RUNNER_R5_V5_REBIND_2026-12-04.md`. Full runner
check_acceptance ACCEPTED (13/13 negative controls refused, incl. 5 review-context ordering-gap controls); documented
rebind from r5_r3 created new generation `runner_r5_v5` (prior generations byte-identical). Synthetic suite 104 PASS
2 FAIL 1 SKIP (both failures assume the placeholder state; diagnosed, not relabelled). Runner review pending; no GPU,
training or evaluation.

2026-12-04 hybrid-NMF DEV run-plan amendment A5 for WM-0 v5: family `vnext`, existing evidence member
`docs/evidence/vnext_2026-11-30/` adds `hybrid_nmf_runtime/NMF_RUN_PLAN_r1_AMENDMENT_A5_2026-12-04.json` (byte copy of
the external pinned A5 on top of RUN_PLAN_r1 + A1-A4). Changes only the generator binding (v5), H1 source root, fresh
v5 data and disclosed v5 limits; arms, metrics, claim test, A3 gate, budget caps, lanes and CPU evaluation unchanged.
Written before any runner_r5_v5 output and before its runner review; no phase launched.

2026-12-04 runner_r5_v5 independent review: family `vnext`, existing evidence member `docs/evidence/vnext_2026-11-30/`
adds `hybrid_nmf_runtime/REVIEW_RUNNER_R5_V5_2026-12-04.md` (verbatim copy, path+sha header). Opus 5.5 fresh-context
review PASS_WITH_LIMITS, no P0/P1; the two suite FAILs accepted as KNOWN_STALE_TEST_ORACLE (not PASS); P2-1 test
oracle, P3-1 stale manifest fields (rebind record + review authoritative), P3-2 procedural A5 items. Phase 1 may launch
as DEV under RUN_PLAN_r1 + A1-A5.

2026-12-04 runner_r5_v5_r1 source_exec fix: family `vnext`, existing evidence member `docs/evidence/vnext_2026-11-30/`
adds `hybrid_nmf_runtime/RUNNER_R5_V5_R1_SOURCE_EXEC_FIX_2026-12-04.md`. New generation (manifest `4de7bbcd…`) after
the phase-1 data PicklingError: entry run as a real `__main__` module, spawn/forkserver refused; real gen/eval Pool,
guard and start-method controls 17/17; suite 104/2/1 (same two stale oracles). Review pending; no relaunch.

2026-12-04 runner_r5_v5_r1 independent review: family `vnext`, existing evidence member `docs/evidence/vnext_2026-11-30/`
adds `hybrid_nmf_runtime/REVIEW_RUNNER_R5_V5_R1_2026-12-04.md` (verbatim copy, path+sha header). PASS_WITH_LIMITS, no
P0/P1; corrects the earlier review (help/dry-run checks missed the Pool defect); real CPU end-to-end smoke; P2-1 eval
cap risk to measure on core 12 before phase-2 execute. Phase-1 relaunch allowed with a new root.
