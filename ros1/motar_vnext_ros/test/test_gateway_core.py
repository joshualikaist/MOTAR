#!/usr/bin/env python3
"""Offline checks of cmd_gateway.GatewayCore (no ROS needed). Yaw cap 90 deg/s (D-2026-11-30-6). Each negative check has a positive control.
Run: python3 -I test_gateway_core.py   (prints PASS/FAIL per check, exit 1 on any FAIL)."""
import importlib.util
import math
import sys

import pathlib
SRC = str(pathlib.Path(__file__).resolve().parents[1] / "scripts" / "cmd_gateway.py")
spec = importlib.util.spec_from_file_location("cmd_gateway", SRC)
gw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gw)

fails = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (" | " + detail if detail else ""))
    if not cond:
        fails.append(name)


def core():
    c = gw.GatewayCore()
    c.set_pose(0.0, 1.5, 0.0)
    return c


def close(a, b, tol=1e-9):
    return abs(a - b) <= tol


# 1 never commanded -> hover, flagged, not counted as a stale event
c = core()
o = c.step(0.0)
check("never_commanded_hover", o[:4] == (0.0, 0.0, 0.0, 0.0) and o[4] & gw.F_NEVER and o[4] & gw.F_STALE
      and c.counts["stale_events"] == 0, str(o[:5]))

# 2 positive control: fresh in-limit VEL3D command passes unchanged (yaw 0)
c = core()
c.set_command([0.0, 0.5, 0.2, 0.1, 0.3, gw.VEL3D, 0.0, 7])
o = c.step(0.1)
check("fresh_passthrough", close(o[0], 0.5) and close(o[1], 0.2) and close(o[2], 0.1) and close(o[3], 0.3)
      and o[4] == 0 and o[8] == 7, str(o))

# 3 rotation: yaw +90 deg, forward 1 m/s -> world +y; left 1 m/s -> world -x
c = gw.GatewayCore()
c.set_pose(0.0, 1.5, math.pi / 2)
c.set_command([0.0, 1.0, 0.0, 0.0, 0.0, gw.VEL3D, 0.0])
o = c.step(0.05)
check("rotate_forward_yaw90", close(o[0], 0.0, 1e-12) and close(o[1], 1.0), str(o[:2]))
c.set_command([0.05, 0.0, 1.0, 0.0, 0.0, gw.VEL3D, 0.0])
o = c.step(0.1)
check("rotate_left_yaw90", close(o[0], -1.0) and close(o[1], 0.0, 1e-12), str(o[:2]))
# the same H command re-rotated after the yaw changed (latest yaw at send time)
c.set_pose(0.1, 1.5, math.pi)
o = c.step(0.12)
check("rerotate_latest_yaw", close(o[0], 0.0, 1e-12) and close(o[1], -1.0), str(o[:2]))

# 4 clamps (negative) with direction preserved
c = core()
c.set_command([0.0, 3.0, 4.0, 2.0, math.radians(120), gw.VEL3D, 0.0])
o = c.step(0.1)
check("clamp_vxy_direction", close(math.hypot(o[0], o[1]), 1.5) and close(o[1] / o[0], 4.0 / 3.0)
      and o[4] & gw.F_CLAMP_VXY, str(o[:2]))
check("clamp_vz", close(o[2], 0.5) and o[4] & gw.F_CLAMP_VZ, str(o[2]))
check("clamp_yaw_rate", close(o[3], math.radians(90)) and o[4] & gw.F_CLAMP_YAW, str(math.degrees(o[3])))
c.set_command([0.1, 0.0, 0.0, -2.0, -math.radians(120), gw.VEL3D, 0.0])
o = c.step(0.15)
check("clamp_negative_sides", close(o[2], -0.5) and close(o[3], -math.radians(90)), str(o[2:4]))
check("clamp_counts_nonzero", c.counts["clamp_vxy"] == 1 and c.counts["clamp_vz"] == 2
      and c.counts["clamp_yaw_rate"] == 2, str(c.counts))
# boundary: exactly at the limit is not clamped (positive control for the clamp)
c = core()
c.set_command([0.0, 1.5, 0.0, 0.5, math.radians(90), gw.VEL3D, 0.0])
o = c.step(0.1)
check("at_limit_not_clamped", o[4] == 0 and close(o[0], 1.5), str(o[:5]))

