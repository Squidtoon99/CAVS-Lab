import math

import pytest

from ips_publisher.image_pose import image_pose


def test_heading_follows_calibrated_front_edge_in_image_coordinates():
    center = (408, 409)
    corners = [(398, 399), (398, 419), (418, 419), (418, 399)]
    expected = {'edge01': math.pi, 'edge12': -math.pi / 2,
                'edge23': 0.0, 'edge30': math.pi / 2}
    for edge, heading in expected.items():
        x, y, actual = image_pose(center, corners, 816, 818, edge)
        assert (x, y) == (408, 409)
        assert actual == pytest.approx(heading)


def test_unconfigured_and_degenerate_detections_are_rejected():
    with pytest.raises(ValueError):
        image_pose((1, 1), [(0, 0)] * 4, 816, 818, 'unset')
    with pytest.raises(ValueError):
        image_pose((1, 1), [(1, 1)] * 4, 816, 818, 'edge01')
