# 03 — Camera-only pipeline audit (S3-W): sensor → … → next sensor, sim and flight runtime

Read-only code audit for the vNext redesign. Written 2026-11-30.

- Worktree `/home/fair/workspaces/aerial_gym_ws/src/MOTAR-camonly-s2b`, branch `camonly/s2b`, HEAD `b2b2c64`.
  Nothing in the repository was edited, staged, committed or run; no simulator, GPU job or test was started.
- Policy audited: CAM-S3 **S3-W** ep18000 (checkpoint SHA `2626a4b2…`, `tools/camref_entry.py:59`), trained at
  `cf11845` through `tools/realveh_entry.py` + `aerial_gym/rl_training/rl_games/train_navrl_cams3.sh`
  (config `ppo_navrl_perception_transformer.yaml`, `~/motar_tmp/cams3_20261127/train_w/launcher.log:6,53`).
- Source identity: SHA-256 of `navrl_task.py`, `navrl_perception.py`, `navrl_depth_model.py`, `navrl_sensor_ablation.py`,
  `navrl_cams2.py`, `navrl_cams3.py`, `navrl_camsafe.py`, `navrl_vehicle_rand.py`, `tools/realveh_entry.py`,
  `lee_controller_config_navrl.py` at HEAD equal the values in the S3-W training receipt
  (`~/motar_tmp/cams3_20261127/train_w/receipt.json`, keys `sha256`, `cams2_sha256`, `cams3_sha256`, `camsafe_sha256`).
  `git diff --stat cf11845 HEAD -- aerial_gym/` shows only one added eval launcher, so the unpinned simulator files read
  here (`navrl_detector.py`, `speed_governor.py`, `base_lee_controller.py`, `velocity_control.py`, task config) are also
  the trained bytes. The runtime files (`tools/camera_policy_runtime.py`, `camera_policy_contract_cams2.py`) changed after
  `cf11845` (RT-S3W additions) and were read at HEAD.
- All S3-W settings quoted below come from the receipt `env_navrl` block, not from defaults.

Labels: **IMPLEMENTED** = seen in executed code; **DECLARED** = only in docs/comments/design; **INFERRED** = derived
from code by reasoning or arithmetic, not observed in a run; **UNKNOWN** = not determinable from the sources read.
"Suspected, not confirmed" marks a possible defect; each one names what would confirm it.

---

## 0. S3-W settings in force (receipt `env_navrl`)

| Item | Value | Where it acts |
|---|---|---|
| Sensor ablation | `NAVRL_SENSOR_ABLATION=no_lidar` | `navrl_sensor_ablation.py:92-102` (perception), `:170-200` (governor) |
| Camera | 312×234, HFOV 66.7°, VFOV 52.6°, detection at the same resolution; mount `[0.08, 0, 0.03]` m | receipt `overrides_after`, `cams2.config_after`; `navrl_perception.py:754-761` |
| Obstacle-depth render | **40×24 ray cast**, bilinear-upsampled to 312×234, far plane 10 m | `navrl_task_config.py` vision `camera_obstacle_width/height/max_range` (=40/24/10); `navrl_detector.py:334-338, 927-938` |
| Depth model | OAK-D: MinZ 0.315, MaxZ 20, σ_d 0.125 px, f·B 29.88, holes 0 | `navrl_depth_model.py:139-167` |
| Measured invalid masks | ON (library 1,849 frames, top 10 rows invalid, advance p 0.5, jump p 0.01), false-near OFF | `navrl_cams3.py:209-266` |
| Camera sector rule | k = 24 (k-th smallest range over every pixel of each 5° bin) | `navrl_cams3.py:340-389` |
| Max velocity / yaw-rate scale | 2.5 m/s per axis / 1.5708 rad/s | `navrl_task.py:4961, 5008`; `lee_controller_config_navrl.py:7,51` |
| Action distribution | squashed Gaussian, latent μ-scale `1.0,0.4,1.0,1.0`, latent std `0.35,0.35,0.05,0.08` | `navrl_action_models.py:99-108, 185-190` |
| Speed governor | riskcap: cap 2.0 m/s (clearance ≤ 3 m) → 2.5 m/s (≥ 5 m), half-width 0.45 m | `speed_governor.py:465-474` |
| Blind cap (camsafe) | ≤ 1.0 m/s when the command bearing is outside ±33.35° | `navrl_camsafe.py:85-92, 163-174` |
| Action delay (cams2) | k ~ U{1, 2} control steps per episode | `navrl_cams2.py:129-143` |
| Altitude | flight altitude 1.5 m; vz from task PI, clamp ±2.5 m/s | `navrl_task.py:4979-5002`; `navrl_cams2.py` `apply_config` |
| Perturbations | `NAVRL_PERCEPTION_PERTURB=0` → perception `training=False` | `navrl_task.py:6477`; `navrl_perception.py:1593-1599, 1640-1641` |
| P9 detection-error injector | ON (HIT/FALSE_LOCK/NO_LOCK Markov, centroid offset, latency) | `navrl_perception.py:954-982, 1646-1690` |
| Vehicle / gain randomisation | T/W 3.5 ±15 % (2.83–4.23), motor τ 20–40 ms, imbalance 5 %; Lee K_vel/K_rot/K_angvel ±20 % | receipt `vehicle_rand`; `base_lee_controller.py:114-134` |
| Tilt limit / tilt compensation | 45° / on | `velocity_control.py:34-78`; `lee_controller_config_navrl.py:60-74` |
| Rates | physics dt 0.01 s × 10 substeps → policy 10 Hz; Lee controller 100 Hz | `base_sim_config.py:28`; `navrl_bars_env.py:54`; `navrl_task.py:1368` |

---

## (a) Pipeline diagram with file:line per arrow

### A1. Simulation (training and evaluation), one control step t → t+1

