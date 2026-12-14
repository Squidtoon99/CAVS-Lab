import pytest

from ips_publisher.undistort_route import transform_route


def test_identity_distortion_preserves_route():
    route = {'image_width': 816, 'image_height': 818, 'points': [[100, 200], [600, 700]]}
    calibration = {'accepted': True, 'image_width': 2040, 'image_height': 2046,
                   'camera_matrix': [[1500, 0, 1020], [0, 1500, 1023], [0, 0, 1]],
                   'distortion': [0, 0, 0, 0, 0]}
    transformed = transform_route(route, calibration)
    for actual, expected in zip(transformed['points'], route['points']):
        assert actual == pytest.approx(expected)
    assert transformed['frame'] == 'camera_undistorted_pixels'


def test_unaccepted_calibration_is_rejected():
    with pytest.raises(ValueError):
        transform_route({}, {'accepted': False})
