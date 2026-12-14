"""Guard the image-pose ↔ SCALEXIO waypoint-demo protocol.

SCALEXIO receives x/y pixels and heading + 10 when armed; it replies with
throttle, steering and 8 * received UDP counter + controller status.
"""
import json
import math
import time
from pathlib import Path

import rclpy
from geometry_msgs.msg import Point, PointStamped
from ips_interfaces.msg import DriveCommand
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from std_msgs.msg import String
from std_srvs.srv import Trigger


class TrackAdapter(Node):
    def __init__(self):
        super().__init__('piracer_track_adapter')
        self.declare_parameter('vehicle_id', 5)
        self.declare_parameter('freshness_seconds', 0.4)
        self.declare_parameter('maximum_run_seconds', 60.0)
        self.declare_parameter('drive_throttle_sign', 1)
        self.declare_parameter('drive_steering_sign', 1)
        self.declare_parameter('drive_steering_gain', 1.0)
        self.declare_parameter('drive_throttle_gain', 1.0)
        self.declare_parameter('esc_reverse_prime', False)
        self.declare_parameter('drive_duty_cycle', 1.0)
        self.declare_parameter('drive_sustain_ratio', 1.0)
        self.declare_parameter('speed_limit_pixels_per_second', 0.0)
        self.declare_parameter('first_section_only', False)
        self.declare_parameter('route_guard_file', '')
        self.declare_parameter('repeat_laps', False)
        self.vehicle_id = self.get_parameter('vehicle_id').value
        self.freshness = float(self.get_parameter('freshness_seconds').value)
        self.maximum_run = float(self.get_parameter('maximum_run_seconds').value)
        self.drive_throttle_sign = self.get_parameter('drive_throttle_sign').value
        self.drive_steering_sign = self.get_parameter('drive_steering_sign').value
        self.drive_steering_gain = float(self.get_parameter('drive_steering_gain').value)
        self.drive_throttle_gain = float(self.get_parameter('drive_throttle_gain').value)
        self.esc_reverse_prime = self.get_parameter('esc_reverse_prime').value
        self.drive_duty_cycle = float(self.get_parameter('drive_duty_cycle').value)
        self.drive_sustain_ratio = float(self.get_parameter('drive_sustain_ratio').value)
        self.speed_limit = float(self.get_parameter('speed_limit_pixels_per_second').value)
        self.first_section_only = self.get_parameter('first_section_only').value
        self.repeat_laps = self.get_parameter('repeat_laps').value
        route_file = self.get_parameter('route_guard_file').value
        self.guard_route = None
        if route_file:
            points = json.loads(Path(route_file).read_text(encoding='utf-8'))['points']
            if (len(points) < 2 or any(len(p) != 2 or not all(math.isfinite(float(v)) for v in p) for p in points)):
                raise ValueError('invalid route guard points')
            self.guard_route = [(float(x), float(y)) for x, y in points]
            if any(a == b for a, b in zip(self.guard_route, self.guard_route[1:])):
                raise ValueError('route guard has a zero-length segment')
        if not (
            0 <= self.vehicle_id <= 255
            and 0 < self.freshness <= 0.5
            and math.isfinite(self.maximum_run)
            and (self.maximum_run == 0 or 0 < self.maximum_run <= 90)
            and self.drive_throttle_sign in (-1, 1)
            and self.drive_steering_sign in (-1, 1)
            and (not self.repeat_laps or (self.guard_route is not None and not self.first_section_only))
            and math.isfinite(self.drive_steering_gain) and 0 < self.drive_steering_gain <= 1.25
            and math.isfinite(self.drive_throttle_gain) and 0 < self.drive_throttle_gain <= 2
            and math.isfinite(self.drive_duty_cycle) and 0 < self.drive_duty_cycle <= 1
            and math.isfinite(self.drive_sustain_ratio) and 0 < self.drive_sustain_ratio <= 1
            and math.isfinite(self.speed_limit) and 0 <= self.speed_limit <= 200
            and (self.speed_limit == 0 or self.esc_reverse_prime)
            and (not self.esc_reverse_prime or self.drive_throttle_sign == -1)
        ):
            raise ValueError('invalid ID or timeout')
        self.pose = None
        self.pose_time = None
        self.previous_speed_pose = None
        self.speed_time = None
        self.speed = None
        self.speed_limited = False
        self.reply_time = None
        self.counter_time = None
        self.counter = None
        self.controller_status = None
        self.reply = None
        self.armed = False
        self.started = None
        self.reason = 'Disarmed'
        self.last_graph_check = 0.0
        self.reverse_prime_start = None
        self.lap_reset_started = None
        self.laps_completed = 0
        self.last_guard_position = None
        self.data_pause = None
        self.camera_fault_recovery = False
        self.recovery_stable_since = None
        self.pose_pub = self.create_publisher(Point, '/scalexio/sample', 1)
        self.drive_pub = self.create_publisher(DriveCommand, f'/vehicle_{self.vehicle_id}/drive_command', 1)
        self.status_pub = self.create_publisher(String, '/piracer/track/status', 1)
        qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT)
        self.pose_sub = self.create_subscription(PointStamped, f'/vehicle_{self.vehicle_id}/image_pose', self.on_pose, qos)
        self.reply_sub = self.create_subscription(Point, '/scalexio/reply', self.on_reply, 1)
        self.start_service = self.create_service(Trigger, '/piracer/track/start', self.start)
        self.stop_service = self.create_service(Trigger, '/piracer/track/stop', self.stop_request)
        self.timer = self.create_timer(0.05, self.tick)
        self.disable()

    def disable(self):
        self.drive_pub.publish(DriveCommand(enable=False, throttle=0.0, steering=0.0))

    def outside_route_guard(self, x, y):
        if self.guard_route is None:
            return False
        if x < 130 or x > 690 or y < 35 or y > 398:
            return True
        distances = []
        for (ax, ay), (bx, by) in zip(self.guard_route, self.guard_route[1:]):
            vx, vy = bx - ax, by - ay
            u = max(0.0, min(1.0, ((x - ax)*vx + (y - ay)*vy)/(vx*vx + vy*vy)))
            distances.append(math.hypot(x - ax - u*vx, y - ay - u*vy))
        return min(distances) > 40.0

    def route_start_aligned(self, x, y, heading):
        if self.guard_route is None or self.outside_route_guard(x, y):
            return False
        best_distance = float('inf')
        best_heading_error = float('inf')
        for (ax, ay), (bx, by) in zip(self.guard_route, self.guard_route[1:]):
            dx, dy = bx - ax, by - ay
            u = max(0.0, min(1.0, ((x-ax)*dx+(y-ay)*dy)/(dx*dx+dy*dy)))
            distance = math.hypot(x-(ax+u*dx), y-(ay+u*dy))
            error = abs(math.atan2(math.sin(heading-math.atan2(dy, dx)),
                                   math.cos(heading-math.atan2(dy, dx))))
            if (distance < best_distance - 1e-9 or
                    (abs(distance-best_distance) <= 1e-9 and error < best_heading_error)):
                best_distance, best_heading_error = distance, error
        return best_distance <= 40.0 and best_heading_error <= 0.9

    def disarm(self, reason):
        self.armed = False
        self.started = None
        self.reverse_prime_start = None
        self.lap_reset_started = None
        self.data_pause = None
        self.camera_fault_recovery = False
        self.recovery_stable_since = None
        self.reason = reason
        self.disable()

    def on_pose(self, msg):
        now = time.monotonic()
        stamp = msg.header.stamp.sec + msg.header.stamp.nanosec / 1e9
        age = time.time() - stamp
        p = msg.point
        if (msg.header.frame_id != 'camera_image_pixels' or
                not all(map(math.isfinite, (p.x, p.y, p.z, age))) or
                not (0 <= p.x <= 816 and 0 <= p.y <= 818 and -math.pi <= p.z <= math.pi)):
            self.pose_time = None
            if self.armed:
                self.disarm('Invalid camera pose')
            return
        if not (-0.5 <= age <= self.freshness):
            self.pose_time = None
            if self.armed:
                self.pause_for_data(now, 'Stale camera pose')
            return
        if self.speed_limit > 0:
            previous = self.previous_speed_pose
            if previous is not None and 0.005 <= stamp - previous[0] <= 0.2 and age <= 0.15:
                instantaneous = math.hypot(p.x - previous[1], p.y - previous[2]) / (stamp - previous[0])
                self.speed = instantaneous if self.speed is None else 0.3 * instantaneous + 0.7 * self.speed
                self.speed_time = now
                if instantaneous >= 2 * self.speed_limit or self.speed >= self.speed_limit:
                    self.speed_limited = True
                elif self.speed < 0.7 * self.speed_limit:
                    self.speed_limited = False
            # A single unusable sample must not erase a still-fresh estimate;
            # tick() independently disarms if that estimate ages past 0.2 s.
            self.previous_speed_pose = (stamp, p.x, p.y)
        self.pose = (p.x, p.y, p.z)
        self.pose_time = now
        if self.armed and self.first_section_only and (p.x < 125 or p.x > 435 or p.y < 30 or p.y >= 185):
            self.disarm('First-section boundary reached')
        if self.armed and self.outside_route_guard(p.x, p.y):
            self.last_guard_position = (p.x, p.y)
            self.disarm('Route boundary reached')
        active = self.armed and self.lap_reset_started is None and not self.camera_fault_recovery
        self.pose_pub.publish(Point(x=p.x, y=p.y, z=p.z + (10.0 if active else 0.0)))

    def on_reply(self, msg):
        if (not all(map(math.isfinite, (msg.x, msg.y, msg.z))) or
                not 0 <= msg.x <= 0.25 or abs(msg.y) > 0.8 or
                msg.z != round(msg.z) or not 0 <= msg.z <= 2044):
            self.reply_time = None
            if self.armed:
                self.disarm('Invalid SCALEXIO output')
            return
        encoded = int(msg.z)
        counter, status = divmod(encoded, 8)
        if status > 4:
            self.reply_time = None
            if self.armed:
                self.disarm('Invalid SCALEXIO controller state')
            return
        now = time.monotonic()
        if self.counter is None:
            self.counter = counter
        elif self.counter != counter:
            self.counter, self.counter_time = counter, now
        self.controller_status = status
        self.reply = (msg.x, msg.y)
        self.reply_time = now
        if self.armed and status == 4:
            if self.camera_fault_recovery:
                pass  # Wait for a fresh disarmed pose to reset the target.
            elif (self.data_pause is not None and self.lap_reset_started is None and
                  self.guard_route is not None and self.speed_limit > 0 and
                  self.pose_time is not None and now - self.pose_time >= 0.35):
                # The target watchdog expired while camera input was absent.
                # Keep motor commands disabled until fresh, stationary and
                # aligned tracking has persisted and the target is disarmed.
                self.camera_fault_recovery = True
                self.recovery_stable_since = None
                self.reason = 'Camera tracking interrupted; resetting controller'
                self.disable()
            else:
                self.disarm('SCALEXIO controller fault')
        elif self.armed and status == 3:
            if not self.repeat_laps:
                self.disarm('Route completed')
            elif self.lap_reset_started is None:
                self.lap_reset_started = now
                self.laps_completed += 1
                self.reason = 'Lap complete; resetting controller'
                self.disable()
        elif self.armed and self.lap_reset_started is not None and status == 0:
            if (self.pose is None or self.outside_route_guard(*self.pose[:2]) or
                    math.hypot(self.pose[0]-400, self.pose[1]-70) > 30 or
                    abs(math.atan2(math.sin(self.pose[2]-math.pi), math.cos(self.pose[2]-math.pi))) > 0.5):
                self.disarm('Lap reset requires the car at the start, facing left')
            elif self.healthy(now):
                self.lap_reset_started = None
                self.reason = 'Continuing to next lap'

    def healthy(self, now):
        return (self.pose_time is not None and self.reply_time is not None and
                self.counter_time is not None and now - self.pose_time < self.freshness and
                now - self.reply_time < self.freshness and now - self.counter_time < self.freshness)

    def pause_for_data(self, now, reason):
        if self.data_pause is None:
            self.data_pause = now
        self.reason = reason + '; waiting for recovery'
        self.reverse_prime_start = None
        self.disable()

    def competing_publisher(self):
        for topic in ('/scalexio/sample', f'/vehicle_{self.vehicle_id}/drive_command'):
            for endpoint in self.get_publishers_info_by_topic(topic):
                if endpoint.node_name != self.get_name():
                    return True
        return False

    def start(self, _request, response):
        now = time.monotonic()
        if self.armed:
            response.success, response.message = False, 'A run is already active.'
        elif self.competing_publisher():
            response.success, response.message = False, 'Stop other pose and drive-command publishers first.'
        elif (not self.healthy(now) or self.controller_status != 0 or
              (self.speed_limit > 0 and (self.speed_time is None or now - self.speed_time > 0.2))):
            response.success, response.message = False, 'Waiting for fresh pose and disarmed SCALEXIO heartbeat.'
        else:
            x, y, heading = self.pose
            heading_error = math.atan2(math.sin(heading-math.pi), math.cos(heading-math.pi))
            aligned = (self.route_start_aligned(x, y, heading) if self.guard_route is not None else
                       math.hypot(x-400, y-70) <= 30 and abs(heading_error) <= 0.5)
            if not aligned:
                response.success, response.message = False, 'Place the car on the route facing its travel direction.'
            else:
                self.armed, self.started, self.reason = True, now, 'Run requested'
                self.laps_completed = 0
                self.last_guard_position = None
                response.success, response.message = True, 'Run requested; stop remains available.'
        return response

    def stop_request(self, _request, response):
        self.disarm('Stopped by operator')
        response.success, response.message = True, 'Disable command sent.'
        return response

    def update_data_recovery(self, now):
        """Keep the motor disabled until interrupted data is safe to use."""
        if not self.armed or self.data_pause is None:
            return
        speed_fresh = self.speed_limit == 0 or (self.speed_time is not None and now - self.speed_time <= 0.2)
        timeout = 5.0 if self.camera_fault_recovery else 2.0
        if now - self.data_pause > timeout:
            self.disarm('Data recovery timed out')
        elif self.camera_fault_recovery:
            ready = (self.healthy(now) and speed_fresh and self.speed is not None and
                     self.speed < 5.0 and self.controller_status == 0 and
                     self.pose is not None and self.route_start_aligned(*self.pose))
            if ready:
                if self.recovery_stable_since is None:
                    self.recovery_stable_since = now
                elif now - self.recovery_stable_since >= 0.5:
                    self.camera_fault_recovery = False
                    self.recovery_stable_since = None
                    self.data_pause = None
                    self.reason = 'Tracking recovered; continuing'
            else:
                self.recovery_stable_since = None
        elif self.healthy(now) and speed_fresh and self.controller_status in (1, 2):
            self.data_pause = None
            self.reason = 'Data recovered; continuing'

    def publish_drive_command(self, now):
        """Publish the controller command or disable the motor while paused."""
        if not (self.armed and self.data_pause is None and
                self.lap_reset_started is None and self.controller_status == 1):
            self.reverse_prime_start = None
            self.disable()
            return

        throttle = self.drive_throttle_sign * min(0.4, self.drive_throttle_gain * self.reply[0])
        steering = max(-1.0, min(1.0, self.drive_steering_sign * self.drive_steering_gain * self.reply[1]))
        if not (self.esc_reverse_prime and throttle < 0):
            self.drive_pub.publish(DriveCommand(enable=True, throttle=throttle, steering=steering))
            return

        # This ESC needs a brief reverse pulse, neutral, then sustained power.
        if self.reverse_prime_start is None:
            self.reverse_prime_start = now
        elapsed = now - self.reverse_prime_start
        if 0.3 <= elapsed < 0.65:
            self.disable()
            return
        prime_throttle = -0.25 if elapsed < 0.3 else throttle
        if elapsed >= 0.85:
            prime_throttle *= self.drive_sustain_ratio
        if elapsed >= 0.65 and (elapsed - 0.65) % 0.2 >= 0.2 * self.drive_duty_cycle:
            prime_throttle = 0.0
        if self.speed_limit > 0 and self.speed_limited:
            prime_throttle = 0.0
        self.drive_pub.publish(DriveCommand(enable=True, throttle=prime_throttle, steering=steering))

    def publish_status(self, now):
        status = {'armed': self.armed, 'controller_status': self.controller_status,
                  'full_loop_guarded': self.guard_route is not None and not self.first_section_only,
                  'repeat_laps': self.repeat_laps, 'laps_completed': self.laps_completed,
                  'data_paused': self.data_pause is not None,
                  'last_guard_position': self.last_guard_position,
                  'healthy': self.healthy(now), 'reason': self.reason,
                  'speed_pixels_per_second': self.speed, 'speed_limited': self.speed_limited}
        self.status_pub.publish(String(data=json.dumps(status)))

    def tick(self):
        now = time.monotonic()
        if self.armed and now - self.last_graph_check >= 0.5:
            self.last_graph_check = now
            if self.competing_publisher():
                self.disarm('Conflicting command or position publisher')
        if self.armed and not self.healthy(now):
            stale = []
            for name, received in (('camera pose', self.pose_time), ('SCALEXIO reply', self.reply_time),
                                   ('SCALEXIO counter', self.counter_time)):
                if received is None or now - received >= self.freshness:
                    stale.append(name)
            self.pause_for_data(now, 'Stale ' + ', '.join(stale))
        if self.armed and self.maximum_run > 0 and now - self.started > self.maximum_run:
            self.disarm('Maximum run time exceeded')
        if self.armed and self.lap_reset_started is not None and now - self.lap_reset_started > 5:
            self.disarm('SCALEXIO lap reset timed out')
        if self.armed and self.speed_limit > 0 and (self.speed_time is None or now - self.speed_time > 0.2):
            self.pause_for_data(now, 'Camera speed estimate stale')
        self.update_data_recovery(now)
        self.publish_drive_command(now)
        self.publish_status(now)


def main():
    rclpy.init()
    node = TrackAdapter()
    try:
        rclpy.spin(node)
    finally:
        node.disarm('Adapter stopped')
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
