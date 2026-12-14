import math
import time
import json
from pathlib import Path
from unittest.mock import Mock

import rclpy
from geometry_msgs.msg import Point, PointStamped
from std_srvs.srv import Trigger

from piracer_control.track_adapter import TrackAdapter


def live_pose(x=400.0, y=70.0, heading=math.pi):
    msg = PointStamped()
    msg.header.frame_id = 'camera_image_pixels'
    now = time.time()
    msg.header.stamp.sec = int(now)
    msg.header.stamp.nanosec = int((now - int(now)) * 1e9)
    msg.point = Point(x=x, y=y, z=heading)
    return msg


def test_start_requires_pose_and_changing_disarmed_target_counter():
    rclpy.init()
    node = TrackAdapter()
    try:
        node.drive_pub = Mock()
        node.pose_pub = Mock()
        node.status_pub = Mock()
        node.competing_publisher = Mock(return_value=False)
        assert not node.start(None, Trigger.Response()).success
        node.on_pose(live_pose())
        node.on_reply(Point(x=0, y=0, z=8*9))
        assert not node.start(None, Trigger.Response()).success
        node.on_reply(Point(x=0, y=0, z=8*10))
        assert node.start(None, Trigger.Response()).success
        node.on_reply(Point(x=0.2, y=-0.4, z=8*11+1))
        node.tick()
        cmd = node.drive_pub.publish.call_args.args[0]
        assert cmd.enable and cmd.throttle == 0.2 and cmd.steering == -0.4
        node.drive_throttle_sign = -1
        node.drive_steering_sign = -1
        node.drive_steering_gain = 1.2
        node.tick()
        cmd = node.drive_pub.publish.call_args.args[0]
        assert cmd.enable and cmd.throttle == -0.2 and abs(cmd.steering - 0.48) < 1e-9
        node.counter_time = time.monotonic() - 1
        node.tick()
        assert node.armed and node.data_pause is not None and not node.drive_pub.publish.call_args.args[0].enable
        node.on_reply(Point(x=0.2, y=-0.4, z=8*12+1))
        node.tick()
        assert node.armed and node.data_pause is None and node.drive_pub.publish.call_args.args[0].enable
    finally:
        node.destroy_node()
        rclpy.shutdown()


def test_invalid_pose_stop_dwell_and_completion():
    rclpy.init()
    node = TrackAdapter()
    try:
        node.drive_pub = Mock()
        node.pose_pub = Mock()
        node.status_pub = Mock()
        node.competing_publisher = Mock(return_value=False)
        node.on_pose(live_pose(x=100))
        node.on_reply(Point(x=0, y=0, z=0))
        node.on_reply(Point(x=0, y=0, z=8*1))
        assert not node.start(None, Trigger.Response()).success
        node.on_pose(live_pose())
        assert node.start(None, Trigger.Response()).success
        node.on_reply(Point(x=0, y=0, z=8*2+2))
        node.tick()
        assert node.armed and not node.drive_pub.publish.call_args.args[0].enable
        node.on_reply(Point(x=0, y=0, z=8*3+3))
        assert not node.armed
        assert node.reason == 'Route completed'
        assert not node.drive_pub.publish.call_args.args[0].enable
        node.on_pose(live_pose())
        node.on_reply(Point(x=0, y=0, z=8*4))
        assert node.start(None, Trigger.Response()).success
        bad = live_pose()
        bad.header.frame_id = 'untrusted_frame'
        node.on_pose(bad)
        assert not node.armed and not node.drive_pub.publish.call_args.args[0].enable
    finally:
        node.destroy_node()
        rclpy.shutdown()


