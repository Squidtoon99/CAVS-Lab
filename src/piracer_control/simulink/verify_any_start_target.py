"""Check route entry on the target without publishing drive commands.

Stop every track adapter before running: this probe publishes simulated poses.
"""
import math
import time

import rclpy
from geometry_msgs.msg import Point
from rclpy.node import Node

rclpy.init()
node = Node('cavs_any_start_probe')
publisher = node.create_publisher(Point, '/scalexio/sample', 1)
replies = []
node.create_subscription(Point, '/scalexio/reply',
                         lambda msg: replies.append((time.monotonic(), msg.x, msg.z)), 1)


def pump(x, y, heading, run, seconds=0.9):
    end = time.monotonic() + seconds
    start = time.monotonic()
    next_pub = 0.0
    while time.monotonic() < end:
        if time.monotonic() >= next_pub:
            publisher.publish(Point(x=x, y=y, z=heading + 10 * run))
            next_pub = time.monotonic() + 0.05
        rclpy.spin_once(node, timeout_sec=0.01)
    return [(throttle, int(z) % 8) for stamp, throttle, z in replies
            if stamp >= start + 0.35 and math.isfinite(z) and z == round(z)]


try:
    pump(400., 70., math.pi, 0, 1.5)
    others = [p.node_name for p in node.get_publishers_info_by_topic('/scalexio/sample')
              if p.node_name != node.get_name()]
    if others:
        raise RuntimeError(f'Other pose publishers are active: {others}')
    for label, x, y, heading, expected in [
        ('left straight', 150., 260., math.pi / 2, 1),
        ('upper straight after intersection', 525., 375., 0., 1),
        ('right curve', 635., 340., math.atan2(-30., 20.), 1),
        ('bottom straight', 350., 70., math.pi, 1),
        ('wrong direction', 150., 260., -math.pi / 2, 4),
        ('off route', 300., 150., 0., 4),
    ]:
        pump(x, y, heading, 0)
        states = pump(x, y, heading, 1)
        assert any(status == expected and (expected != 1 or throttle > 0)
                   for throttle, status in states), (label, states[-5:])
        print(f'PASS {label}: status {expected}', flush=True)
    pump(435., 70., math.pi, 0)
    assert any(status == 1 for _, status in pump(435., 70., math.pi, 1))
    assert any(status == 3 for _, status in pump(415., 70., math.pi, 1)), 'finish did not complete'
    assert any(status == 0 for _, status in pump(415., 70., math.pi, 0)), 'reset failed'
    states = pump(415., 70., math.pi, 1, 1.5)
    assert states and all(status == 1 and throttle > 0 for throttle, status in states), states[-5:]
    print('PASS finish, reset and stationary next-lap start without repeated completion', flush=True)
finally:
    pump(400., 70., math.pi, 0, 0.5)
    node.destroy_node()
    rclpy.shutdown()
