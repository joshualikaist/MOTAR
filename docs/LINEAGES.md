# Lineage map of `docs/`

Where each top-level file of `docs/` and each evidence folder belongs, and why it stays where it is. Nothing
was moved to build this map (repository cleanup of 2026-12-04, [record](cleanup/repo_cleanup_2026-12-04.md)).
Experiment families, with what to read first, are in [`EXPERIMENTS.md`](EXPERIMENTS.md); paths that must never
move are listed in [`cleanup/preserved_contract_paths.md`](cleanup/preserved_contract_paths.md). Code is indexed in
[`../tools/README.md`](../tools/README.md).

The classification is a snapshot of the read-only survey of 2026-12-04 (references counted by file name).
"Can it move?" says why a file stays: a preregistration or a file that tests, code, results or the site
cite by path does not move. A file added later is listed as unclassified until the next survey.

## Top-level files of `docs/`

### Canonical documents (13)

| File | Can it move? |
| --- | --- |
| `docs/.nojekyll` | canonical; edit in place |
| `docs/DECISIONS.md` | canonical; edit in place |
| `docs/EVIDENCE.md` | canonical; edit in place |
| `docs/EXPERIMENTS.md` | canonical; edit in place |
| `docs/HISTORY.md` | canonical; edit in place |
| `docs/OPERATIONS.md` | canonical; edit in place |
| `docs/PROJECT_STATE.md` | canonical; edit in place |
| `docs/README.md` | canonical; edit in place |
| `docs/REPRODUCIBILITY.md` | canonical; edit in place |
| `docs/ROADMAP.md` | canonical; edit in place |
| `docs/SENSOR_CONTRACT.md` | canonical; edit in place |
| `docs/index.html` | canonical; edit in place |
| `docs/research_git_traceability_protocol.md` | canonical; edit in place |

### NavRL reference platform (August 2026) (9)

| File | Can it move? |
| --- | --- |
| `docs/MOTAR_SYSTEM_SPEC_2026-08-24.md` | no: cited by name from tests, code, results or the site |
| `docs/navrl_hardware_identification_manifest.yaml` | could move with link fixes (survey Phase 4, not approved) |
| `docs/navrl_import_origin_audit_2026-08-22.md` | could move with link fixes (survey Phase 4, not approved) |
| `docs/navrl_physical_target_audit_2026-08-21.md` | no: linked from frozen `VERIFICATION.md` / `RESEARCH_PLAN.md` |
| `docs/navrl_ref5in_payload_packaging_contract_2026-08-23.md` | could move with link fixes (survey Phase 4, not approved) |
| `docs/navrl_ref5in_thrust_stand_protocol_2026-08-23.md` | could move with link fixes (survey Phase 4, not approved) |
| `docs/reference_platform_proposal_2026-08.md` | never: read by a test, the preserved-path list or the public link check |
| `docs/topology_layout_snapshot_contract.md` | could move with link fixes (survey Phase 4, not approved) |
| `docs/v1_shared_airframe_contract.md` | no: cited by name from tests, code, results or the site |

### Physical target, routing and braking (25 August to 2 September 2026) (29)

