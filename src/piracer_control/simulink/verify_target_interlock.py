"""Exercise deployed SCALEXIO controller without publishing drive commands.

Run only after stopping all adapters that publish /scalexio/sample.
"""
import math
import time

import rclpy
from geometry_msgs.msg import Point
from rclpy.node import Node

rclpy.init()
node = Node('cavs_target_interlock_probe')
publisher = node.create_publisher(Point, '/scalexio/sample', 1)
replies = []
node.create_subscription(Point, '/scalexio/reply', lambda msg: replies.append((time.monotonic(), msg.x, msg.y, msg.z)), 1)


def pump(seconds, encoded, send=True):
    end = time.monotonic() + seconds
    next_pub = 0.0
    while time.monotonic() < end:
        if send and time.monotonic() >= next_pub:
            publisher.publish(Point(x=400.0, y=70.0, z=encoded))
            next_pub = time.monotonic() + 0.05
        rclpy.spin_once(node, timeout_sec=0.01)


def states_after(start):
    return [(t, x, y, int(z) // 8, int(z) % 8) for t, x, y, z in replies
            if t >= start and math.isfinite(z) and z == round(z) and 0 <= z <= 2044]


try:
    pump(1.5, math.pi)
    competitors = [p.node_name for p in node.get_publishers_info_by_topic('/scalexio/sample')
                   if p.node_name != node.get_name()]
    if competitors:
        raise RuntimeError(f'Other /scalexio/sample publishers: {competitors}')
    start = time.monotonic()
    pump(1.0, math.pi)
    idle = states_after(start)
    assert idle and any(s[4] == 0 for s in idle) and len({s[3] for s in idle}) >= 2, 'no changing idle heartbeat'
    start = time.monotonic()
    pump(1.0, math.pi + 10)
    active = states_after(start)
    assert any(s[4] == 1 and abs(s[1]-0.2) < 1e-6 for s in active), 'target did not enter driving state'
    start = time.monotonic()
    pump(1.0, math.pi + 10, send=False)
    stale = states_after(start)
    assert any(s[4] == 4 and abs(s[1]) < 1e-6 for s in stale), 'target did not fault and stop on stale input'
    start = time.monotonic()
    pump(1.0, math.pi)
    reset = states_after(start)
    assert any(s[4] == 0 and abs(s[1]) < 1e-6 for s in reset), 'target did not reset on disarm'
    print('PASS: changing input counter, armed output, stale-input fault, and disarm reset', flush=True)
finally:
    node.destroy_node()
    rclpy.shutdown()
