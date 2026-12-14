"""Transform a route from raw preview coordinates into an accepted lens frame."""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np


def transform_route(route, calibration):
    if not calibration.get('accepted', False):
        raise ValueError('refusing to use an unaccepted calibration')
    w, h = calibration['image_width'], calibration['image_height']
    pw, ph = route['image_width'], route['image_height']
    matrix = np.asarray(calibration['camera_matrix'], dtype=np.float64)
    distortion = np.asarray(calibration['distortion'], dtype=np.float64)
    pts = np.array([[[x*w/pw, (ph-y)*h/ph]] for x, y in route['points']], dtype=np.float64)
    corrected = cv2.undistortPoints(pts, matrix, distortion, P=matrix).reshape(-1, 2)
    result = dict(route)
    result['frame'] = 'camera_undistorted_pixels'
    result['description'] = 'Lens-corrected candidate route; requires ground-plane validation.'
    result['points'] = [[float(x*pw/w), float(ph-y*ph/h)] for x, y in corrected]
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--route', type=Path, required=True)
    parser.add_argument('--calibration', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    route = json.loads(args.route.read_text(encoding='utf-8'))
    calibration = json.loads(args.calibration.read_text(encoding='utf-8'))
    result = transform_route(route, calibration)
    args.output.write_text(json.dumps(result, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
