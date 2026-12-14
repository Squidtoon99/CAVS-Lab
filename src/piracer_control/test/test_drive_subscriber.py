import math
import unittest
from unittest.mock import patch

import rclpy
from ips_interfaces.msg import DriveCommand
from piracer_control.node import DriveSubscriber


class FakeDriver:
    def __init__(self):
        self.actions = []

    def apply(self, throttle, steering):
        self.actions.append(('apply', throttle, steering))

    def stop(self):
        self.actions.append(('stop',))

    def close(self):
        self.actions.append(('close',))


class DriveSubscriberTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rclpy.init()

    @classmethod
    def tearDownClass(cls):
        rclpy.shutdown()

    def setUp(self):
        self.node = DriveSubscriber()
        self.driver = FakeDriver()
        self.node.driver = self.driver

    def tearDown(self):
        self.node.destroy_node()

    def test_valid_command_then_watchdog_stop(self):
        with patch('piracer_control.node.time.monotonic', return_value=100.0):
            self.node.on_command(DriveCommand(enable=True, throttle=0.1, steering=-0.2))
        self.assertEqual(self.driver.actions, [('apply', 0.1, -0.2)])
        with patch('piracer_control.node.time.monotonic', return_value=100.6):
            self.node.check_timeout()
        self.assertEqual(self.driver.actions[-1], ('stop',))
        self.assertIsNone(self.node.last_command)

    def test_disabled_and_invalid_commands_stop(self):
        for throttle, steering in [(0.36, 0.0), (0.0, 1.1), (math.nan, 0.0)]:
            self.node.on_command(DriveCommand(enable=True, throttle=throttle, steering=steering))
            self.assertEqual(self.driver.actions[-1], ('stop',))
        self.node.on_command(DriveCommand(enable=False, throttle=0.1, steering=0.1))
        self.assertEqual(self.driver.actions[-1], ('stop',))
        self.assertFalse(any(action[0] == 'apply' for action in self.driver.actions))


if __name__ == '__main__':
    unittest.main()
