# Tools index

An index of `tools/` by research line, built on 2026-12-04 from file names (repository cleanup,
[record](../docs/cleanup/repo_cleanup_2026-12-04.md)). Nothing was moved: tests import or name about 300 of these
files, receipts in `results/` and `docs/evidence/` bind others by path and SHA-256, and launchers compare the
tree. Commands for everyday checks are in [`docs/OPERATIONS.md`](../docs/OPERATIONS.md). The lineage of a tool
is a name-based guess; the experiment family in [`docs/EXPERIMENTS.md`](../docs/EXPERIMENTS.md) that cites it
is authoritative.

What the current vNext line actually runs, and which `vnext_*` files are current, library, idle or finished, is in
[`docs/CODE_MAP.md`](../docs/CODE_MAP.md). The "vNext (current)" list below is the 2026-12-04 name index. New vNext
evaluation experiments are spec files in [`vnext_lab_specs/`](vnext_lab_specs/__init__.py) run by `vnext_lab.py`.

## Historical runners: do not re-run

These files name a worktree removed or a branch deleted on 2026-12-04 (found by scanning their text), so
they fail or act on the wrong tree if run again. Their bytes stay unchanged because receipts bind them; read them
as records. Analysers of the same families that name no removed path are not listed. Removed sources are kept:
`cplanner/motar/replay.py` in tag `archive/2026-12-04/cplanner-dev`, untracked runs in
`~/workspaces/aerial_gym_ws/worktree_preserved_20261204/`. `daily_publish.sh` is the exception: it stays in use
for a publication the user asks for, with the settings in `docs/OPERATIONS.md` section 2.

| File | Removed names it contains |
| --- | --- |
| `boia_shadow.py` | `codex/mt-p1` |
| `camdx1_eval_run.py` | `camonly/dev`, `camonly/s2b` |
| `camk1_train.py` | `camonly/dev` |
| `camk1e_run.py` | `camonly/dev` |
| `camk2_train.py` | `MOTAR-camonly`, `camonly/dev` |
| `camk2e_run.py` | `camonly/dev` |
| `camk2v2_train.py` | `MOTAR-camonly`, `camonly/dev` |
| `camk2v3_train.py` | `MOTAR-camonly`, `camonly/dev` |
| `camonly_run.py` | `camonly/dev` |
| `camref_eval_run.py` | `MOTAR-camonly`, `camonly/s2b`, `gainrand/dev` |
| `camref_stage3_run.py` | `MOTAR-camonly-s2b` |
| `cams1_train.py` | `camonly/dev` |
| `cams2a_eval_run.py` | `camonly/dev` |
| `cams2a_train.py` | `camonly/dev` |
| `cams2b_eval_run.py` | `MOTAR-camonly`, `camonly/dev` |
| `cams2b_train.py` | `MOTAR-camonly`, `camonly/dev` |
| `cams3_train.py` | `MOTAR-camonly`, `camonly/s2b` |
| `daily_publish.sh` | `MOTAR-camonly-s2b`, `camonly/s2b` |
| `gr1_train.py` | `gainrand/dev` |
| `gr_run.py` | `MOTAR-mt-p1`, `gainrand/dev` |
| `sitl_bridge.py` | `MOTAR-cplanner` |
| `sitl_dev08_attempt.py` | `MOTAR-cplanner` |
| `sitl_s3b_formal.py` | `MOTAR-cplanner` |

## Top-level files by research line (395 files)

### Repository infrastructure (tests, docs, records, sessions, environment) (15)

`agent_session.py`, `audit_checkpoint_references.py`, `audit_public_history.py`, `benchmark_record_integrity.py`, `build_result_manifest.py`, `check_public_docs.py`, `check_record_integrity.py`, `create_navrl_source_bundle.py`, `lint_experiments.py`, `motar_doctor.py`, `run_record_validation_checks.py`, `run_tests.py`, `runtime_fingerprint.py`, `tb_merge_lineage.py`, `update_status_snapshot.py`

### vNext (current) (20)

