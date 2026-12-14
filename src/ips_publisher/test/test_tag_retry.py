import numpy as np

from ips_publisher.tag_retry import TargetRetry


class Tag:
    def __init__(self, center, margin=30):
        self.tag_id = 5
        self.hamming = 0
        self.decision_margin = margin
        self.center = np.array(center, dtype=float)
        self.corners = self.center + np.array([[-2, -2], [2, -2], [2, 2], [-2, 2]])


class Detector:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def detect(self, image, **kwargs):
        self.calls.append((image.shape, kwargs['camera_params']))
        return self.responses.pop(0)


def test_recent_crop_restores_global_coordinates_and_camera_center():
    detector = Detector([[Tag((256, 256))]])
    retry = TargetRetry(detector, 5, 20, (1800, 1800, 1024, 1024), .15)
    retry.observe([Tag((1000, 1200))], now=1.0)
    result = retry.detect(np.zeros((2046, 2040), np.uint8), now=1.1)
    assert detector.calls == [((512, 512), (1800, 1800, 280, 80))]
    np.testing.assert_allclose(result[0].center, (1000, 1200))
    np.testing.assert_allclose(result[0].corners[0], (998, 1198))


def test_crop_miss_reacquires_full_frame_and_rejects_low_margin():
    detector = Detector([[Tag((30, 40), margin=10)], [Tag((1700, 100))]])
    retry = TargetRetry(detector, 5, 20, (1800, 1800, 1024, 1024), .15)
    retry.observe([Tag((1000, 1200))], now=1.0)
    result = retry.detect(np.zeros((2046, 2040), np.uint8), now=1.1)
    assert len(detector.calls) == 2
    assert detector.calls[1] == ((2046, 2040), (1800, 1800, 1024, 1024))
    np.testing.assert_allclose(result[0].center, (1700, 100))
    assert retry.center == (1700.0, 100.0)


def test_expired_position_retries_full_frame_directly():
    detector = Detector([[Tag((1700, 100))]])
    retry = TargetRetry(detector, 5, 20, (1800, 1800, 1024, 1024), .15)
    retry.observe([Tag((1000, 1200))], now=1.0)
    result = retry.detect(np.zeros((2046, 2040), np.uint8), now=2.0)
    assert len(detector.calls) == 1 and detector.calls[0][0] == (2046, 2040)
    np.testing.assert_allclose(result[0].center, (1700, 100))