```
[policy step t: rl_games player/agent]  obs_t (898) --normalize_input (running mean/std, clip 5)--> NavRL Transformer
   navrl_transformer_network.py:155-206 (17 tokens, is_rnn False :152-153; actor/critic share trunk, yaml :12 separate False)
   --> raw_mu --> latent = raw_mu * (1,0.4,1,1) --> a_t = tanh(latent) (deterministic) / tanh(N(latent, std)) (train)
       navrl_action_models.py:185-190
        |
        v
NavRLTask.step(a_t)                                   navrl_task.py:5011
   target advanced first (virtual target, legacy)      :5025 (_advance_target)
        |
        v
cams2 wrapper transform_action_to_command            navrl_cams2.py:129-133
   hist <- roll; hist[0] = a_t ; a_exec = hist[k], k~U{1,2} per env/episode (zero before first action)
        |
        v
NavRLTask.transform_action_to_command(a_exec)         navrl_task.py:4953-5009
   xy: clamp(a_exec[0:2]) * 2.5 m/s, vehicle (yaw-only) FLU frame          :4960-4961
   xy -> camsafe(_apply_sensor_speed_governor)  ->  ablation wrapper -> riskcap        :4967
        ablation: clearance on camera-fused scan only; out-of-FOV command -> clearance 0
              navrl_sensor_ablation.py:131-148, 151-153, 170-184
        riskcap law: cap = 2.0 + clip((c-3)/2,0,1)*0.5            speed_governor.py:465-474, 497-503
        camsafe: |bearing| > 33.35 deg -> |v| <= 1.0 m/s          navrl_camsafe.py:85-92, 163-174
   _last_governed_action_xy = governed/2.5                                     :4968-4970
   vz: overwritten = clamp(4*(1.5 - z) + 1.0*int(1.5 - z), +-2.5)               :4979-5002
   yaw: a_exec[3] * 1.5708 * governor_yaw_scale(=1)                             :5006-5008
        |
        v
prev_action <- [governed(a_exec)_xy/2.5 , a_t_z , a_t_yaw]  (mixed time!)      navrl_task.py:5051-5057
        |
        v
sim_env.step(command)  10 physics substeps of 0.01 s                        env_manager.py:444-474
   each substep: robot.step -> update_states() (derived yaw-only quat, vehicle linvel, body angvel)
                 base_multirotor.py:287-300
   -> Lee velocity controller (100 Hz)                                      velocity_control.py:20-97
        setpoint_position = current position (no position loop)            :27-31
        v_cmd vehicle->world with CURRENT yaw-only quat each substep        base_lee_controller.py:141-143
        accel = K_vel*(v_cmd_w - v_w); 45 deg tilt limit; T = f_z/b3_z      velocity_control.py:32-80
        euler yaw-rate -> body rates, clamp |body z| <= 1.5708             :87-91; base_lee_controller.py:152-155
   -> control allocation -> motor model (tau 20-40 ms, randomised caps) -> PhysX rigid body (full attitude)
   -> IGE refresh: robot_position/orientation/linvel/angvel are views of the root-state tensor
      (fresh after the last substep); derived tensors were computed BEFORE that substep   IGE_env_manager.py:442-451, 588-594
        |
        v
compute_state_reward_and_terminations (camsafe + cams2 wrappers)   navrl_task.py:6019-6304; navrl_camsafe.py:176-188;
   reward/termination use GT target, GT velocity, perception visibility of the previous obs     navrl_cams2.py:145-163
        |
        v
post_reward_calculation_step: reset finished envs, then render sensors     env_manager.py:438-442; navrl_task.py:5165-5175
   warp LiDAR (yaw-only attach, 72x4, 12 m) still rendered               warp_sensor.py:186-194; navrl_lidar_config.py:75
   reset_idx -> perception/detector/prev_action/cams2 history reset      navrl_task.py:4897-4902; navrl_cams2.py:135-143
        |
        v
camsafe add_static_safety_reward: r_ss from RAW LiDAR + LiDAR segmentation (training only)   navrl_camsafe.py:190-200
        |
        v
get_return_tuple -> _process_obs_perception                                 navrl_task.py:6331-6333, 6450-6540
   pos = robot_position (fresh), vel_w = robot_linvel (fresh), q_veh = robot_vehicle_orientation (yaw-only; 1 substep old)
   detector.render_raw_rgbd(pos, q_veh, target_pos, target_quat)            navrl_detector.py:916-991
        camera pose = pos + R_yaw*[0.08,0,0.03], orientation = q_veh (yaw-only)         :820-831
        obstacle depth: 40x24 warp ray cast, far 10 m -> bilinear 312x234          :874-886, 927-938
        RGB: grey depth-shaded bars; target = v3 drone mesh painted flat red        :940-974 (+ D8 mesh_flat)
        depth = Euclidean range along ray (not z-depth)                              navrl_depth_model.py:21-22
   lidar_m = _lidar_distance_m()   (raw LiDAR, 288)                         navrl_task.py:6013-6017, 6464
        |
        v
perception.observe   (wrapper chain: ablation(outer) -> depth model -> cams3 measured(inner) -> original)
   ablation: every LiDAR bin := 12 m (no return)                            navrl_sensor_ablation.py:92-102
   depth model: z-noise, MinZ/MaxZ invalid -> 20 m ("no return")            navrl_depth_model.py:139-167 (:163)
   cams3 measured: recorded invalid masks + top 10 rows -> 20 m             navrl_cams3.py:209-266 (:243-246)
   original observe                                                         navrl_perception.py:2184-2444
     _detect_rgbd: colour rule score>=0.55 & depth<20 m; count>=2           :1579-1609
        (dropout 0.3 / RGB-depth noise skipped: training=False)             :1593-1599, 1640-1641
        P9 injector: state/offset/latency (0 or 1 step)                     :1646-1690
        centroid -> ray -> measurement (vehicle) -> ring buffer delay        :1738-1760, 1221-1281
     lift to world with capture-time pose (P3 fix, default on)              :2211-2214; navrl_task_config.py:330
     CV Kalman filter step (world frame, dt 0.1, memory 5 s)                :2229-2235; :640-724
     LiDAR association: needs a return < 0.995*12 m -> never in no_lidar    :2085-2091
     fuse: target pixels -> 12 m; column/sector min; >=10 m -> no return;   :1910-1921, 216-229; navrl_cams3.py:357-385
           in-FOV bins (|theta|<=33.35 deg, 13 bins) copied to all 4 rows   :1916-1921
     static_state = scan/12; obstacle tokens (cluster_sector, vehicle frame) :1922, 1926-2013
     target token (vehicle frame, x active); robot token                    :2137-2172, 2332-2341
     histories: roll every 5 steps (global counter), newest slot each step  :2174-2182, 983
     obs = [static 288 | obstacle 480 | robot 50 | target 80]               :2346-2351, 2387-2392
   critic states = obs + 8 GT extras (central value net only)               navrl_task.py:6520-6540; yaml :73-84
        |
        v
obs_{t+1} -> policy step t+1
```

### A2. Flight runtime (CPU replay / proposed live path), one control step

```
measured frame {rgb uint8, depth_z_m optical, invalid mask, intrinsics, camera_to_body_rotation, mount_flu_m,
                rgb_t, depth_t, aligned, rectified}  +  estimator state {pos, vel (world ENU), quat_xyzw (FLU->ENU),
                yaw_rate_rps, t}  (replay NPZ: camera_policy_runtime.py:2266-2297; live: no in-repo node accepts S3-W)
        |
        v
CameraPolicyRuntime.step                                                camera_policy_runtime.py:2171
   validate_state: full attitude R, yaw = atan2(R10,R00)                :204-230
   _validate_timing: ages <= 0.35 s, skew <= 25 ms, monotone, period 0.1+-0.025 s     :1982-2000
   latency guard: floor(age/0.1+0.5) > 2 -> refused                     :1905-1920, 2182-2187
        |
        v
_preprocess_cams2 -> project_rgbd_min_valid (v2 CPU) or CudaProjector  :2053-2072, 889-946, 956+
   rel = yaw_R^T * body_R (roll/pitch only); rotation = rel @ optical; offset = rel@mount - [0.08,0,0.03]   :810-814
   valid source samples -> 3-D points -> nearest trained pixel (312x234, fx 237.04, fy 236.73, c (155.5,116.5))
   min level-camera z per pixel; ranges = z / cos                       :896-911, 850-856
   sensor-invalid-only pixel -> "sensor_invalid"; nothing landed -> "no_return" (not imaged)     :912-946
   interior sampling hole -> frame REFUSED                               :937-941
   floor/ceiling removal (floor ON by default; needs estimator-height assertion)   :2061-2062; contract GROUND_DEFAULT
   invalid | no_return -> 20 m (max_camera_range) = training no-return  :2063-2065
        |
        v
perception.observe (same byte-pinned module, num_envs=1, CPU, training=False)    :2196-2200
   lidar_m = full(288, 12 m); vehicle_quat = yaw-only quat from estimator yaw; drone_vel_w = estimator vel;
   yaw_rate = yaw_rate_rps / 1.5708; previous_action = runtime prev
   ablation(no_lidar) + cams3 sector k=24 installed as in training; depth model / measured masks / P9 OFF  :1771-1776, 1849-1866
   structural-slot check (trained constants) -> refuse on mismatch       :2203-2208
        |
        v
actor (deterministic tanh, CPU player built from the checkpoint)        :2209-2212
   cmd_xy = a[0:2]*2.5 -> _govern (same no_lidar riskcap on THIS frame)  :2213-2214, 2097-2112
   published = cap_blind(governed a_t)  (no delay applied here)          :2114-2131
   prev = [cap(govern(a_{t-k_hat}))/2.5 , a_t_z , a_t_yaw]               :2125-2130
        |
        v
result: velocity_vehicle_flu_mps [vx,vy,0], velocity_world_enu_mps rotated by CAPTURE yaw, vz = 0,
        yaw_rate_rps = a[3]*1.5708, 'command_sent': False                :2223-2253
        |
        v (not implemented in repo for S3-W)
ROS 1 gateway design: PositionTarget FRAME_LOCAL_NED, mask 1507 = XY velocity + Z position 1.5 m + yaw rate,
  rotate level->ENU with the LATEST yaw at 20 Hz        ~/motar_tmp/ros1_port_20261124/DESIGN.md:25-26, 131, 259
  -> MAVROS -> PX4 v1.17 position/velocity/attitude controllers -> real vehicle (1.1 kg) -> OAK-D (body-fixed)
```

