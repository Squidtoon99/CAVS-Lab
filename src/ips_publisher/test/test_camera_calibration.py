import cv2
import numpy as np

from ips_publisher import camera_calibration as calibration


def test_full_board_detector_finds_known_checkerboard():
    old = calibration.PATTERN
    try:
        calibration.PATTERN = (9, 6)
        image = np.full((600, 800), 255, dtype=np.uint8)
        for row in range(7):
            for col in range(10):
                if (row + col) % 2 == 0:
                    image[90+row*45:90+(row+1)*45, 120+col*45:120+(col+1)*45] = 0
        found, corners = calibration.detect_grid(image)
        assert found and corners.shape == (54, 1, 2)
    finally:
        calibration.PATTERN = old


def test_duplicate_detection_ignores_quarter_turn_relabeling():
    base = np.array([1000., 1000., 100., 80., 0., 0.])
    duplicate = np.array([1005., 1005., 100., 80., np.pi/2, 0.])
    different = np.array([1300., 1000., 100., 80., 0., 0.])
    assert not calibration.distinct(duplicate, [base])
    assert calibration.distinct(different, [base])
