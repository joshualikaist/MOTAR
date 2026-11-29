# 04 — Simulation / flight-software inventory and recorded throughput (read-only, 2026-11-30)

Scope: what is installed on this workstation, what SITL work exists, what Isaac Gym throughput was recorded for the
camera-only line, what bridges exist, and what a short Gazebo benchmark would have to measure. Nothing was launched:
no Gazebo, PX4, Isaac Gym, training, evaluation, GPU job or test suite. No repository file was edited.

Labels: **MEASURED** = a command run today, or a number in a run record. **IMPLEMENTED** = code or a build exists.
**DECLARED** = stated in a document but not checked here. **INFERRED** = derived by me from MEASURED numbers or
from absence. **UNKNOWN** = not found.

Paths: `S2B` = `/home/fair/workspaces/aerial_gym_ws/src/MOTAR-camonly-s2b` (branch `camonly/s2b`, HEAD `b2b2c64`),
`SITL` = `S2B/docs/evidence/sitl_2026-11-05`, `TMP` = `/home/fair/motar_tmp`,
`PX4` = `/home/fair/workspaces/px4_ws/PX4-Autopilot`, `SGC` = `PX4/Tools/simulation/gazebo-classic/sitl_gazebo-classic`.

---

## 1. Installed versions

| Item | Command | Output | Label |
| --- | --- | --- | --- |
| OS | `cat /etc/os-release` | `Ubuntu 20.04.6 LTS (Focal Fossa)`; kernel `5.15.0-139-generic` (`uname -r`) | MEASURED |
| CPU / RAM | `lscpu`, `free -g` | 13th Gen Intel i7-13700K, 24 logical CPUs (online 0-23, `/sys/.../cpu/offline` empty today); 31 GiB RAM | MEASURED |
| CPU hazard | workspace memory note | cpu4/5 had MCE/segfaults from 2026-10-28; re-enabled on 2026-11-02 | DECLARED |
| Disk | `df -h /` | 117 G, 107 G used, **3.6 G free (97 %)** | MEASURED |
| GPU / driver | `nvidia-smi` | RTX 3070, 8192 MiB, driver **570.133.07**, driver CUDA 12.8; 579 MiB used at idle today (display, RustDesk) | MEASURED |
| System CUDA toolkit | `ls -d /usr/local/cuda*` | `/usr/local/cuda-11.7`; `nvcc` not on PATH | MEASURED |
| Gazebo Classic | `gazebo --version` | `Gazebo multi-robot simulator, version 11.15.1`; dpkg `gazebo11 11.15.1-1~focal`, `libgazebo11(-dev)`, `gazebo11-plugin-base`; `/usr/bin/gz` belongs to `gazebo11` (`dpkg -S`) | MEASURED |
| `gz --version` | `gz --version` | `Invalid arguments` (this is Gazebo Classic's `gz` tool, which has no `--version`) | MEASURED |
| gz-sim / Ignition Gazebo | `ign gazebo --versions`, `ign --commands` | Only `ignition-tools 1.5.0`. `ign` lists topic/service/fuel/msg/log/sdf commands and **no `gazebo` command**. The Ignition libraries present (common3 3.17.1, math6 6.17.0, msgs5 5.11.1, transport8 8.5.1, fuel-tools4 4.9.2, sdformat9 9.10.1) are Gazebo 11 dependencies. **No gz-sim / ign-gazebo installed.** | MEASURED |
| PX4-Autopilot | `find /home/fair -maxdepth 4 -name 'PX4-Autopilot*'`; `git -C PX4 describe --tags` | One checkout, `/home/fair/workspaces/px4_ws/PX4-Autopilot`: **`v1.14.3`** (`1dacb4cdef2d…`). Local changes: airframes 10090 `navrl_quad`, 10091 `navrl_iris`, 10092 `navrl_quad_s4` + CMake registration; untracked models `navrl_iris`, `navrl_quad`, `navrl_quad_s4` and worlds `motar_dbg_{iters100,step1ms,step2ms,worldsolver}.world` in `SGC` (submodule at `2e3ed9b`) | MEASURED |
| PX4 SITL build | `ls PX4/build/px4_sitl_default/bin/px4` | Built 2026-11-05 01:19; `build_sitl.log` ends `exit3=0` | MEASURED |
| PX4 on the real vehicle | `S2B/field_data/oakd_2026-11-26/indoor_20261126/px4/2026-11-25_px4_reflash_param_diff.md:3-6` | 11-24 parameter file is v1.17.0. After the reflash the version could not be read ("probably the same v1.17.0" [추정]). **Not the same as the v1.14.3 SITL checkout.** | DECLARED |
| ROS 1 / ROS 2 | `ls /opt/ros`; `rosversion -d`; `printenv \| grep ROS`; `dpkg -l \| grep ros-` | `/opt/ros` absent; `rosversion` not found; no ROS variables; no `ros-*` packages. `rclpy`, `rospy`, `px4_msgs`, `mavros_msgs` not importable in the `px4` or `aerialgym` env | MEASURED (none installed) |
| MAVROS / px4_msgs / XRCE agent | `find /home/fair -maxdepth 5 -name px4_msgs -o -name mavros …`; `which MicroXRCEAgent` | Nothing found | MEASURED (absent) |
| Docker | `which docker` | `docker: command not found` | MEASURED |
| MAVLink clients | `pip list` in conda env `px4` (Python 3.8.20) | `pymavlink 2.4.50`, `mavsdk 4.1.0`, `empy 3.3.4`, `kconfiglib 14.1.0`, `Jinja2 3.1.6` | MEASURED |
| DepthAI SDK | `pip list` in `/home/fair/venvs/oakd-depthai-2.29` | `depthai 2.29.0.0` (only in that venv) | MEASURED |
| Isaac Gym | `/home/fair/isaacgym/python/setup.py:32`; `pip show isaacgym` | `version='1.0.preview4'`; pip reports `1.0rc4` from `/home/fair/isaacgym/python` (**Preview 4**) | MEASURED |
| torch / CUDA (aerialgym env) | `PYTHONNOUSERSITE=1 CUDA_VISIBLE_DEVICES="" …/envs/aerialgym/bin/python -c 'import torch…'` | Python 3.8.20, `torch 2.4.1+cu121`, `torch.version.cuda 12.1`, cuDNN 90100 | MEASURED |
| Other aerialgym packages | `pip list` | `aerial_gym 2.0.0` (editable, main checkout), `rl-games 1.6.5`, `warp-lang 1.0.0`, `numpy 1.23.0` | MEASURED |
| Gazebo Classic support status | external knowledge, not checked on this host | Gazebo Classic 11 reached end of life in January 2025. Current gz-sim releases and ROS 2 Humble target Ubuntu 22.04, not 20.04. | INFERRED (external) |

## 2. SITL work already done (PX4 v1.14.3 + Gazebo Classic 11)

### 2.1 Common setup

| Fact | Source | Label |
| --- | --- | --- |
| Headless runs on cores 6,7,12,13 at `nice -n 10`, CUDA hidden, alongside GR-1b PPO training on the GPU | `SITL/README.md:9` | DECLARED |
| Lockstep SITL; the bridge acts every 100 ms of sim time; RTF and compute time are recorded | `S2B/docs/plans/sitl_validation_plan_v1.md:106` | DECLARED |
| Command path: pymavlink on UDP 14540; body XY velocity rotated to NED, z position hold, yaw rate | `SITL/README.md:13-16` | IMPLEMENTED |
| PX4 `empty.world`: ODE quick, iters 10, `max_step_size 0.004`, `real_time_factor 1`, `real_time_update_rate 250` | `SGC/worlds/empty.world:19-33` | MEASURED (file) |
| S3b worlds raise ODE iters to 100 (EKF diverged at 10) and add the episode's bars as static boxes | `S2B/tools/sitl_s3b_closed_loop.py:5,56-58,74-86`; `SITL/README.md:95` | IMPLEMENTED |
| Debug worlds: 1 ms/1000 Hz, 2 ms/500 Hz, iters 100, `world` solver | `SGC/worlds/motar_dbg_*.world:18-33` | MEASURED (file) |
| **One PX4+Gazebo instance at a time.** The owned session takes a lock for PX4 instance 0 and refuses if any `gzserver`/`gzclient`/`gazebo`/`px4` process runs. Each episode boots a fresh rootfs, world and Gazebo. | `S2B/tools/sitl_owned_session.py:5-19,88` | IMPLEMENTED |
| No speed-up above real time: no `PX4_SIM_SPEED_FACTOR` or unthrottled `real_time_update_rate` in any SITL tool | `grep` over `S2B/tools/sitl_*.py`, `sitl_s4/*.cc` | INFERRED (absence) |
| Gazebo cameras need an X `DISPLAY` for OpenGL. The S4 runner refuses to start while any CUDA job runs (RustDesk excepted). | `S2B/tools/sitl_s4.py:45,357-358,367-374` | IMPLEMENTED |

### 2.2 Vehicles and sensors

| Model | Contents | Source | Label |
| --- | --- | --- | --- |
| `iris` (PX4 stock) | Used in S1 offboard tests | `SITL/README.md:24` | MEASURED (run) |
| `navrl_quad` (airframe 10090) | Custom quad matching the Isaac `navrl_quad`: base link 0.20 kg + 4 × 0.00625 kg rotors; standard PX4 plugins (motor model, IMU, baro, mag, groundtruth, mavlink); damping corrected to 4e-5/step; `THR_MDL_FAC 1`; `MPC_XY_VEL_MAX 3.6`. dev07 onward adds a downward rangefinder as the height reference. | `SGC/models/navrl_quad/navrl_quad.sdf:9,350-569`; `SITL/README.md:32-40,100-101` | IMPLEMENTED |
| `navrl_iris` (airframe 10091) | 1.5 kg iris body (S3c) | `SGC/models/navrl_iris/navrl_iris.sdf:8` | IMPLEMENTED |
| `navrl_quad_s4` (airframe 10092) | navrl_quad + Gazebo **`gpu_ray` LiDAR 72×4 at 20 Hz** (−10…+20°, 0.2–12 m), **RGB camera 160×90, HFOV 1.518 rad (87°), 20 Hz**, **depth camera 160×90, 87°, 20 Hz, 0.05–20 m**, mounted 0.10 m forward, 0.03 m up | `SGC/models/navrl_quad_s4/navrl_quad_s4.sdf:42-73` | IMPLEMENTED |
| Gazebo world plugins | `libmotar_s4_bridge.so` (LiDAR+RGB+depth over localhost TCP, kinematic target pose in) and `libmotar_rgbd_bridge.so` (RGB-D only, 2026-11-11). Both are built: `TMP/s4_gazebo_20261106/build/`, `TMP/camera_runtime_20261111/plugin_build_v2/` | `S2B/tools/sitl_s4/motar_s4_bridge.cc:1-10`; `motar_rgbd_bridge.cc:1-10` | IMPLEMENTED |
| S4 target | Red **sphere**, radius 0.15 m, kinematic, no collision. Not the drone-shaped target. | `S2B/tools/sitl_s4_gazebo.py:20-26,252-254` | IMPLEMENTED |
| Camera mismatch with the camera-only policy | The Gazebo camera is 160×90 at 87°. CAM-S2a/S3-W trained at 312×234, 66.7°×52.6° (section 3). No Gazebo model with the trained camera was found. | comparison of the two sources | INFERRED |

### 2.3 Units, run counts, RTF and timing

| Unit (date) | What ran | Runs | RTF | Timing / throughput | Source | Label |
| --- | --- | --- | --- | --- | --- | --- |
| S1/S2 offboard tests (11-04/05) | iris + navrl_quad step responses | 6 runs listed | 1.00 (runs 03-05; earlier n/r) | setpoint period 10 Hz (max gap 0.21 s once); TIMESYNC RTT ≈ 0.1 ms; command-to-response onset 0.10-0.24 s | `SITL/README.md:22-29,45-47` | MEASURED |
| S3b dev07 (11-05) | Policy F, navrl_quad + rangefinder, MOTAR's own ray-cast sensors rendered from the Gazebo truth pose | 20 episodes (10 × 70 bars, 10 × 205 bars) | 0.996-1.004 / 0.999-1.003 | ran during a GR-1b GPU evaluation | `SITL/README.md:96-114` | MEASURED |
| tune_velloop (11-05) | PX4 velocity loop vs MOTAR's Lee loop | 7 gain settings | 1.000 | — | `SITL/README.md:123-141` | MEASURED |
| S3b formal v1 (11-06) | Policy F, navrl_quad, MOTAR sensors, bars from G8 r2 | **162 episodes**, 162 VALID | **0.995-1.006** | 16:50-18:50 KST (≈ 44 s per episode, INFERRED); compute max 41 ms (first step), otherwise < 11 ms; lateness ≤ 0.024 s | `SITL/s3b_formal/README.md:78-79,87-91,101-103`; `execution_record.json` `timing_and_state` | MEASURED |
| S3c v1 (11-07) | `iris` arm (navrl_iris) + `delay1` arm (navrl_quad, one-step delay) | 80 episodes (40+40) | 0.996-1.005 | attempt 11:33:57-12:33:10 (59 min, ≈ 44 s/episode, INFERRED); compute max 46 ms | `SITL/s3c_s4/README.md:99,111,128-129,153-154` | MEASURED |
| S4 v1 (11-07) | Policy F on **Gazebo's own gpu_ray LiDAR, RGB and depth** (navrl_quad_s4) | 60 episodes (40 `ground` + 20 `raw`) | **0.998-1.003** | attempt 12:34:12-13:35:44 (61 min, ≈ 61 s/episode, INFERRED); compute max 42 ms; frame age median 0.028 s, max 0.144 s; capture 51 % / 26 % vs Isaac 100 % | `SITL/s3c_s4/README.md:101,111,176-177,201,208` | MEASURED |
| S4F-1 v1 (11-08) | S4 `ground` arm, 2×2 appearance × floor | 160 episodes + 4 cell smokes | 0.997-1.003 | 15:44-18:10 KST (2 h 22 min incl. smokes); compute max 46 ms; **1.64 GB of ULogs** (0.55 GB gzipped) | `SITL/s4f1/README.md:3-5,36-41,82`; `reading_attempt01.json` `timing_and_state` | MEASURED |
| S4R-1 v1 attempt02 (11-10) | Gazebo-sensor repeatability, fresh boot per episode | 12 episodes (attempt01 ABORTED at 8/12) | ≈ 1.000-1.002 | episode wall 46.0-103.5 s (median 52.6 s); compute median ≈ 5.5 ms | `SITL/s4r1/attempt02_episodes.jsonl` (`wall_s`, `steps`, `real_time_factor`); `attempt0{1,2}_final.json` | MEASURED |
| Per-episode fixed cost | linear fit over those 12 episodes: wall ≈ **42.4 s + 0.108 s × steps** (one step = 0.1 s sim) | — | — | ≈ 42 s per episode of boot/arm/takeoff overhead; ≈ 1.08 wall s per sim s while flying | derived from the row above | INFERRED |
| S5 safety v2 (11-10) | 10 failsafe scenarios, navrl_quad | 10 | ≈ 1.000 | episode wall 43.8-62.8 s (median 49.0 s) | `SITL/s5_safety_v2/attempt01_episodes.jsonl` | MEASURED |
| All SITL ULogs | data-utility audit | 462 ULogs | — | — | `S2B/docs/EXPERIMENTS.md:1019` | DECLARED |
| Isaac reference for SITL | `aerial_gym_simulator/results/sitl_ref_v1_r2/` = G8 obs/state dumps (128 episodes per cell, 27-30 s per cell) and G9 Lee-loop step responses (attempts 2-4) | — | — | — | `…/sitl_ref_v1_r2/g8/g8_report.json` `records[*].wall_s` | MEASURED |

Summary of the record:
- **Every SITL run was a single instance throttled to real time (RTF ≈ 1.0).** At 10 Hz that is 10 env-steps/s
  while flying, plus about 42 s per episode (INFERRED).
- Gazebo's own camera rendering was used only at 160×90 with LiDAR (S4, S4F-1, S4R-1). RTF stayed at 1.0 there. The
  GPU and VRAM use of `gzserver` rendering was never recorded (UNKNOWN).
- Physics-only SITL ran alongside Isaac GPU training without losing RTF (`SITL/README.md:9,113-114`). Gazebo camera
  rendering alongside a CUDA job was refused by design, so it was never tested (INFERRED from `sitl_s4.py:367-374`).
- Outcome repeatability is poor with Gazebo sensors: S4F-1 scene agreement κ ≈ 0 (`SITL/s4f1/README.md:64-70`); S4R-1
  pairs already differ at k = 0 (`S2B/docs/EXPERIMENTS.md:1029-1033`). Physics-only S3b block C repeated 10/10
  (`SITL/s3b_formal/README.md:91`).
- All flown SITL policies were Policy F (camera + LiDAR, 87°). **No camera-only policy has flown in Gazebo** (section 4).

## 3. Isaac Gym throughput, camera-only line

Common facts: 128 envs; rl_games config `ppo_navrl_perception_transformer.yaml` with `horizon_length 32`, so
**4,096 env-steps per epoch** (`S2B/aerial_gym/rl_training/rl_games/ppo_navrl_perception_transformer.yaml:59-62`).
Physics dt 0.01 s × 10 physics steps per env step = 0.1 s sim per env step
(`S2B/aerial_gym/config/sim_config/base_sim_config.py:28`; `S2B/aerial_gym/config/env_config/navrl_bars_env.py:54`).
Cameras are ray-cast with NVIDIA Warp (`use_warp: True`, Isaac graphics device −1, no Isaac Gym cameras)
(`TMP/cams3_20261127/train_w/launcher.log:57,59,70`). The printed "step time" is rl_games' summed `env_step` time over the
horizon (`…/site-packages/rl_games/common/a2c_common.py:799-803,841`), so it excludes the PPO update.

| Run | Camera (render) | Epochs | Step time median (s/epoch, env only) | Wall | Env-steps/s, env only | Env-steps/s, wall | VRAM peak | Sources | Label |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| CAM-K1 seed 1 (11-07), 205 bars, continuation from F | 66°×54°; resolution not overridden → default **160×90** | 3,000 | **4.412** (n = 3,000) | 14,499 s (4.83 s/epoch) | ≈ 928 | ≈ 848 | not recorded | `TMP/camk1_20261106/train_s1/launcher.log:47,49`; `S2B/docs/evidence/camonly_2026-11-04/camk1/train_report_s1.json:13-15`; `camk1/README.md:10-17`; default `S2B/aerial_gym/config/task_config/navrl_task_config.py:183-184` | step time + wall MEASURED; resolution and rates INFERRED |
| CAM-S2a (11-23/24), from scratch, density curriculum from 70 bars | **312×234, 66.7°×52.6°** | 12,000 | **3.520** (n = 12,000) | 22:13:27-11:20:30 = 47,223 s (3.94 s/epoch) | ≈ 1,164 | ≈ 1,041 | not recorded | `TMP/cams2a_20261123/train_s1/launcher.log:54,56`; `…/train_s1/run_report.json:32,35` | step time + wall MEASURED; rates INFERRED |
| CAM-S3 S3-W (11-27), fine-tune 15001-18000 at 205 bars | **312×234, 66.7°×52.6°** | 3,000 | **3.845** (report `median_step_s` 3.8448; log 3.052-5.903) | 17:46:25-21:18:15 = 12,710 s (4.24 s/epoch) | ≈ 1,065 | ≈ 967 | **7,500 MiB** (smokes 7,656 / 7,389) | `S2B/docs/evidence/camonly_2026-11-04/cams3/train_w_run_report.json:67,71,113-114,127,134`; `smoke_134545_run_report.json:80`; `smoke_174319_run_report.json:108`; receipt `TMP/jetson_handoff_s3w_20261128/s3w_training_receipt.json` (`env_navrl`) | MEASURED; rates INFERRED |
| CAM-S3-E evaluation (11-27), 12 cells × 128 envs, 205 bars, 1,024 quota episodes each | 312×234 | — | — | 250-335 s per cell (process start included) | — | **753-821, median 791** (task_steps × 128 / duration_s) | not recorded | `TMP/cams3e_20261127/gpu1/eval/*/*/episode_ledger_summary.json` (`task_steps`), `receipt.json` (`duration_s`); `cams3/eval_run_report.json` `records[*].wall_s` | wall MEASURED; rates INFERRED |

Notes:
- The VRAM figure is whole-GPU `memory.used` polled with `nvidia-smi`, so it includes the display and RustDesk
  (≈ 0.6 GiB at idle today) (`S2B/tools/cams3_train.py:199-204`). **The 8 GiB card was about 92 % full during
  training** (INFERRED).
- In aggregate sim time, ≈ 1,065 env-steps/s is ≈ 106 simulated seconds per wall second across 128 envs, ≈ 0.83× real
  time per env (INFERRED). Single-instance Gazebo SITL ran at 1.0× real time for one vehicle.
- Step time is not monotone in resolution. 160×90 at 205 bars (CAM-K1) was slower than 312×234 on the CAM-S2a
  curriculum. Density, code version and governor changes are confounded, so no render-cost slope can be read
  (INFERRED).
- Run cores: `0-3,8-11,14-23` (`cams3/train_w_run_report.json:38`).
- Policy inference on the workstation CPU, one thread, for S3-W: median ≈ 46 ms per step. Orin NX not measured.
  (`TMP/jetson_handoff_s3w_20261128/00_README_KO.md:40`, DECLARED [기록].)

## 4. Bridges between the learned policy and Gazebo/PX4, and their status

| Bridge | What it is | Status | Source | Label |
| --- | --- | --- | --- | --- |
| pymavlink SITL bridge for Policy F | `tools/sitl_bridge.py`, `sitl_s3b_closed_loop.py`, `sitl_owned_session.py`, `sitl_s3b_formal.py`, `sitl_s3c.py`, `sitl_s4*.py`, `sitl_s5_safety.py`. 10 Hz sim-time loop; F's governed velocity/yaw-rate to PX4 offboard. | **Ran**: S3b/S3c/S4/S4F-1/S4R-1/S5 (section 2.3). S3a (observation/action equivalence) reads NOT_EQUIVALENT (target-velocity slice). | `SITL/README.md:61-90`; `SITL/s3b_formal/README.md:1-28` | IMPLEMENTED + MEASURED |
| Camera-only Gazebo path | `tools/sitl_camera.py` (pymavlink, type mask 1507 = XY velocity + Z position + yaw rate), `sitl_s4_gazebo.py` `sensor_mode='rgbd'`, `libmotar_rgbd_bridge.so` | Source and plugin build only. The prep record says "No Gazebo, GPU, hardware … was performed". **No executed camera-only Gazebo episode was found.** | `SITL/camera_runtime/README.md:6,14-22,221-227` | IMPLEMENTED; run UNKNOWN (none found) |
| ROS 2 runtime (PX4 uXRCE-DDS, px4_msgs) | `ros2/motar_camera_policy/` (ament_python, two launch files), `tools/camera_ros2_{node,px4_node,adapter,session,px4}.py`; policy node + separate PX4 gateway (geofence, priming, revoke latch) | CPU tests only. "This host has no installed/executed ROS graph"; rclpy/px4_msgs objects NOT_TESTED; Python 3.8 policy vs Humble Python 3.10 ABI open | `SITL/camera_runtime/README.md:142-187` | IMPLEMENTED (CPU only) |
| ROS 1 Noetic + MAVROS 1.20 port (the real vehicle's stack) | Design: policy node + MAVROS gateway, `/mavros/setpoint_raw/local`, mask 1507, brake burst on revoke | **DRAFT design only**, "nothing here is implemented". No `rospy`/`mavros_msgs` code in `S2B` (`git grep` empty). | `TMP/ros1_port_20261124/DESIGN.md:1-17` | DECLARED (design); code absence MEASURED |
| Jetson handoff, S3-W policy (11-28) | Checkpoint `s3w_ep18000.pth`, obs-norm, receipt; RT-S3W runtime commit `4f6b709` | Review r1: **GO for desk / hand-held shadow test only, not flight**; flight not approved by the user | `TMP/jetson_handoff_s3w_20261128/00_README_KO.md:5-10`; `TMP/runtime_s3w_20261128/user_approval.json` | DECLARED |
| HMPC | External reference (Benders et al., planner/tracker co-design; their stack is PX4 SITL + Gazebo + Docker + ForcesPro) used to write a real-flight safety protocol | `PROTOCOL_DRAFT_v1.md` is a DRAFT (2026-11-13), not reviewed; "No stage starts from this draft". No HMPC code here; Docker not installed. | `TMP/realflight_protocol_20261113/PROTOCOL_DRAFT_v1.md:1-3,14-45,189`; `sources/hmpc_repo_sim.md` | DECLARED |
| Upstream aerial_gym examples | `aerial_gym/examples/rl_games_example/rl_games_ros_node.py`, `position_setpoint_task_sim2real_px4` task | Upstream examples; not used by the camera-only line | `git grep` in `MOTAR-camonly`; `S2B/aerial_gym/task/position_setpoint_task_sim2real_px4/` | INFERRED |

## 5. What a short benchmark must measure before any Gazebo training-time estimate

No training time is estimated here. These are the gaps in the record above that any estimate would depend on.

1. **Unthrottled single-instance speed.** Every recorded run was locked to RTF ≈ 1.0. Measure the maximum lockstep
   RTF (and env-steps/s at the 10 Hz policy rate) with `real_time_update_rate` unthrottled or `PX4_SIM_SPEED_FACTOR` > 1.
   Do it at the ODE settings actually used (step 4 ms, quick iters 100), and say whether PX4 SITL stays in the loop or
   a PX4-free physics stand-in is used.
2. **Render cost at the trained camera.** Gazebo has rendered only 160×90 / 87° RGB + depth + 72×4 `gpu_ray` at 20 Hz.
   Measure per-frame render time and its share of the step for RGB-D at **312×234, 66.7°×52.6°**, without LiDAR (the
   RGB-D plugin), at 10 Hz and 20 Hz, with the drone-shaped target mesh instead of the sphere.
3. **Bottleneck split per step.** Physics, sensor render, plugin TCP frame transfer, perception/policy inference
   (≈ 46 ms CPU one-thread recorded for S3-W, 5-46 ms bridge compute in SITL) and PX4 lockstep wait. State whether CPU
   or GPU is limiting.
4. **GPU memory and utilisation of `gzserver` rendering.** Never recorded. Isaac training already used about 7.4-7.7
   GiB of 8 GiB (whole-GPU poll). Measure gzserver VRAM per instance, and whether rendering can run beside an Isaac/CUDA
   job at all. The S4 runner refused that combination, so it is untested.
5. **Reset cost.** The record implies about 42 s per episode for a fresh boot (rootfs, gzserver, spawn, arm, takeoff).
   Measure a warm reset (pose teleport + EKF reset without reboot) and its validity against the fresh-boot reference,
   since training-scale episode counts depend on it.
6. **Parallel instances.** The harness enforces one PX4 instance (lock on instance 0, refuses foreign
   gzserver/px4). Measure throughput and RTF for N = 1, 2, 4, … instances (PX4 `-i`, separate ports and worlds, or
   multi-vehicle worlds), CPU cores per instance on the 24-thread i7-13700K, RSS per instance, and the point where
   aggregate env-steps/s stops rising.
7. **Real-time factor and timing integrity under load.** At the chosen speed and parallelism: RTF distribution,
   frame age, lateness vs the 0.15 s bound, and sim-time vs PX4-time skew, as the S3b/S4 runners record.
8. **Repeatability / variance.** With Gazebo sensors, per-scene outcomes did not repeat (κ ≈ 0). Measure
   boot-to-boot outcome and trajectory variance for fixed seeds, because the number of runs needed per comparison
   depends on it.
9. **Episode-length distribution.** Measure the distribution of steps to termination in Gazebo (on scenes captured in
   both, S4 `ground` took a median of 179.5 steps against 33.5 in physics-only S3b; `SITL/s3c_s4/README.md:233-234`), since wall time per episode = fixed cost + steps × step cost.
10. **Disk and log volume per episode.** ULogs were about 10 MB per episode in S4F-1 (1.64 GB for about 164 episodes),
    and `/` has 3.6 GB free. Measure bytes per episode with logging on and off.
11. **Common unit for comparison with Isaac.** Report env-steps/s and simulated seconds per wall second, aggregate and
    per instance. The Isaac reference on this host is about 930-1,160 env-steps/s (env-only) and about 790 in
    evaluation, both at 128 envs.
12. **Stack versions under test.** The benchmark covers only what is installed: Gazebo Classic 11.15.1 + PX4 v1.14.3
    on Ubuntu 20.04. gz-sim and ROS are not installed, and the vehicle's FC is probably v1.17.0. Any other
    simulator or PX4 version would need its own measurement.