### A3. Action space, command frame, rates, outputs

- **Action**: 4-D, each in (−1, 1) after tanh. Deterministic action = `tanh(μ_scale ⊙ raw_μ)`, μ_scale = (1.0, **0.4**,
  1.0, 1.0); training samples `tanh(N(μ_scale ⊙ raw_μ, std))`, std = (0.35, 0.35, 0.05, 0.08)
  (`navrl_action_models.py:99-108, 185-190`). The 0.4 on the lateral channel is a **pre-tanh latent multiplier**, not an
  output scale: vy can still reach ±2.5 m/s (IMPLEMENTED). Mapping (`navrl_task.py:4960-5008`):
  a0 → vx = 2.5·a0 m/s (forward, level vehicle frame), a1 → vy = 2.5·a1 m/s (left), a2 → requested vz (always
  overwritten by the altitude PI; kept only in `prev_action[2]`), a3 → Euler yaw rate = 1.5708·a3 rad/s (CCW +).
  Per-axis limit, so the pre-governor norm can reach √2·2.5 = 3.54 m/s; riskcap caps the norm at 2.5 m/s and the blind
  cap at 1.0 m/s outside ±33.35° (IMPLEMENTED).
- **Command frame**: xy in the yaw-only level vehicle frame; the Lee controller rotates it to world with the vehicle's
  current yaw at every 100 Hz update (`base_lee_controller.py:141-143`); vz in world z; yaw as Euler yaw rate.
- **Rates (sim)**: physics/controller/motor 100 Hz; camera render, perception, KF and policy 10 Hz; history snapshot
  every 0.5 s (5 snapshots, `navrl_perception.py:983, 2174-2182`); command held 0.1 s (ZOH); LiDAR rendered each step
  (only for reward). **Rates (runtime)**: 10 Hz ± 25 ms enforced (`camera_policy_runtime.py:1997-1999`); the ROS 1
  gateway would republish at 20 Hz (DECLARED, DESIGN.md:131-139).
- **Runtime output**: a proposal dict with `command_sent: False` (`camera_policy_runtime.py:2244`); replay report
  `commands_sent: 0`, gazebo/hardware `NOT_TESTED` (`:2327-2328`). Published xy = current governed + blind-capped a_t;
  vz = 0; yaw = a3·1.5708; plus `capture_yaw_rad`, `proposal_frame='level_body_flu'` (`:2245-2253`). IMPLEMENTED.
