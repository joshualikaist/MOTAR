#!/usr/bin/env bash
# Source me: environment for MOTAR vNext SITL (PX4 v1.17.0 = the vehicle's firmware + Gazebo Classic + ROS Noetic).
unset LD_LIBRARY_PATH PYTHONPATH PYTHONHOME   # ~/.bashrc puts the aerialgym conda libs on LD_LIBRARY_PATH
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
PX4_DIR=${PX4_DIR:-/home/fair/workspaces/px4_ws/PX4-Autopilot-v1.17.0}
source /opt/ros/noetic/setup.bash
source "$PX4_DIR/Tools/simulation/gazebo-classic/setup_gazebo.bash" "$PX4_DIR" "$PX4_DIR/build/px4_sitl_default" >/dev/null
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export ROS_PACKAGE_PATH="$ROS_PACKAGE_PATH:$PX4_DIR:$PX4_DIR/Tools/simulation/gazebo-classic/sitl_gazebo-classic:$HERE"
