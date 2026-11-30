#!/usr/bin/env python3
"""MOTAR vNext command gateway G (spec §21.8, §5.2 option V2; D-2026-11-30-1).

Turns heading-frame motion commands into PX4 offboard velocity setpoints through MAVROS.

Input  `~cmd_topic` (default /motar/cmd_h), std_msgs/Float64MultiArray, `data` laid out as (MotionReference, spec §6):
    [0] t_created   s, ROS time (sim time under use_sim_time); the command age is now - t_created
    [1] vx_H        m/s, forward along the current heading (horizontal projection of body x)
    [2] vy_H        m/s, left (horizontal, perpendicular to the heading)
    [3] vz          m/s, up; used only when alt_mode = 1 (VEL3D)
    [4] yaw_rate    rad/s, counter-clockwise about world up (ENU convention)
    [5] alt_mode    0 = ALT_HOLD (vz = PI(z_hold - z)), 1 = VEL3D (vz from [3])
    [6] z_hold_O    m, ENU up in the EKF2 local frame O; used only in ALT_HOLD
    [7] ref_id      optional trace id (echoed in the applied topic)
  A message with fewer than 7 values, or with a non-finite value in [0..6], is rejected (counted as `invalid`) and does
  not refresh the command; the gateway then falls back to hover once the previous command goes stale.

Output `/mavros/setpoint_raw/local` (mavros_msgs/PositionTarget) at `~rate_hz` (30 Hz), always, including before the
  first command (zero setpoints let PX4 enter OFFBOARD):
  - coordinate_frame FRAME_LOCAL_NED; MAVROS converts our ENU velocity and yaw rate to NED,
  - type_mask 1479: position, acceleration/force and yaw ignored; vx, vy, vz and yaw_rate used,
  - the H command is rotated into O with the latest EKF2 yaw (/mavros/local_position/pose) just before each send,
  - ALT_HOLD: vz = kp (z_hold - z) + ki * integral, integral term bounded by `~alt_i_max`, conditional integration,
  - our clamps: |v_xy| <= `~vxy_max` (1.5 m/s, scaled along the commanded direction), |vz| <= `~vz_max` (0.5 m/s),
    |yaw_rate| <= `~yaw_rate_max_deg` (90 deg/s, user 2026-11-30, D-2026-11-30-6). PX4 itself only limits offboard yaw by MC_YAWRATE_MAX (200 deg/s),
  - if the latest valid command is older than `~stale_s` (0.3 s), or the pose is missing or older than `~pose_timeout_s`,
    it sends zero velocity and zero yaw rate (hover). Offboard loss beyond this node is PX4's COM_OF_LOSS_T failsafe.

Records:
  - `/motar/cmd_gateway/applied` std_msgs/Float64MultiArray per send:
    [t_send, ref_id, vx_O, vy_O, vz_O, yaw_rate, flags, cmd_age_s, yaw_used_rad, z_used_m]
    flags bits: 1 STALE, 2 CLAMP_VXY, 4 CLAMP_VZ, 8 CLAMP_YAW_RATE, 16 NO_POSE, 32 ALT_HOLD, 64 NEVER_COMMANDED
  - `/diagnostics` diagnostic_msgs/DiagnosticArray at 1 Hz (name "motar_cmd_gateway") with cumulative counts:
    sends, stale_sends, stale_events, clamp_vxy, clamp_vz, clamp_yaw_rate (send cycles clamped), invalid_inputs,
    no_pose_sends, plus the latest command age.
  - rosout: every entry into and exit from stale, and every clamp episode (start of a run of clamped sends per axis),
    each with the running counts.
"""
import math

IGNORE_MASK_VEL_YAWRATE = 1 | 2 | 4 | 64 | 128 | 256 | 1024   # PX, PY, PZ, AFX, AFY, AFZ, YAW -> 1479

