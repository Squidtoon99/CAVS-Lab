import time
from unittest.mock import Mock

import rclpy
from geometry_msgs.msg import Point
from ips_interfaces.msg import VehicleObservation
from std_srvs.srv import Trigger

from piracer_control.scalexio_adapter import ScaleXioAdapter


def test_adapter_requires_fresh_matching_feedback_and_disables_on_timeout():
    rclpy.init()
    node = ScaleXioAdapter()
    try:
        node.command_pub = Mock()
        node.armed = True
        observation = VehicleObservation(vehicle_id=5)
        observation.pose.position.x = 1.4
        node.on_observation(observation)
        node.on_reply(Point(x=0.2, y=0.0, z=1.0))
        node.tick()
        assert not node.command_pub.publish.call_args.args[0].enable

        node.on_reply(Point(x=0.2, y=0.7, z=1.0))
        node.tick()
        assert not node.command_pub.publish.call_args.args[0].enable

        node.on_reply(Point(x=0.2, y=-0.7, z=1.0))
        node.tick()
        command = node.command_pub.publish.call_args.args[0]
        assert command.enable and command.throttle == 0.2 and command.steering == -0.7

        node.last_observation = time.monotonic() - 1
        node.tick()
        assert not node.command_pub.publish.call_args.args[0].enable

        node.on_observation(observation)
        node.on_reply(Point(x=float('nan'), y=0.7, z=1.0))
        node.tick()
        assert not node.command_pub.publish.call_args.args[0].enable

        node.active_until = time.monotonic() - 1
        node.tick()
        assert node.finished and not node.command_pub.publish.call_args.args[0].enable
    finally:
        node.destroy_node()
        rclpy.shutdown()


def test_interactive_start_and_stop_are_bounded_and_require_fresh_inputs():
    rclpy.init()
    node = ScaleXioAdapter()
    try:
        node.command_pub = Mock()
        node.interactive = True
        assert not node.start_demo(None, Trigger.Response()).success
        observation = VehicleObservation(vehicle_id=5)
        observation.pose.position.x = 1.4
        node.on_observation(observation)
        node.on_reply(Point(x=0.2, y=-0.7, z=1.0))
        assert node.start_demo(None, Trigger.Response()).success
        assert node.armed and node.active_until is not None
        assert not node.start_demo(None, Trigger.Response()).success
        node.active_until = time.monotonic() - 1
        node.tick()
        assert not node.armed and not node.finished
        assert not node.command_pub.publish.call_args.args[0].enable
        assert node.start_demo(None, Trigger.Response()).success
        assert node.stop_demo(None, Trigger.Response()).success
        assert not node.armed and not node.command_pub.publish.call_args.args[0].enable
    finally:
        node.destroy_node()
        rclpy.shutdown()
