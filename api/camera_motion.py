"""Robust camera motion from pitch texture and markings between adjacent samples."""

import cv2 as cv
import numpy as np


def _background(image, players):
    height, width = image.shape[:2]
    scale = min(1.0, 640 / max(width, height))
    w, h = round(width * scale), round(height * scale)
    small = cv.resize(image, (w, h), interpolation=cv.INTER_AREA)
    gray = cv.cvtColor(small, cv.COLOR_BGR2GRAY)
    # Retain line intersections surrounded by grass, excluding most stand and graphic edges.
    grass = cv.inRange(cv.cvtColor(small, cv.COLOR_BGR2HSV), (30, 42, 32), (95, 255, 255))
    radius = round(0.025 * h)
    mask = cv.blur(grass, (2 * radius + 1, 2 * radius + 1))
    mask = cv.threshold(mask, 128, 255, cv.THRESH_BINARY)[1]
    sx, sy = w / width, h / height
    for p in players:
        x, y = p["x"], p["y"]
        pad = 0.2 * p["h"]
        a = round((x - pad) * sx), round((y - pad) * sy)
        b = round((x + p["w"] + pad) * sx), round((y + p["h"] + pad) * sy)
        cv.rectangle(mask, a, b, 0, -1)
    return gray, mask, np.array([sx, sy], np.float32)


class CameraMotion:
    """Map the previous image to the current one. Reset at every cut and source gap."""

    def __init__(self):
        self.previous = None

    def reset(self):
        self.previous = None

    def update(self, image, players):
        previous = self.previous
        gray, mask, scale = _background(image, players)
        self.previous = image.shape, gray, mask
        if previous is None or previous[0] != image.shape:
            return None
        _, old, support = previous
        h, w = gray.shape
        points = cv.goodFeaturesToTrack(old, 180, 0.01, 0.03 * h, mask=support)
        if points is None or len(points) < 6:
            return None

        moved, forward, _ = cv.calcOpticalFlowPyrLK(old, gray, points, np.empty_like(points))
        returned, reverse, _ = cv.calcOpticalFlowPyrLK(gray, old, moved, np.empty_like(moved))
        x, y = np.rint(moved[:, 0]).astype(int).T
        valid = (x >= 0) & (x < w) & (y >= 0) & (y < h)
        valid &= mask[y.clip(0, h - 1), x.clip(0, w - 1)] > 0
        valid &= (forward[:, 0] & reverse[:, 0]) != 0
        valid &= np.linalg.norm((returned - points)[:, 0], axis=1) < 0.004 * h
        if valid.sum() < 6:
            return None
        start, end = points[valid, 0] / scale, moved[valid, 0] / scale
        affine, inliers = cv.estimateAffinePartial2D(
            start, end, method=cv.RANSAC, ransacReprojThreshold=0.005 * image.shape[0]
        )
        if affine is None or inliers is None or not np.isfinite(affine).all():
            return None
        anchors = start[inliers.ravel() > 0]
        if len(anchors) < max(6, 0.15 * len(points), 0.6 * len(start)):
            return None
        area = cv.contourArea(cv.convexHull(anchors))
        if area < 0.03 * image.shape[0] * image.shape[1]:
            return None
        if not 0.8 < np.linalg.norm(affine[:, 0]) < 1.25:
            return None
        return affine