def test_reverse_engagement_and_stale_interruption():
    rclpy.init()
    node = TrackAdapter()
    try:
        node.drive_pub = Mock()
        node.status_pub = Mock()
        node.competing_publisher = Mock(return_value=False)
        node.healthy = Mock(return_value=True)
        node.drive_throttle_sign = -1
        node.drive_throttle_gain = 1.5
        node.esc_reverse_prime = True
        node.armed = True
        node.started = time.monotonic()
        node.controller_status = 1
        node.reply = (0.2, 0.1)
        node.tick()
        cmd = node.drive_pub.publish.call_args.args[0]
        assert cmd.enable and cmd.throttle == -0.25
        node.reverse_prime_start = time.monotonic() - 0.4
        node.tick()
        assert not node.drive_pub.publish.call_args.args[0].enable
        node.reverse_prime_start = time.monotonic() - 0.7
        node.tick()
        assert abs(node.drive_pub.publish.call_args.args[0].throttle - (-0.3)) < 1e-9
        node.drive_duty_cycle = 0.5
        node.reverse_prime_start = time.monotonic() - 0.8
        node.tick()
        cmd = node.drive_pub.publish.call_args.args[0]
        assert cmd.enable and cmd.throttle == 0.0 and cmd.steering == 0.1
        node.drive_duty_cycle = 1.0
        node.drive_sustain_ratio = 0.5
        node.reverse_prime_start = time.monotonic() - 1.1
        node.tick()
        assert abs(node.drive_pub.publish.call_args.args[0].throttle - (-0.15)) < 1e-9
        node.healthy = Mock(return_value=False)
        node.tick()
        assert node.armed and node.data_pause is not None and not node.drive_pub.publish.call_args.args[0].enable
        assert node.reverse_prime_start is None
        node.data_pause = time.monotonic() - 2.1
        node.tick()
        assert not node.armed and node.reason == 'Data recovery timed out'
    finally:
        node.destroy_node()
        rclpy.shutdown()


def test_speed_gate_stops_power_and_stale_speed_disarms():
    rclpy.init()
    node = TrackAdapter()
    try:
        node.drive_pub = Mock()
        node.pose_pub = Mock()
        node.status_pub = Mock()
        node.competing_publisher = Mock(return_value=False)
        node.healthy = Mock(return_value=True)
        node.drive_throttle_sign = -1
        node.esc_reverse_prime = True
        node.speed_limit = 40.0
        old = live_pose(x=390)
        stamp = time.time() - 0.08
        old.header.stamp.sec = int(stamp)
        old.header.stamp.nanosec = int((stamp - int(stamp)) * 1e9)
        node.on_pose(old)
        node.on_pose(live_pose(x=400))
        assert node.speed_limited
        speed_time = node.speed_time
        duplicate = live_pose(x=400)
        duplicate.header.stamp.sec = int(node.previous_speed_pose[0])
        duplicate.header.stamp.nanosec = int((node.previous_speed_pose[0] % 1) * 1e9)
        node.on_pose(duplicate)
        assert node.speed_time == speed_time and node.speed_limited
        node.armed = True
        node.started = time.monotonic()
        node.controller_status = 1
        node.reply = (0.2, 0.1)
        node.tick()
        cmd = node.drive_pub.publish.call_args.args[0]
        assert cmd.enable and cmd.throttle == 0.0
        node.speed_time = time.monotonic() - 1
        node.tick()
        assert node.armed and node.data_pause is not None and not node.drive_pub.publish.call_args.args[0].enable
        node.stop_request(None, Trigger.Response())
        assert not node.armed and node.data_pause is None
    finally:
        node.destroy_node()
        rclpy.shutdown()


def test_first_section_boundary_disarms():
    rclpy.init()
    node = TrackAdapter()
    try:
        node.drive_pub = Mock()
        node.pose_pub = Mock()
        node.first_section_only = True
        node.armed = True
        node.started = time.monotonic()
        node.on_pose(live_pose(x=150, y=185))
        assert not node.armed
        assert node.reason == 'First-section boundary reached'
        assert not node.drive_pub.publish.call_args.args[0].enable
        assert node.pose_pub.publish.call_args.args[0].z == math.pi
    finally:
        node.destroy_node()
        rclpy.shutdown()