| File | Can it move? |
| --- | --- |
| `docs/braking_aware_route_v3_lower1p25_matched_spawn_result_2026-09-01.md` | no: cited by name from tests, code, results or the site |
| `docs/corrected_nonoverlap_route_gate_r2_result_2026-08-31.md` | no: cited by name from tests, code, results or the site |
| `docs/navrl_joint_speed_preregistration_2026-08-21.md` | never: preregistration (path contract) |
| `docs/physical_target_recovery_v2_lower1p25_result_2026-08-26.md` | no: cited by name from tests, code, results or the site |
| `docs/physical_target_recovery_v2_no_connector_forensics_result_2026-08-26.md` | no: cited by name from tests, code, results or the site |
| `docs/physical_target_route_recovery_result_2026-08-25.md` | no: cited by name from tests, code, results or the site |
| `docs/prereg_2026-08-24_physical_target_speed_envelope.md` | never: preregistration (path contract) |
| `docs/preregistration_active_search_geofence_2026-08-21.md` | never: preregistration (path contract) |
| `docs/preregistration_braking_aware_route_v3_2026-09-01.md` | never: preregistration (path contract) |
| `docs/preregistration_braking_aware_route_v3_lower1p25_2026-09-01.md` | never: preregistration (path contract) |
| `docs/preregistration_braking_aware_route_v3_lower1p25_matched_spawn_2026-09-01.md` | never: preregistration (path contract) |
| `docs/preregistration_braking_aware_route_v3_lower1p25_matched_spawn_gpu_authority_2026-09-01.md` | never: preregistration (path contract) |
| `docs/preregistration_corrected_nonoverlap_physical_off_curriculum_2026-09-01.md` | never: preregistration (path contract) |
| `docs/preregistration_corrected_nonoverlap_physical_off_heldout_eval_2026-09-02.md` | never: preregistration (path contract) |
| `docs/preregistration_corrected_nonoverlap_physical_off_smoke_2026-09-01.md` | never: preregistration (path contract) |
| `docs/preregistration_corrected_nonoverlap_route_gate_2026-08-31.md` | never: preregistration (path contract) |
| `docs/preregistration_corrected_nonoverlap_route_gate_r2_2026-08-31.md` | never: preregistration (path contract) |
| `docs/preregistration_navrl_physical_target_braking_2026-08-25.md` | never: preregistration (path contract) |
| `docs/preregistration_navrl_physical_target_braking_lower1p25_2026-08-26.md` | never: preregistration (path contract) |
| `docs/preregistration_navrl_v2_corrected_density_geometry_2026-08-27.md` | never: preregistration (path contract) |
| `docs/preregistration_physical_target_global_route_2026-08-25.md` | never: preregistration (path contract) |
| `docs/preregistration_physical_target_recovery_v2_gate_2026-08-25.md` | never: preregistration (path contract) |
| `docs/preregistration_physical_target_recovery_v2_lower1p25_gate_2026-08-26.md` | never: preregistration (path contract) |
| `docs/preregistration_physical_target_recovery_v2_no_connector_forensics_2026-08-26.md` | never: preregistration (path contract) |
| `docs/preregistration_physical_target_route_recovery_forensics_2026-08-25.md` | never: preregistration (path contract) |
| `docs/preregistration_physical_target_routed_simulator_gate_2026-08-25.md` | never: preregistration (path contract) |
| `docs/preregistration_physical_target_speed_controller_calibration_2026-08-26.md` | never: preregistration (path contract) |
| `docs/preregistration_physical_target_speed_controller_calibration_stage2_2026-08-26.md` | never: preregistration (path contract) |
| `docs/preregistration_physical_target_two_envelope_recovery_2026-08-25.md` | never: preregistration (path contract) |

### Diagnostics and the A-series safety-filter attribution (21 August to 10 September 2026) (32)

| File | Can it move? |
| --- | --- |
| `docs/HANDOVER_2026-09-06.md` | no: cited by name from tests, code, results or the site |
| `docs/SAM3_PERCEPTION_VERIFICATION_PLAN_2026-09-03.md` | no: cited by name from tests, code, results or the site |
| `docs/a5_ablation_table.md` | no: cited by name from tests, code, results or the site |
| `docs/a7_arc_attribution_table.md` | no: cited by name from tests, code, results or the site |
| `docs/a7_preexecution_audit_2026-09-05.md` | no: linked from the A7 preregistration |
| `docs/a8_readaptation_table.md` | no: cited by name from tests, code, results or the site |
| `docs/diagnostic_synthesis_2026-08-21.md` | no: cited by name from tests, code, results or the site |
| `docs/discipline_review_2026-08-22.md` | never: read by a test, the preserved-path list or the public link check |
| `docs/paper_draft_2026-09-05.md` | no: cited by name from tests, code, results or the site |
| `docs/prereg_2026-08-13_detector_coupling.md` | never: preregistration (path contract) |
| `docs/prereg_2026-08-21_n1_real_frame_reflection_audit.md` | never: preregistration (path contract) |
| `docs/prereg_2026-08-22_detection_range_2stage.md` | never: preregistration (path contract) |
| `docs/prereg_2026-08-22_honest_sensor_adaptation.md` | never: preregistration (path contract) |
| `docs/prereg_2026-08-22_paired_reflection_consistency.md` | never: preregistration (path contract) |
| `docs/prereg_2026-08-22_sensor_fidelity.md` | never: preregistration (path contract) |
| `docs/prereg_2026-08-24_distance_fidelity.md` | never: preregistration (path contract) |
| `docs/prereg_2026-09-01_distractor_envelope.md` | never: preregistration (path contract) |
| `docs/prereg_2026-09-02_speed_governor_stopcap_screen.md` | never: preregistration (path contract) |
| `docs/prereg_2026-09-03_s1_structure_fix_shadow.md` | never: preregistration (path contract) |
| `docs/prereg_2026-09-04_contact_corridor_forensics.md` | never: preregistration (path contract) |
| `docs/prereg_2026-09-04_depth_noise_model_order.md` | never: preregistration (path contract) |
| `docs/prereg_2026-09-05_a1_forensics_replication.md` | never: preregistration (path contract) |
| `docs/prereg_2026-09-05_a3_star_convex_shadow.md` | never: preregistration (path contract) |
| `docs/prereg_2026-09-05_a4_geometry_baselines.md` | never: preregistration (path contract) |
| `docs/prereg_2026-09-05_a7_arc_attribution.md` | never: preregistration (path contract) |
| `docs/prereg_2026-09-05_a8_filter_readaptation.md` | never: preregistration (path contract) |
| `docs/preregistration_p10_seed_replication_2026-09-10.md` | never: preregistration (path contract) |
| `docs/preregistration_s1_blind_search_state_2026-09-03.md` | never: preregistration (path contract) |
| `docs/preregistration_sam_instance_adapter_offline_2026-09-03.md` | never: preregistration (path contract) |
| `docs/research_authority_2026-08-26.json` | never: read by a test, the preserved-path list or the public link check |
| `docs/safety_filter_survey_2026-09-02.md` | no: cited by name from tests, code, results or the site |
| `docs/verification_report_2026-09-06.md` | no: linked from a test-parsed plan |