F_STALE, F_CLAMP_VXY, F_CLAMP_VZ, F_CLAMP_YAW, F_NO_POSE, F_ALT_HOLD, F_NEVER = 1, 2, 4, 8, 16, 32, 64
ALT_HOLD, VEL3D = 0, 1


def yaw_from_quat(w, x, y, z):
    """ENU yaw of the body x axis projected on the horizontal plane."""
    return math.atan2(2.0 * (w * z + x * y), 1.0 - 2.0 * (y * y + z * z))


class GatewayCore:
    """ROS-free core so the clamp, stale and rotation logic can be tested offline."""

    def __init__(self, vxy_max=1.5, vz_max=0.5, yaw_rate_max=math.radians(90.0), stale_s=0.3, pose_timeout_s=0.5,
                 alt_kp=1.5, alt_ki=0.2, alt_i_max=0.2):
        self.vxy_max, self.vz_max, self.yaw_rate_max = vxy_max, vz_max, yaw_rate_max
        self.stale_s, self.pose_timeout_s = stale_s, pose_timeout_s
        self.alt_kp, self.alt_ki, self.alt_i_max = alt_kp, alt_ki, alt_i_max
        self.cmd = None             # (t_created, vx, vy, vz, yaw_rate, alt_mode, z_hold, ref_id)
        self.pose = None            # (t_stamp, z, yaw)
        self.i_term = 0.0           # ALT_HOLD integral contribution (m/s)
        self.prev_mode = None
        self.last_t = None
        self.counts = dict(sends=0, stale_sends=0, stale_events=0, clamp_vxy=0, clamp_vz=0, clamp_yaw_rate=0,
                           invalid_inputs=0, no_pose_sends=0)
        self.prev_flags = F_STALE | F_NEVER   # start-up is not counted as a stale event

    def set_command(self, data):
        """Returns True if accepted."""
        if len(data) < 7 or not all(math.isfinite(v) for v in data[:7]) or int(round(data[5])) not in (ALT_HOLD, VEL3D):
            self.counts["invalid_inputs"] += 1
            return False
        ref_id = float(data[7]) if len(data) > 7 and math.isfinite(data[7]) else -1.0
        self.cmd = (float(data[0]), float(data[1]), float(data[2]), float(data[3]), float(data[4]),
                    int(round(data[5])), float(data[6]), ref_id)
        return True

    def set_pose(self, t_stamp, z, yaw):
        self.pose = (t_stamp, z, yaw)

    def step(self, now):
        """Returns (vx_O, vy_O, vz_O, yaw_rate, flags, cmd_age, yaw_used, z_used, ref_id) for one send at time `now`."""
        dt = 0.0 if self.last_t is None else max(0.0, min(0.2, now - self.last_t))
        self.last_t = now
        flags = 0
        cmd_age = float("inf") if self.cmd is None else now - self.cmd[0]
        if self.cmd is None:
            flags |= F_NEVER
        pose_ok = self.pose is not None and (now - self.pose[0]) <= self.pose_timeout_s
        if not pose_ok:
            flags |= F_NO_POSE
        # A command stamped more than 50 ms in the future is treated as stale too (clock mismatch).
        stale = self.cmd is None or cmd_age > self.stale_s or cmd_age < -0.05
        if stale:
            flags |= F_STALE
        ref_id = -1.0 if self.cmd is None else self.cmd[7]
        yaw_used = self.pose[2] if self.pose is not None else float("nan")
        z_used = self.pose[1] if self.pose is not None else float("nan")
        if stale or not pose_ok:
            self.i_term = 0.0
            self.prev_mode = None
            out = (0.0, 0.0, 0.0, 0.0)
        else:
            _, vx_h, vy_h, vz_c, yr, mode, z_hold, _ = self.cmd
            # horizontal clamp along the commanded direction
            n = math.hypot(vx_h, vy_h)
            if n > self.vxy_max:
                vx_h, vy_h = vx_h * self.vxy_max / n, vy_h * self.vxy_max / n
                flags |= F_CLAMP_VXY
            # H -> O with the latest yaw (re-rotated at every send)
            c, s = math.cos(yaw_used), math.sin(yaw_used)
            vx_o, vy_o = c * vx_h - s * vy_h, s * vx_h + c * vy_h
            if mode == ALT_HOLD:
                flags |= F_ALT_HOLD
                if self.prev_mode != ALT_HOLD:
                    self.i_term = 0.0
                err = z_hold - z_used
                p = self.alt_kp * err
                vz_raw = p + self.i_term
                # conditional integration: skip when saturated and the error pushes further into saturation
                if not (abs(vz_raw) >= self.vz_max and err * vz_raw > 0):
                    self.i_term = max(-self.alt_i_max, min(self.alt_i_max, self.i_term + self.alt_ki * err * dt))
                vz = p + self.i_term
            else:
                self.i_term = 0.0
                vz = vz_c
            self.prev_mode = mode
            if abs(vz) > self.vz_max:
                vz = math.copysign(self.vz_max, vz)
                # ALT_HOLD saturation is the designed climb/descent rate limit, still counted as a clamp
                flags |= F_CLAMP_VZ
            if abs(yr) > self.yaw_rate_max:
                yr = math.copysign(self.yaw_rate_max, yr)
                flags |= F_CLAMP_YAW
            out = (vx_o, vy_o, vz, yr)
        c = self.counts
        c["sends"] += 1
        if flags & F_STALE:
            c["stale_sends"] += 1
            if not self.prev_flags & F_STALE:
                c["stale_events"] += 1
        if flags & F_NO_POSE:
            c["no_pose_sends"] += 1
        if flags & F_CLAMP_VXY:
            c["clamp_vxy"] += 1
        if flags & F_CLAMP_VZ:
            c["clamp_vz"] += 1
        if flags & F_CLAMP_YAW:
            c["clamp_yaw_rate"] += 1
        self.prev_flags = flags
        return out + (flags, cmd_age, yaw_used, z_used, ref_id)


