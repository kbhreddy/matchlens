"""Experimental image-to-pitch mapping from manually supplied landmarks (6B.17).

Isolated prototype: nothing in production imports it. Coordinates follow
``pitch_vision``: metres from the screen-left, far corner of a nominal
105 x 68 pitch. Anything the evidence cannot support is unknown (None).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from itertools import combinations
from numbers import Real

import cv2 as cv
import numpy as np

from .camera_motion import CameraMotion
from .pitch_vision import project

MAX_RESIDUAL_M = 1.5  # a fit point further off than this contradicts the others
MARGIN_M = 10.0  # furthest a projection may sit outside the fitted landmarks
PAINT_PX = 4  # a projected marking must land this close to thin bright paint
MIN_HITS = 0.6  # share of visible marking samples on paint, in each direction
MIN_SAMPLES = 30  # half a metre apart, so 15 m of visible marking per direction
PATIENCE = 5  # consecutive failed frames before a keyframe is abandoned

# Arc meets the penalty area front this far from the middle of the pitch.
_ARC = (9.15**2 - 5.5**2) ** 0.5


class Rejected(ValueError):
    """The landmarks cannot determine a trustworthy mapping."""


def landmarks(end: str) -> dict[str, tuple[float, float]]:
    """Named ground points of the penalty area at the screen-left or right end."""
    right = {
        "corner_far": (105.0, 0.0),
        "pa_far_gl": (105.0, 13.84),
        "pa_far_front": (88.5, 13.84),
        "ga_far_gl": (105.0, 24.84),
        "ga_far_front": (99.5, 24.84),
        "ga_near_gl": (105.0, 43.16),
        "ga_near_front": (99.5, 43.16),
        "arc_far": (88.5, 34 - _ARC),
        "arc_near": (88.5, 34 + _ARC),
        "pa_near_front": (88.5, 54.16),
        "pa_near_gl": (105.0, 54.16),
        "spot": (94.0, 34.0),
        "post_far": (105.0, 30.34),
        "post_near": (105.0, 37.66),
    }
    if end == "right":
        return right
    if end != "left":
        raise ValueError(end)
    return {name: (105.0 - x, y) for name, (x, y) in right.items()}


@dataclass(frozen=True)
class Calibration:
    matrix: np.ndarray  # image pixels to pitch metres, w > 0 on the pitch side
    support: np.ndarray  # convex hull of the fitted landmarks, pitch metres
    end: str
    fitted: dict[str, tuple[float, float]]  # the clicks behind the fit, never valid as checks
    size: tuple[int, int]


def _spread(points: np.ndarray) -> np.ndarray:
    centred = points - points.mean(axis=0)
    return centred / max(float(np.sqrt((centred**2).sum(axis=1).mean())), 1e-9)


def _has_basis(image: np.ndarray, pitch: np.ndarray) -> bool:
    """Four points with no three on a line, in both the image and the pitch."""
    views = _spread(image), _spread(pitch)
    for four in combinations(range(len(image)), 4):
        if all(
            abs(np.linalg.det(np.array([p[b] - p[a], p[c] - p[a]]))) > 0.05
            for p in views
            for a, b, c in combinations(four, 3)
        ):
            return True
    return False


def _apply(matrix: np.ndarray, points: np.ndarray) -> np.ndarray:
    return cv.perspectiveTransform(points[None].astype(np.float64), matrix)[0]


def _numbers(value: object, shape: tuple[int, ...]) -> np.ndarray | None:
    """Finite floats of exactly this shape, or None. Text and booleans are not numbers."""
    try:
        # Keep each item's own type: a numeric dtype would turn True into 1.0.
        items = np.asarray(value, dtype=object)
        if items.shape != shape or not all(
            isinstance(v, Real) and not isinstance(v, bool) for v in items.flat
        ):
            return None
        array = items.astype(np.float64)
    except (ValueError, OverflowError):  # ragged nesting, or an integer too big for a float
        return None
    return array if np.isfinite(array).all() else None


def _usable(matrix: np.ndarray) -> bool:
    """Finite, invertible and not mirrored."""
    values = _numbers(matrix, (3, 3))
    return bool(
        values is not None and np.linalg.matrix_rank(values) == 3 and np.linalg.det(values) > 0
    )


def fit(points: dict[str, tuple[float, float]], end: str, size: tuple[int, int]) -> Calibration:
    """Fit one keyframe, or raise Rejected with the reason."""
    table = landmarks(end)
    if len(points) < 4:
        raise Rejected("fewer than four landmarks")
    image = np.array([points[n] for n in points], np.float64)
    pitch = np.array([table[n] for n in points], np.float64)
    width, height = size
    if not np.isfinite(image).all():
        raise Rejected("non-finite pixel")
    if (image < 0).any() or (image > (width - 1, height - 1)).any():
        raise Rejected("pixel outside the image")
    if min(np.linalg.norm(a - b) for a, b in combinations(image, 2)) < 4:
        raise Rejected("two landmarks share a pixel")
    if not _has_basis(image, pitch):
        raise Rejected("collinear landmarks")
    if cv.contourArea(cv.convexHull(image.astype(np.float32))) < 0.03 * width * height:
        raise Rejected("landmarks bunched in the image")
    support = cv.convexHull(pitch.astype(np.float32))
    if cv.contourArea(support) < 100:
        raise Rejected("landmarks bunched on the pitch")
    matrix, _ = cv.findHomography(image, pitch, 0)
    if matrix is None or not np.isfinite(matrix).all():
        raise Rejected("no homography")
    w = image @ matrix[2, :2] + matrix[2, 2]
    if (w < 0).all():
        matrix, w = -matrix, -w
    if (w <= 0).any():
        raise Rejected("horizon crosses the landmarks")
    # The sign of the local Jacobian is det(H) / w^3; a camera never mirrors the ground.
    if np.linalg.det(matrix) <= 0:
        raise Rejected("mirrored mapping")
    if np.linalg.norm(_apply(matrix, image) - pitch, axis=1).max() > MAX_RESIDUAL_M:
        raise Rejected("inconsistent landmarks")
    clicks = {n: (float(x), float(y)) for n, (x, y) in points.items()}
    return Calibration(matrix, support, end, clicks, size)


def project_supported(
    calibration: Calibration, x: float, y: float, matrix: np.ndarray | None
) -> list[float] | None:
    """Pitch position of a ground pixel, or None beyond the evidence.

    ``matrix`` is what Propagator.step returned, so None means unknown. For the
    static keyframe view, pass ``calibration.matrix`` explicitly.
    """
    if matrix is None or not _usable(matrix) or not matrix[2] @ (x, y, 1.0) > 0:
        return None
    position = project(matrix, x, y)
    if position is None:
        return None
    outside = -cv.pointPolygonTest(calibration.support, (position[0], position[1]), True)
    return position if outside <= MARGIN_M else None


def verify(calibration: Calibration, held: dict[str, tuple[float, float]], end: str) -> dict:
    """Score a keyframe on landmarks the fit never saw. Needs at least three.

    Evidence that cannot be an independent check raises Rejected.
    """
    if end != calibration.end:
        raise Rejected("checks name the other pitch end")
    refit = fit(calibration.fitted, end, calibration.size)
    if not (
        np.array_equal(refit.matrix, calibration.matrix)
        and np.array_equal(refit.support, calibration.support)
    ):
        raise Rejected("calibration does not match its fit landmarks")
    if not isinstance(held, Mapping):
        raise Rejected("no held-out landmarks supplied")
    table = landmarks(end)
    width, height = calibration.size
    checks = {}
    seen = [np.array(p) for p in calibration.fitted.values()]
    for name, pixel in held.items():
        if name not in table:
            raise Rejected("unknown landmark")
        if name in calibration.fitted:
            raise Rejected("fit landmark reused as a check")
        point = _numbers(pixel, (2,))
        if point is None:
            raise Rejected("pixel is not a pair of finite numbers")
        if (point < 0).any() or (point > (width - 1, height - 1)).any():
            raise Rejected("pixel outside the image")
        if any(np.linalg.norm(point - other) < 4 for other in seen):
            raise Rejected("two landmarks share a pixel")
        if not calibration.matrix[2] @ (*point, 1.0) > 0:
            raise Rejected("check is beyond the horizon")
        seen.append(point)
        checks[name] = point
    metres, pixels = {}, {}
    back = np.linalg.inv(calibration.matrix)
    for name, pixel in checks.items():
        mapped = _apply(calibration.matrix, np.array([pixel]))[0]
        metres[name] = float(np.linalg.norm(mapped - table[name]))
        predicted = _apply(back, np.array([table[name]]))[0]
        pixels[name] = float(np.linalg.norm(predicted - pixel))
    median = float(np.median(list(metres.values()))) if metres else None
    worst = max(metres.values(), default=None)
    trusted = False
    if median is not None and worst is not None and len(metres) >= 3:
        trusted = median <= 2 and worst <= 5
    return dict(
        trusted=trusted,
        median_m=median,
        max_m=worst,
        error_m=metres,
        error_px=pixels,
    )


def _template() -> tuple[np.ndarray, np.ndarray]:
    """Marking samples in pitch metres, and whether each runs along the touchline."""
    runs = []

    def line(a, b):
        count = max(2, int(np.linalg.norm(np.subtract(b, a)) * 2))
        runs.append(np.linspace(a, b, count))

    def arc(centre, start, stop):
        angle = np.linspace(start, stop, int(9.15 * (stop - start) * 2))
        runs.append(np.c_[centre[0] + 9.15 * np.cos(angle), centre[1] + 9.15 * np.sin(angle)])

    for y in (0, 68):
        line((0, y), (105, y))
    for x in (0, 52.5, 105):
        line((x, 0), (x, 68))
    for end, sign in ((0, 1), (105, -1)):
        for depth, top in ((16.5, 13.84), (5.5, 24.84)):
            line((end, top), (end + sign * depth, top))
            line((end + sign * depth, top), (end + sign * depth, 68 - top))
            line((end, 68 - top), (end + sign * depth, 68 - top))
    half = np.arccos(5.5 / 9.15)
    arc((11, 34), -half, half)
    arc((94, 34), np.pi - half, np.pi + half)
    arc((52.5, 34), 0, 2 * np.pi)
    along = [np.abs(np.gradient(r[:, 0])) >= np.abs(np.gradient(r[:, 1])) for r in runs]
    return np.vstack(runs), np.concatenate(along)


_POINTS, _ALONG = _template()


def paint_support(image: np.ndarray, matrix: np.ndarray, players: list) -> list[tuple[int, float]]:
    """(visible samples, share on paint) for markings along and across the pitch."""
    if not _usable(matrix):
        return [(0, 0.0), (0, 0.0)]
    height, width = image.shape[:2]
    gray = cv.cvtColor(image, cv.COLOR_BGR2GRAY)
    thin = cv.morphologyEx(gray, cv.MORPH_TOPHAT, np.ones((9, 9), np.uint8))
    paint = cv.dilate((thin > 18).astype(np.uint8), np.ones((2 * PAINT_PX + 1,) * 2, np.uint8))
    back = np.linalg.inv(matrix)
    points = np.c_[_POINTS, np.ones(len(_POINTS))] @ back.T
    # Points behind the camera project to nonsense; their w has the wrong sign.
    front = points[:, 2] > 1e-9
    xy = np.full((len(points), 2), -1.0)
    xy[front] = points[front, :2] / points[front, 2:]
    x, y = xy.T
    seen = front & (x >= 0) & (x < width - 0.5) & (y >= 0) & (y < height - 0.5)
    for p in players:
        seen &= ~((x >= p["x"]) & (x <= p["x"] + p["w"]) & (y >= p["y"]) & (y <= p["y"] + p["h"]))
    result = []
    for direction in (_ALONG, ~_ALONG):
        use = seen & direction
        hits = paint[np.rint(y[use]).astype(int), np.rint(x[use]).astype(int)]
        result.append((int(use.sum()), float(hits.mean()) if use.any() else 0.0))
    return result


class Propagator:
    """Carry one keyframe through one continuous shot while the markings agree."""

    def __init__(self, calibration: Calibration, held: dict[str, tuple[float, float]], end: str):
        if not verify(calibration, held, end)["trusted"]:
            raise Rejected("keyframe has not passed independent verification")
        # A private refit, so later edits to the caller's arrays cannot move it.
        self.calibration = fit(calibration.fitted, end, calibration.size)
        self.motion = CameraMotion()
        self.matrix = None
        self.lost = False
        self.reason = ""
        self.failures = 0

    def _lose(self, reason: str) -> None:
        self.lost, self.matrix, self.reason = True, None, reason

    def step(self, image, players, *, cut=False, gap=False) -> np.ndarray | None:
        """Feed every frame in order, starting with the keyframe itself.

        Returns a copy, so editing it cannot move the chain.
        """
        if self.lost:
            return None
        if cut or gap:
            return self._lose("cut" if cut else "source gap")
        affine = self.motion.update(image, players)
        move = None
        if affine is not None:
            affine = _numbers(affine, (2, 3))
            move = None if affine is None else np.vstack([affine, (0, 0, 1)])
            if move is None or not _usable(move):
                return self._lose("invalid transform")
        if self.matrix is None:
            self.matrix = self.calibration.matrix
        elif move is None:
            return self._lose("camera motion lost")
        else:
            self.matrix = self.matrix @ np.linalg.inv(move)
        if not _usable(self.matrix):
            return self._lose("invalid transform")
        support = paint_support(image, self.matrix, players)
        if any(n < MIN_SAMPLES or share < MIN_HITS for n, share in support):
            self.failures += 1
            self.reason = "markings disagree"
            if self.failures >= PATIENCE:
                self._lose("markings disagree")
            return None
        self.failures, self.reason = 0, ""
        return self.matrix.copy()
