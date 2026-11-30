# PX4 overlay for MOTAR vNext SITL (v1.17.0, the vehicle's firmware)

Copies of the files this unit added to the local PX4 checkout `~/workspaces/px4_ws/PX4-Autopilot-v1.17.0`
(tag v1.17.0, commit d6f12ad1c4 = the vehicle's firmware, shallow). Until 2026-11-30 16:38 the same checkout was
v1.18.0 (`PX4-Autopilot-v1.18.0`, 935addf1d6); it was converted in place (fetch v1.17.0, re-apply this overlay,
rebuild; `~/motar_tmp/vnext_20261130/px4_v117_inplace/`) and the v1.18.0 objects were pruned. This folder was
`ros1/px4_v118_overlay/` until then.

**Correction 2026-11-30 (D-2026-11-30-5):** the vehicle runs **v1.17.0** (`d6f12ad1c4`), read from the flight controller
by the vehicle team (`field_data/jetson_reply_2026-11-30/R2_px4/px4_version_20261130_145552.txt`). The SITL now runs v1.17.0 (converted the same day).

- `10093_gazebo-classic_motar_r250` goes in `ROMFS/px4fmu_common/init.d-posix/airframes/`. It is also registered in that
  directory's CMakeLists.txt and in `src/modules/simulation/simulator_mavlink/sitl_targets_gazebo-classic.cmake`.
  SITL reads the build copy `build/px4_sitl_default/etc/init.d-posix/airframes/`, which a PX4 build copies from ROMFS;
  after editing, copy the file there too (or rebuild).
  The airframe carries the vehicle's own parameters from the 11-26 dump (taken on v1.17.0). On v1.17.0 all of them exist
  (on the earlier v1.18.0 proxy, MC_AT_START, MPC_LAND_RC_HELP and MPC_USE_HTE did not).
  **SITL-only deviation (2026-11-30):** `MPC_THR_HOVER` 0.25 -> 0.385, the hover thrust PX4 estimated for this Gazebo
  model (reason in the file). Not a vehicle value.
- `motar_r250.sdf.jinja` and `model.config` go in `Tools/simulation/gazebo-classic/sitl_gazebo-classic/models/motar_r250/`.
  Generate the sdf with `scripts/jinja_gen.py` (needs jinja2; the `px4` conda env has it):
  `cd .../sitl_gazebo-classic && python scripts/jinja_gen.py models/motar_r250/motar_r250.sdf.jinja $PWD`, then
  `GAZEBO_MODEL_PATH=$PWD/models gz sdf -k models/motar_r250/motar_r250.sdf`.
  Mass, inertia and motor values are DECLARED or INFERRED priors (see the file header).
  **Camera (2026-11-30, spec §22.1):** OAK-D-like forward RGB-D from one Gazebo depth sensor with
  `libgazebo_ros_openni_kinect.so`: `/oak/rgb/image_raw` (bgr8, 624 x 468, 30 Hz), `/oak/rgb/camera_info`,
  `/oak/sim/depth_m` (32FC1 m, NaN outside 0.315-10 m), `/oak/stereo/camera_info`, `/oak/sim/points` (only when
  subscribed); `ros1/motar_vnext_ros/scripts/sim_depth_to_mm.py` republishes the depth as `/oak/stereo/image_raw`
  (16UC1 mm, 0 = invalid), the vehicle driver's format. Frame `oak_rgb_camera_optical_frame` (static TF from
  `base_link` in the launch file). Iris visual meshes are drawn at half scale (visual only) so the body and props stay
  out of the image.

## Running

`source ros1/motar_vnext_ros/sitl_env.sh && roslaunch motar_vnext_ros sitl_r250.launch` (headless by default).

- The launch file inlines PX4's `posix_sitl.launch` so that gzserver runs with `--lockstep`; without it the camera
  published 56-78 unique frames per sim second in 4 ms bursts instead of 30 Hz.
- It starts the VIO emulator, the command gateway (`cmd_gateway.py`, spec §21.8; input layout in its docstring) and,
  with `camera:=true` (default), the depth adapter and the optical-frame TF.
- **Arming:** the boot mode AUTO.LOITER (Hold) requires a global position (found on the v1.18.0 proxy, to be re-checked on v1.17.0; `mode_req_global_position`
  covers Mission, Loiter and RTL), and the EV-only EKF2 has none, so `commander check` and MAVROS arming fail in Hold
  ("Arming denied: Resolve system health failures first"; the event `check_modes_global_pos` is sent only as a MAVLink
  event, which is why the console shows no reason). OFFBOARD needs a recent setpoint stream (`check_modes_offboard_signal_lost`).
  The gateway streams zero setpoints from start-up, so: `set_mode OFFBOARD`, then arm. No parameter change is needed.
- Smoke test: `~/motar_tmp/vnext_20261130/sitl_smoke/smoke4_gateway.sh` (results and tables in that folder).
