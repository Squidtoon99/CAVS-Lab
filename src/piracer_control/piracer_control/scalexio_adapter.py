"""Adapt camera observations and SCALEXIO Point transport to drive commands."""
import math
import time

import rclpy
from geometry_msgs.msg import Point
from ips_interfaces.msg import DriveCommand, VehicleObservation
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from std_srvs.srv import Trigger


class ScaleXioAdapter(Node):
    def __init__(self):
        super().__init__('piracer_scalexio_adapter')
        self.declare_parameter('vehicle_id', 5)
        self.declare_parameter('observation_timeout', 0.5)
        self.declare_parameter('reply_timeout', 0.5)
        self.declare_parameter('active_seconds', 1.2)
        self.declare_parameter('armed', False)
        self.declare_parameter('verify_demo_feedback', True)
        self.declare_parameter('interactive', False)
        self.vehicle_id = self.get_parameter('vehicle_id').value
        self.observation_timeout = float(self.get_parameter('observation_timeout').value)
        self.reply_timeout = float(self.get_parameter('reply_timeout').value)
        self.active_seconds = float(self.get_parameter('active_seconds').value)
        self.armed = self.get_parameter('armed').value
        self.verify_demo_feedback = self.get_parameter('verify_demo_feedback').value
        self.interactive = self.get_parameter('interactive').value
        if not (0 <= self.vehicle_id <= 255 and
                all(math.isfinite(x) and 0 < x <= 10 for x in
                    (self.observation_timeout, self.reply_timeout)) and
                math.isfinite(self.active_seconds) and self.active_seconds >= 0):
            raise ValueError('invalid adapter ID or timeout')
        if self.interactive and (self.armed or not 0 < self.active_seconds <= 10):
            raise ValueError('interactive mode requires disarmed startup and a bounded duration')
        self.position_pub = self.create_publisher(Point, '/scalexio/sample', 1)
        self.command_pub = self.create_publisher(DriveCommand, f'/vehicle_{self.vehicle_id}/drive_command', 1)
        observation_qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT)
        self.observation_sub = self.create_subscription(VehicleObservation, f'/vehicle_{self.vehicle_id}/vehicleObservation', self.on_observation, observation_qos)
        self.reply_sub = self.create_subscription(Point, '/scalexio/reply', self.on_reply, 1)
        self.last_observation = None
        self.last_x = None
        self.last_reply = None
        self.reply = None
        self.active_until = None
        self.finished = False
        self.last_logged = 0.0
        self.timer = self.create_timer(0.05, self.tick)
        if self.interactive:
            self.start_service = self.create_service(Trigger, '/piracer/demo/start', self.start_demo)
            self.stop_service = self.create_service(Trigger, '/piracer/demo/stop', self.stop_demo)
        self.stop()

    def stop(self):
        self.command_pub.publish(DriveCommand(enable=False, throttle=0.0, steering=0.0))

    def on_observation(self, msg):
        p = msg.pose.position
        if msg.vehicle_id != self.vehicle_id or not all(map(math.isfinite, (p.x, p.y, p.z))):
            self.last_observation = None
            return
        self.last_observation = time.monotonic()
        self.last_x = p.x
        self.position_pub.publish(Point(x=p.x, y=p.y, z=p.z))
        if self.last_observation - self.last_logged > 1:
            self.get_logger().info(f'camera_xyz=({p.x:.6f},{p.y:.6f},{p.z:.6f})')
            self.last_logged = self.last_observation

    def on_reply(self, msg):
        if (not all(map(math.isfinite, (msg.x, msg.y, msg.z))) or
                abs(msg.x) > 0.25 or abs(msg.y) > 0.8 or msg.z not in (0.0, 1.0)):
            self.last_reply = None
            self.stop()
            return
        self.last_reply = time.monotonic()
        self.reply = msg

    def ready(self, now):
        fresh = (self.last_observation is not None and self.last_reply is not None and
                 now - self.last_observation < self.observation_timeout and
                 now - self.last_reply < self.reply_timeout)
        if fresh and self.verify_demo_feedback:
            expected = min(0.8, max(-0.8, -0.5 * self.last_x))
            fresh = abs(self.reply.y - expected) <= 0.1
        return fresh and self.reply.z == 1.0

    def start_demo(self, _request, response):
        if self.armed:
            response.success = False
            response.message = 'A demo is already running.'
        elif not self.ready(time.monotonic()):
            response.success = False
            response.message = 'Waiting for fresh camera data and matching SCALEXIO feedback.'
        else:
            self.armed = True
            self.active_until = time.monotonic() + self.active_seconds
            response.success = True
            response.message = f'Demo started; automatic stop after {self.active_seconds:.1f} seconds.'
        return response

    def stop_demo(self, _request, response):
        self.armed = False
        self.active_until = None
        self.stop()
        response.success = True
        response.message = 'Disable command sent.'
        return response

    def tick(self):
        now = time.monotonic()
        if not self.armed:
            self.stop()
            return
        if self.active_until is not None and now >= self.active_until:
            self.stop()
            self.armed = False
            self.active_until = None
            self.finished = not self.interactive
            self.get_logger().info('test duration elapsed; disabled')
            return
        if not self.ready(now):
            self.stop()
            return
        if self.active_until is None and self.active_seconds > 0:
            self.active_until = now + self.active_seconds
        self.command_pub.publish(DriveCommand(enable=True, throttle=self.reply.x, steering=self.reply.y))
        self.get_logger().info(f'scalexio_command throttle={self.reply.x:.6f} steering={self.reply.y:.6f}')


def main():
    rclpy.init()
    node = ScaleXioAdapter()
    try:
        while rclpy.ok() and not node.finished:
            rclpy.spin_once(node, timeout_sec=0.1)
    finally:
        node.stop()
        for _ in range(3):
            rclpy.spin_once(node, timeout_sec=0.05)
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