### Independent renderer and the dynamic mesh D8 (11 to 14 September 2026) (22)

| File | Can it move? |
| --- | --- |
| `docs/d8c_perception_path_audit_2026-09-24.md` | never: read by a test, the preserved-path list or the public link check |
| `docs/preregistration_dynamic_mesh_detector_d8_2026-09-13.md` | never: preregistration (path contract) |
| `docs/preregistration_dynamic_mesh_policy_sensitivity_d8b_2026-09-13.md` | never: preregistration (path contract) |
| `docs/preregistration_renderer_followup_2026-09-14.md` | never: preregistration (path contract) |
| `docs/preregistration_renderer_r3_2026-09-11.md` | never: preregistration (path contract) |
| `docs/preregistration_renderer_r4_2026-09-11.md` | never: preregistration (path contract) |
| `docs/preregistration_renderer_r4b_2026-09-11.md` | never: preregistration (path contract) |
| `docs/renderer_background_v1_contract.md` | no: cited by name from tests, code, results or the site |
| `docs/renderer_buffer_contract_v1.json` | no: cited by name from tests, code, results or the site |
| `docs/renderer_contract_v1_2026-09-14.md` | no: cited by name from tests, code, results or the site |
| `docs/renderer_cpu_install_plan_2026-09-12.md` | no: cited by name from tests, code, results or the site |
| `docs/renderer_cpu_quickstart_2026-09-12.md` | never: read by a test, the preserved-path list or the public link check |
| `docs/renderer_measurement_contract_v1.md` | no: cited by name from tests, code, results or the site |
| `docs/renderer_public_tools.md` | never: read by a test, the preserved-path list or the public link check |
| `docs/renderer_r1_audit_2026-09-11.md` | could move with link fixes (survey Phase 4, not approved) |
| `docs/renderer_r1_audit_2026-09-11.sha256` | could move with link fixes (survey Phase 4, not approved) |
| `docs/renderer_r2_prototype_2026-09-11.md` | no: cited by name from tests, code, results or the site |
| `docs/renderer_r3_r5_results_2026-09-11.md` | no: linked from the r4b preregistration; experiment-index record |
| `docs/renderer_reverification_protocol_2026-09-11.md` | no: cited by name from tests, code, results or the site |
| `docs/renderer_track_status_v1.json` | could move with link fixes (survey Phase 4, not approved) |
| `docs/renderer_track_v1_freeze_2026-09-14.md` | no: cited by name from tests, code, results or the site |
| `docs/renderer_urdf_loader_v1_contract.md` | never: read by a test, the preserved-path list or the public link check |

### Public release and record envelope (12 to 14 September 2026) (25)

