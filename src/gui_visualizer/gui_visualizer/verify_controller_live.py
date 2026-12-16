"""Verify the deployed controller's disarmed heartbeat without driving."""
import json
import time
import rclpy
from rclpy.node import Node
from std_msgs.msg import String

rclpy.init()
node = Node('cavs_controller_deployment_check')
states = []
node.create_subscription(String, '/piracer/track/status', lambda m: states.append(json.loads(m.data)), 10)
end = time.monotonic() + 15
try:
    while time.monotonic() < end:
        rclpy.spin_once(node, timeout_sec=0.1)
        if states and states[-1].get('healthy') and not states[-1].get('armed') and states[-1].get('controller_status') == 0:
            print('Disarmed SCALEXIO heartbeat verified', flush=True)
            break
    else:
        raise RuntimeError('No healthy disarmed controller heartbeat after deployment')
finally:
    node.destroy_node()
    rclpy.shutdown()