- **Paths that accept S3-W**:
  - `camera_policy_runtime.py` CLI replay / `CameraPolicyRuntime`: accepts a CAM-S2 contract with the `cams3` block,
    variant `CAM-S3W` (`camera_policy_contract_cams2.py:89-91`; RT-S3W review r1 verdict "GO for a Jetson desk /
    hand-held shadow test (no flight)", `docs/evidence/camonly_2026-11-04/rt_s3w/REVIEW_r1.md`). IMPLEMENTED.
  - ROS 2 node: **refuses** every CAM-S2 contract (`camera_ros2_node.py:75-78`). IMPLEMENTED.
  - MAVLink companion CLI: **refuses** CAM-S2 (`camera_companion.py:80-82`). IMPLEMENTED. The underlying function
    `sitl_camera.run_control` (`sitl_camera.py:155-252`) has no lineage check, but enforces a 0.15 s compute/age bound,
    `|yaw| ≤ 3.0`, vz = 0 and sends `TM_POS_Z_VEL_XY_YAWRATE` with the capture-yaw world velocity (`:236-241`); whether a
    CAM-S2 runtime would run through it is UNKNOWN (not qualified, not tested).
  - ROS 1 / MAVROS port: design only (`~/motar_tmp/ros1_port_20261124/DESIGN.md`); no `*ros1*` / `*mavros*` file exists
    under `tools/`. DECLARED.

### A4. Observation layout (898-D, S3-W)

Order fixed by `navrl_perception.py:2346-2351`, parsed by `navrl_transformer_network.py:155-172`.

| Slots | Segment | Content (per element) | Live / constant |
|---|---|---|---|
| 0–287 | static scan 4 rows × 72 bins (5°, bin i at 180−5i°), /12 m | camera sector value (k=24) for the 13 in-FOV bins (i = 30…42, \|θ\| ≤ 30°), copied into all 4 rows; else 12 m (no return) | 13 unique live values × 4 rows = 52 live; **236 constant 1.0** (IMPLEMENTED by construction, `:1916-1922` + ablation) |
| 288–767 | obstacle history 5 snapshots × 8 slots × 12 | [x/12, y/12, **0**, **0,0,0** (velocity), 0.30/12·valid, 1−r/12, σ_r²/144, σ_lat²/144, 0.12/144·valid, valid] in that snapshot's vehicle frame | z and velocity = **160 structural zeros** (4 × 40 tokens); the rest depend on validity (`:1991-2013`) |
| 768–817 | robot history 5 × 10 | [v_vehicle/2.5 (3, incl. vz), body-z rate/1.5708, prev_action (4), z/(3·1.5), **1.0**] | 5 constant (bias), rest live (`:2332-2341`) |
| 818–897 | target history 5 × 16 | [rel_pos/20 (3), rel_vel/2 (3), pos_var/400 (3), vel_var/4 (3), camera conf, **LiDAR conf**, age/5 s, 0.15/12] × track active | LiDAR conf = **5 structural zeros** in no_lidar (`:2085-2091`); rest live (`:2137-2172`) |

Code-derived structural constants: 236 + 160 + 5 + 5 = **406** (INFERRED by construction). The prior checkpoint
running-variance measurement reports ≈412 constant dims (`~/motar_tmp/research_20261128/audit/AUDIT_ko.md:25`); the
≈6-dim difference is not reconciled here (UNKNOWN). The runtime enforces the structural slots it derives from the
normaliser's variance floor and refuses a step that deviates (`camera_policy_runtime.py:1893-1903, 2203-2208`).
History semantics (INFERRED from `:2174-2182`): the newest slot is rewritten every step; the other four are the values
in force at the last four roll instants, so their ages depend on a **global** step counter phase (per env arbitrary in
training; the runtime restarts the phase at 0, `camera_policy_runtime.py:1939-1941`). Snapshots are not ego-motion
registered: each is expressed in its own yaw frame.

---

## (b) Answers

### Q1. Is the vehicle's actual orientation the same as the sensor rendering orientation?

**No — the vehicle flies with full attitude, every simulated sensor is rendered yaw-only (gimbal-level). IMPLEMENTED.**
- Physics uses the full PhysX attitude (`robot_orientation`); the Lee controller commands tilt up to 45°
  (`velocity_control.py:34-53`, `NAVRL_MAX_TILT_DEG=45`).
- The camera is rendered with `q_veh = obs_dict["robot_vehicle_orientation"]` (`navrl_task.py:6459, 6461-6463`), which
  is `vehicle_frame_quat_from_quat` = roll and pitch zeroed (`aerial_gym/utils/math.py:176-180`,
  `base_multirotor.py:289`). The detector sets the render orientation to that quaternion and the origin to
  `pos + R_yaw·[0.08, 0, 0.03]` (`navrl_detector.py:820-831`).
- The LiDAR (reward only in S3-W) is attached yaw-only (`warp_sensor.py:186-194`, `navrl_lidar_config.py:75`).
- Consequence (INFERRED): the policy never saw horizon tilt, tilt-induced FOV loss, or a camera origin that moves with
  pitch. The real OAK-D is body-fixed; the runtime closes the gap by reprojection (Q2–Q4).
- Additional timing detail (IMPLEMENTED code path; magnitude INFERRED): the derived tensors
  (`robot_vehicle_orientation`, `robot_vehicle_linvel`, `robot_body_angvel`) are recomputed only at the start of each
  physics substep (`base_multirotor.py:287-300`, called from `robot_manager.py:486-489`), while `robot_position` /
  `robot_linvel` are views refreshed after the last substep (`IGE_env_manager.py:442-451, 588-594`). The observation
  and the camera render therefore combine a fresh position with a yaw, vehicle-frame velocity and body rate that are
  one substep (10 ms) old. Suspected, not confirmed, to matter: at 1.57 rad/s it is ≈0.9° of yaw. Confirm by logging
  `yaw(robot_orientation) − yaw(robot_vehicle_orientation)` at observation time.

### Q2. Where is the yaw-only virtual camera created?

- **Simulation (IMPLEMENTED)**: there is no separate "virtual" camera; the only camera *is* yaw-only.
  `NavRLTargetDetector._render` (`navrl_detector.py:820-831`) with ray tables built in the level vehicle camera frame
  (`:368-380` target/RGB rays at 312×234; `:382-405` obstacle rays at 40×24), invoked by `render_raw_rgbd`
  (`:916-925`) from `NavRLTask._process_obs_perception` (`navrl_task.py:6461-6463`).
- **Flight runtime (IMPLEMENTED)**: the trained level camera is reconstructed by reprojection in
  `project_rgbd_min_valid` (CPU v2, `camera_policy_runtime.py:889-946`) / `CudaProjector` (`:956`), sharing
  `_projection_inputs` (`:786-823`): `yaw_r` from the estimator yaw, `rel = yaw_rᵀ·body_R` (roll/pitch only),
  `rotation = rel @ camera_to_body_rotation`, `offset = rel @ mount − cam.translation_m` (`:810-814`), splat to the
  trained 312×234 grid. Selected at construction (`:1750`) and used by `_preprocess_cams2` (`:2059-2060`). Older
  CAM-K2 path: `project_rgbd` (`:314`). The trained grid comes from the contract
  (`camera_policy_contract_cams2.py:258-262`), with the same formula as perception (`navrl_perception.py:758-761`).

### Q3. Input attitude and intrinsics used by the runtime reprojection

IMPLEMENTED (`camera_policy_runtime.py:204-245, 786-823`):
- Attitude: estimator `quat_xyzw`, FLU body → ENU world, full attitude, normalised (`:204-213`); yaw =
  `atan2(R[1,0], R[0,0])` (`:229`); only the roll/pitch residual `yaw_rᵀ·R` enters the projection (yaw drops out).
  The attitude is the one at `state['t']`; the runtime does not interpolate to the capture stamp, it only bounds the
  RGB/depth/state skew at 25 ms (`:1993-1994`). (The ROS 2 session interpolates pose to the RGB stamp per DESIGN.md:378,
  but that node refuses CAM-S2.)
- Extrinsics: per-frame `camera_to_body_rotation` (checked proper rotation) and `mount_flu_m` (`:806-809`); trained
  camera translation `[0.08, 0, 0.03]` m from the contract.
- Source intrinsics: per-frame `intrinsics {width, height, fx, fy, cx, cy}` (`:233-245, 791`), pinhole, no
  distortion model: the frame must carry `aligned=True` and `rectified=True` (`:789-790`). Refused if coarser than the
  trained angular resolution (`sfx < tfx`, `:794-796`).
- Target intrinsics: 312×234, fx = 237.04, fy = 236.73, cx = 155.5, cy = 116.5 (INFERRED arithmetic from
  `camera_policy_contract_cams2.py:258-262` with 66.7°/52.6°).
- Depth: optical z in metres → 3-D points → per-pixel minimum level-camera z → range = z / cos (`:896-911, 850-856`),
  matching the simulator's range-along-ray encoding (`navrl_depth_model.py:21-22`).

### Q4. How are regions left unobserved by reprojection marked?

IMPLEMENTED (`camera_policy_runtime.py:912-946, 2063-2065`):
- A trained pixel that received a valid sample → its minimum range.
- Only sensor-invalid rays landed on it → `sensor_invalid`.
- Nothing landed (tilt band outside the source FOV, disocclusion behind a near edge, uncovered border) → `no_return`,
  colour 0.
- An *interior* sampling hole (imaged, enclosed, unsampled) → the whole frame is **refused** (`:937-941`).
- `_preprocess_cams2` then sets every `sensor_invalid | no_return` pixel (and removed floor/ceiling returns) to
  `max_camera_range` = 20 m (`:2063-2065`), which perception reads as **no return = free** (see Q5). The contract states
  this explicitly: `depth.invalid_encoding = "no_return"` (`camera_policy_contract_cams2.py:272-275`).
- There is no separate "unobserved" channel in the 898-D observation; unobserved, invalid and free are the same value.

### Q5. Are invalid depth and free space confused?

**Yes, by design, in both sim and runtime. IMPLEMENTED and DECLARED.**
- Sim encoding chain:
  - depth-model invalid (MinZ 0.315 m / MaxZ 20 m / holes) → 20 m (`navrl_depth_model.py:154-164`);
  - measured masks + top 10 rows → 20 m (`navrl_cams3.py:243-246`);
  - target pixels → 12 m (`navrl_perception.py:1910-1912`).
  - renderer no-hit is `far_plane` (`navrl_detector.py:46`), clamped at 10 m (`:933-938`).
  - In the fusion, a column/sector value ≥ 10 m becomes the LiDAR no-return 12 m (`navrl_perception.py:216-229,
    1913-1915`) → static scan 1.0 (`:1922`), not eligible as an obstacle token (cluster_sector, `:267`), and in the
    governor no-return → full clearance (`navrl_sensor_ablation.py:144-146`; `speed_governor.py:218-221`) → riskcap
    releases to 2.5 m/s.
- The depth-model docstring calls this "optimistic: a bar closer than MinZ disappears instead of being clamped to
  MinZ" (`navrl_depth_model.py:29-31`, DECLARED). The contract lists it as open item P1-3 ("textureless/IR-off
  invalid regions read as free space", `camera_policy_contract_cams2.py:42-46`, DECLARED).
- Runtime: identical encoding (Q4), so there is no train/test mismatch in the encoding itself. The hazard is semantic:
  the policy cannot distinguish "unknown" from "free".
- Mitigations that exist:
  - the sector rule makes a 5° bin "free" only when fewer than 24 of its ≈23 columns × 234 rows of pixels carry a
    near valid range (`navrl_cams3.py:340-351`, INFERRED count);
  - the blind cap limits motion outside the FOV (a rule, not an observation).
- Also free-by-construction: the 236 out-of-FOV scan slots (1.0) and the target-carved bins (12 m).

### Q6. Timestamp alignment and delay models

- **Sim alignment (IMPLEMENTED)**:
  - RGB and depth come from one `_render` call on one state (`navrl_detector.py:916-991`).
  - Ego state is read from the same post-physics state, except the derived yaw/velocity/body-rate tensors, which are
    one physics substep (10 ms) older (Q1).
  - There is no camera exposure/readout model, no depth latency, no estimator latency and no ego-state noise:
    `NAVRL_POSE_NOISE_*` are unset and `training=False` skips image noise.
- **Delay models in sim**:
  1. Action delay k ~ U{1, 2} control steps (100–200 ms), drawn per env at every reset, applied to the whole 4-D
     action, zero before the first action of the episode (`navrl_cams2.py:119-143`). IMPLEMENTED.
  2. Detection latency from the P9 injector. Per-sample latency is drawn from the recorded table and rounded to steps
     (`navrl_empirical_error.py:128-129, 179-203`). In `results/perception_p9_2026-09-09/p9_error_injector.json` the
     samples round to 0 steps in ≥ 99.5 % of cases and to 1 step otherwise (bin 1: 0.5 %, bin 2: 0.1 %, bin 3: 0.2 %;
     max 121 ms; computed here from the JSON). The delayed detection is lifted with the capture-time pose
     (`navrl_perception.py:1249-1269, 2211-2214`; `latency_ego_motion_fix` default on, `navrl_task_config.py:330`).
     IMPLEMENTED. The obstacle depth is not delayed.
  3. Fixed `NAVRL_DETECTION_LATENCY_S` = 0 (mutually exclusive with P9, `navrl_perception.py:961-962`).
  4. Actuation: Lee attitude loop, motor time constant 20–40 ms, 0.1 s zero-order hold of each command. IMPLEMENTED.
- **Runtime alignment (IMPLEMENTED, `camera_policy_runtime.py:1982-2000, 1905-1920`)**:
  - RGB, depth and state stamps must be on one shared clock, within 25 ms of each other, no older than 0.35 s,
    strictly increasing, and spaced 0.1 ± 0.025 s.
  - A step whose capture-to-proposal age implies more than 2 steps (age ≥ 0.25 s) is refused.
  - Downstream gateway/MAVROS/PX4 latency is not seen by the runtime. The contract records it as unmeasured
    (`camera_policy_contract_cams2.py:37-40`, DECLARED).
  - The previous-action channel uses a fixed operator estimate k_hat ∈ {1, 2} instead of the true delay
    (`:2125-2130`).
  - No delay is applied to the published command: the vehicle's own latency plays that role (DECLARED,
    `PREVIOUS_ACTION_NOTE`).
