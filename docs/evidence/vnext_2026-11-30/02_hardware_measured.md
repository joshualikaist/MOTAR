# 02 — Real vehicle, sensors, compute, latency and data: evidence with status labels

- Collected 2026-11-30 (read-only; no edit, stage, commit, checkout, test or simulator in any repository).
- Worktree read: `/home/fair/workspaces/aerial_gym_ws/src/MOTAR-camonly-s2b`, branch `camonly/s2b`, HEAD `b2b2c64`.
- One external check: GitHub API compare of the ULog PX4 hash against PX4 release tags (row 4.1-F6).

## Status labels used here (never upgraded)

| Label | Used when |
| --- | --- |
| MEASURED | A machine-readable measurement record exists that we can read (CSV, JSON, npz, ULog-derived summary, PX4 parameter dump, recorded ROS message), together with its measurement conditions. |
| IMPLEMENTED | The value is in executable code or config (simulator, runtime, PX4 parameter set, vehicle-side contract YAML). It is a setting, not a measurement of the physical vehicle. |
| DECLARED | Stated by the user, the senior, the TA, the vehicle-side (Jetson) team's prose reports or user pastes, or equipment docs. **Vehicle-team numbers that the team calls "measured" but whose raw data never reached this workstation are DECLARED here.** The conditions they state are given in the notes column. |
| INFERRED | Derived from other data (photo reading, 1/hover-throttle, arithmetic of reported values). |
| UNKNOWN | Not found anywhere. |

Path aliases used in the source column:

| Alias | Path |
| --- | --- |
| `WT` | `/home/fair/workspaces/aerial_gym_ws/src/MOTAR-camonly-s2b` |
| `FD` | `WT/field_data/oakd_2026-11-26` (Git, commit 3e90a7d) |
| `FDi`, `FDo` | `FD/indoor_20261126`, `FD/outdoor_20261126` |
| `YAW` | `FDi/2026-11-25_yaw_limit_answer_to_training.md` (vehicle team, 11-25) |
| `DIFF` | `FDi/px4/2026-11-25_px4_reflash_param_diff.md` (vehicle team) |
| `FLT` | `FDo/flight/flight_20261126_report.txt` (vehicle team summary of ULogs 74-77) |
| `J23` | `~/motar_tmp/jetson_data_20261123/extracted/motar_jetson_to_training_20261123` |
| `CPT` | `J23/2026-11-23_camera_profile_tests.md` (vehicle team, 11-23) |
| `DYN` | `~/motar_tmp/jetson_data_20261123/dynamics.json` (our script `.../scripts/dynamics.py` on the local 2024-12 ULogs) |
| `J24` | `~/motar_tmp/jetson_inbox_20261124/motar_jetson_to_training_20261124` |
| `P4`, `P5`, `TRT`, `REQ`, `UPD`, `PRG`, `VC` | `J24/2026-11-23_phase4_report.md`, `J24/2026-11-23_phase5_report.md`, `J24/2026-11-24_phase6_trt.md`, `J24/2026-11-24_phase6_requests_to_training.md`, `J24/2026-11-24_training_update.md`, `J24/00_2026-11-24_progress_to_training.md`, `J24/policy_contract_ours.yaml` (vehicle-side contract) |
| `J28` | `~/motar_tmp/jetson_in_20261128/unz/motar_jetson_to_training_20261128_all/01_s3w_reply_to_training.md` |
| `VF` | `~/motar_tmp/cams1_20261123/vehicle_facts/README.md` (our record of the user's 11-23 pastes of the vehicle-side session) |
| `RULES` | `~/motar_tmp/cams2_design_20261123/RULES.md` (CAM-S2 design rules) |
| `R1P` | `~/motar_tmp/ros1_port_20261124/DESIGN.md` (DRAFT design, nothing implemented) |
| `DEC`, `WL` | `WT/docs/DECISIONS.md`, `WT/WORKLOG.md` |
| `MEM` | user auto-memory notes (pointers only; flagged wherever they are the only support) |

---

## 4.1 Vehicle

### A. Physical vehicle

| item | value | status | source | measurement conditions / notes |
| --- | --- | --- | --- | --- |
| Model / frame class | "250-class" quadrotor; frame make and model not recorded | DECLARED | DEC:478 (TA via user, 2026-11-18) | Frame brand/model UNKNOWN. "Generic 250 Racer" below is only a PX4 parameter preset. |
| PX4 airframe preset | SYS_AUTOSTART 4050 "Generic 250 Racer" (11-23 and 11-26 07:02 dumps); 4001 "Generic Quadcopter" in the 11-24 02:52 dump | IMPLEMENTED | `J23/px4_params_AFTER_rcl_change_20261123_204520.params`; `J24/px4_params_v1.17_20261124_025210.params`; `FDo/px4/px4_params_20261126_070248.params`; DIFF:22,98 | A parameter preset, not geometry. After the 11-25 reflash 4050 came back; 17 control params were then reset by hand to the 11-24 generic-quad values (DIFF:85-93). |
| Total (take-off) mass | 1.1 kg | DECLARED | DEC:428-431 (senior via user, 2026-11-08) | No weighing record or conditions anywhere. Battery inclusion: "included" per user 11-08 22:10 (**MEM only**, motar-real-vehicle-specs); "take-off weight 1.1 kg" re-confirmed 11-23 (VF:49-50, user paste, not in Git). DEC:440-441 still lists "whether 1.1 kg includes the battery" as OPEN. |
| Mass without battery and props | "roughly 600-700 g" | DECLARED | VF:41-42, 49-50 | User estimate; scale, date and configuration not recorded. |
| Battery | 4S; chemistry, capacity, mass UNKNOWN | IMPLEMENTED (BAT1_N_CELLS 4); voltage MEASURED | param dumps (BAT1_N_CELLS 4, BAT1_CAPACITY -1 in all three); DYN:60-63 (in-air 16.41 -> 14.24 V, log 04); VF:76 | Capacity not configured (BAT1_CAPACITY -1). MC_BAT_SCALE_EN 0 (VF:24). 11-26 ULogs 76/77: "Battery 1 disconnected", "Critical battery", "over voltage. Land now!" (FLT:71-74, 120-121), cause unexplained. Jetson shut down when external and battery power were both connected (P5:57). |
| Flight time | about 10 min | DECLARED | DEC:478 (TA) | Conditions UNKNOWN. |
| Motors | 4 x T-Motor Velox 2550KV | DECLARED | DEC:428-431; VF:47-48 (user re-confirmed 11-23) | Stator size UNKNOWN ("2306-class" is INFERRED, VF:51). No thrust-stand data (user 11-08, **MEM only**). |
| Propellers | 5x4.3x3 (5-inch, 3-blade) | DECLARED | DEC:431 | Brand UNKNOWN ("T5143S class" INFERRED, **MEM only**). |
| Motor layout / outline | adjacent motor centres ~165-170 mm, motor diagonal ~235-240 mm; width with props ~0.30 m; prop tip-to-tip diagonal ~0.36-0.37 m; stack top ~160-170 mm above table | INFERRED | VF:43-45; RULES:10 (R1) | Read from a photo with a ruler (~5.7-5.9 px/mm), +-1-2 cm perspective. Not taped, no CAD. |
| Propeller disk | 5-inch = 0.127 m diameter (spec) | DECLARED | DEC:431 | Prop clearance / swept envelope not measured. |
| PX4 rotor geometry | CA_ROTOR0 PX/PY 0.15/0.15 m (11-23); 1.0/1.0 normalised (11-24, 11-26) | IMPLEMENTED | param dumps above | Airframe defaults, not measured arm lengths. |
| Centre of mass | UNKNOWN | UNKNOWN | — | Never measured; the camera mount is only given "from the FC / vehicle centre". |
| Inertia | UNKNOWN | UNKNOWN | — | No measurement, no CAD. All inertia values below are simulator choices. |
| Target drone | "identical" to the own vehicle (same frame, ~0.30 m wide with props) | DECLARED | VF:52-53 (user, 11-23) | User 11-26 "same footprint, slightly lower": **MEM only**. Apparent frontal width at taped stops 0.165-0.222 m (box px x taped distance / 473.8, `FDo/drone_stop_frames/drone_boxes_measured.json`) — INFERRED; the simulator assumed 0.30 m (`sim_0p30m_width_px_624` field). |

### B. Measured flight data and dynamics

| item | value | status | source | measurement conditions / notes |
| --- | --- | --- | --- | --- |
| Hover throttle (2024-12-30) | `vehicle_thrust_setpoint` median 0.2872 (p5 0.2779, p95 0.293, n 12,534) in log 04; 0.2953 (p5 0.2853, p95 0.3126, n 6,389) in log 05 | MEASURED | DYN:54-59, 170-175; method `~/motar_tmp/jetson_data_20261123/scripts/dynamics.py:81-89`; ULogs `J23/px4_log_04_*.ulg`, `J23/px4_log_05_*.ulg` (local) | Airborne samples with \|vz\| < 0.15 m/s; POSCTL; log 04 54 s airborne, battery 16.41 -> 14.24 V. Old lab config (PX4 v1.14-era racer preset, THR_MDL_FAC probably 0.3: DIFF:36 "unconfirmed"). Vehicle mass/payload on that date UNKNOWN. HTE estimate stuck (VF:22). |
| Thrust-to-weight | ~3.5 (3.4-3.6) | INFERRED | VF:22-25; UPD:20-23; prereg `WT/docs/plans/prereg_camonly_s2a_2026-11-23.md:24` ("measured hover 0.287") | = 1 / hover throttle. Assumes normalised thrust proportional to force (THR_MDL_FAC 0.3 unverified), no battery scaling, 2024-12 payload. **MEM calls T/W "MEASURED" — not supported; it is INFERRED.** Earlier 4.0 (DEC:438-439) was also INFERRED from another motor's bench table. |
| Hover on the current FC config | UNKNOWN | UNKNOWN | FLT:63-158; `FDo/00_outdoor_KO.md:142`; J28:32-34 | 11-26 ULogs 76/77: "Takeoff detected" at 2.64 s / 3.47 s, roll up to 20.3 / 38.8 deg, battery errors, landed after ~4-6 s. No steady hover. THR_MDL_FAC is 0.0 since 11-24, so the 2024-12 throttle does not transfer (UPD:14, 22). |
| Closed-loop velocity / yaw response on the vehicle | UNKNOWN | UNKNOWN | VF:66-67; RULES:34, 62 | 2024-12 POSCTL setpoints track the state: tau not identifiable (fitted 0.04 s is an artefact). RULES R18 numbers (response starts 0.10 s later, settles 0.45 s later; yaw rise 0.28 vs 0.11 s) come from our PX4 v1.14.3 SITL, not the vehicle. "tau ~0.55 s + 0.1 s dead time" is a design choice. |
| Hover attitude (2024-12, log 04) | tilt mean 2.3, p95 5.7, max 13.7 deg; hover velocity sd ~0.05 m/s | MEASURED | DYN (`tilt_deg`, `hover_state_std`); VF:64-66 | POSCTL hover, VIO-fused, old config. |
| 2024-12 incident (log 05) | OFFBOARD body-rate command -> tilt 40-51 deg, vy 7.45 m/s, flip (151 deg), termination 37.56 s | MEASURED | `~/motar_tmp/jetson_data_20261123/incident_log05.txt`; VF:68-72 | Battery emergency before OFFBOARD. Not the current software. |
| Hand-held rotation rates achieved | outdoor in-place max 110.6 deg/s; walking turns up to 246.9 deg/s; indoor up to 197 deg/s | MEASURED | `FDo/yaw_stats.json`; `FDo/*/fc_imu_50hz.csv`; `FDi/00_analysis_KO.md:28-33` | PX4 gyro z, bias removed, 0.2 s mean (outdoor). Hand-held, props off; not flight dynamics. |

### C. PX4 control parameters now on the vehicle (11-26 07:02 dump)

| item | value | status | source | measurement conditions / notes |
| --- | --- | --- | --- | --- |
| Rate and tilt limits | MC_ROLLRATE_MAX / PITCHRATE_MAX 220, MC_YAWRATE_MAX 200 deg/s; MPC_TILTMAX_AIR 45 deg; MPC_MAN_TILT_MAX 35 deg | IMPLEMENTED | `FDo/px4/px4_params_20261126_070248.params`; DIFF:85-93 | 11-25 reflash had set 1600/1600/1000 deg/s; restored 11-25 19:10-19:15. "11-24 generic gains have never flown on this vehicle" (DIFF:102). |
| Attitude / rate gains, filters | MC_ROLL_P 4.0, MC_ROLLRATE_P 0.15, D 0.003, I 0.2; MC_YAW_P 2.8; IMU_GYRO_CUTOFF 40 Hz, IMU_DGYRO_CUTOFF 20 Hz | IMPLEMENTED | same dump; DIFF:87-92 | 11-23 (racer) values were 8.0 / 0.08 / 90 Hz. |
| Velocity loop | MPC_XY_VEL_P/I/D_ACC 1.8 / 0.4 / 0.2; MPC_XY_P 0.95; MPC_ACC_HOR 3; MPC_XY_VEL_MAX 12 m/s | IMPLEMENTED | same dump | Unchanged 11-23 -> 11-26. The simulator's Lee K_vel midpoint is 2.5 (below). |
| Thrust model | THR_MDL_FAC 0.0; MPC_THR_HOVER 0.25 (initial) with MPC_USE_HTE 1 | IMPLEMENTED | same dump; UPD:14-15 | 11-23: THR_MDL_FAC 0.3, MPC_THR_HOVER 0.5. |
| Offboard yaw-rate limit | only MC_YAWRATE_MAX (200 deg/s) applies; MPC_YAWRAUTO_MAX 60 deg/s does not act in offboard | DECLARED | YAW:6-9, 22-38 | Vehicle-team PX4 v1.17.0 source reading ("FROM_SOURCE"); SITL test NOT_MEASURED (YAW:72-76). The trained 60 / 90 deg/s cap must be enforced by our runtime. |
| Estimator | EKF2_EV_CTRL 11 (VIO pos/vel/yaw), EKF2_HGT_REF 3 (VIO height), EKF2_EV_DELAY 15 ms, EKF2_BARO_CTRL 1, EKF2_MAG_TYPE 5 (off), GPS off | IMPLEMENTED | same dump; DIFF:8-17, 71-80 | No GNSS at the sites (DEC:476-477). EV_DELAY was 10 ms on 11-23. |
| Motor outputs | AUX1-4, PWM_AUX_TIM0 -4 (DShot300); output order changed three times (11-23 / 11-24 / 11-25) | IMPLEMENTED; order check DECLARED | DIFF:38-50, 104-111; `FDi/00_analysis_KO.md:100` | Lab verified order/direction with a QGC motor test on 11-26 (DECLARED). |

### D. Simulator nominal used by the camera-only line (CAM-S2a / S2b-FT / S3-W)

| item | value | status | source | measurement conditions / notes |
| --- | --- | --- | --- | --- |
| Robot | `navrl_quad` only; the real-vehicle entry refuses any other robot | IMPLEMENTED | `WT/tools/realveh_entry.py:48, 113-116, 288-289` | `navrl_ref5in` is NOT used by this line. |
| Mass, geometry, collision | 0.25 kg total (base 0.225 + 4 x 0.00625); motors at (+-0.13, +-0.13) m = 0.184 m radius, 0.368 m motor diagonal; collision box 0.28 x 0.28 x 0.08 m | IMPLEMENTED | `WT/resources/robots/quad/quad_navrl_collide.urdf:18, 22, 57, 64`; `WT/aerial_gym/config/robot_config/base_quad_config.py:166-173`; `navrl_quad_config.py:21-27` | Real: ~1.1 kg, ~235-240 mm diagonal, ~0.30 x 0.30 x 0.17 m (RULES:37 R21 proposes 0.30 x 0.30 x 0.17; deferred per prereg s2a:33-36). |
| Inertia | base_link Ixx = Iyy 4.225e-4, Izz 8.45e-4 kg m^2 | IMPLEMENTED | `quad_navrl_collide.urdf:23` | Thrust is scaled so accelerations match a heavier vehicle; rotational dynamics stay navrl_quad's (`WT/aerial_gym/task/navrl_task/navrl_vehicle_rand.py:56-59` comment on CAM-K2 v2). |
| Thrust, T/W, motor lag | stock max_thrust 2 N/motor (T/W 3.262); run time: per-motor limit = 3.5 x m x g / 4, per-env delivered-thrust factor +-15 % (T/W 2.975-4.025), per-motor +-5 %, tau U[0.02, 0.04] s; thrust_to_torque 0.01 | IMPLEMENTED | `base_quad_config.py:178-191`; `navrl_vehicle_rand.py:9-31`; `WT/tools/camref_eval_run.py:176-178`; prereg s2a:24; prereg `WT/docs/plans/prereg_camonly_s2b_2026-11-24.md:149-150` | Nominal from the INFERRED T/W 3.5. thrust_to_torque is unidentified. |
| Controller | Lee velocity control, K_vel 2.0-3.0 (midpoint 2.5), K_rot 0.8-1.2 / 0.4-0.6, K_angvel 0.1-0.2, gain randomisation +-20 %; max tilt 45 deg; yaw-rate ceiling 1.0472 rad/s (S2b) and 1.5708 rad/s (S3-W) | IMPLEMENTED | `WT/aerial_gym/config/controller_config/lee_controller_config.py:20-43`; `lee_controller_config_navrl.py:14-37, 51, 74`; prereg s2a:25; `WT/docs/plans/prereg_camonly_s3w_2026-11-27.md:46` | No model of PX4's velocity loop (P_ACC 1.8) or its measured response. |
| Altitude, speed | 1.5 m flight altitude; 2.5 m/s per axis (FREE 2.5) | IMPLEMENTED | prereg s2a:27-29; prereg s2b:150-151 | |
| `navrl_ref5in` (not used here) | 1.20 kg (URDF 1.048 + 4 x 0.038), 220 mm diagonal, 9.6 N/motor (T/W 3.262), analytic inertia Ixx = Iyy 3.2226e-3, Izz 3.93e-3 | IMPLEMENTED (opt-in, other lineage) | `WT/aerial_gym/config/robot_config/navrl_ref5in_quad_config.py:4-24, 34, 47-51`; `WT/resources/robots/quad/quad_navrl_ref5in.urdf:64-65` | Docstring: "not flight-proven or CAD-validated". User 11-11 "the real vehicle is NOT ref5in": **MEM only**. |

### E. Flight controller hardware and firmware (1.14 vs 1.17 resolved by date)

| item | value | status | source | measurement conditions / notes |
| --- | --- | --- | --- | --- |
| FC hardware | Pixhawk 6C (`PX4_FMU_V6C`, board 56) | MEASURED (ULog header) | FLT:2, 36, 63, 112; P5:13; DIFF:105 | Read from the four 11-26 ULogs (local copies in `~/motar_tmp/jetson_in_20261127_outdoor/.../flight/`). |
| F1. 2026-11-18 | "PX4 about 1.14, exact version unknown" | DECLARED | DEC:474-475 (TA) | |
| F2. 2026-11-23 | v1.14.3, git `1dacb4cd`, flight software `010e03ff`; airframe 4050 | DECLARED | VF:9; YAW:55 | Vehicle-side file `px4_version_20261123.txt` is not on this workstation. |
| F3. 2026-11-24 ~03:00 KST | lab upgraded to v1.17.0, airframe 4001 | DECLARED | UPD:9-10; P5:47 | Param dump `J24/px4_params_v1.17_20261124_025210.params` (IMPLEMENTED values). `ver all` NOT_MEASURED; AUTOPILOT_VERSION unanswered (YAW:56-58). |
| F4. 2026-11-25 18:51 | FC reflashed; version not read; vehicle team: "probably the same v1.17.0" from 1,093 identical param names; airframe back to 4050 | INFERRED (by vehicle team) | DIFF:1-6 | |
| F5. ULogs 74-77 (file dates 2026-11-25T23:53 to 2026-11-26T00:00; clock basis UNKNOWN) | header `PX4 d6f12ad1c4` | MEASURED | FLT:2, 36, 63, 112 | |
| F6. Hash -> release | `d6f12ad1c4f70ad3230afd7d86e971421e02fef4` is **identical** to tag `v1.17.0` (0 ahead / 0 behind); rc1/rc2/beta1 are behind it | MEASURED (external check) | GitHub API compare, run 2026-11-30 by this session | Settles the question: the vehicle runs PX4 v1.17.0 release. |
| F7. Our SITL / ROS 2 runtime | PX4 v1.14.3 (px4_msgs binding, Gazebo SITL) | IMPLEMENTED | R1P:43, 97; MEM motar-sitl-transfer-status | SITL results are on a different PX4 major version than the vehicle. |

---

## 4.2 Sensors and compute

### A. Camera

| item | value | status | source | measurement conditions / notes |
| --- | --- | --- | --- | --- |
| Device | Luxonis OAK-D-PRO-FF (EEPROM product name) | DECLARED | VF:3; `FDo/00_outdoor_KO.md:54-55` | Vehicle side read the EEPROM on 11-23; no dump here. TA's 11-18 "probably OV9782 (Pro W)" was wrong (DEC:468-470 still records it as unconfirmed). MEM calls this "MEASURED". |
| Sensors | colour IMX378 (12 MP), stereo pair OV9282, IMU BNO086 | DECLARED | VF:3; P4:12 | Shutter type and focus mode of the vehicle driver not recorded. |
| Stereo baseline | 0.0751 m (0.07507) | DECLARED | P4:42; VF:30 | Factory EEPROM calibration. |
| RGB stream used ("setting D") | 624 x 468 from the 12 MP mode via ISP 2/13, 30 fps, auto exposure and AWB; topic `/oak/rgb/image_raw` bgr8 | DECLARED | `FDo/00_outdoor_KO.md:54, 62`; `FDi/00_analysis_KO.md:20`; VC:50-51 | Started with `1_start_all.sh setd` (vehicle repo, not seen). Exposure time NOT_MEASURED. |
| Depth stream used | stereo 400P mono pair -> depth aligned on device to the colour camera (CAM_A), 624 x 468 16UC1 mm, 0 = invalid; HIGH_ACCURACY, LR check on, subpixel on, confidence 240, median 5, extended disparity off; IR dot projector and flood off; topic `/oak/stereo/image_raw` | DECLARED | `FDo/00_outdoor_KO.md:55-61`; VF:28-30; VC:53-55 | |
| Rates | all image streams 30 Hz, IMU 400 Hz, 0 drops (setting D desk test) | DECLARED | CPT:9-15 | 20 s per setting, indoor desk, static. |
| Recorded pair rate | colour + depth pairs at 5 Hz, pair time skew max 0.2 ms | MEASURED (5 Hz: frames/duration in `stats.json`); skew DECLARED | `FD/*/*/stats.json` (`frames`, `duration_s`); `FDi/00_analysis_KO.md:22` | Hand-held, props off. |
| Frame the depth is aligned to | `oak_rgb_camera_optical_frame`; depth camera_info K = RGB K | MEASURED (recorded camera_info) | `FDi/camera_info/D_rgb43_624_align_*_camera_info.yaml:6-13`; `FDo/camera_info/*.yaml:1-8` | Geometric accuracy of the on-device alignment: UNKNOWN (CPT:34; VC:66 "ASSUMPTION"). |
| Driver-published intrinsics | fx 500.466, fy 500.260, cx 309.340, cy 247.605 @ 624 x 468; RGB D rational_polynomial (8 coeffs: -1.4495, -21.51, 1.1e-4, -3.4e-4, 62.83, -1.584, -20.68, 61.34); depth D = 0 | MEASURED (recorded message content) | same yaml:10-13 | Vehicle side: this fx is WRONG in the 4:3 mode (4K-crop calibration rescaled), implying 63.9 x 50.1 deg (CPT:29-32). |
| Corrected intrinsics | fx = fy = 473.8, cx 309.5, cy 246.7 @ 624 x 468 -> 66.7 x 52.6 deg (up 27.5, down 24.9 deg) | DECLARED | CPT:29-33; REQ:27; `FDo/00_outdoor_KO.md:63` | Method: feature-matching scale 0.4615 vs the 16:9 image, agrees with the full-sensor calculation "within a few px". No calibration file or data here. Whether the 624 x 468 image is undistorted: UNKNOWN (`FDo/00_outdoor_KO.md:63`); runtime treats it as a pinhole (VC:65 ASSUMPTION). These values are IMPLEMENTED in the vehicle contract (VC:58-63) and in training (66.7 x 52.6 deg, prereg s2a:22). |
| Effective RGB FOV | 66.7 x 52.6 deg | DECLARED (derived by vehicle team from fx 473.8) | CPT:22, 31 | Not independently checked here. |
| Effective depth valid region | same grid as RGB; rows 0-18 ~100 % invalid in every frame, 50 % crossing near rows 22-23 of 468; right edge more invalid than left (scene-dependent bands: right 0-83 px, left 0-51 px) | MEASURED | `FD/*/*/stats.json` (`row_invalid_profile`, `grid_invalid_9x13`); `FDi/00_analysis_KO.md:66-77`; J28:22-27; RULES:72 | 4,685 frames (1,984 indoor in 6 scenes + 2,701 outdoor in 8 scenes), hand-held at ~1.5 m (ESTIMATED), props off; recomputed by `WT/tools/field_data_check.py` from `masks.npz`. |
| Older 400p profile (pre-setting D) | depth 640 x 400 on the rectified right mono, fx 398.10 -> 77.6 x 53.3 deg; colour 1280 x 720 fx 1026.6 -> 63.9 x 38.7 deg | DECLARED | VF:4-5 | Still the VIO's mono resolution. D-2026-11-06-1 had said 80 x 55 deg stereo (DEC:403-405). |
| Depth range properties | MinZ 0.315 m (extended disparity off); f x B 29.88 px m; resolution 0.105 m @ 5 m, 0.42 m @ 10 m; false far values up to 59.8 m | DECLARED | VF:6-7, 18, 30; `FDi/00_analysis_KO.md:64` | Indoor static, 400p profile; earlier recordings cable-contaminated. Simulator uses f x B 29.88, MinZ 0.315, MaxZ 20 m (prereg s2a:23; IMPLEMENTED). |
| Depth failure modes (measured) | invalid median 6.2-36.9 % per scene, 64-95 % of invalid pixels in blobs > 1,000 px; grey wall at ~1 m: 69 % invalid and 51 % of valid pixels > 20 % wrong; outdoor sky: 76.9 % of sky pixels carry a fake depth, median 12.58 m; thin target drone seen through (taped 2 / 3 / 5 m -> in-box median 2.69 / 4.6 / 7.24 m) | MEASURED (masks/stats) and DECLARED (wall, sky, box numbers computed by the vehicle team from raw frames) | `FDi/summary.txt`, `FDo/summary.txt`; `FDi/00_analysis_KO.md:79-85`; `FDo/sky_false_wall_stats.json`; `FDo/drone_stop_frames/drone_boxes_measured.json` | Hand-held, 11-26 indoor lab and outdoor pine park 16:07-16:35 KST, clear sky, late-afternoon sun; exposure not recorded. |

### B. Extrinsics, VIO, stream sharing

| item | value | status | source | measurement conditions / notes |
| --- | --- | --- | --- | --- |
| Camera-to-body (FC) extrinsics | body FLU (0.075, 0, 0.025) m, rpy (0, 0, 0) | DECLARED (photo estimate, "not a calibration") | P5:43, 48; VC:72-74 (PROVISIONAL) | TA nominal: 8 cm forward, 3 cm up, level (DEC:471). PHASE 3 accelerometer suggested ~2.5 deg pitch, unresolved (VC:74; REQ:27). PX4 EV_POS kept 0 (bridge applies the offset). |
| Training camera pose | mount [0.08, 0, 0.03] m, level camera that follows yaw only (body tilt not rendered) | IMPLEMENTED | `WT/tools/camera_policy_contract_cams2.py:9-10`; prereg s2a:22; WL 2026-11-29 entry ("S3-W renders its camera with the yaw-only vehicle quaternion") | CAM-K2-era contract used [0.10, 0, 0.03] (VC:33). The flight runtime reprojects the body-fixed OAK-D into this level camera. |
| Camera-IMU (OAK) extrinsics | EEPROM stereo calibration + IMU URDF design value; static tilt difference 0.3-1.2 deg | DECLARED | P4:15, 47 | No Kalibr-type calibration. IMU accel x bias ~0.28 m/s^2 (P4:46). |
| VIO | OpenVINS (container `vins:latest`, commit 17b73cf; "OpenVINS 2.7" in the paste), stereo mono OV9282 640 x 400 at 30 Hz + BNO086 at 400 Hz, IR off, no colour | DECLARED | P4:9-12; VF:32 | Config `src/motar_vio_bridge/config/openvins_oakd_raw400/` on the vehicle only. Online extrinsic calibration OFF (it shrank distances by 25 %, P4:42). |
| VIO quality (reports) | loop 2.56 m: 2.1-2.6 cm error; static drift 1.3 cm / 10 min; indoor hand-held rotation to 197 deg/s without break; walk 37 m: 0.25 m (~0.7 %); two divergences 3-4 min after start (11-26 03:50, 04:29); outdoor: jumps of 0.73 m and 1.19 m during slow rotation (~31 deg/s); outdoor walk 95.8 m: return error 0.20 / 0.37 m | DECLARED; outdoor tracks MEASURED in `vio_10hz.csv` | P4:23-31; UPD:36-48; `FDi/00_analysis_KO.md:26-51`; `FDo/00_outdoor_KO.md:7-10, 124-138` | All hand-held or props-off. VIO with props spinning in flight: UNKNOWN. Outdoor PX4 pose unusable (bridge in HOLD_RESET; `FDo/00_outdoor_KO.md:49`). |
| Driver / stream sharing | one ROS 1 `depthai_ros_driver` (2.10.3, depthai-core 2.28.0) owns the OAK-D and publishes colour, aligned depth, the mono pair and IMU; OpenVINS and the policy node subscribe to it; one DepthAI host connection per device | DECLARED | VF:28; DEC:500-507; R1P:47, 97-113 | Setting D (12 MP mode) slows every stream, including the VIO mono (15 -> 43 ms) and IMU p99 (26 -> 38 ms) (CPT:9-16, 22-25). VIO load under setting D was not tested on 11-23 (CPT:36-39). |

### C. Compute and links

| item | value | status | source | measurement conditions / notes |
| --- | --- | --- | --- | --- |
| Companion | Jetson Orin NX (reported RAM 15.5 GB -> 16 GB variant INFERRED) | DECLARED | DEC:472-473 (TA); VF:13-14 | Module SKU not read out. |
| JetPack / OS | JetPack 5.1.3 (L4T R35.5.0), Ubuntu 20.04, Python 3.8.10, CUDA 11.4, cuDNN 8.6, TensorRT 8.5.2.2 | DECLARED | VF:13, 37; TRT:123 | No `jetson_release` output here. |
| ROS / MAVROS | ROS 1 Noetic, MAVROS 1.20; ROS 2 Humble not supported on 20.04; FC uXRCE-DDS off | DECLARED; UXRCE_DDS_CFG 0 IMPLEMENTED | VF:37; REQ:35; param dumps | Our ROS 1 port design is a DRAFT (R1P:3-4). |
| ML runtime | container `irl`: PyTorch 2.0.0a0+nv23.02, ONNX 1.13; rl_games 1.6.5 wheel on PYTHONPATH; plan: TensorRT FP32 with TF32 off | DECLARED | TRT:14-26, 45; PRG:39 | Loading a torch-2.4.1 checkpoint under torch 2.0: NOT_TESTED (R1P:168-170). |
| DepthAI | `depthai_ros_driver` 2.10.3 / depthai-core 2.28.0 | DECLARED | VF:28 | Our own recorder targets aarch64 depthai 2.29.0.0 (`~/motar_tmp/oakd_recorder_20261118/UNIT_C_r1.md:125`), not the vehicle driver. |
| PX4 <-> companion link | USB to the FMU-v6C | DECLARED | P5:13; J28:18 | No serial/ethernet link reported. TELEM1 (MAV_0_CONFIG 101, 57600 baud) is the radio for QGC (IMPLEMENTED; DIFF:49). |
| MAVROS plugins | sys_status, sys_time (TIMESYNC), odom, local_position, imu only; no setpoint plugin, so no command path to PX4 | DECLARED | P5:14-15; YAW:63 | |
| Topic rates | VIO bridge -> MAVROS 30 Hz; `/mavros/local_position/odom` ~50 Hz; `/mavros/imu/data` ~200 Hz; EV fused at 22.9 Hz in the 2024-12 log | DECLARED (bags not here); 22.9 Hz MEASURED | P5:11; VC:78-79; DYN:68 | Recorded `fc_imu_50hz.csv` median dt 21 ms and `px4_pose_10hz.csv` median dt 128 ms (MEASURED from the CSVs; downsampled exports, not driver rates). |
| Planned command interface | `/mavros/setpoint_raw/local` PositionTarget, FRAME_LOCAL_NED, type_mask 1507 (vx, vy, z = 1.5 m, yaw_rate), gateway at 20 Hz | DECLARED (design only) | YAW:64-67; R1P:25, 139 | Not implemented, not bench-tested. |

---

## 4.3 Latency

No raw latency data reached this workstation (`~/motar_tmp/jetson_in_20261127_latency/` is empty). Every on-vehicle number
below is the vehicle team's report (DECLARED). Stage numbers come from different days and software versions; percentiles are not additive.

| stage | value | status | source | reference timestamps / method / samples / unit / distribution |
| --- | --- | --- | --- | --- |
| Exposure / sensor integration | UNKNOWN | UNKNOWN | YAW:92-95; `FDi/00_analysis_KO.md:96`; `FDo/00_outdoor_KO.md:62` | Auto exposure; the ROS driver does not publish per-frame exposure. |
| Capture -> Orin arrival, setting D (on-device ISP, stereo, alignment and USB) | depth 77, colour 73, mono 43 ms; IMU p50 / p99 18.2 / 37.8 ms | DECLARED | CPT:3-7, 15 | Reference: device capture time (depthai, mapped to host clock) -> arrival in an Orin ROS node. 20 s per setting (~600 frames at 30 Hz, count not stated). Image columns give one number each (p50 per the header); no tails. Indoor desk, static, VIO not running. |
| Same, older 400p profile | depth 34.7, colour 38.8, mono 15.5 ms; IMU 15.5 / 26.3 ms (table) — another paste: depth 35.5/39.7, mono 16.0/17.6, colour 41.7/43.6, IMU 15.7/26.5 ms (p50/p99) | DECLARED | CPT:11; VF:8 | Two sessions disagree by up to 3 ms (colour). |
| Capture -> arrival, live (11-26/27) | ~74 ms | DECLARED | WL:27368 | Shadow mode, v2 CUDA runtime; no distribution given. |
| Capture -> compute start | p5 72.9 / p50 76.5 / p95 107.3 ms | DECLARED | WL:27368 | Includes waiting for the 10 Hz tick against 30 Hz frames. Vehicle side plans to align the tick (expected p95 -30 ms; an expectation). |
| Preprocessing: reprojection to the level camera | live v1 CPU 207 ms (88 % of a step, 11-26); live v2 CUDA 39.3 / 43.4 ms (p50/p95); Orin bench median/p95 v1 CPU 140/143-150/153, v2 CPU 90/92-101/104, v2 CUDA 33.4/38.5-33.8/40.1 ms | DECLARED | WL:27316, 27364, 27366 | Bench: 3 golden cases (level, pitch 2.5, roll 10) x 60 reps (`~/motar_tmp/latency_20261126/handoff_v2/README.md`); CUDA first call 49.5 s cold cache, 1.47 s warm (WL:27367). CAM-K2 runtime full-res z-buffer: 80-185 ms (PRG:54). |
| Compute start -> result (whole step: reprojection + perception + actor) | p50 / p95 69.1 / 74.3 ms | DECLARED | WL:27364 | v2 CUDA, torch 1 thread. Perception-only and actor-only shares in this run: not split. |
| Inference (actor only) | TensorRT FP32: p50 2.7-3.0 / p99 3.4-4.7 ms at 10 Hz spacing (0.8-0.9 ms back-to-back); trtexec GPU p50 0.81 / p99 0.93 ms; torch CPU 1 thread p50 8.8 / p99 11.7 ms; actor p50 6.0 ms (1 thread) vs 10.9 ms (default) | DECLARED | TRT:22-26, 112-122; VC:129 | Synthetic random weights of the CAM-K2 v3 actor (898 -> 4), batch 1; trtexec 3,000 runs; load average 2-8. Not the S2b / S3-W checkpoints. |
| End-to-end capture -> result (proposal published) | p50 153.7 / p95 185.2 / p99 192.5 / p99.9 212.2 / max 366.4 ms; 2 of 12,010 steps > 0.25 s; 20-min window p95 184.4-185.7 ms | DECLARED (NOT_VERIFIED against raw) | WL:27362-27365; J28:17 | Live shadow mode (no PX4 command), 1,200 s, 11,992 steps, 10.00 Hz, v2 CUDA projection, torch 1 thread, CPU 37 %, GPU 21 %, remote desktop connected. Reference: image capture stamp -> result. Scene and motion not stated. |
| Earlier end-to-end values | v1 CPU p50/p95 337/358 ms (898/1095 with 8 threads); step-1 CPU 266/286 ms; CAM-K2 runtime at 208 x 156: 115-190 ms, on-time share 77 % at low load and 1-25 % under desktop load | DECLARED | WL:27316, 27365; PRG:54-58; YAW:85 | Superseded software. |
| Command transport (publish -> MAVROS -> PX4) | UNKNOWN | UNKNOWN | YAW:87; `FDi/00_analysis_KO.md:95` | No command path exists. Link-level proxies only: MAVROS TIMESYNC RTT p50 2.5 ms (P5:29, 11-23, v1.14.3); "Jetson <-> PX4 USB round trip p50 4.7 ms" (J28:18, method not stated). |
| Control response (PX4 -> vehicle motion) | UNKNOWN | UNKNOWN | see 4.1-B | Neither the velocity loop nor the yaw loop has been measured on v1.17.0. |
| VIO / estimator path | OpenVINS odomimu p50 / p99 / max 16.1 / 40.8 / 85.3 ms (373 Hz, 897 gaps, max 43 ms); poseimu 62.4 / 101.9 / 132.9 ms; bridge age p50 19.4 / p95 21.7 / max 58.5 ms (v1.14), p50 14.6 ms (v1.17); VIO yaw-rate vs FC gyro lag -3 ms (v1.14) and -7 ms (v1.17); PX4-side EV timestamp - sample p50 / p99 6.9 / 25.4 ms (2024-12 log 04) | DECLARED; last item MEASURED | P4:33-39; P5:27, 42, 50-52; DYN:69-72 | P4: 60 s hand-held, capture -> Orin. Bridge: ~2,800 samples, 9 late (> 60 ms). Cross-correlation of rates. |
| Simulator latency model | action delay k ~ U{1, 2} control steps of 0.1 s per episode; runtime refuses capture age >= 0.25 s (implied k > 2); capture-age bound 0.35 s | IMPLEMENTED | `WT/tools/camera_policy_contract_cams2.py:17, 35-38`; prereg s2a:26; prereg s3w:32-33 | Vehicle team plans `--previous-action-delay-steps 2` from p50 ~0.16 s (J28:16-19); the S3-W handoff suggests 1 or 2. |

What the end-to-end number does not include: exposure, command transport, PX4 response. Stage medians (arrival ~74, compute
start 76.5, step 69.1) do not add up exactly to the 153.7 ms end-to-end median; the remainder is not explained in any report
(INFERRED observation, not a spec).

---

## 4.4 Data availability

| item | value | status | source | notes |
| --- | --- | --- | --- | --- |
| Raw RGB-D in Git | **No.** Git has only invalid-depth masks (`masks.npz`, every frame at 5 Hz, 14 scenes, 4,685 frames, 624 x 468, bit-packed) | MEASURED (inventory) | `FD/README.md:41-46`; `FD/EXCLUDED.json` (111 entries, SHA-256 only, no sizes) | Excluded: 8 `raw_pairs.npz`, 84 drone-stop images, 4 ULogs, 14 colour panels, 1 figure. |
| Raw RGB-D outside Git (local) | 8 `raw_pairs.npz`, 239 colour + depth pairs (rgb uint8 [N,468,624,3], depth_mm uint16, sky mask), 144.9 MB total (11.3-22.5 MB each); 84 drone-stop rgb jpg + 16-bit depth png (13 MB) | MEASURED (inventory) | `~/motar_tmp/jetson_in_20261127_outdoor/motar_jetson_to_training_20261126_outdoor/*/raw_pairs.npz`, `.../drone_stop_frames/`; frame lists in `FDo/*/raw_pairs_index.json` | Outdoor only, selected frames (taped stops first, then sky + near object). No indoor raw frames anywhere here. Also in `~/motar_tmp/jetson_in_20261128/motar_jetson_to_training_20261128_all.zip` (170 MB). |
| Rosbags / mcap | **none on this workstation** | MEASURED (inventory: no `*.bag`, `*.mcap`, `*.db3` under `~/motar_tmp`) | `find` 2026-11-30 | On the Jetson only: 11-26 indoor bags ~1.6 GB in `~/motar_ws/data/handheld/20261126/` (`FDi/00_analysis_KO.md:5-7`); outdoor bags kept on the Jetson (`FDo/00_outdoor_KO.md:4`); PHASE 4/5 bags (`vio1_loop`, `p5_frame_check(_v117).bag`, `static10min.bag`, `pilot_test_*.bag`, `vibration_test_034228.bag`) on the Jetson (P4:20-21; P5:17, 45, 48, 69, 72). |
| PX4 ULogs | 2024-12-30 logs 04 (7.8 MB) and 05 (5.7 MB); 11-26 logs 74-77 (0.58-1.57 MB) | MEASURED (inventory) | `J23/px4_log_0{4,5}_*.ulg`; `~/motar_tmp/jetson_in_20261127_outdoor/.../flight/px4_log_7{4..7}_*.ulg` | 74-77 not in Git; text summary FLT in Git. No ULog of a real hover on the current config exists. |
| PX4 parameter dumps | 11-23 before/after RC-loss change; 11-24 v1.17; 11-26 05:35 and 07:02 (Git) | MEASURED (files) | `J23/*.params`; `J24/px4_params_v1.17_*.params`; `FDi/px4/`, `FDo/px4/` + `param_changes.log` | MAVROS full CSV dumps. |
| Calibration files | only the driver camera_info YAMLs (wrong fx for setting D) | MEASURED (files) | `FDi/camera_info/`, `FDo/camera_info/` | The corrected intrinsics exist only as numbers in reports. Not here: OAK EEPROM dump, `body_T_cam_provisional_20261123.yaml`, OpenVINS config, `imu_noise.json`, any camera-IMU or camera-body calibration. |
| Summary statistics | per scene `stats.json` (invalid share mean/median/p95, 468-row profile, 9 x 13 grid, blob sizes, valid-depth histogram, centre 80 x 80 per second), `summary.txt`, `yaw_stats.json`, `stops_analysis.json`, `sky_false_wall_stats.json`, `drone_boxes_*.json`, `scene_descriptions.json`, `sky_scan_analysis.json`, `frame_bins.npz` + `frames.json`; `DYN` (2024-12 hover) | MEASURED (files) | `FD/**`; DYN | Blob, histogram and centre statistics need raw frames to re-derive (`WT/tools/field_data_check.py:13-16`). |
| Time series in Git | per outdoor scene `vio_10hz.csv` (OpenVINS odomimu), `fc_imu_50hz.csv` (`/mavros/imu/data`, FLU), `px4_pose_10hz.csv` (unusable outdoors); indoor `px4_pose_10hz.csv` for rotate/walk | MEASURED (files) | `FDo/*/`, `FDi/044318_rotate/`, `FDi/050447_walk/` | Time base: seconds from the scene's first PX4 IMU message (`FDo/00_outdoor_KO.md:36-37`). |
| Analysis scripts | `WT/tools/field_data_check.py` (integrity, masks, scan re-run); `FD/outdoor_scan_analysis_20261127/scripts/*.py` (needs `raw_pairs.npz` and the runtime sources in `source_sha256.txt`); `~/motar_tmp/jetson_data_20261123/scripts/{dynamics,incident,incident2,inventory}.py` | IMPLEMENTED | as listed | Vehicle-side tools (`handheld_depth_analysis.py`, `outdoor_raw_pairs.py`, `outdoor_yaw_stats.py`, `bag_logs_export.py`, `outdoor_scene_analysis.py`) are on the Jetson only. |
| Manifests (paths / hashes only) | `FD/SHA256SUMS` (128 files), `VEHICLE_TEAM_SHA256SUMS` (indoor, outdoor), `FD/EXCLUDED.json`, `outdoor_scan_analysis_20261127/source_sha256.txt`, `drone_stop_frames/*_index.json`, `raw_pairs_index.json` | MEASURED (files) | `FD/` | |
| Latency raw data | none | UNKNOWN (never transferred) | WL:27363 ("no raw files transferred"); empty `~/motar_tmp/jetson_in_20261127_latency/` | |

### Analyses possible from summaries alone (Git and local summaries)

- Invalid-depth rates, row and column structure, the fixed top band and blob statistics by scene; resampling the measured masks into training (as CAM-S3 does).
- Obstacle-scan replay results already binned (`frame_bins.npz`): sky phantoms and ground false positives by assumed camera height.
- Hand-held VIO behaviour: drift, jumps and VIO-vs-gyro yaw comparison (`vio_10hz.csv`, `fc_imu_50hz.csv`, `yaw_stats.json`).
- Achievable rotation rates under hand-held motion; PX4 parameter diffs across 11-23 / 11-24 / 11-26.
- 2024-12 hover throttle and its INFERRED T/W (old configuration only).
- Latency budget arithmetic on the reported (DECLARED) percentiles only.

### Analyses that need raw data (not on this workstation unless noted)

- Depth error against taped distances, sky fake-depth values, wall striping and thin-object see-through: need raw depth (outdoor subset local as `raw_pairs.npz`; indoor raw only in Jetson bags).
- Any target-detector work on real colour images (local outdoor subset: 239 pairs + 84 drone-stop images; full video only in bags).
- Intrinsics re-calibration, distortion check of the 624 x 468 output, depth-to-colour alignment accuracy, camera-to-body extrinsics: need checkerboard/feature data or EEPROM dump; none here.
- Per-frame exposure / motion blur: never recorded.
- Stage-split latency distributions, tails and their correlation with load: need the vehicle's per-step logs; none transferred.
- PX4 velocity / yaw step response, hover thrust on v1.17.0, vibration effect on VIO: need a manual hover flight with ULog + MAVROS bag; none exists.

---

## Inconsistencies found

1. PX4 version: TA "about 1.14" (11-18) -> v1.14.3 (11-23) -> v1.17.0 (11-24) -> reflash 11-25 version unread -> ULog hash = v1.17.0 release (checked 11-30). Our SITL, the ROS 2 px4_msgs binding and parts of R1P still say v1.14.3.
2. Airframe preset flip-flops 4050 -> 4001 -> 4050; the generic gains now set by hand have never flown on this vehicle (DIFF:102).
3. T/W 3.5 is called "MEASURED" in MEM and "measured hover 0.287" in prereg s2a:24, but it is 1/throttle from a 2024-12 log under THR_MDL_FAC 0.3 with an unknown payload; THR_MDL_FAC is 0.0 now.
4. Mass 1.1 kg "incl. battery" is supported by MEM and VF only; DEC:440-441 still has it open. No weighing record.
5. Simulator vehicle is 0.25 kg / 0.368 m motor diagonal / Lee K_vel 2.5 with thrust rescaled; real is ~1.1 kg / ~0.24 m diagonal / PX4 P_ACC 1.8; inertia and response are unmodelled on both sides.
6. Intrinsics: driver camera_info fx 500.47 (in Git) vs vehicle-side 473.8 (prose only, no calibration file); distortion status unknown.
7. Camera pitch: photo 0 deg vs PHASE 3 ~2.5 deg, unresolved; training camera is level and yaw-only while the real camera is body-fixed.
8. Mount: TA 8 cm / 3 cm, vehicle bridge 7.5 / 2.5 cm (photo), training 8 / 3 cm (CAM-S2+), earlier contract 10 / 3 cm.
9. Logs 74-77: the vehicle team calls them "short ground tests, not take-off flights" (J28:32), while FLT shows "Takeoff detected", roll to 38.8 deg and battery errors, and `FDo/00_outdoor_KO.md:142` says "the first manual flight failed during take-off".
10. "No earlier flight logs exist" (DEC:504, user 11-18) vs the 2024-12-30 ULogs 04/05 delivered on 11-23.
11. Target size: sim 0.30 m vs measured apparent frontal width 0.165-0.222 m; depth on the target reads 35-50 % too far (see-through).
12. File names say `fc_imu_50hz` and `px4_pose_10hz`, but median sample intervals are 21 ms and 128 ms.
13. Capture-to-arrival is reported as 77 ms (11-23 desk) and ~74 ms (11-27 live), 35-42 ms in the older 400p profile; VF:8 and CPT:11 disagree by up to 3 ms for the same 400p profile.
