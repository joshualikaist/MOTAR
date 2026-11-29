"""MOTAR vNext modules (D-2026-11-30-1; spec docs/plans/vnext_design_spec_2026-11-30.md).

Pure torch / numpy. Nothing here imports aerial_gym or Isaac Gym, so every module runs and is tested on the CPU and
can later be called from an Isaac Gym task, a Gazebo/ROS node or the onboard runtime with the same code path.

Frames (spec section 5.1):
  O  gravity-aligned local odometry frame (ENU-like: z up). In simulation this is the world frame.
  B  body FLU (x forward, y left, z up).
  H  heading frame: origin at the body, z up, x = horizontal projection of body x.
  C  camera optical frame (x right, y down, z forward); OAK-D depth is aligned to the RGB optical frame.
  M  map frame: axes parallel to O, origin on the voxel lattice near the vehicle (integer voxel shifts only).
Quaternions are xyzw, as in the rest of the repository.
"""