class GatewayNode:
    def __init__(self):
        import rospy
        from diagnostic_msgs.msg import DiagnosticArray
        from geometry_msgs.msg import PoseStamped
        from mavros_msgs.msg import PositionTarget
        from std_msgs.msg import Float64MultiArray
        self.rospy = rospy
        self.PositionTarget, self.Float64MultiArray, self.DiagnosticArray = PositionTarget, Float64MultiArray, DiagnosticArray
        gp = rospy.get_param
        self.core = GatewayCore(
            vxy_max=float(gp("~vxy_max", 1.5)), vz_max=float(gp("~vz_max", 0.5)),
            yaw_rate_max=math.radians(float(gp("~yaw_rate_max_deg", 90.0))), stale_s=float(gp("~stale_s", 0.3)),
            pose_timeout_s=float(gp("~pose_timeout_s", 0.5)), alt_kp=float(gp("~alt_kp", 1.5)),
            alt_ki=float(gp("~alt_ki", 0.2)), alt_i_max=float(gp("~alt_i_max", 0.2)))
        self.rate_hz = float(gp("~rate_hz", 30.0))
        self.sp_pub = rospy.Publisher(gp("~setpoint_topic", "/mavros/setpoint_raw/local"), PositionTarget, queue_size=1)
        self.applied_pub = rospy.Publisher("/motar/cmd_gateway/applied", Float64MultiArray, queue_size=10)
        self.diag_pub = rospy.Publisher("/diagnostics", DiagnosticArray, queue_size=2)
        rospy.Subscriber(gp("~pose_topic", "/mavros/local_position/pose"), PoseStamped, self.on_pose, queue_size=1)
        rospy.Subscriber(gp("~cmd_topic", "/motar/cmd_h"), Float64MultiArray, self.on_cmd, queue_size=1)
        self.prev_flags = 1 | 64
        rospy.Timer(rospy.Duration(1.0 / self.rate_hz), self.tick)
        rospy.Timer(rospy.Duration(1.0), self.publish_diag)
        c = self.core
        rospy.loginfo("cmd_gateway: %.0f Hz, |v_xy|<=%.2f m/s, |vz|<=%.2f m/s, |yaw_rate|<=%.1f deg/s, stale %.2f s, "
                      "ALT_HOLD kp %.2f ki %.2f i_max %.2f, type_mask %d", self.rate_hz, c.vxy_max, c.vz_max,
                      math.degrees(c.yaw_rate_max), c.stale_s, c.alt_kp, c.alt_ki, c.alt_i_max, IGNORE_MASK_VEL_YAWRATE)

    def on_pose(self, msg):
        q = msg.pose.orientation
        self.core.set_pose(msg.header.stamp.to_sec(), msg.pose.position.z, yaw_from_quat(q.w, q.x, q.y, q.z))

    def on_cmd(self, msg):
        if not self.core.set_command(list(msg.data)):
            n = self.core.counts["invalid_inputs"]
            self.rospy.logwarn_throttle(1.0, "cmd_gateway: rejected invalid command (invalid_inputs=%d): %s", n,
                                        list(msg.data)[:8])

    def tick(self, _evt):
        rospy = self.rospy
        now = rospy.Time.now()
        vx, vy, vz, yr, flags, age, yaw_used, z_used, ref_id = self.core.step(now.to_sec())
        sp = self.PositionTarget()
        sp.header.stamp = now
        sp.header.frame_id = "map"
        sp.coordinate_frame = self.PositionTarget.FRAME_LOCAL_NED
        sp.type_mask = IGNORE_MASK_VEL_YAWRATE
        sp.velocity.x, sp.velocity.y, sp.velocity.z = vx, vy, vz
        sp.yaw_rate = yr
        self.sp_pub.publish(sp)
        a = self.Float64MultiArray()
        a.data = [now.to_sec(), ref_id, vx, vy, vz, yr, float(flags), age if math.isfinite(age) else -1.0,
                  yaw_used, z_used]
        self.applied_pub.publish(a)
        self.log_transitions(flags, age)
        self.prev_flags = flags

    def log_transitions(self, flags, age):
        rospy, c, pf = self.rospy, self.core.counts, self.prev_flags
        if flags & 1 and not pf & 1 and not flags & 64:
            rospy.logwarn("cmd_gateway: STALE (command age %.3f s > %.2f s) -> hover; stale_events=%d",
                          age, self.core.stale_s, c["stale_events"])
        if pf & 1 and not flags & 1:
            rospy.loginfo("cmd_gateway: command fresh again (age %.3f s); stale_sends so far=%d", age, c["stale_sends"])
        for bit, name in ((2, "clamp_vxy"), (4, "clamp_vz"), (8, "clamp_yaw_rate")):
            if flags & bit and not pf & bit:
                rospy.loginfo("cmd_gateway: %s episode start; %s=%d sends so far", name, name, c[name])
        if flags & 16 and not pf & 16:
            rospy.logwarn("cmd_gateway: no fresh pose -> hover; no_pose_sends=%d", c["no_pose_sends"])

    def publish_diag(self, _evt):
        from diagnostic_msgs.msg import DiagnosticStatus, KeyValue
        st = DiagnosticStatus()
        st.name = "motar_cmd_gateway"
        st.hardware_id = "sitl" if self.rospy.get_param("/use_sim_time", False) else "vehicle"
        st.level = DiagnosticStatus.WARN if self.prev_flags & (1 | 16) else DiagnosticStatus.OK
        st.message = "flags=%d" % self.prev_flags
        st.values = [KeyValue(k, str(v)) for k, v in sorted(self.core.counts.items())]
        st.values.append(KeyValue("last_flags", str(self.prev_flags)))
        arr = self.DiagnosticArray()
        arr.header.stamp = self.rospy.Time.now()
        arr.status = [st]
        self.diag_pub.publish(arr)


if __name__ == "__main__":
    import rospy
    rospy.init_node("cmd_gateway")
    GatewayNode()
    rospy.spin()
