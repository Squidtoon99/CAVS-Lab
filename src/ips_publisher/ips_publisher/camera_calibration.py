"""Capture checkerboard images from the Basler and estimate lens distortion.

The target is the OpenCV 9x6-inner-corner checkerboard. Units for its squares
can be arbitrary for lens intrinsics; metric track-plane calibration is separate.
"""
import argparse
import json
import math
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
from pypylon import pylon


# A 5×4 inner-corner patch on the 9×6 board is large enough to resolve at
# this camera distance. Every square has the same spacing; the patch origin
# may vary between views because each view has independent extrinsics.
PATTERN = (5, 4)


def detect_grid(gray):
    if PATTERN == (9, 6):
        found, corners = cv2.findChessboardCorners(
            gray, PATTERN, cv2.CALIB_CB_ADAPTIVE_THRESH | cv2.CALIB_CB_NORMALIZE_IMAGE | cv2.CALIB_CB_FAST_CHECK)
        if found:
            return True, corners
    _, binary = cv2.threshold(gray, 150, 255, cv2.THRESH_BINARY)
    _, _, stats, _ = cv2.connectedComponentsWithStats(binary)
    regions = [s for s in stats[1:] if 500 <= s[4] <= 200000 and s[2] >= 40 and s[3] >= 40]
    regions.sort(key=lambda s: s[4], reverse=True)
    for x, y, width, height, _ in regions[:5]:
        x0, y0 = max(0, x-20), max(0, y-20)
        x1, y1 = min(gray.shape[1], x+width+20), min(gray.shape[0], y+height+20)
        roi = cv2.resize(gray[y0:y1, x0:x1], None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        found, corners = cv2.findChessboardCorners(roi, PATTERN,
                                                   cv2.CALIB_CB_ADAPTIVE_THRESH | cv2.CALIB_CB_NORMALIZE_IMAGE)
        if found:
            corners = corners / 2.0 + np.array([[[x0, y0]]], dtype=np.float32)
            return True, corners
    return False, None


def signature(corners):
    p = corners.reshape(PATTERN[1], PATTERN[0], 2)
    center = p.mean(axis=(0, 1))
    a, b, c, d = p[0, 0], p[0, -1], p[-1, -1], p[-1, 0]
    width = (np.linalg.norm(b-a) + np.linalg.norm(c-d)) / 2
    height = (np.linalg.norm(d-a) + np.linalg.norm(c-b)) / 2
    angle = math.atan2(float(b[1]-a[1]), float(b[0]-a[0]))
    perspective = math.log(max(np.linalg.norm(b-a), 1e-6) / max(np.linalg.norm(c-d), 1e-6))
    return np.array([center[0], center[1], width, height, angle, perspective], dtype=float)


def distinct(sig, previous):
    for old in previous:
        center_dist = np.linalg.norm(sig[:2]-old[:2])
        scale_change = abs(math.log(max(sig[2], 1) / max(old[2], 1)))
        # A square subgrid can be relabeled by quarter turns. Require real
        # position or scale diversity; perspective on a tiny patch is noisy.
        rotation = abs(0.25 * math.atan2(math.sin(4*(sig[4]-old[4])), math.cos(4*(sig[4]-old[4]))))
        tilt_change = max(abs(sig[5]-old[5]),
                          abs(math.log(max(sig[2], 1) / max(sig[3], 1)) -
                              math.log(max(old[2], 1) / max(old[3], 1)))) if PATTERN == (9, 6) else 0
        if center_dist < 120 and scale_change < 0.18 and rotation < 0.18 and tilt_change < 0.08:
            return False
    return True


def refine_corners(gray, corners):
    sig = signature(corners)
    pitch = min(sig[2] / (PATTERN[0]-1), sig[3] / (PATTERN[1]-1))
    radius = max(1, min(3, int(pitch * 0.25)))
    cv2.cornerSubPix(gray, corners, (radius, radius), (-1, -1),
                     (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_MAX_ITER, 40, 0.01))
    return corners


def capture(folder, exposure):
    folder.mkdir(parents=True, exist_ok=True)
    camera = pylon.InstantCamera(pylon.TlFactory.GetInstance().CreateFirstDevice())
    camera.Open()
    camera.ExposureAuto.Value = 'Off'
    camera.ExposureTime.Value = exposure
    camera.GainAuto.Value = 'Off'
    camera.Gain.Value = 5.0
    camera.BlackLevel.Value = 15.0
    camera.StartGrabbing(pylon.GrabStrategy_LatestImageOnly)
    converter = pylon.ImageFormatConverter()
    converter.OutputPixelFormat = pylon.PixelType_Mono8
    signatures = []
    existing = sorted(folder.glob('view_*.png'))
    next_id = max((int(p.stem.split('_')[-1]) for p in existing), default=0) + 1
    for path in existing:
        previous_frame = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
        if previous_frame is not None:
            found, previous_corners = detect_grid(previous_frame)
            if found:
                sig = signature(refine_corners(previous_frame, previous_corners))
                if distinct(sig, signatures):
                    signatures.append(sig)
    last_capture = 0.0
    last_debug = 0.0
    last_detection = 0.0
    last_corners = None
    worker = ThreadPoolExecutor(max_workers=1)
    pending = None
    print('CALIBRATION_WINDOW_READY', flush=True)
    try:
        while True:
            result = camera.RetrieveResult(200, pylon.TimeoutHandling_Return)
            if result is None:
                cv2.waitKey(1)
                continue
            try:
                if not result.GrabSucceeded():
                    continue
                gray = converter.Convert(result).GetArray().copy()
            except Exception as exc:
                print(f'FRAME_SKIPPED {exc}', flush=True)
                continue
            finally:
                result.Release()
            if time.monotonic() - last_debug >= 5:
                cv2.imwrite(str(folder / 'latest_debug.png'), gray)
                last_debug = time.monotonic()
            if pending is not None and pending.done():
                try:
                    detect_frame, found, corners = pending.result()
                    if found:
                        refine_corners(detect_frame, corners)
                        last_corners = corners
                        last_detection = time.monotonic()
                        sig = signature(corners)
                        if distinct(sig, signatures) and time.monotonic() - last_capture > 1.0:
                            name = f'view_{next_id:02d}.png'
                            cv2.imwrite(str(folder / name), detect_frame)
                            signatures.append(sig)
                            next_id += 1
                            last_capture = time.monotonic()
                            print(f'CAPTURED {name} center=({sig[0]:.0f},{sig[1]:.0f}) width={sig[2]:.0f}', flush=True)
                except Exception as exc:
                    print(f'DETECTION_SKIPPED {exc}', flush=True)
                pending = None
            if pending is None:
                def analyze(frame):
                    ok, pts = detect_grid(frame)
                    return frame, ok, pts
                pending = worker.submit(analyze, gray.copy())
            found = last_corners is not None and time.monotonic() - last_detection < 0.5
            view = cv2.cvtColor(cv2.convertScaleAbs(gray, alpha=1.4), cv2.COLOR_GRAY2BGR)
            if found:
                cv2.drawChessboardCorners(view, PATTERN, last_corners, found)
            view = cv2.resize(view, (816, 818))
            text = f'{len(signatures)} views | ' + ('board detected' if found else 'show full checkerboard')
            cv2.putText(view, text, (12, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0) if found else (0, 80, 255), 2)
            cv2.putText(view, 'Move and tilt board; Q ends capture', (12, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)
            cv2.imshow('Basler lens calibration', view)
            if cv2.waitKey(1) & 0xff in (ord('q'), 27):
                break
    finally:
        camera.StopGrabbing()
        camera.Close()
        cv2.destroyAllWindows()
        worker.shutdown(wait=False, cancel_futures=True)
    print(f'CAPTURE_FINISHED {len(signatures)}', flush=True)


def solve(folder, output):
    files = sorted(folder.glob('view_*.png'))
    if len(files) < 15:
        raise RuntimeError(f'Need at least 15 distinct views; found {len(files)}')
    object_template = np.zeros((PATTERN[0]*PATTERN[1], 3), np.float32)
    object_template[:, :2] = np.mgrid[0:PATTERN[0], 0:PATTERN[1]].T.reshape(-1, 2)
    object_points, image_points, used, signatures = [], [], [], []
    shape = None
    for path in files:
        gray = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
        if gray is None:
            continue
        if shape is not None and gray.shape != shape:
            raise RuntimeError('Camera resolution changed during capture')
        shape = gray.shape
        ok, corners = detect_grid(gray)
        if ok:
            refine_corners(gray, corners)
            sig = signature(corners)
            if not distinct(sig, signatures):
                continue
            signatures.append(sig)
            object_points.append(object_template.copy())
            image_points.append(corners)
            used.append(path.name)
    if len(used) < 15:
        raise RuntimeError(f'Only {len(used)} distinct images have detectable corners')
    rms, matrix, distortion, rvecs, tvecs = cv2.calibrateCamera(object_points, image_points, (shape[1], shape[0]), None, None)
    errors = []
    for obj, img, rv, tv in zip(object_points, image_points, rvecs, tvecs):
        projected, _ = cv2.projectPoints(obj, rv, tv, matrix, distortion)
        errors.append(float(np.sqrt(np.mean(np.sum((img - projected)**2, axis=2)))))
    # A held-out reprojection test detects some overfitting, though it cannot
    # by itself establish ground-plane accuracy or a well-conditioned fit.
    train = [i for i in range(len(used)) if i % 5 != 0]
    held = [i for i in range(len(used)) if i % 5 == 0]
    _, km, dm, _, _ = cv2.calibrateCamera([object_points[i] for i in train],
                                           [image_points[i] for i in train],
                                           (shape[1], shape[0]), None, None)
    held_errors = []
    for i in held:
        ok, rv, tv = cv2.solvePnP(object_points[i], image_points[i], km, dm)
        if ok:
            projected, _ = cv2.projectPoints(object_points[i], rv, tv, km, dm)
            held_errors.append(float(np.sqrt(np.mean(np.sum((image_points[i]-projected)**2, axis=2)))))
    centers = np.array([s[:2] for s in signatures])
    coverage = ((centers[:, 0].max()-centers[:, 0].min()) / shape[1],
                (centers[:, 1].max()-centers[:, 1].min()) / shape[0])
    focal_ratio = float(matrix[0, 0] / matrix[1, 1])
    # Compare the actual proposed correction under four leave-one-quarter-out
    # fits. A small reprojection RMS alone can hide unstable edge distortion.
    probes = np.array([[[0.05*shape[1], 0.05*shape[0]]], [[0.95*shape[1], 0.05*shape[0]]],
                       [[0.05*shape[1], 0.95*shape[0]]], [[0.95*shape[1], 0.95*shape[0]]]], dtype=np.float64)
    corrections = []
    for fold in range(4):
        subset = [i for i in range(len(used)) if i % 4 != fold]
        _, fold_k, fold_d, _, _ = cv2.calibrateCamera([object_points[i] for i in subset],
                                                      [image_points[i] for i in subset],
                                                      (shape[1], shape[0]), None, None)
        corrections.append(cv2.undistortPoints(probes, fold_k, fold_d, P=fold_k).reshape(-1, 2))
    corrections = np.asarray(corrections)
    edge_spread = float(np.max(np.linalg.norm(corrections - corrections.mean(axis=0), axis=2)))
    accepted = bool(rms < 1.5 and len(held_errors) == len(held) and
                    max(held_errors, default=float('inf')) < 2.0 and edge_spread < 6.0 and
                    coverage[0] > 0.65 and coverage[1] > 0.65 and 0.95 < focal_ratio < 1.05)
    result = {'model': 'opencv_pinhole', 'image_width': shape[1], 'image_height': shape[0],
              'camera_matrix': matrix.tolist(), 'distortion': distortion.flatten().tolist(),
              'rms_pixels': float(rms), 'per_view_rms_pixels': errors, 'images': used,
              'held_out_rms_pixels': held_errors, 'coverage_fraction': coverage,
              'focal_ratio': focal_ratio, 'edge_crossvalidation_spread_pixels': edge_spread,
              'accepted': accepted,
              'warning': 'Candidate only; independent ground-plane validation is required.'}
    output.write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps({'rms_pixels': rms, 'views': len(used), 'coverage': coverage,
                      'focal_ratio': focal_ratio, 'held_out_errors': held_errors, 'edge_spread_pixels': edge_spread,
                      'accepted': accepted, 'output': str(output)}), flush=True)


def main():
    global PATTERN
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['capture', 'solve'])
    parser.add_argument('--folder', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=Path('camera_calibration.json'))
    parser.add_argument('--exposure', type=float, default=5000.0)
    parser.add_argument('--full-board', action='store_true', help='Use the full 9x6 inner-corner board')
    args = parser.parse_args()
    if args.full_board:
        PATTERN = (9, 6)
    if args.mode == 'capture':
        capture(args.folder, args.exposure)
    else:
        solve(args.folder, args.output)


if __name__ == '__main__':
    main()