`build_vnext_design_page.py`, `train_vnext_c.sh`, `vnext_b0_run.py`, `vnext_b0_warp_gpu.py`, `vnext_bc_bench_validate.py`, `vnext_bc_check_ckpt.py`, `vnext_display_budget.py`, `vnext_entry.py`, `vnext_filter_v2_bench.py`, `vnext_nmf_collision_gate.py`, `vnext_order_analyse.py`, `vnext_order_run.py`, `vnext_reward_order_check.py`, `vnext_run_guard.py`, `vnext_tgt3_compare.py`, `vnext_wm0_factorial_analyse.py`, `vnext_x1_run.py`, `vnext_x2f_analyse.py`, `vnext_x2f_run.py`, `x1_reading_amendment2.py`

### Real vehicle, SITL, ROS and field data (36)

`build_field_data_20261126.py`, `build_field_page_20261126.py`, `field_data_check.py`, `oakd_camera.py`, `oakd_field_recorder.py`, `oakd_outdoor_replay.py`, `oakd_recording_convert.py`, `realveh_entry.py`, `realveh_python`, `sitl_agq_geometry_diag.py`, `sitl_agq_geometry_launch.py`, `sitl_bridge.py`, `sitl_camera.py`, `sitl_dev08_attempt.py`, `sitl_dev08_link.py`, `sitl_dev08_prefix_contract.py`, `sitl_dev08_step.py`, `sitl_formal_readiness.py`, `sitl_g8_ref_dump.py`, `sitl_g9_lee_steps.py`, `sitl_g9_lee_steps_v2.py`, `sitl_owned_session.py`, `sitl_s3a_equivalence.py`, `sitl_s3a_policy_precision.py`, `sitl_s3b_closed_loop.py`, `sitl_s3b_dev08.py`, `sitl_s3b_dev08_prefix.py`, `sitl_s3b_formal.py`, `sitl_s3c.py`, `sitl_s4.py`, `sitl_s4_gazebo.py`, `sitl_s4_model.py`, `sitl_s4f1.py`, `sitl_s4r1.py`, `sitl_s5_safety.py`, `sitl_training_geometry.py`

### Camera-only line, gain randomization and load invariance (64)

`actionhold_analyse.py`, `actionhold_hook.py`, `actionhold_run.py`, `build_camonly_public_status.py`, `camdx1_eval_analyse.py`, `camdx1_eval_run.py`, `camera_companion.py`, `camera_estimator_link.py`, `camera_policy_contract.py`, `camera_policy_contract_cams2.py`, `camera_policy_export_obs_norm.py`, `camera_policy_runtime.py`, `camera_ros2_adapter.py`, `camera_ros2_node.py`, `camera_ros2_px4.py`, `camera_ros2_px4_node.py`, `camera_ros2_session.py`, `camk1_train.py`, `camk1e_analyse.py`, `camk1e_run.py`, `camk2_train.py`, `camk2e_analyse.py`, `camk2e_run.py`, `camk2v2_train.py`, `camk2v3_train.py`, `camk2v3e_analyse.py`, `camk2v3e_run.py`, `camonly_c0_gate.py`, `camonly_c2_analyse.py`, `camonly_c2trace_analyse.py`, `camonly_entry.py`, `camonly_python`, `camonly_run.py`, `camonly_trace_run.py`, `camref_entry.py`, `camref_eval_analyse.py`, `camref_eval_run.py`, `camref_python`, `camref_stage2_analyse.py`, `camref_stage2_run.py`, `camref_stage3_analyse.py`, `camref_stage3_run.py`, `cams1_train.py`, `cams2a_eval_analyse.py`, `cams2a_eval_run.py`, `cams2a_train.py`, `cams2b_eval_analyse.py`, `cams2b_eval_run.py`, `cams2b_python`, `cams2b_train.py`, `cams3_build_mask_library.py`, `cams3_python`, `cams3_train.py`, `camtrain_entry.py`, `camtrain_python`, `daily_publish.sh`, `gr1_analyse.py`, `gr1_train.py`, `gr_analyse.py`, `gr_run.py`, `publish_gate.py`, `staterec_hook.py`, `tload_run.py`, `zeroaction_hook.py`

