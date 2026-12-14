"""Exercise AprilTag detection and ROS publication without a physical camera."""

import math
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import cv2
import numpy as np
import rclpy
from ips_interfaces.msg import VehicleObservation
from geometry_msgs.msg import PointStamped
from rclpy.qos import QoSProfile, ReliabilityPolicy

from ips_publisher.publisher import VehicleDetectionNode


class FakeGrab:
    def __init__(self):
        self.released = False

    def GrabSucceeded(self):
        return True

    def Release(self):
        self.released = True


class FakeCamera:
    def __init__(self):
        self.grab = FakeGrab()

    def IsGrabbing(self):
        return True

    def IsOpen(self):
        return False

    def RetrieveResult(self, *_args):
        return self.grab


class SyntheticObservationTest(unittest.TestCase):
    def test_visible_tag_is_published(self):
        dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11)
        marker = cv2.aruco.generateImageMarker(dictionary, 1, 320)
        image = np.full((2046, 2040), 255, dtype=np.uint8)
        image[863:1183, 860:1180] = marker
        camera = FakeCamera()

        class FakeConverter:
            def Convert(self, _grab):
                return SimpleNamespace(GetArray=lambda: image)

        rclpy.init(args=['--ros-args', '-r', '__ns:=/cavs_synthetic_test',
                         '-p', 'system.tag_front_edge:=edge12'])
        publisher = None
        observer = None
        try:
            with patch('ips_publisher.publisher.pylon.ImageFormatConverter', FakeConverter), \
                 patch.object(VehicleDetectionNode, 'initialise_camera',
                              lambda node: setattr(node, 'camera', camera)):
                publisher = VehicleDetectionNode()
            observer = rclpy.create_node('synthetic_observation_test')
            seen = []
            image_poses = []
            qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)
            sub = observer.create_subscription(
                VehicleObservation, '/cavs_synthetic_test/vehicle_1/vehicleObservation',
                seen.append, qos)
            image_sub = observer.create_subscription(PointStamped, '/cavs_synthetic_test/vehicle_1/image_pose',
                                                     image_poses.append, qos)
            deadline = time.monotonic() + 10
            while (not sub.get_publisher_count() or not image_sub.get_publisher_count()) and time.monotonic() < deadline:
                rclpy.spin_once(observer, timeout_sec=0.1)
            self.assertGreater(sub.get_publisher_count(), 0, 'observation publisher not discovered')
            self.assertGreater(image_sub.get_publisher_count(), 0, 'image pose publisher not discovered')
            publisher.timer_callback()
            deadline = time.monotonic() + 5
            while (not seen or not image_poses) and time.monotonic() < deadline:
                rclpy.spin_once(observer, timeout_sec=0.1)
            self.assertEqual(len(seen), 1)
            self.assertEqual(seen[0].vehicle_id, 1)
            self.assertTrue(all(math.isfinite(x) for x in (
                seen[0].pose.position.x, seen[0].pose.position.y, seen[0].pose.position.z)))
            self.assertGreater(seen[0].pose.position.z, 0)
            self.assertEqual(len(image_poses), 1)
            self.assertEqual(image_poses[0].header.frame_id, 'camera_image_pixels')
            self.assertTrue(all(math.isfinite(v) for v in
                                (image_poses[0].point.x, image_poses[0].point.y, image_poses[0].point.z)))
            self.assertTrue(camera.grab.released)
        finally:
            if publisher is not None:
                publisher.destroy_node()
            if observer is not None:
                observer.destroy_node()
            rclpy.shutdown()


if __name__ == '__main__':
    unittest.main()
