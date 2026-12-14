"""PCA9685 driver using the calibration in driving_test_standalone/fig_8.py."""

import math
import time


def valid_command(throttle, steering, max_throttle):
    return (math.isfinite(throttle) and math.isfinite(steering)
            and abs(throttle) <= max_throttle and abs(steering) <= 1.0)


class PiRacerProDriver:
    def __init__(self, bus_number=1, address=0x40, steering_trim=0.0):
        if not math.isfinite(steering_trim) or abs(steering_trim) > 0.3:
            raise ValueError('steering trim must be finite and in [-0.3, 0.3]')
        self.steering_trim = steering_trim
        from smbus2 import SMBus
        self.bus = SMBus(bus_number)
        self.address = address
        self.bus.write_byte_data(address, 0x00, 0x00)
        old_mode = self.bus.read_byte_data(address, 0x00)
        self.bus.write_byte_data(address, 0x00, (old_mode & 0x7f) | 0x10)
        self.bus.write_byte_data(address, 0xfe, round(25000000 / (4096 * 50)) - 1)
        self.bus.write_byte_data(address, 0x00, old_mode)
        time.sleep(0.005)
        self.bus.write_byte_data(address, 0x00, old_mode | 0xa1)
        self.stop()

    def _pulse(self, channel, microseconds):
        duty = max(0, min(4095, int(microseconds * 4096 / 20000)))
        base = 0x06 + 4 * channel
        for offset, value in enumerate((0, 0, duty & 0xff, duty >> 8)):
            self.bus.write_byte_data(self.address, base + offset, value)

    def apply(self, throttle, steering):
        self._pulse(0, 1500 + 400 * max(-1.0, min(1.0, steering + self.steering_trim)))
        self._pulse(1, 1500 + 500 * throttle)

    def stop(self):
        self._pulse(1, 1500)
        self._pulse(0, 1500 + 400 * self.steering_trim)

    def close(self):
        try:
            self.stop()
        finally:
            self.bus.close()