### Occlusion, BOIA, Q02, H-R3, S-L1, environment qualification, KROC2027 and B1-R (59)

`b1r_analysis.py`, `b1r_hook.py`, `b1r_publication_audit.py`, `b1r_run.py`, `boia_raw_inventory.py`, `boia_replay.py`, `boia_shadow.py`, `e_l0_analysis.py`, `e_l0_launcher.py`, `e_l0_run.py`, `eq1d_analysis.py`, `eq1d_fixture_launcher.py`, `eq1d_run.py`, `h_r3_analysis.py`, `h_r3_env_isolation.py`, `h_r3_env_isolation_analysis.py`, `h_r3_env_isolation_launcher.py`, `h_r3_env_isolation_run.py`, `h_r3_launcher.py`, `h_r3_p02_analysis.py`, `h_r3_p02_launcher.py`, `h_r3_p02_planning.py`, `h_r3_p02_rng.py`, `h_r3_p02_run.py`, `h_r3_p03_analysis.py`, `h_r3_p03_isolation.py`, `h_r3_p03_launcher.py`, `h_r3_p03_run.py`, `h_r3_posthoc.py`, `h_r3_review_corrections.py`, `h_r3_run.py`, `kroc2027_eval.py`, `kroc2027_motion_verify.py`, `kroc2027_mt_summary.py`, `kroc2027_packet_replay.py`, `occlusion_analysis.py`, `occlusion_confirmatory.py`, `occlusion_confirmatory_analysis.py`, `recovery_observability.py`, `s_l1a_analysis.py`, `s_l1a_launcher.py`, `s_l1a_run.py`, `s_l1b_analysis.py`, `s_l1b_launcher.py`, `s_l1b_run.py`, `s_l1c_analysis.py`, `s_l1c_launcher.py`, `s_l1c_run.py`, `s_l1c_v2_analysis.py`, `s_l1c_v2_cpu.py`, `s_l1c_v2_launcher.py`, `s_l1c_v2_report.py`, `s_l1c_v2_run.py`, `s_l1d_analysis.py`, `s_l1d_c02_analysis.py`, `s_l1d_c02_launcher.py`, `s_l1d_c02_run.py`, `s_l1d_launcher.py`, `s_l1d_run.py`

### Policy F, perception, renderer, target motion and public release (July to September 2026) (201)

