"""Publish samples from Windows and check the reply from the SCALEXIO."""

import argparse
import math
import secrets
import sys
import time

import rclpy
from geometry_msgs.msg import Point


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=5)
    parser.add_argument("--timeout", type=float, default=20.0,
                        help="Maximum seconds for discovery or for each reply")
    args = parser.parse_args()
    if args.count < 1 or not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("count and timeout must be positive")

    rclpy.init()
    node = rclpy.create_node("windows_scalexio_sample")
    publisher = node.create_publisher(Point, "/scalexio/sample", 10)
    expected = None
    matched = False

    def receive(msg):
        nonlocal matched
        if (msg.x, msg.y, msg.z) == expected:
            matched = True

    subscriber = node.create_subscription(Point, "/scalexio/reply", receive, 10)
    try:
        deadline = time.monotonic() + args.timeout
        while not publisher.get_subscription_count() or not subscriber.get_publisher_count():
            if time.monotonic() >= deadline:
                raise TimeoutError("Missing ROS bridge endpoint on /scalexio/sample or /scalexio/reply")
            rclpy.spin_once(node, timeout_sec=0.1)

        # Distinct values let the test reject stale replies from a previous run.
        base = secrets.randbelow(1 << 30)
        for offset in range(args.count):
            value = float(base + offset * 3)
            expected = (value, value / 2.0, -value)
            matched = False
            deadline = time.monotonic() + args.timeout
            next_send = 0.0
            while not matched:
                now = time.monotonic()
                if now >= deadline:
                    raise TimeoutError(
                        f"Sent ({value:g}, {value / 2.0:g}, {-value:g}), "
                        f"timed out waiting for {expected}"
                    )
                if now >= next_send:
                    publisher.publish(Point(x=value, y=value / 2.0, z=-value))
                    next_send = now + 0.2
                rclpy.spin_once(node, timeout_sec=0.05)
            print(
                f"Windows sent ({value:.1f}, {value / 2.0:.1f}, {-value:.1f}), "
                f"SCALEXIO replied ({expected[0]:.1f}, {expected[1]:.1f}, "
                f"{expected[2]:.1f})",
                flush=True,
            )
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    try:
        main()
    except TimeoutError as exc:
        sys.exit(str(exc))
