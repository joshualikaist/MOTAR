#!/usr/bin/env python3
"""MOTAR vNext SITL VIO emulator (D-2026-11-30-1; spec §20.9).

The real vehicle has no GNSS and no rangefinder: EKF2 fuses external vision only (EKF2_EV_CTRL 11, EKF2_HGT_REF 3,
vehicle parameter dump 2026-11-26). In SITL this node stands in for OpenVINS: it reads the Gazebo ground-truth pose of
the vehicle model and publishes it to MAVROS (/mavros/vision_pose/pose, ENU) at `rate_hz`, with
  - white noise (pos_sigma_m, yaw_sigma_rad),
  - random-walk drift (drift_mps: std of the drift velocity increments; hand-held OpenVINS drift was 0.2-0.7 % of
    distance, DECLARED),
  - jumps (jump_rate_hz, jump_m; hand-held jumps of 0.73 m and 1.19 m were reported, DECLARED),
  - a fixed latency (latency_s; the vehicle's EKF2_EV_DELAY is 15 ms, and the OpenVINS output age p50 was ~16 ms,
    DECLARED).
It also publishes /motar/vio_emulator/error (the injected position error) for evaluation only; that topic is ground
truth derived and must never feed a controller or a policy (observation contract).
"""
import collections
import math
import random

import rospy
from gazebo_msgs.msg import ModelStates
from geometry_msgs.msg import PoseStamped, Vector3Stamped


class VioEmulator:
    def __init__(self):
        self.model = rospy.get_param("~model", "motar_r250")
        self.rate_hz = float(rospy.get_param("~rate_hz", 30.0))
        self.pos_sigma = float(rospy.get_param("~pos_sigma_m", 0.01))
        self.yaw_sigma = float(rospy.get_param("~yaw_sigma_rad", 0.005))
        self.drift_mps = float(rospy.get_param("~drift_mps", 0.0))
        self.jump_rate = float(rospy.get_param("~jump_rate_hz", 0.0))
        self.jump_m = float(rospy.get_param("~jump_m", 0.8))
        self.latency = float(rospy.get_param("~latency_s", 0.015))
        self.rng = random.Random(int(rospy.get_param("~seed", 0)))
        self.drift = [0.0, 0.0, 0.0]
        self.buf = collections.deque()
        self.last_truth = None
        self.pub = rospy.Publisher("/mavros/vision_pose/pose", PoseStamped, queue_size=10)
        self.err_pub = rospy.Publisher("/motar/vio_emulator/error", Vector3Stamped, queue_size=10)
        rospy.Subscriber("/gazebo/model_states", ModelStates, self.on_states, queue_size=1)
        rospy.Timer(rospy.Duration(1.0 / self.rate_hz), self.tick)
        rospy.loginfo("vio_emulator: model=%s rate=%.0f Hz drift=%.4f m/s jumps=%.3f Hz x %.2f m latency=%.3f s",
                      self.model, self.rate_hz, self.drift_mps, self.jump_rate, self.jump_m, self.latency)

    def on_states(self, msg):
        try:
            i = msg.name.index(self.model)
        except ValueError:
            return
        self.last_truth = msg.pose[i]

    def tick(self, _evt):
        if self.last_truth is None:
            return
        dt = 1.0 / self.rate_hz
        if self.drift_mps > 0:
            for k, w in enumerate((1.0, 1.0, 0.3)):
                self.drift[k] += self.rng.gauss(0.0, self.drift_mps * math.sqrt(dt)) * w
        if self.jump_rate > 0 and self.rng.random() < self.jump_rate * dt:
            a = self.rng.uniform(-math.pi, math.pi)
            self.drift[0] += self.jump_m * math.cos(a)
            self.drift[1] += self.jump_m * math.sin(a)
            rospy.logwarn("vio_emulator: injected jump %.2f m", self.jump_m)
        p, q = self.last_truth.position, self.last_truth.orientation
        msg = PoseStamped()
        now = rospy.Time.now()
        msg.header.stamp = now
        msg.header.frame_id = "map"
        e = [self.drift[k] + self.rng.gauss(0.0, self.pos_sigma) for k in range(3)]
        msg.pose.position.x, msg.pose.position.y, msg.pose.position.z = p.x + e[0], p.y + e[1], p.z + e[2]
        dyaw = self.rng.gauss(0.0, self.yaw_sigma)                       # small yaw noise about world z
        cz, sz = math.cos(dyaw / 2), math.sin(dyaw / 2)
        msg.pose.orientation.w = cz * q.w - sz * q.z
        msg.pose.orientation.x = cz * q.x - sz * q.y
        msg.pose.orientation.y = cz * q.y + sz * q.x
        msg.pose.orientation.z = cz * q.z + sz * q.w
        self.buf.append((now.to_sec() + self.latency, msg, e))
        while self.buf and self.buf[0][0] <= now.to_sec():
            _, m, err = self.buf.popleft()
            self.pub.publish(m)
            ev = Vector3Stamped()
            ev.header = m.header
            ev.vector.x, ev.vector.y, ev.vector.z = err
            self.err_pub.publish(ev)


if __name__ == "__main__":
    rospy.init_node("vio_emulator")
    VioEmulator()
    rospy.spin()