- **Orin step time**: UNKNOWN. The code comment cites a vehicle-side measurement of 337 ms capture→result with
  1 thread (`camera_policy_runtime.py:1724-1726`, 2026-11-26, earlier runtime). The RT-S3W handoff README says the
  Orin NX value is not measured; the host CPU median is ≈46 ms
  (`docs/evidence/camonly_2026-11-04/rt_s3w/handoff_README_KO.md:38`). INFERRED: 337 ms would exceed the 0.25 s
  refusal threshold, so every step would be refused.

### Q7. Frames of velocity and angular velocity

IMPLEMENTED:
- **Observation, linear velocity**: world velocity rotated by the yaw-only quaternion = level vehicle frame (FLU),
  3-D including vz, divided by 2.5 (`navrl_perception.py:2334`; input `robot_linvel` world, `navrl_task.py:6458`).
- **Observation, angular velocity**: `robot_body_angvel[:, 2]` = body-frame z rate under full attitude, divided by
  1.5708 (`navrl_task.py:6472-6473`; `base_multirotor.py:294`). The runtime uses the estimator `yaw_rate_rps`, which
  the ROS adapter takes from the Odometry body angular.z (`camera_ros2_adapter.py:428-430`; DESIGN.md:345 "small-tilt
  approximation"). Consistent body-z convention.
- **Observation, target and obstacles**: KF in world frame; tokens in the vehicle frame of each snapshot
  (`navrl_perception.py:2154-2155, 1995-1996`).
- **Action xy**: level vehicle frame, rotated to world inside the controller with the current yaw at 100 Hz
  (`base_lee_controller.py:141-143`).
- **Action yaw**: Euler yaw rate (about world z), converted to body rates and clamped on body z
  (`velocity_control.py:87-91`; `base_lee_controller.py:153-155`). Observation (body z rate) and action (Euler yaw
  rate) differ under tilt by about cos φ cos θ (INFERRED).
- **Action vz**: world z.
- **Runtime outputs**: `velocity_vehicle_flu_mps` (level frame) and `velocity_world_enu_mps`, rotated once with the
  capture yaw (`camera_policy_runtime.py:2228-2230`).
  - The SITL MAVLink path uses the capture-yaw world vector (`sitl_camera.py:236-241`). With up to 0.2 s of delay at
    1.57 rad/s that is a heading error of up to ≈0.31 rad (INFERRED).
  - The ROS 1 design proposes rotating at the latest yaw at 20 Hz (DESIGN.md:26, D4). DECLARED, not implemented.

### Q8. Which policy outputs are overwritten?

IMPLEMENTED unless marked:

| Output | Overwrite / transform | Evidence |
|---|---|---|
| all 4 | replaced by a_{t−k}, k ∈ {1,2} (sim only) | `navrl_cams2.py:129-133` |
| vz (a2) | **fully overwritten** by altitude PI 4·e + 1.0·∫e, clamp ±2.5 m/s, target 1.5 m; a2 survives only in `prev_action[2]` | `navrl_task.py:4979-5002, 5053`; `navrl_task_config.py:458-463` |
| vx, vy | per-axis clamp → riskcap norm cap 2.0–2.5 m/s (clearance from the camera-fused scan; command outside FOV gets clearance 0 → 2.0) | `navrl_task.py:4967`; `speed_governor.py:465-474`; `navrl_sensor_ablation.py:181-183` |
| vx, vy | camsafe blind cap: bearing outside ±33.35° → ≤ 1.0 m/s (so a pure lateral command never exceeds 1 m/s) | `navrl_camsafe.py:85-92, 163-174` |
| vx, vy | controller: 45° tilt limit scales horizontal force; tilt thrust compensation | `velocity_control.py:34-78` |
| yaw (a3) | ×1.5708 × governor yaw scale (= 1: yaw cap disabled; the ablation refuses it, `navrl_sensor_ablation.py:186-193`); controller clamps body-z rate at 1.5708 | `navrl_task.py:5006-5008`; `base_lee_controller.py:153-155` |
| prev_action | xy = governed+capped **delayed** command, z/yaw = **current raw** action (mixed time) | `navrl_task.py:5051-5057`; contract `previous_action` (`camera_policy_contract_cams2.py:268`) |
| Runtime vz | published 0; ROS 1 design: Z **position** 1.5 m held by PX4 (vz ignored) | `camera_policy_runtime.py:2228-2230`; DESIGN.md:25, 259 (DECLARED) |
| Runtime yaw | a3·1.5708, PX4 only limits by MC_YAWRATE_MAX 200°/s | `camera_policy_contract_cams2.py:67-68, 94-95` (DECLARED) |

Not overwritten: the evaluation-only yaw clip is refused for S3-W (`tools/camref_entry.py:196-197`).

### Q9. Reset of hidden state between rollouts

The policy is feed-forward (`is_rnn` False, `navrl_transformer_network.py:152-153`). Its memory is the KF tracker, the
5×0.5 s histories, the latency ring buffers, the P9 Markov state, the action-delay buffer and the altitude-PI integral.

- **Sim, reset (IMPLEMENTED)**:
  - `NavRLTask.reset_idx` → `detector.reset_idx`, `perception.reset_idx`, `prev_action = 0`, `_visible_now = False`
    (`navrl_task.py:4897-4902`); `_z_err_integral`, `prev_vel_w`, `prev_pos/rel` (`:4890-4895`).
  - `perception.reset_idx` clears the tracker, the robot/target/obstacle histories, `last_target_like`, the P9
    state and all latency buffers (`navrl_perception.py:1193-1219`).
  - The cams2 wrapper zeroes the action history and redraws k (`navrl_cams2.py:135-143`).
  - The robot reset redraws controller gains and vehicle factors (`base_multirotor.py:201-202`; `navrl_vehicle_rand.py`
    reset wrapper `:322-328`).
- **Sim, not reset (IMPLEMENTED, judged intentional)**:
  - the global `perception.step_count`, so the history roll phase is arbitrary per env (`:2175`);
  - the measured-mask pointer and the depth-model RNG (sensor processes; `navrl_cams3.py:189, 195-206`);
  - the inactive detector-noise Markov chain (`:909-914`, comment says deliberate).
  - No defect found here.
- **Sim ordering**: finished envs are reset and re-rendered before the next observation, so the first observation of
  an episode uses the fresh spawn and `prev_action = 0` (`navrl_task.py:5168-5175`). IMPLEMENTED.
- **Runtime (IMPLEMENTED)**:
  - `reset()` clears perception (tracker, histories, buffers), sets `step_count = 0`, zeroes `prev` and the k_hat
    action history, and clears the stamps (`camera_policy_runtime.py:1934-1948`). It runs at construction and on
    explicit reset.
  - Any refusal before `observe` leaves history untouched (`:2195`). Because `_last_now` is not advanced, the next step
    fails the 10 Hz period check and forces a reset (`:1997-1999`, INFERRED).
  - When a live flight session resets (prime, revoke, takeover) is defined only in the ROS 1 design ("a new prime
    needs ~stop + a fresh policy session reset", DESIGN.md:429). DECLARED, not implemented.
  - Suspected, not confirmed: if the policy runs during PRIMING/hover before OFFBOARD, the action history fills with
    commands that were never applied. Confirm in the shadow test by comparing `/motar/px4/applied` with the runtime
    history (DESIGN.md 6.5 / Q7 open).

### Q10. Can training-only ground truth reach the actor input?

**No path found in the S3-W perception configuration.** Each candidate path, traced:

- **Target pose**: passed only to the renderer (`navrl_task.py:6461-6463`); perception's API has no target argument
  (`navrl_perception.py:2184-2199`). IMPLEMENTED.
  - Caveat: the "detector" is effectively an oracle silhouette. The renderer paints the exact mesh mask flat red
    (`navrl_detector.py:969-974`) and the colour rule recovers it, so detection quality before P9 equals a ground-truth
    mask. P9 then injects misses, false locks and offsets from mask-derived statistics only
    (`navrl_perception.py:1669-1675`).
- **Segmentation / GT visibility**: `segmentation_pixels` is read only by the reward (`navrl_camsafe.py:195`) and by
  the legacy 1265-D vision path, which **does** put the LiDAR target mask into its actor (`navrl_task.py:6408-6409,
  6428`). That path is not used by S3-W (perception mode, `:6336-6338`), but it is a hazard if anything reuses it.
  `_visible_now` (perception-derived) feeds the reward and the cams2 capture rule only.
- **LiDAR raycast**:
  - The ablation wrapper replaces every LiDAR bin by 12 m before the original `observe` runs
    (`navrl_sensor_ablation.py:92-102`).
  - The raw scan is stored as `_ablation_raw_lidar_m` and `_ablation_raw_target_like`, which are used only for the
    `*_obs_only` governor modes, not for `no_lidar` (`:97, 109-127, 175-177`).
  - The governor scan is fully replaced by camera values and no-return (`:131-148`).
- **r_ss reads the simulator raycast: CONFIRMED (IMPLEMENTED).**
  - camsafe's replacement `add_static_safety_reward` uses `self._lidar_distance_m()` = warp LiDAR `depth_range_pixels`
    (360°, 72×4, 12 m), clipped at 4 m, with target returns removed via `segmentation_pixels == 50`
    (`navrl_camsafe.py:190-200`; `navrl_task.py:6013-6017`). The module docstrings call it training-only
    (`navrl_sensor_ablation.py:29`).
  - INFERRED consequence: the reward depends on out-of-FOV obstacles that neither the actor nor the critic observes.
- **Critic**:
  - `states` = 898 actor obs + 8 GT extras: rpos_veh/dist (3), dist/40, target vel_veh/2 (3),
    closing/(2.5+2) (`navrl_task.py:6520-6540`).
  - These are consumed only by the central-value MLP (`ppo_navrl_perception_transformer.yaml:73-84`).
  - In rl_games, with a central value net the actor network's own value head gets no loss
    (`rl_games/algos_torch/a2c_continuous.py:75`, installed copy; the repo's custom agent subclass was not audited).
  - The player drops `states` (`runner.py:70` comment). The critic has no LiDAR input.
- **Ego state**: perfect simulator pose/velocity (no estimator model). This is not a target leak but a sim-to-real gap.
- **Initial conditions**:
  - The FOV curriculum rotates the spawn yaw toward the GT target (`navrl_task.py:2460-2482`), active only before
    saturation.
  - CAM-DX1 in-view start is evaluation-only.
  - These shape the episode start, not the actor input.

---

## Suspected issues and design-relevant observations (not confirmed defects)

| # | Observation | Status | How to confirm |
|---|---|---|---|
| S1 | Obstacle depth is a 40×24 ray cast (1.67°/column) bilinearly upsampled to 312×234: a 0.20–0.30 m thin bar (`bars_h3_thin`) beyond ≈7–10 m can fall between ray columns, and edges produce interpolated "flying-pixel" ranges. The sector rule's thin-obstacle gain is computed on 312 columns that are interpolated from 40. | code IMPLEMENTED (`navrl_detector.py:334-338, 927-938`); 40×24 DECLARED as P1-3 (`camera_policy_contract_cams2.py:42-46`); miss/flying-pixel effect INFERRED | Render a thin bar at bearings between and on raycast columns at 3–10 m; compare the k=24 sector value with exact geometry |
| S2 | The sim has no floor or ceiling (`create_ground_plane=False`, bars only); a real camera sees the floor in the lower rows beyond ≈3 m at 1.5 m altitude. The sector rule reduces over all rows, so any floor pixels that survive removal become near obstacles in every bin. | sim IMPLEMENTED (`navrl_bars_env.py:60`); runtime floor removal default ON (`camera_policy_contract.py:29`); effect INFERRED | Replay the 2026-11-26 OAK-D recordings through the runtime with floor removal on/off; log per-bin sector ranges |
| S3 | `prev_action` mixes times: xy = governed a_{t−k}, z/yaw = raw a_t; the executed yaw is a_{t−k}. | IMPLEMENTED; DECLARED in the contract | Sim ablation (not run): feed delayed yaw in prev_action and compare training curves |
| S4 | The sim governs and blind-caps the delayed action on the newest frame (application time); the runtime governs a_t at capture time, and the vehicle executes it k steps later on an older frame. | DECLARED P2-4 (`camera_policy_contract_cams2.py:47-49`); IMPLEMENTED both sides | GPU parity with episode-level delay, as P2-6 asks |
| S5 | The runtime detector is the red colour rule; the real target is an unpainted drone, so the target token stays zero unless a detector paints a mask (ROS 1 D8, design only). | DECLARED (contract `detector.kind = bootstrap_red`, `camera_policy_contract_cams2.py:276-277`; DESIGN.md:30, 172-242) | Desk/shadow test with the real target in view: `camera_visible` rate |
| S6 | Derived yaw/velocity/body-rate tensors are 10 ms stale against position at observation time. | IMPLEMENTED path; impact INFERRED small | Log the yaw difference (Q1) |
| S7 | P9 latency is almost always 0 steps, so the policy expects same-frame detections; real detector latency adds to the capture age. | computed from the P9 JSON; DECLARED in DESIGN.md:237-238 | Measure detector latency on the Orin |
| S8 | Height feature z/4.5 assumes estimator z = height above the floor; the sim altitude loop is a velocity PI on true height, PX4 holds EKF-origin z. | DECLARED P2-5 (`camera_policy_contract_cams2.py:50-51`), DESIGN.md:324-331 | Flight log: EKF z versus a rangefinder or tape height |
| S9 | Reward r_ss and the visibility bonus use information the critic does not get (360° LiDAR). | INFERRED design implication | Value-error analysis split by out-of-FOV obstacle proximity |
| S10 | The blind cap turns the action into a forward cone: \|v\| > 1 m/s is only possible within ±33.35° of the nose; lateral dodging is limited to 1 m/s. | IMPLEMENTED | — (design choice) |
| S11 | The SITL/MAVLink path rotates the command once at capture yaw, while the sim controller re-rotates at 100 Hz with the current yaw. | IMPLEMENTED (`sitl_camera.py:236-241`); fix DECLARED (D4) | — |
| S12 | The sim vehicle is a 0.25 kg body with a thrust cap that makes T/W 2.83–4.23; the real vehicle is 1.1 kg with measured T/W ≈ 3.5. Equivalence is argued only for scaled mass/inertia/gains; drag and the PX4 cascade are not modelled. | DECLARED (`navrl_vehicle_rand.py:36-45`); PX4 behaviour UNKNOWN | Hover/step-response flight logs versus sim step response |

---

## (c) 구성별 요약표

| 구성 | 현재 구현 | 실기와의 차이 | 증거 | 설계 영향 |
|---|---|---|---|---|
| 카메라 자세 | 시뮬 카메라·LiDAR 모두 yaw-only(짐벌 수평) 렌더, 원점 pos+R_yaw·[0.08,0,0.03] | 실기 OAK-D는 기체 고정(roll/pitch 그대로) → 런타임 재투영 필요 | `navrl_detector.py:820-831`; `math.py:176-180`; `warp_sensor.py:186-194` | 기울기 대역(미관측)·자세 추정 오차가 관측에 들어감; 학습 시 자세 기인 FOV 손실 경험 없음 |
| 재투영(런타임) | 추정기 quat(전체 자세)→roll/pitch 잔차로 312×234 수평 카메라로 splat, 픽셀별 최소 z | 왜곡 모델 없음(rectified 필수), 상태 보간 없음(skew ≤25 ms), 내부 구멍은 프레임 거부 | `camera_policy_runtime.py:786-823, 889-946` | 시간 정렬·보간 계층 필요; 기울기 대역 처리 규칙 명시 필요 |
| 장애물 깊이 렌더 | 40×24 ray cast → bilinear 312×234, 원거리 10 m, Euclidean range | 실기는 312×234 이상 해상도 실측 깊이(더 선명, 텍스처 없는 곳 invalid) | `navrl_detector.py:334-338, 927-938`; 계약 P1-3 | 얇은 장애물 누락·flying pixel 의심(S1); sector k=24 효과 재검증 필요 |
| invalid vs free | invalid·미관측·바닥제거·no-hit·타깃 carve 모두 "no return"(=자유)로 인코딩 | 동일 인코딩(학습/런타임 일치) 그러나 의미상 unknown=free | `navrl_depth_model.py:29-31,163`; `navrl_perception.py:216-229`; `camera_policy_runtime.py:2063-2065` | 관측에 validity/unknown 채널 신설 필요(안전 핵심) |
| 바닥/천장 | 시뮬에 바닥·천장 메시 없음(막대만) | 실기는 하단 행에 바닥(≈3 m 이후) 보임 → 런타임 바닥 제거(estimator 높이 단언 필요) | `navrl_bars_env.py:60`; `camera_policy_contract.py:29` | 바닥/하늘/벽 포함 장면 또는 행 분리 표현 필요(S2) |
| 시야(FOV)·정적 스캔 | 72 bin 중 FOV 13 bin만 살아있음, 4행 복사, 236 dim 상수 1.0 | 실기도 동일(LiDAR 없음) | `navrl_perception.py:1916-1922`; ablation `:92-102` | 236+160+5+5 ≈406 상수 dim → 메모리/지도 slot로 재설계 여지 |
| 타깃 검출 | 메시 실루엣을 빨강 단색 도색 → 색 규칙(사실상 oracle mask) + P9 오류 주입 | 실기 타깃은 무도색 드론; 런타임 검출기는 빨강 규칙(물리 NOT_TESTED) | `navrl_detector.py:969-974`; `navrl_perception.py:1599-1690`; 계약 `detector` | 실제 검출기 + 그 오류·지연 통계로 학습 필요(S5, S7) |
| 타깃 추적 | 월드 좌표 CV-KF(dt 0.1, 5 s 기억), capture-time pose로 lift, LiDAR 연계 꺼짐 | 실기 pose는 VIO/EKF 추정치(노이즈·드리프트) | `navrl_perception.py:640-724, 2211-2235, 2085-2091` | ego 추정 노이즈 모델 필요; LiDAR conf 5 dim 상수 |
| ego 상태 | GT pos/vel/yaw/body rate, 노이즈 없음; 파생 텐서 10 ms 지연 | 실기는 OpenVINS+EKF2, 지연·노이즈·리셋 | `navrl_task.py:6457-6478`; `base_multirotor.py:287-300` | estimator 모델·지연 도메인 랜덤화 필요(S6) |
| 높이 특징 | z/(3×1.5), z = 바닥 기준 실제 높이 | 실기 z = EKF 원점 기준 | `navrl_perception.py:2337`; 계약 P2-5 | 높이 기준 정의·검증 필요(S8) |
| 행동 공간 | 4-D tanh, μ-scale(1,0.4,1,1), vx/vy ±2.5 m/s(축별), yaw ±1.5708 rad/s, vz 무시 | 런타임 동일; PX4는 yaw 200°/s만 제한 | `navrl_action_models.py:185-190`; `navrl_task.py:4960-5008` | vz 출력 제거 또는 의미 부여; 축별→노름 제한 일관화 |
| 명령 좌표계 | 수평 차량 프레임 xy, 컨트롤러가 100 Hz로 현재 yaw로 회전 | 런타임/SITL은 캡처 yaw로 1회 회전(ROS1 설계는 20 Hz 최신 yaw) | `base_lee_controller.py:141-143`; `camera_policy_runtime.py:2228-2230`; `sitl_camera.py:236-241` | 게이트웨이 회전 시점 통일(S11) |
| 안전 계층 | riskcap(2.0–2.5 m/s, 카메라 clearance), 시야 밖 1 m/s blind cap | 런타임은 캡처 시점에 적용, 시뮬은 적용 시점(최신 프레임) | `speed_governor.py:465-474`; `navrl_camsafe.py:85-92`; 계약 P2-4 | 필터를 actuation 시점 최신 프레임에서 재적용하는 계층 필요(S4) |
| 고도 제어 | 태스크 PI 속도(4e+∫e, ±2.5), 목표 1.5 m | 실기는 PX4 위치 z 유지(EKF 원점), vz=0 송신 | `navrl_task.py:4979-5002`; DESIGN.md:25,259 | 수직 동역학 불일치; 높이 기준 통일 필요 |
| 지연 모델 | 행동 지연 k∈{1,2}(에피소드별), P9 검출 지연 0/1 step, 모터 τ 20–40 ms, ZOH 0.1 s | 실측 capture→PX4 지연 미측정; Orin 스텝 시간 미측정 | `navrl_cams2.py:119-143`; P9 JSON; README `:38` | 지연 측정 후 분포 재설정; 0.25 s 거부 임계와 Orin 성능 확인 |
| 이전 행동 채널 | xy=지연·governor·cap 거친 a_{t−k}, z/yaw=현재 a_t | 런타임은 고정 k_hat로 근사, 실제 적용 명령 피드백 없음 | `navrl_task.py:5051-5057`; `camera_policy_runtime.py:2114-2131` | applied-command 피드백(설계 6.5) 또는 채널 재정의(S3) |
| 리셋 | 시뮬: tracker·history·지연버퍼·cams2 이력·PI 적분 리셋 | 런타임: reset()은 있으나 비행 중 호출 시점은 ROS1 설계에만 존재 | `navrl_task.py:4890-4902`; `navrl_perception.py:1193-1219`; `camera_policy_runtime.py:1934-1948` | 세션 상태기계(prime/revoke)와 정책 리셋 결합 구현 필요 |
| GT 누출 | actor 입력 경로 없음; r_ss=원시 LiDAR(학습 전용); critic=GT 8 dim | 해당 없음 | `navrl_camsafe.py:190-200`; `navrl_task.py:6520-6540`; yaml `:73-84` | 보상·critic의 비관측 정보 의존 → 가치 분산(S9); 레거시 1265-D 경로 재사용 금지 |
| 기체 동역학 | 0.25 kg 본체 + 추력 상한(T/W 2.83–4.23), Lee 100 Hz, 45° tilt, 게인 ±20 % | 실기 1.1 kg, PX4 v1.17 캐스케이드, T/W≈3.5 | `navrl_vehicle_rand.py:1-45`; `velocity_control.py` | 실기 스텝 응답으로 동역학/컨트롤러 동정 필요(S12) |
| 비행 경로 수용 | 런타임 replay만 S3-W 수용(command_sent False) | ROS2 노드·MAVLink companion은 CAM-S2 거부; ROS1 포트 미구현 | `camera_ros2_node.py:75-78`; `camera_companion.py:80-82`; `camera_policy_runtime.py:2244` | 비행 통합 계층(ROS1+MAVROS) 신규 구현 필요 |

---

## UNKNOWN / not determined here

- Orin NX step time for S3-W, the real capture→PX4 latency L, and the k_hat the vehicle needs.
- PX4 v1.17 offboard behaviour for the design's mask 1507: yaw-rate path, velocity limits (`MPC_XY_VEL_MAX`), and how
  z-position hold interacts with velocity xy.
- The real tilt distribution in flight, and how often reprojection leaves untrained bands (not imaged → free).
- The real invalid-depth share on bars and on the target at 1–10 m with the vehicle's OAK-D configuration (RT-S3W
  review P3-1 asks for the top-10-row share).
- The ≈6-dim difference between the code-derived structural constants (406) and the running-variance count (≈412).
- Whether the repo's custom rl_games agent (`early_stop_a2c_agent.py`) changes central-value handling (not audited).

## 20-line summary

1. S3-W = camera-only 898-D feed-forward Transformer, a 4-D tanh action, 10 Hz policy, 100 Hz Lee controller (sim).
2. HEAD source of every simulator module used by S3-W equals the trained bytes (receipt SHA match).
3. The vehicle flies with full attitude; the simulated camera (and LiDAR) are rendered yaw-only/level.
4. The runtime rebuilds that level camera by reprojecting body-fixed OAK-D depth with the estimator's roll/pitch.
5. Reprojection inputs: estimator quat_xyzw, per-frame extrinsics and intrinsics; trained target 312×234, fx ≈ 237.
6. Unobserved, sensor-invalid, floor-removed and no-hit pixels all become 20 m = "no return" = free, in sim and runtime.
7. Invalid = free is declared "optimistic" in the code; the observation has no validity/unknown channel.
8. Sim RGB/depth/state come from one instant (derived yaw/vel/rate 10 ms stale); no estimator noise or latency.
9. Delay models: action delay k ∈ {1,2} per episode; P9 detection latency 0 steps in ≥ 99.5 % of samples; motor τ 20–40 ms.
10. Observation velocity = level vehicle frame; angular rate = body z; action = level-frame xy plus Euler yaw rate.
11. vz is always overwritten (altitude PI in sim, PX4 z-position hold in the ROS 1 design); a2 lives on only in prev_action.
12. xy is capped by riskcap (2.0–2.5 m/s) and by a 1 m/s blind cap outside ±33.35°; yaw = a3 × 1.5708.
13. prev_action mixes the delayed governed xy with the current raw z and yaw; the runtime approximates it with a fixed k_hat.
14. Sim reset clears the tracker, histories, latency buffers, delay history and PI integral; the history-roll phase stays global.
15. The runtime reset exists, but when it fires in flight is only designed (ROS 1), not implemented.
16. No GT path into the actor found; r_ss reads the raw 360° simulator LiDAR (training only); the critic gets 8 GT dims.
17. The legacy 1265-D vision path does put the LiDAR target mask in its actor; S3-W does not use it, so do not reuse it.
18. Obstacle depth is a 40×24 ray cast upsampled to 312×234; a thin-bar miss is suspected, not confirmed.
19. Only the runtime replay accepts S3-W (command_sent False); the ROS 2 node and the MAVLink companion refuse CAM-S2.
20. Biggest redesign levers: a validity channel, floor/sky scenes, a real detector, estimator noise/latency, a flight integration layer.
