# PX4 v1.18.0 overlay for MOTAR vNext SITL

Copies of the files this unit added to the local PX4 checkout `~/workspaces/px4_ws/PX4-Autopilot-v1.18.0`
(tag v1.18.0, commit 935addf1d6, shallow clone).

**Correction 2026-11-30 (D-2026-11-30-5):** the vehicle runs **v1.17.0** (`d6f12ad1c4`), read from the flight controller
by the vehicle team (`field_data/jetson_reply_2026-11-30/R2_px4/px4_version_20261130_145552.txt`). This v1.18.0 SITL is a
proxy until a v1.17.0 SITL is rebuilt (disk decision pending).

- `10093_gazebo-classic_motar_r250` goes in `ROMFS/px4fmu_common/init.d-posix/airframes/`. It is also registered in that
  directory's CMakeLists.txt and in `src/modules/simulation/simulator_mavlink/sitl_targets_gazebo-classic.cmake`.
  The airframe carries the vehicle's own parameters from the 11-26 dump (taken on v1.17.0). Three of them do not exist
  in v1.18.0: MC_AT_START, MPC_LAND_RC_HELP and MPC_USE_HTE. A v1.18 dump from the vehicle is requested as R2.
- `motar_r250.sdf.jinja` and `model.config` go in `Tools/simulation/gazebo-classic/sitl_gazebo-classic/models/motar_r250/`.
  Generate the sdf with `scripts/jinja_gen.py`. Mass, inertia and motor values are DECLARED or INFERRED priors (see the
  file header).

Run: `source ros1/motar_vnext_ros/sitl_env.sh && roslaunch motar_vnext_ros sitl_r250.launch`.