| File | Can it move? |
| --- | --- |
| `docs/PUBLIC_RELEASE_CHECKLIST.md` | never: read by a test, the preserved-path list or the public link check |
| `docs/RESEARCH_EVIDENCE_INDEX.md` | never: read by a test, the preserved-path list or the public link check |
| `docs/SIM2REAL_3DAY_EXECUTION_PLAN.md` | no: cited by name from tests, code, results or the site |
| `docs/eth_ds5_current_tree_audit_2026-09-14.json` | could move with link fixes (survey Phase 4, not approved) |
| `docs/eth_ds5_public_release_inventory_2026-09-14.json` | no: cited by name from tests, code, results or the site |
| `docs/eth_ds5_public_release_inventory_2026-09-14.md` | never: read by a test, the preserved-path list or the public link check |
| `docs/external_data_manifest.json` | no: cited by name from tests, code, results or the site |
| `docs/public_evidence_reproduction_2026-09-12.md` | no: cited by name from tests, code, results or the site |
| `docs/public_release_audit_2026-09-12.md` | never: read by a test, the preserved-path list or the public link check |
| `docs/public_release_audit_2026-09-14.md` | no: cited by a test-read inventory JSON |
| `docs/public_release_denylist.json` | no: cited by name from tests, code, results or the site |
| `docs/public_release_file_policy.md` | could move with link fixes (survey Phase 4, not approved) |
| `docs/public_release_status_2026-09-14.md` | never: read by a test, the preserved-path list or the public link check |
| `docs/record_envelope_audit_2026-09-14.json` | no: cited by name from tests, code, results or the site |
| `docs/record_envelope_v2.json` | no: cited by name from tests, code, results or the site |
| `docs/record_envelope_v2_2026-09-14.md` | no: cited by name from tests, code, results or the site |
| `docs/record_envelope_v2_status.json` | no: cited by name from tests, code, results or the site |
| `docs/repository_followup_2026-09-12.md` | no: cited by name from tests, code, results or the site |
| `docs/repository_status_2026-09-14.json` | never: read by a test, the preserved-path list or the public link check |
| `docs/research_status_registry.json` | no: cited by name from tests, code, results or the site |
| `docs/research_status_registry.schema.json` | no: cited by name from tests, code, results or the site |
| `docs/results_overview_2026-09-12.md` | never: read by a test, the preserved-path list or the public link check |
| `docs/status_manifest.json` | never: read by a test, the preserved-path list or the public link check |
| `docs/status_manifest.schema.json` | no: cited by name from tests, code, results or the site |
| `docs/track_d_state_2026-09-12.md` | no: cited by name from tests, code, results or the site |

### Target motion, external baseline and paper (16 to 26 September 2026) (21)

| File | Can it move? |
| --- | --- |
| `docs/external_baseline_selection_2026-09-19.json` | no: pair of a test-cited `.md` |
| `docs/external_baseline_selection_2026-09-19.md` | no: cited by name from tests, code, results or the site |
| `docs/external_matched_baseline_readiness_2026-09-18.md` | no: cited by name from tests, code, results or the site |
| `docs/literature_quantitative_ledger_2026-09-18.json` | never: read by a test, the preserved-path list or the public link check |
| `docs/literature_quantitative_positioning_2026-09-18.md` | never: read by a test, the preserved-path list or the public link check |
| `docs/paper_claim_evidence_matrix_2026-09-18.md` | no: cited by name from tests, code, results or the site |
| `docs/paper_claim_evidence_matrix_2026-09-19.md` | never: read by a test, the preserved-path list or the public link check |
| `docs/paper_evidence_spine_2026-09-19.md` | never: read by a test, the preserved-path list or the public link check |
| `docs/paper_figure_plan_2026-09-19.md` | no: cited by name from tests, code, results or the site |
| `docs/paper_outline_2026-09-19.md` | never: read by a test, the preserved-path list or the public link check |
| `docs/prereg_2026-09-17_target_motion_complexity_e0_e1_e2.md` | never: preregistration (path contract) |
| `docs/prereg_2026-09-24_target_motion_replication_7seed.md` | never: preregistration (path contract) |
| `docs/preregistration_external_matched_baseline_draft_2026-09-19.md` | never: preregistration (path contract) |
| `docs/preregistration_task_diagnostics_t1_2026-09-14.md` | never: preregistration (path contract) |
| `docs/preregistration_task_diagnostics_t2_2026-09-14.md` | never: preregistration (path contract) |
| `docs/presentation_target_algorithm_answers_2026-09-17.md` | no: cited by name from tests, code, results or the site |
| `docs/quantitative_positioning_registry.json` | never: read by a test, the preserved-path list or the public link check |
| `docs/relation_to_published_systems_2026-09-16.md` | never: read by a test, the preserved-path list or the public link check |
| `docs/target_behavior_ladder_2026-09-16.md` | never: read by a test, the preserved-path list or the public link check |
| `docs/target_motion_algorithm_2026-09-17.md` | never: read by a test, the preserved-path list or the public link check |
| `docs/target_motion_training_environment_audit_2026-08-25.md` | no: linked from a frozen document |

