"""Receive normalized drive commands and stop when commands go stale."""

import math
import time

import rclpy
from rclpy.clock import Clock, ClockType
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, HistoryPolicy, QoSProfile, ReliabilityPolicy
from ips_interfaces.msg import DriveCommand
from .driver import PiRacerProDriver, valid_command


class DriveSubscriber(Node):
    def __init__(self):
        super().__init__('piracer_drive_subscriber')
        self.declare_parameter('vehicle_id', 1)
        self.declare_parameter('command_timeout', 0.5)
        self.declare_parameter('max_throttle', 0.35)
        self.declare_parameter('dry_run', True)
        self.declare_parameter('tunneled_input', False)
        self.declare_parameter('steering_trim', 0.0)
        vehicle_id = self.get_parameter('vehicle_id').value
        self.timeout = float(self.get_parameter('command_timeout').value)
        self.max_throttle = float(self.get_parameter('max_throttle').value)
        dry_run = self.get_parameter('dry_run').value
        tunneled_input = self.get_parameter('tunneled_input').value
        steering_trim = float(self.get_parameter('steering_trim').value)
        if not isinstance(vehicle_id, int) or not 0 <= vehicle_id <= 255:
            raise ValueError('vehicle_id must be an integer in [0, 255]')
        if not math.isfinite(self.timeout) or self.timeout <= 0:
            raise ValueError('command_timeout must be finite and positive')
        if not math.isfinite(self.max_throttle) or not 0 < self.max_throttle <= 1:
            raise ValueError('max_throttle must be in (0, 1]')
        if not math.isfinite(steering_trim) or abs(steering_trim) > 0.3:
            raise ValueError('steering_trim must be finite and in [-0.3, 0.3]')
        self.driver = None if dry_run else PiRacerProDriver(steering_trim=steering_trim)
        self.last_command = None
        self.is_stopped = True
        qos = QoSProfile(history=HistoryPolicy.KEEP_LAST, depth=1,
                         reliability=ReliabilityPolicy.RELIABLE,
                         durability=DurabilityPolicy.VOLATILE)
        topic_suffix = 'tunneled_drive_command' if tunneled_input else 'drive_command'
        topic = f'/vehicle_{vehicle_id}/{topic_suffix}'
        self.subscription = self.create_subscription(DriveCommand, topic, self.on_command, qos)
        self.steady_clock = Clock(clock_type=ClockType.STEADY_TIME)
        self.timer = self.create_timer(min(self.timeout / 4, 0.05), self.check_timeout,
                                       clock=self.steady_clock)
        self.get_logger().info(f'Listening on {topic}; dry_run={dry_run}')

    def stop(self, reason):
        if self.driver is not None:
            self.driver.stop()
        if not self.is_stopped:
            self.get_logger().info(f'Neutral and centered: {reason}')
        self.last_command = None
        self.is_stopped = True

    def on_command(self, msg):
        if not msg.enable:
            self.stop('disabled')
            return
        throttle, steering = float(msg.throttle), float(msg.steering)
        if not valid_command(throttle, steering, self.max_throttle):
            self.stop('invalid command')
            self.get_logger().warning('Rejected command outside limits or nonfinite')
            return
        if self.driver is not None:
            self.driver.apply(throttle, steering)
        self.last_command = time.monotonic()
        self.is_stopped = False
        self.get_logger().info(f'Accepted throttle={throttle:.3f} steering={steering:.3f}')

    def check_timeout(self):
        if self.last_command is not None and time.monotonic() - self.last_command >= self.timeout:
            self.stop('command timeout')

    def destroy_node(self):
        try:
            if self.driver is not None:
                self.driver.close()
        finally:
            super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = None
    try:
        node = DriveSubscriber()
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if node is not None:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
