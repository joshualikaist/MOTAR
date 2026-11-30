#!/usr/bin/env python3
"""SITL only: convert the Gazebo depth image to the vehicle's depth encoding (spec §22.1, evidence 02 rows 122-127).

The vehicle's depthai_ros_driver publishes depth aligned to the RGB camera on `/oak/stereo/image_raw` as 16UC1 in
millimetres with 0 = invalid. The Gazebo openni_kinect plugin publishes 32FC1 metres with NaN outside
[pointCloudCutoff, pointCloudCutoffMax]. This node converts `~in_topic` (default /oak/sim/depth_m) to `~out_topic`
(default /oak/stereo/image_raw); values outside [`~min_m`, `~max_m`] (0.315-10 m) or non-finite become 0.
It adds no noise and none of the measured invalid-depth structure (top band, sky fake depth, see-through);
those belong to the perception contract, not to this format adapter.
"""
import numpy as np
import rospy
from sensor_msgs.msg import Image


class DepthToMm:
    def __init__(self):
        self.min_m = float(rospy.get_param("~min_m", 0.315))
        self.max_m = float(rospy.get_param("~max_m", 10.0))
        self.pub = rospy.Publisher(rospy.get_param("~out_topic", "/oak/stereo/image_raw"), Image, queue_size=2)
        rospy.Subscriber(rospy.get_param("~in_topic", "/oak/sim/depth_m"), Image, self.on_depth, queue_size=1,
                         buff_size=2 ** 24)
        self.warned = False

    def on_depth(self, msg):
        if self.pub.get_num_connections() == 0:
            return
        if msg.encoding != "32FC1":
            if not self.warned:
                rospy.logerr("sim_depth_to_mm: expected 32FC1, got %s; not converting", msg.encoding)
                self.warned = True
            return
        dt = np.dtype(np.float32).newbyteorder(">" if msg.is_bigendian else "<")
        a = np.frombuffer(msg.data, dtype=dt).reshape(msg.height, msg.step // 4)[:, :msg.width]
        valid = np.isfinite(a) & (a >= self.min_m) & (a <= self.max_m)
        mm = np.where(valid, np.rint(np.where(valid, a, 0.0) * 1000.0), 0).astype("<u2")
        out = Image()
        out.header = msg.header
        out.height, out.width = msg.height, msg.width
        out.encoding = "16UC1"
        out.is_bigendian = 0
        out.step = msg.width * 2
        out.data = mm.tobytes()
        self.pub.publish(out)


if __name__ == "__main__":
    rospy.init_node("sim_depth_to_mm")
    DepthToMm()
    rospy.spin()
