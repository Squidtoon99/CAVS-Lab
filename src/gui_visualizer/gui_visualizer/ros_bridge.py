"""ROS2 subscriber node spun in a daemon thread; exposes a thread-safe
snapshot of vehicle data for the Qt GUI to poll."""

import copy
import json
import math
import os
import threading
import time
from collections import deque
from typing import Dict

from PyQt5.QtCore import QObject

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy


from geometry_msgs.msg import Point, PointStamped
from ips_interfaces.msg import DriveCommand, VehicleObservation
from sensor_msgs.msg import CompressedImage
from std_srvs.srv import Trigger
from std_msgs.msg import String

from .data_model import VehicleState


class ROSBridge(QObject):
    """Bridges ROS2 VehicleObservation topics into a thread-safe dict."""

    def __init__(self, num_vehicles: int = 20, parent=None):
        super().__init__(parent)
        self.vehicle_id = int(os.environ.get('CAVS_VEHICLE_ID', '5'))
        self._lock = threading.Lock()
        self._vehicles: Dict[int, VehicleState] = {}
        self._image_trail = deque(maxlen=300)
        self._telemetry = {'preview': None, 'preview_time': 0.0,
                           'reply': None, 'reply_time': 0.0,
                           'image_pose': None, 'image_pose_time': 0.0,
                           'command': None, 'command_time': 0.0,
                           'track_status': None, 'track_status_time': 0.0,
                           'service_message': ''}

        # ── ROS node ──
        self._node = Node("vehicle_visualizer_node")
        qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)
        self._node.create_subscription(CompressedImage, '/ips/camera/preview/compressed', self._on_preview, qos)
        self._node.create_subscription(Point, '/scalexio/reply', self._on_reply, 1)
        self._node.create_subscription(PointStamped, f'/vehicle_{self.vehicle_id}/image_pose', self._on_image_pose, qos)
        self._node.create_subscription(DriveCommand, f'/vehicle_{self.vehicle_id}/drive_command', self._on_command, 1)
        self._node.create_subscription(String, '/piracer/track/status', self._on_track_status, 1)
        self._start_client = self._node.create_client(Trigger, '/piracer/demo/start')
        self._stop_client = self._node.create_client(Trigger, '/piracer/demo/stop')
        self._track_start_client = self._node.create_client(Trigger, '/piracer/track/start')
        self._track_stop_client = self._node.create_client(Trigger, '/piracer/track/stop')

        for i in range(0, num_vehicles):
            topic = f"vehicle_{i}/vehicleObservation"
            self._node.create_subscription(
                VehicleObservation,
                topic,
                lambda msg, vid=i: self._on_observation(msg, vid),
                qos,
            )
        self._node.get_logger().info(
            f"Visualizer subscribing to {num_vehicles} vehicle topics."
        )

    def _on_observation(self, msg: VehicleObservation, vehicle_id: int):
        with self._lock:
            if vehicle_id not in self._vehicles:
                self._vehicles[vehicle_id] = VehicleState(vehicle_id=vehicle_id)
            v = self._vehicles[vehicle_id]

            v.position_x = msg.pose.position.x
            v.position_y = msg.pose.position.y
            v.position_z = msg.pose.position.z

            v.yaw = math.atan2(v.position_y, v.position_x)

            v.last_seen = time.time()
            v.msg_count += 1
            v.trail.append((v.position_x, v.position_y))

    def _on_preview(self, msg):
        with self._lock:
            self._telemetry['preview'] = bytes(msg.data)
            self._telemetry['preview_time'] = time.time()

    def _on_reply(self, msg):
        with self._lock:
            self._telemetry['reply'] = (msg.x, msg.y, msg.z)
            self._telemetry['reply_time'] = time.time()

    def _on_image_pose(self, msg):
        if msg.header.frame_id != 'camera_image_pixels':
            return
        if not all(map(math.isfinite, (msg.point.x, msg.point.y, msg.point.z))):
            return
        now = time.time()
        with self._lock:
            previous_time = self._telemetry['image_pose_time']
            if self._image_trail and now - previous_time > 0.5:
                self._image_trail.append(None)
            last = self._image_trail[-1] if self._image_trail else None
            if last is None or math.hypot(msg.point.x - last[0], msg.point.y - last[1]) >= 1.0:
                self._image_trail.append((msg.point.x, msg.point.y))
            self._telemetry['image_pose'] = (msg.point.x, msg.point.y, msg.point.z)
            self._telemetry['image_pose_time'] = now

    def _on_command(self, msg):
        with self._lock:
            self._telemetry['command'] = (msg.enable, msg.throttle, msg.steering)
            self._telemetry['command_time'] = time.time()

    def _on_track_status(self, msg):
        try:
            status = json.loads(msg.data)
        except (ValueError, TypeError):
            return
        with self._lock:
            self._telemetry['track_status'] = status
            self._telemetry['track_status_time'] = time.time()

    def request_demo(self, start):
        client = self._start_client if start else self._stop_client
        self._request_service(client, 'Sending request…', 'Adapter unavailable; no request sent.')

    def request_track(self, start):
        client = self._track_start_client if start else self._track_stop_client
        self._request_service(client, 'Sending track request…', 'Track adapter unavailable; no request sent.')

    def _request_service(self, client, sending, unavailable):
        if not client.service_is_ready():
            with self._lock:
                self._telemetry['service_message'] = unavailable
            return
        with self._lock:
            self._telemetry['service_message'] = sending
        client.call_async(Trigger.Request()).add_done_callback(self._on_service_response)

    def _on_service_response(self, future):
        try:
            response = future.result()
            message = response.message
        except Exception as exc:
            message = f'Demo request failed: {exc}'
        with self._lock:
            self._telemetry['service_message'] = message

    # ── Public access (called from Qt main thread) ──

    def snapshot(self) -> Dict[int, VehicleState]:
        """Return a thread-safe copy of the vehicle data."""
        with self._lock:
            return copy.deepcopy(self._vehicles)

    def telemetry(self):
        with self._lock:
            result = dict(self._telemetry)
            result['image_trail'] = list(self._image_trail)
        result['service_ready'] = self._start_client.service_is_ready() and self._stop_client.service_is_ready()
        result['track_ready'] = self._track_start_client.service_is_ready() and self._track_stop_client.service_is_ready()
        return result

    def clear_trails(self):
        with self._lock:
            for vehicle in self._vehicles.values():
                vehicle.trail.clear()
            self._image_trail.clear()

    def set_trail_length(self, maxlen):
        with self._lock:
            for vehicle in self._vehicles.values():
                vehicle.trail = deque(vehicle.trail, maxlen=maxlen)
            self._image_trail = deque(self._image_trail, maxlen=maxlen)

    # ── Lifecycle ──

    def start_spin(self):
        """Spin the ROS node in a daemon thread."""
        self._spin_thread = threading.Thread(
            target=rclpy.spin, args=(self._node,), daemon=True
        )
        self._spin_thread.start()

    def shutdown(self):
        self._node.destroy_node()