def test_full_loop_guard_disarms_and_publishes_unarmed_pose():
    rclpy.init()
    node = TrackAdapter()
    try:
        node.drive_pub = Mock()
        node.pose_pub = Mock()
        node.guard_route = [(400.0, 70.0), (200.0, 70.0)]
        node.armed = True
        node.on_pose(live_pose(x=300.0, y=109.0))
        assert node.armed
        node.on_pose(live_pose(x=300.0, y=111.0))
        assert not node.armed
        assert node.reason == 'Route boundary reached'
        assert not node.drive_pub.publish.call_args.args[0].enable
        assert node.pose_pub.publish.call_args.args[0].z == math.pi
        node.armed = True
        node.on_pose(live_pose(x=100.0, y=70.0))
        assert not node.armed
    finally:
        node.destroy_node()
        rclpy.shutdown()


def test_repeat_lap_resets_target_and_stop_cancels_restart():
    rclpy.init()
    node = TrackAdapter()
    try:
        node.drive_pub = Mock()
        node.pose_pub = Mock()
        node.status_pub = Mock()
        node.competing_publisher = Mock(return_value=False)
        node.repeat_laps = True
        node.guard_route = [(400.0, 70.0), (200.0, 70.0)]
        node.on_pose(live_pose())
        node.on_reply(Point(x=0.0, y=0.0, z=8.0))
        node.on_reply(Point(x=0.0, y=0.0, z=16.0))
        assert node.start(None, Trigger.Response()).success
        for counter in (3, 6):
            node.on_reply(Point(x=0.0, y=0.0, z=float(8*counter+3)))
            assert node.armed and node.lap_reset_started is not None
            assert not node.drive_pub.publish.call_args.args[0].enable
            node.on_pose(live_pose())
            assert node.pose_pub.publish.call_args.args[0].z == math.pi
            node.on_reply(Point(x=0.0, y=0.0, z=float(8*(counter+1))))
            assert node.armed and node.lap_reset_started is None
            node.on_pose(live_pose())
            assert node.pose_pub.publish.call_args.args[0].z == math.pi + 10
        assert node.laps_completed == 2
        node.on_reply(Point(x=0.0, y=0.0, z=8.0*9+3))
        node.stop_request(None, Trigger.Response())
        node.on_reply(Point(x=0.0, y=0.0, z=8.0*10))
        assert not node.armed and node.lap_reset_started is None
        assert not node.drive_pub.publish.call_args.args[0].enable
    finally:
        node.destroy_node()
        rclpy.shutdown()


def test_route_guard_accepts_observed_minor_deviations():
    rclpy.init()
    node = TrackAdapter()
    try:
        route_file = Path(__file__).resolve().parents[3] / 'config' / 'candidate_route.json'
        node.guard_route = json.loads(route_file.read_text(encoding='utf-8'))['points']
        assert not node.outside_route_guard(634.0, 285.0)
        assert not node.outside_route_guard(630.0, 285.0)
        assert not node.outside_route_guard(586.0, 349.0)
        assert not node.outside_route_guard(586.0, 344.0)
        assert node.outside_route_guard(550.0, 330.0)
        assert not node.outside_route_guard(599.8, 339.7)
        assert not node.outside_route_guard(609.6, 328.1)
    finally:
        node.destroy_node()
        rclpy.shutdown()


def test_start_on_route_requires_correct_direction():
    rclpy.init()
    node = TrackAdapter()
    try:
        node.drive_pub = Mock()
        node.pose_pub = Mock()
        node.competing_publisher = Mock(return_value=False)
        route_file = Path(__file__).resolve().parents[3] / 'config' / 'candidate_route.json'
        node.guard_route = json.loads(route_file.read_text(encoding='utf-8'))['points']
        node.on_pose(live_pose(x=150.0, y=260.0, heading=math.pi/2))
        node.on_reply(Point(x=0.0, y=0.0, z=8.0))
        node.on_reply(Point(x=0.0, y=0.0, z=16.0))
        assert node.start(None, Trigger.Response()).success
        node.stop_request(None, Trigger.Response())
        node.on_pose(live_pose(x=150.0, y=260.0, heading=-math.pi/2))
        assert not node.start(None, Trigger.Response()).success
        node.on_pose(live_pose(x=300.0, y=150.0, heading=math.pi))
        assert not node.start(None, Trigger.Response()).success
    finally:
        node.destroy_node()
        rclpy.shutdown()