### Simulation experiment map (November 2026) (1)

| File | Can it move? |
| --- | --- |
| `docs/SIMULATION_EXPERIMENT_MAP.md` | no: basis of the 2026-12-04 results prune plan |

## Evidence folders (`docs/evidence/`)

One folder per unit (the rule since 2026-10-31). The folders stay where they are: the experiment index
names them, and some are bound by tests (for example `b1r_v1`).

- **vNext (current, from 2026-11-30):** `vnext_2026-11-30`
- **Camera-only line, SITL, gain randomization and load invariance (November 2026):** `camonly_2026-11-04`, `gain_randomization_2026-11-04`, `sitl_2026-11-05`, `tload_2026-11-05`
- **Environment qualification and sensor-fusion corrections (16 to 19 October 2026):** `e_l0_evaluation_2026-10-18`, `eq0_environment_audit_2026-10-17`, `eq1_validation_2026-10-18`, `eq1d_qualification_2026-10-18`, `mt_precision_review_2026-10-16`, `r_p1a_cpu_2026-10-16`, `r_p1a_v2_cpu_2026-10-16`, `s_l1a_2026-10-18`, `s_l1b_2026-10-18`, `s_l1c_2026-10-18`, `s_l1c_v2_2026-10-18`, `s_l1d_2026-10-18`
- **H-R3 re-observation by translation (18 to 19 October 2026):** `h_r3_env_isolation_2026-10-18`, `h_r3_p02_2026-10-18`, `h_r3_p03_preparation_2026-10-19`, `h_r3_pilot_2026-10-18`
- **Occlusion, BOIA and its site updates (17 to 22 October 2026):** `boia_g4_p0_2026-10-20`, `boia_g4r3_c02_2026-10-20`, `boia_g4r3_research_2026-10-20`, `boia_g4r4_2026-10-20`, `boia_g4r5_2026-10-21`, `boia_g4r6_shadow_preflight_2026-10-21`, `boia_g4r7_shadow_v2_preflight_2026-10-21`, `boia_g4r_2026-10-20`, `boia_shadow_q01_v2_run_2026-10-21`, `occ_p2_confirmatory_2026-10-17`, `occ_p2_pre_execution_2026-10-17`, `website_boia_progress_2026-10-22`, `website_figure_rebuild_2026-10-22`
- **Q02/Q03 reacquisition (21 to 22 October 2026; one folder per review round, before the one-folder rule):** `q02a_cpu_2026-10-21`, `q02a_fable_review_2026-10-21`, `q02a_v21_fable_delta_review_2026-10-22`, `q02a_v21_repair_2026-10-22`, `q02a_v22_fable_confirmation_review_2026-10-22`, `q02a_v22_repair_2026-10-22`, `q02a_v23_fable_final_review_2026-10-22`, `q02a_v23_repair_2026-10-22`, `q02a_v24_fable_confirmation_review_2026-10-22`, `q02a_v24_repair_2026-10-22`, `q02a_v25_opus_final_review_2026-10-22`, `q02a_v25_repair_2026-10-22`, `q02a_v26_opus_review_2026-10-22`, `q02a_v26_repair_2026-10-22`, `q02a_v2_fable_rereview_2026-10-21`, `q02a_v2_repair_2026-10-21`, `q02b_q03_cpu_package_2026-10-22`, `q02b_q03_opus_review_2026-10-22`
- **B1-R classical baselines (24 October 2026; kept, user 2026-12-04):** `b1r_cpu_gate_2026-10-24`, `b1r_v1`, `b1r_v1_audit`, `b1r_warp_isolation_fix_2026-10-24`