# 5 stale: fresh at age 0.29 s, hover at 0.31 s, one stale event, recovers on a new command
c = core()
c.set_command([1.0, 0.5, 0.0, 0.0, 0.2, gw.VEL3D, 0.0])
c.set_pose(1.28, 1.5, 0.0)
o1 = c.step(1.29)
c.set_pose(1.30, 1.5, 0.0)
o2 = c.step(1.31)
check("fresh_before_0p3", close(o1[0], 0.5) and not o1[4] & gw.F_STALE, str(o1[:5]))
check("stale_after_0p3", o2[:4] == (0.0, 0.0, 0.0, 0.0) and o2[4] == gw.F_STALE and c.counts["stale_events"] == 1,
      str(o2[:5]) + " " + str(c.counts["stale_events"]))
c.set_command([1.35, 0.5, 0.0, 0.0, 0.0, gw.VEL3D, 0.0])
c.set_pose(1.35, 1.5, 0.0)
o3 = c.step(1.36)
check("recover_after_stale", close(o3[0], 0.5) and not o3[4] & gw.F_STALE, str(o3[:5]))
# future-stamped command (clock mismatch) -> stale
c.set_command([2.0, 0.5, 0.0, 0.0, 0.0, gw.VEL3D, 0.0])
o4 = c.step(1.40)
check("future_stamp_stale", o4[:4] == (0.0, 0.0, 0.0, 0.0) and o4[4] & gw.F_STALE, str(o4[:5]))

# 6 no pose / old pose -> hover; positive control with fresh pose done above
c = gw.GatewayCore()
c.set_command([0.0, 0.5, 0.0, 0.0, 0.0, gw.VEL3D, 0.0])
o = c.step(0.05)
check("no_pose_hover", o[:4] == (0.0, 0.0, 0.0, 0.0) and o[4] & gw.F_NO_POSE, str(o[:5]))
c.set_pose(0.0, 1.5, 0.0)
c.set_command([0.6, 0.5, 0.0, 0.0, 0.0, gw.VEL3D, 0.0])
o = c.step(0.7)
check("old_pose_hover", o[:4] == (0.0, 0.0, 0.0, 0.0) and o[4] & gw.F_NO_POSE, str(o[:5]))

# 7 invalid input rejected and counted; previous valid command kept
c = core()
c.set_command([0.0, 0.5, 0.0, 0.0, 0.0, gw.VEL3D, 0.0])
ok = c.set_command([0.05, float("nan"), 0.0, 0.0, 0.0, gw.VEL3D, 0.0])
ok2 = c.set_command([0.05, 0.1, 0.0, 0.0, 0.0, 5, 0.0])
ok3 = c.set_command([0.05, 0.1])
o = c.step(0.1)
check("invalid_rejected", not ok and not ok2 and not ok3 and c.counts["invalid_inputs"] == 3 and close(o[0], 0.5),
      str(c.counts["invalid_inputs"]))

# 8 ALT_HOLD: sign, saturation and VEL3D vz ignored
c = gw.GatewayCore()
c.set_pose(0.0, 0.1, 0.0)
c.set_command([0.0, 0.0, 0.0, -0.4, 0.0, gw.ALT_HOLD, 1.5])
o = c.step(0.05)
check("alt_hold_climb_saturates", close(o[2], 0.5) and o[4] & gw.F_ALT_HOLD and o[4] & gw.F_CLAMP_VZ, str(o[2]))
c.set_pose(0.06, 1.6, 0.0)
c.set_command([0.06, 0.0, 0.0, 0.4, 0.0, gw.ALT_HOLD, 1.5])
o = c.step(0.08)
check("alt_hold_small_error_P", -0.2 < o[2] < -0.1 and not o[4] & gw.F_CLAMP_VZ, str(o[2]))
# integral bounded
c = gw.GatewayCore()
t = 0.0
for k in range(3000):
    t += 1 / 30
    c.set_pose(t, 1.45, 0.0)
    c.set_command([t, 0.0, 0.0, 0.0, 0.0, gw.ALT_HOLD, 1.5])
    o = c.step(t)
check("alt_hold_integral_bounded", close(c.i_term, 0.2) and close(o[2], 1.5 * 0.05 + 0.2), "%.4f %.4f" % (c.i_term, o[2]))

print("RESULT", "FAIL" if fails else "PASS", len(fails), "failures")
sys.exit(1 if fails else 0)
