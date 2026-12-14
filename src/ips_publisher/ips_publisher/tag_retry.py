"""Full-resolution target retry with a recent-position crop and full-frame fallback."""
import time
import cv2
import numpy as np


class TargetRetry:
    def __init__(self, detector, target_id, minimum_margin, camera_params, tag_size,
                 sharpen_strength=0.0, crop_size=512, max_center_age=0.75):
        self.detector = detector
        self.target_id = target_id
        self.minimum_margin = minimum_margin
        self.camera_params = tuple(camera_params)
        self.tag_size = tag_size
        self.sharpen_strength = sharpen_strength
        self.crop_size = crop_size
        self.max_center_age = max_center_age
        self.center = None
        self.center_time = None

    def valid(self, tag):
        return tag.tag_id == self.target_id and tag.hamming == 0 and tag.decision_margin >= self.minimum_margin

    def observe(self, tags, now=None):
        for tag in tags:
            if self.valid(tag):
                self.center = tuple(float(v) for v in tag.center)
                self.center_time = time.monotonic() if now is None else now
                break

    def _detect(self, image, x0, y0):
        image = np.ascontiguousarray(image)
        if self.sharpen_strength:
            strength = self.sharpen_strength
            image = cv2.addWeighted(image, 1 + strength, cv2.GaussianBlur(image, (0, 0), 1), -strength, 0)
        fx, fy, cx, cy = self.camera_params
        tags = self.detector.detect(image, estimate_tag_pose=True,
                                    camera_params=(fx, fy, cx-x0, cy-y0), tag_size=self.tag_size)
        accepted = [tag for tag in tags if self.valid(tag)]
        if x0 or y0:
            for tag in accepted:
                tag.center += (x0, y0)
                tag.corners += (x0, y0)
        return accepted

    def detect(self, image, now=None):
        now = time.monotonic() if now is None else now
        height, width = image.shape[:2]
        accepted = []
        if self.center is not None and self.center_time is not None and now-self.center_time <= self.max_center_age:
            half = self.crop_size // 2
            x0 = max(0, int(round(self.center[0]))-half)
            y0 = max(0, int(round(self.center[1]))-half)
            x1 = min(width, x0+self.crop_size)
            y1 = min(height, y0+self.crop_size)
            x0 = max(0, x1-self.crop_size)
            y0 = max(0, y1-self.crop_size)
            accepted = self._detect(image[y0:y1, x0:x1], x0, y0)
        if not accepted:
            accepted = self._detect(image, 0, 0)
        self.observe(accepted, now)
        return accepted
