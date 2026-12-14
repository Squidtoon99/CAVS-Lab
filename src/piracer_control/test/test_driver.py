import sys
import types
import unittest
from unittest.mock import patch

from piracer_control.driver import PiRacerProDriver


class FakeBus:
    def __init__(self, bus_number):
        self.bus_number = bus_number
        self.writes = []
        self.closed = False

    def write_byte_data(self, address, register, value):
        self.writes.append((address, register, value))

    def read_byte_data(self, address, register):
        return 0

    def close(self):
        self.closed = True


def pwm_writes(channel, microseconds):
    duty = int(microseconds * 4096 / 20000)
    return [(0x40, 0x06 + 4 * channel + i, value)
            for i, value in enumerate((0, 0, duty & 0xff, duty >> 8))]


class DriverTest(unittest.TestCase):
    def test_trim_applies_to_active_and_stopped_steering(self):
        with patch.dict(sys.modules, {'smbus2': types.SimpleNamespace(SMBus=FakeBus)}), \
             patch('piracer_control.driver.time.sleep'):
            driver = PiRacerProDriver(steering_trim=0.15)
        self.assertEqual(driver.bus.writes[-8:], pwm_writes(1, 1500) + pwm_writes(0, 1560))
        driver.apply(0.0, -0.15)
        self.assertEqual(driver.bus.writes[-8:], pwm_writes(0, 1500) + pwm_writes(1, 1500))
        driver.stop()
        self.assertEqual(driver.bus.writes[-8:], pwm_writes(1, 1500) + pwm_writes(0, 1560))

    def test_reference_pulses_and_neutral_shutdown(self):
        with patch.dict(sys.modules, {'smbus2': types.SimpleNamespace(SMBus=FakeBus)}), \
             patch('piracer_control.driver.time.sleep'):
            driver = PiRacerProDriver()
        self.assertEqual(driver.bus.bus_number, 1)
        self.assertEqual(driver.bus.writes[-8:], pwm_writes(1, 1500) + pwm_writes(0, 1500))
        driver.apply(0.1, -0.2)
        self.assertEqual(driver.bus.writes[-8:], pwm_writes(0, 1420) + pwm_writes(1, 1550))
        driver.close()
        self.assertEqual(driver.bus.writes[-8:], pwm_writes(1, 1500) + pwm_writes(0, 1500))
        self.assertTrue(driver.bus.closed)


if __name__ == '__main__':
    unittest.main()