`analyse_navrl_detector_coupling.py`, `analyse_navrl_detector_coupling_binbias.py`, `analyze_navrl_corrected_nonoverlap_physical_curriculum.py`, `analyze_navrl_corrected_nonoverlap_physical_smoke.py`, `analyze_navrl_density_feasibility.py`, `analyze_navrl_joint_speed.py`, `analyze_navrl_ref5in_smoke.py`, `analyze_navrl_topology_labels.py`, `analyze_navrl_v2_postrun.py`, `analyze_navrl_v2_reachability.py`, `attach_archive_notices.py`, `attest_navrl_ref5in_p2.py`, `audit_eth_ds5_camera_model.py`, `audit_external_data_release.py`, `audit_navrl_v2_density_geometry.py`, `audit_perception_selection.py`, `benchmark_dynamic_mesh_raycast.py`, `benchmark_navrl_camera_cost.py`, `benchmark_navrl_target_route_planner.py`, `benchmark_perception_overlap.py`, `benchmark_renderer_characterization.py`, `benchmark_renderer_pipeline.py`, `benchmark_renderer_r5.py`, `benchmark_renderer_transfer.py`, `build_a5_ablation_table.py`, `build_a7_arc_attribution_table.py`, `build_a8_readaptation_table.py`, `build_literature_positioning_doc.py`, `build_nps_detfly_joint_dataset.py`, `build_nps_sequence_manifest.py`, `build_paper_figures.py`, `build_perception_error_model.py`, `build_perception_motion_features.py`, `build_perception_p9_injector.py`, `build_public_release_candidate.py`, `build_publication_figures_20261022.py`, `build_quantitative_positioning_figure.py`, `build_research_page_20261022.py`, `build_research_task_contract.py`, `build_target_motion_figures.py`, `build_target_motion_result_doc.py`, `build_tm_publication.py`, `build_tm_replication_record.py`, `build_visibility_reacquisition_audit.py`, `calibrate_eth_ds5_cam0.py`, `check_eth_ds5_attitude_gate.py`, `check_eth_ds5_attitude_reliability.py`, `check_eth_ds5_local_data.py`, `check_eth_ds5_reprojection.py`, `check_research_authority.py`, `compare_renderer_background_validation.py`, `compare_renderer_r3.py`, `compare_renderer_r4.py`, `diagnose_navrl_physical_target_invalid_events.py`, `diagnose_navrl_physical_target_recovery_v2_no_connector.py`, `diagnose_navrl_physical_target_recovery_v2_packed.py`, `diagnose_navrl_physical_target_route_recovery.py`, `diagnose_rc_silhouette_quantization.py`, `download_detfly_dataset.py`, `eval_air2air_detector_zeroshot.py`, `eval_detfly_zeroshot.py`, `eval_navrl_detector_domain_shift.py`, `eval_perception_kf.py`, `eval_perception_temporal.py`, `eval_renderer_r3.py`, `eval_renderer_r4.py`, `evaluate_corridor_gate.py`, `export_renderer_dataset.py`, `extract_eth_ds5.py`, `fetch_eth_ds5_calibration_images.py`, `freeze_joint_detector.py`, `generate_bar_assets.py`, `generate_navrl_ref5in_v2_assets.py`, `generate_parameter_catalog.py`, `generate_platform_spec.py`, `generate_shared_airframe.py`, `measure_eth_ds5_size_range.py`, `measure_range_error_proxy.py`, `measure_renderer_contract.py`, `navrl_recovery_packed_telemetry.py`, `navrl_reflection_offline_audit.py`, `navrl_sensor_profile.py`, `navrl_sim2real_ingest.py`, `navrl_sim2real_telemetry.py`, `navrl_stats.py`, `navrl_two_zone_replay.py`, `navrl_v2_recovery_attestation.py`, `perception_candidates.py`, `perception_crop_verifier.py`, `perception_kf.py`, `perception_streaming.py`, `perception_temporal.py`, `pool_navrl_seed_replication.py`, `prepare_detfly_dataset.py`, `prepare_eth_ds5.py`, `prepare_eth_ds5_frames.py`, `prepare_eth_ds5_review.py`, `prepare_nps_drones_dataset.py`, `preview_research_overview.py`, `probe_corridor_geometry.py`, `probe_dynamic_mesh_shadow.py`, `probe_dynamic_mesh_treatment.py`, `probe_lidar_bearing.py`, `probe_navrl_braking.py`, `probe_navrl_physical_target_braking.py`, `probe_placement_slits.py`, `probe_target_appearance_in_sim.py`, `probe_target_motion.py`, `record_envelope_v2.py`, `render_paper_blocks.py`, `render_presentation_figures.py`, `render_rc_figures.py`, `render_readme_figures.py`, `render_renderer_contract_figures.py`, `render_research_overview.py`, `run_dynamic_mesh_policy_sensitivity_d8b.py`, `run_forensics_invariance_check.py`, `run_joint_detector_training.py`, `run_navrl_a8_readaptation.py`, `run_navrl_braking_route_v3_cell.py`, `run_navrl_braking_route_v3_confirmatory.sh`, `run_navrl_braking_route_v3_gate.py`, `run_navrl_braking_route_v3_pilot.sh`, `run_navrl_camera_cost_sweep.sh`, `run_navrl_contact_geometry.py`, `run_navrl_depth_noise_order.py`, `run_navrl_distractor_envelope.py`, `run_navrl_filter_grid.py`, `run_navrl_instance_adapter_offline.py`, `run_navrl_physical_target_braking_lower1p25_fresh.sh`, `run_navrl_physical_target_braking_v2_fresh.py`, `run_navrl_physical_target_braking_v2_fresh.sh`, `run_navrl_physical_target_recovery_v2_lower1p25_gate.sh`, `run_navrl_physical_target_speed_controller_calibration.py`, `run_navrl_physical_target_speed_controller_calibration_stage2.py`, `run_navrl_ref5in_active_search_geofence_eval.py`, `run_navrl_ref5in_camera_range_control.py`, `run_navrl_ref5in_cv_first_acquisition.py`, `run_navrl_ref5in_cv_heading_diagnostic.py`, `run_navrl_ref5in_cv_heading_near_open.py`, `run_navrl_ref5in_cv_heading_telemetry.py`, `run_navrl_ref5in_d1_eval.py`, `run_navrl_ref5in_detection_range_stage1.py`, `run_navrl_ref5in_detection_range_stage1_campaign.py`, `run_navrl_ref5in_mode_probe.py`, `run_navrl_ref5in_oob_exit_forensics.py`, `run_navrl_ref5in_outcome_diagnostic.py`, `run_navrl_ref5in_outcome_diagnostic.sh`, `run_navrl_ref5in_outcome_diagnostic_v2.py`, `run_navrl_ref5in_p2.sh`, `run_navrl_ref5in_reflection_audit.py`, `run_navrl_ref5in_sensor_fidelity.py`, `run_navrl_s1_shadow.py`, `run_navrl_sim2real_software_preflight.py`, `run_perception_candidate_producer.py`, `run_rc_replication_campaign.py`, `run_renderer_background_validation.py`, `run_renderer_characterization.py`, `run_renderer_urdf_smoke.py`, `run_renderer_validation.py`, `select_eth_ds5_alignment_frames.py`, `select_perception_association.py`, `select_perception_p7bc.py`, `summarize_navrl_corrected_nonoverlap_heldout.py`, `summarize_navrl_grid.py`, `summarize_navrl_v2_causal_1to3.py`, `summarize_navrl_v2_detector_robustness.py`, `summarize_navrl_v2_fixed_speed.py`, `summarize_navrl_v2_forgetting.py`, `summarize_navrl_v2_limit_audit.py`, `summarize_navrl_v2_riskcap.py`, `summarize_navrl_v2_riskcap_postadapt.py`, `summarize_navrl_v2_speed_governor.py`, `summarize_navrl_v2_stopcap_screen.py`, `summarize_s1_search_state.py`, `target_motion_replication.py`, `test_navrl_p3_math.py`, `test_navrl_p3_stage0.py`, `tile_nps_yolo_dataset.py`, `track_eth_ds5_drone.py`, `train_navrl_target_detector.py`, `train_navrl_target_detector_v2.py`, `train_perception_temporal.py`, `validate_envelope_v2_live.py`, `validate_gt_browser_tracking.js`, `validate_renderer_export.py`, `verify_eth_ds5_video.py`, `verify_navrl_braking_route_v3_gate.py`, `verify_navrl_corrected_nonoverlap_route_gate.py`, `verify_navrl_corrected_nonoverlap_route_gate_r2.py`, `verify_navrl_detector_noise_gate.py`, `verify_navrl_physical_target.py`, `verify_navrl_physical_target_braking.py`, `verify_navrl_physical_target_recovery_v2_gate.py`, `verify_navrl_physical_target_routed_simulator_gate.py`, `verify_navrl_physical_target_speed_envelope.py`, `verify_navrl_ref_platform.py`, `verify_nps_detfly_joint_dataset.py`, `verify_perception_candidates.py`, `verify_perception_streaming.py`, `verify_renderer_measurements.py`

## Subdirectories

- `actionhold_site/` (1 files)
- `archive/` (3 files)
- `audits/` (21 files)
- `b1r_site/` (1 files)
- `browser_validation/` (2 files)
- `renderer_validation/` (23 files)
- `sitl_s4/` (3 files)
- `staterec_site/` (1 files)
- `zeroaction_site/` (1 files)
