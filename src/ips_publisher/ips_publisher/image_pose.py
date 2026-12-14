"""Convert an oriented AprilTag detection into a camera image-plane pose.

Coordinates use the 816x818 preview grid, origin at bottom left, and radians
counterclockwise. They are image pixels, not calibrated ground coordinates.
"""
import math


def image_pose(center, corners, image_width, image_height, front_edge):
    edges = {'edge01': (0, 1), 'edge12': (1, 2),
             'edge23': (2, 3), 'edge30': (3, 0)}
    if front_edge not in edges:
        raise ValueError('front_edge must be a calibrated corner pair')
    if image_width <= 0 or image_height <= 0 or len(corners) != 4:
        raise ValueError('invalid image or corner dimensions')
    # The printed tag may be mounted in any orientation. The front edge is
    # chosen using the detector's numbered corners during calibration.
    i, j = edges[front_edge]
    edge_x = (corners[i][0] + corners[j][0]) / 2
    edge_y = (corners[i][1] + corners[j][1]) / 2
    dx = (edge_x - center[0]) * 816 / image_width
    dy = (center[1] - edge_y) * 818 / image_height
    if not all(math.isfinite(float(v)) for v in (center[0], center[1], dx, dy)) or math.hypot(dx, dy) < 1e-6:
        raise ValueError('nonfinite or degenerate tag detection')
    return (float(center[0]) * 816 / image_width,
            (image_height - float(center[1])) * 818 / image_height,
            math.atan2(dy, dx))