def test_camera_watchdog_recovery_waits_for_stationary_aligned_pose():
    rclpy.init()
    node = TrackAdapter()
    try:
        node.drive_pub = Mock()
        node.pose_pub = Mock()
        node.status_pub = Mock()
        node.competing_publisher = Mock(return_value=False)
        node.guard_route = [(400.0, 70.0), (200.0, 70.0)]
        node.speed_limit = 40.0
        node.armed = True
        node.started = time.monotonic()
        node.data_pause = time.monotonic() - 0.4
        node.pose_time = time.monotonic() - 0.4
        node.on_reply(Point(x=0, y=0, z=8*5+4))
        assert node.armed and node.camera_fault_recovery
        assert not node.drive_pub.publish.call_args.args[0].enable

        node.on_pose(live_pose(x=300))
        assert node.pose_pub.publish.call_args.args[0].z == math.pi
        node.on_reply(Point(x=0, y=0, z=8*6))
        node.speed, node.speed_time = 20.0, time.monotonic()
        node.tick()
        assert node.camera_fault_recovery and node.recovery_stable_since is None
        node.speed = 0.0
        node.tick()
        assert node.recovery_stable_since is not None
        assert not node.drive_pub.publish.call_args.args[0].enable
        node.recovery_stable_since = time.monotonic() - 0.6
        node.tick()
        assert node.armed and not node.camera_fault_recovery and node.data_pause is None
        assert not node.drive_pub.publish.call_args.args[0].enable
        node.on_pose(live_pose(x=300))
        assert node.pose_pub.publish.call_args.args[0].z == math.pi + 10
        node.on_reply(Point(x=0.2, y=0, z=8*7+1))
        node.tick()
        assert node.drive_pub.publish.call_args.args[0].enable

        node.stop_request(None, Trigger.Response())
        node.on_reply(Point(x=0, y=0, z=8*8+4))
        assert not node.armed and not node.camera_fault_recovery
    finally:
        node.destroy_node()
        rclpy.shutdown()


def test_other_controller_faults_still_disarm():
    rclpy.init()
    node = TrackAdapter()
    try:
        node.drive_pub = Mock()
        node.armed = True
        node.pose_time = time.monotonic()
        node.on_reply(Point(x=0, y=0, z=8*5+4))
        assert not node.armed and node.reason == 'SCALEXIO controller fault'
        assert not node.drive_pub.publish.call_args.args[0].enable
    finally:
        node.destroy_node()
        rclpy.shutdown()


def test_camera_recovery_does_not_resume_misaligned_or_after_timeout():
    rclpy.init()
    node = TrackAdapter()
    try:
        node.drive_pub = Mock()
        node.pose_pub = Mock()
        node.status_pub = Mock()
        node.competing_publisher = Mock(return_value=False)
        node.guard_route = [(400.0, 70.0), (200.0, 70.0)]
        node.speed_limit = 40.0
        node.armed, node.started = True, time.monotonic()
        node.camera_fault_recovery = True
        node.data_pause = time.monotonic() - 1
        node.on_pose(live_pose(x=300, heading=0.0))
        node.on_reply(Point(x=0, y=0, z=8*5))
        node.on_reply(Point(x=0, y=0, z=8*6))
        node.speed, node.speed_time = 0.0, time.monotonic()
        node.tick()
        assert node.camera_fault_recovery and node.recovery_stable_since is None
        assert not node.drive_pub.publish.call_args.args[0].enable
        node.data_pause = time.monotonic() - 5.1
        node.tick()
        assert not node.armed and node.reason == 'Data recovery timed out'
    finally:
        node.destroy_node()
        rclpy.shutdown()
