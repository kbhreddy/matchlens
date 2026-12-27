"""Single-frame pitch calibration for wide views from the stands.

Coordinates are metres from the screen-left, far corner of a nominal 105 x 68
pitch. No inference about team direction, camera continuity or actual venue size.
"""

from math import isfinite

import cv2
import numpy as np

# Front edges of the penalty areas extended to meet the two touchlines. These
# virtual intersections stay useful when the real corners are outside the crop.
_GRID = np.array([[16.5, 0], [88.5, 0], [88.5, 68], [16.5, 68]], np.float32)


def _checkpoints() -> np.ndarray:
    """Sample markings that must agree with a fitted pitch."""
    t = np.linspace(0, 1, 64)
    angle = t * 2 * np.pi
    lines = [
        (52.5 + 9.15 * np.cos(angle), 34 + 9.15 * np.sin(angle)),
        (52.5 + t * 0, t * 68),
    ]
    for x, direction in ((16.5, -1), (88.5, 1)):
        lines.append((x + t * 0, 13.84 + t * 40.32))
        for y in (13.84, 54.16):
            lines.append((x + direction * t * 16.5, y + t * 0))
    return np.array(lines, np.float32).transpose(0, 2, 1).copy()


_CHECKS = _checkpoints()


def project(matrix: np.ndarray | None, x: float, y: float) -> list[float] | None:
    """Map one on-ground pixel. Never snap an out-of-play point to the pitch."""
    if matrix is None or not (isfinite(x) and isfinite(y)):
        return None
    u, v, w = matrix @ (x, y, 1.0)
    if not isfinite(w) or abs(w) < 1e-9:
        return None
    a, b = float(u / w), float(v / w)
    if not (0 <= a <= 105 and 0 <= b <= 68):
        return None
    return [round(a, 2), round(b, 2)]


def _supported(mask: np.ndarray, matrix: np.ndarray) -> bool:
    """Check the circle, halfway line and both boxes, allowing local occlusions."""
    height, width = mask.shape
    points = cv2.perspectiveTransform(_CHECKS, matrix)
    if not np.isfinite(points).all():
        return False
    x, y = np.rint(points).astype(np.int32).transpose(2, 0, 1)
    inside = (0 <= x) & (x < width) & (0 <= y) & (y < height)
    hits = np.zeros_like(inside)
    nearby = cv2.dilate(mask, np.ones((7, 7), np.uint8))
    hits[inside] = nearby[y[inside], x[inside]] != 0
    circle, halfway, left, lt, lb, right, rt, rb = hits.mean(axis=1)
    return min(circle, halfway, left, right) >= 0.60 and max(lt, lb) >= 0.45 and max(rt, rb) >= 0.45


def _refine(segment: np.ndarray, paint: np.ndarray) -> np.ndarray:
    """Fit a homogeneous line to the stripe centre, using both edges of the paint."""
    x, y, u, v = segment
    dx, dy = u - x, v - y
    px, py = (paint - (x, y)).T
    length = np.hypot(dx, dy)
    along = (px * dx + py * dy) / length
    across = (py * dx - px * dy) / length
    close = (np.abs(across) <= 3) & (along >= 0) & (along <= length)
    a, b, cx, cy = cv2.fitLine(paint[close], cv2.DIST_L2, 0, 0.01, 0.01).ravel()
    return np.array([-b, a, b * cx - a * cy], dtype=np.float64)


class PitchMapper:
    """Re-measure each frame. Missing evidence immediately clears calibration."""

    def update(self, bgr: np.ndarray) -> np.ndarray | None:
        """Return an image-to-pitch homography, or None for unsupported views."""
        height, width = bgr.shape[:2]
        if width < 320 or height < 180:
            return None
        # Bound line-search work and keep the pixel tolerances resolution independent.
        if width > 1080:
            resized = cv2.resize(
                bgr, (1080, round(height * 1080 / width)), interpolation=cv2.INTER_AREA
            )
            matrix = self.update(resized)
            if matrix is None:
                return None
            return matrix @ np.diag([1080 / width, resized.shape[0] / height, 1])

        mask = cv2.inRange(bgr, (135, 155, 135), (255, 255, 255))
        if not 0.002 < cv2.countNonZero(mask) / mask.size < 0.10:
            return None
        segments = cv2.HoughLinesP(
            mask,
            1,
            np.pi / 360,
            max(20, height // 13),
            minLineLength=height * 0.2,
            maxLineGap=height * 0.06,
        )
        if segments is None:
            return None
        lines = segments[:, 0].astype(np.float64)
        x, y, u, v = lines.T
        horizontal = (abs(u - x) > width * 0.30) & (abs(v - y) < abs(u - x) * 0.35)
        if horizontal.sum() < 2:
            return None
        touch = lines[horizontal]
        x, y, u, v = touch.T
        levels = y + (width / 2 - x) * (v - y) / (u - x)
        if np.ptp(levels) < height * 0.4:
            return None

        # Reject short diagonals from the arcs or passing players. A penalty
        # front spans 40.32 / 68 of the width in pitch space, less in perspective.
        x, y, u, v = lines.T
        transverse = (abs(v - y) > np.ptp(levels) * 0.36) & (abs(u - x) < abs(v - y))
        if transverse.sum() < 3:
            return None
        across = lines[transverse]
        x, y, u, v = across.T
        mid = (levels.min() + levels.max()) / 2
        positions = x + (mid - y) * (u - x) / (v - y)
        centre = positions[np.argmin(abs(positions - width / 2))]
        # The penalty fronts are the innermost long lines on either side of halfway.
        left = positions < centre - width * 0.15
        right = positions > centre + width * 0.15
        if not left.any() or not right.any():
            return None
        paint = cv2.findNonZero(mask).reshape(-1, 2).astype(np.float32)
        top = _refine(touch[levels.argmin()], paint)
        bottom = _refine(touch[levels.argmax()], paint)
        west = _refine(across[left][positions[left].argmax()], paint)
        east = _refine(across[right][positions[right].argmin()], paint)
        grid = np.cross([top, top, bottom, bottom], [west, east, east, west])
        if np.any(abs(grid[:, 2]) < 0.25):
            return None
        corners = np.asarray(grid[:, :2] / grid[:, 2:], np.float32)
        if not cv2.isContourConvex(corners) or cv2.contourArea(corners) < 0.12 * mask.size:
            return None
        from_pitch = cv2.getPerspectiveTransform(_GRID, corners)
        if not _supported(mask, from_pitch):
            return None
        return cv2.getPerspectiveTransform(corners, _GRID)
