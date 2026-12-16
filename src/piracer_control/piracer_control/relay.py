"""Relay drive messages over a local TCP port carried by an SSH tunnel."""

import json
import math
import socket
import threading
import time

import rclpy
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, HistoryPolicy, QoSProfile, ReliabilityPolicy
from ips_interfaces.msg import DriveCommand

PORT = 19120
MAX_FRAME = 256
FRAME_TIMEOUT = 0.2
QOS = QoSProfile(history=HistoryPolicy.KEEP_LAST, depth=1,
                 reliability=ReliabilityPolicy.RELIABLE,
                 durability=DurabilityPolicy.VOLATILE)


def parse_command(data):
    """Accept only a small, complete and well-typed command object."""
    if len(data) > MAX_FRAME:
        raise ValueError('command too long')
    obj = json.loads(data)
    if not isinstance(obj, dict) or set(obj) != {'enable', 'throttle', 'steering'}:
        raise ValueError('invalid command fields')
    if type(obj['enable']) is not bool:
        raise ValueError('enable must be boolean')
    for field in ('throttle', 'steering'):
        if type(obj[field]) not in (float, int) or not math.isfinite(obj[field]):
            raise ValueError('command values must be finite numbers')
        if abs(obj[field]) > 1.0:
            raise ValueError('command values must be normalized')
    return DriveCommand(enable=obj['enable'], throttle=float(obj['throttle']),
                        steering=float(obj['steering']))


class Sender(Node):
    def __init__(self):
        super().__init__('piracer_command_sender')
        self.declare_parameter('vehicle_id', 1)
        vehicle_id = self.get_parameter('vehicle_id').value
        if not isinstance(vehicle_id, int) or not 0 <= vehicle_id <= 255:
            raise ValueError('vehicle_id must be an integer in [0, 255]')
        self.sub = self.create_subscription(DriveCommand, f'/vehicle_{vehicle_id}/drive_command',
                                            self.forward, QOS)
        self.get_logger().info(f'Relaying vehicle {vehicle_id} commands to SSH tunnel port {PORT}')

    def forward(self, msg):
        try:
            command = {'enable': msg.enable, 'throttle': msg.throttle, 'steering': msg.steering}
            try:
                frame = json.dumps(command, allow_nan=False).encode('ascii') + b'\n'
                parse_command(frame)
            except (ValueError, OverflowError):
                frame = b'{"enable":false,"throttle":0.0,"steering":0.0}\n'
            with socket.create_connection(('127.0.0.1', PORT), timeout=0.1) as connection:
                if connection.recv(1) != b'R':
                    raise ValueError('receiver not ready')
                connection.sendall(frame)
        except (OSError, ValueError) as exc:
            self.get_logger().warning(f'Command not forwarded: {exc}')


class Receiver(Node):
    def __init__(self):
        super().__init__('piracer_command_receiver')
        self.declare_parameter('vehicle_id', 1)
        vehicle_id = self.get_parameter('vehicle_id').value
        if not isinstance(vehicle_id, int) or not 0 <= vehicle_id <= 255:
            raise ValueError('vehicle_id must be an integer in [0, 255]')
        self.pub = self.create_publisher(DriveCommand, f'/vehicle_{vehicle_id}/tunneled_drive_command', QOS)
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.listener.bind(('127.0.0.1', PORT))
        self.listener.listen(8)
        self.listener.settimeout(0.2)
        self.closing = threading.Event()
        self.worker = threading.Thread(target=self.accept, daemon=True)
        self.worker.start()
        self.get_logger().info(f'Accepting tunneled vehicle {vehicle_id} commands on loopback:{PORT}')

    def accept(self):
        while not self.closing.is_set():
            try:
                connection, _ = self.listener.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with connection:
                deadline = time.monotonic() + FRAME_TIMEOUT
                connection.settimeout(FRAME_TIMEOUT)
                try:
                    connection.sendall(b'R')
                    data = bytearray()
                    while len(data) <= MAX_FRAME and not data.endswith(b'\n'):
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            raise ValueError('command expired')
                        connection.settimeout(remaining)
                        chunk = connection.recv(MAX_FRAME + 1 - len(data))
                        if not chunk:
                            break
                        data.extend(chunk)
                    if time.monotonic() > deadline or not data.endswith(b'\n'):
                        raise ValueError('incomplete frame')
                    self.pub.publish(parse_command(bytes(data)))
                except (OSError, ValueError, json.JSONDecodeError) as exc:
                    self.get_logger().warning(f'Invalid or incomplete command: {exc}')

    def destroy_node(self):
        self.closing.set()
        self.listener.close()
        self.worker.join(timeout=1)
        super().destroy_node()


def _run(cls, args):
    rclpy.init(args=args)
    node = None
    try:
        node = cls()
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if node is not None:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


def sender_main(args=None):
    _run(Sender, args)


def receiver_main(args=None):
    _run(Receiver, args)
