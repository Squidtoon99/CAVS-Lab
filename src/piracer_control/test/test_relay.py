import unittest
import socket
import time
from unittest.mock import patch

import rclpy
from piracer_control.relay import Receiver, parse_command


class RelayCommandTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rclpy.init()

    @classmethod
    def tearDownClass(cls):
        rclpy.shutdown()

    def test_valid_and_disabled(self):
        msg = parse_command(b'{"enable":true,"throttle":0.12,"steering":-0.22}\n')
        self.assertEqual((msg.enable, msg.throttle, msg.steering), (True, 0.12, -0.22))
        self.assertFalse(parse_command(b'{"enable":false,"throttle":0,"steering":0}\n').enable)

    def test_invalid_frames(self):
        for frame in (b'{}', b'{"enable":1,"throttle":0,"steering":0}',
                      b'{"enable":true,"throttle":NaN,"steering":0}',
                      b'{"enable":true,"throttle":1.1,"steering":0}',
                      b'x' * 257):
            with self.subTest(frame=frame), self.assertRaises((ValueError, TypeError)):
                parse_command(frame)

    def test_receiver_discards_timed_out_frames(self):
        class FakePublisher:
            def __init__(self):
                self.messages = []

            def publish(self, message):
                self.messages.append(message)

        with patch('piracer_control.relay.PORT', 0):
            node = Receiver()
        fake = FakePublisher()
        node.pub = fake
        port = node.listener.getsockname()[1]
        try:
            with socket.create_connection(('127.0.0.1', port), timeout=1) as conn:
                self.assertEqual(conn.recv(1), b'R')
                conn.sendall(b'{"enable":true,"throttle":0.1,"steering":-0.2}\n')
            deadline = time.monotonic() + 1
            while not fake.messages and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertEqual(len(fake.messages), 1)
            with socket.create_connection(('127.0.0.1', port), timeout=1) as conn:
                self.assertEqual(conn.recv(1), b'R')
                time.sleep(0.3)
                try:
                    conn.sendall(b'{"enable":true,"throttle":0.1,"steering":0}\n')
                except OSError:
                    pass
            time.sleep(0.1)
            self.assertEqual(len(fake.messages), 1)
        finally:
            node.destroy_node()


if __name__ == '__main__':
    unittest.main()
