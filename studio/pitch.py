"""Aspect-preserving pitch projection. No display or Pygame dependency."""

from dataclasses import dataclass
from math import acos, cos, pi, sin

from tracking.models import PitchDimensions, Point
from tracking.validation import validate_pitch

# IFAB Law 1. Goal depth is a display convention for the overhead view.
GOAL_WIDTH = 7.32
GOAL_DEPTH = 2.0
PENALTY_AREA = 16.5
GOAL_AREA = 5.5
PENALTY_SPOT = 11.0
RADIUS = 9.15
ARC_ANGLE = acos((PENALTY_AREA - PENALTY_SPOT) / RADIUS)


@dataclass(frozen=True)
class Projection:
    scale: float
    left: float
    top: float

    @classmethod
    def fit(cls, pitch: PitchDimensions, bounds: tuple[int, int, int, int]):
        """Fit the playing surface plus a four-metre surround for goals and markers."""
        validate_pitch(pitch)
        x, y, width, height = bounds
        if width <= 0 or height <= 0:
            raise ValueError("Pitch viewport must have positive dimensions")
        scale = min(width / (pitch.length + 8), height / (pitch.width + 8))
        return cls(scale, x + (width - pitch.length * scale) / 2,
                   y + (height - pitch.width * scale) / 2)

    def project(self, point: Point) -> Point:
        x, y = point
        return self.left + x * self.scale, self.top + y * self.scale

    def unproject(self, point: Point) -> Point:
        x, y = point
        return (x - self.left) / self.scale, (y - self.top) / self.scale


def markings(pitch: PitchDimensions):
    """Yield polylines in metres. Reflect each end to keep the geometry symmetric."""
    length, width = pitch.length, pitch.width
    mid = width / 2
    yield [(0, 0), (length, 0), (length, width), (0, width), (0, 0)]
    yield [(length / 2, 0), (length / 2, width)]
    for end, direction in ((0, 1), (length, -1)):
        for depth in (GOAL_AREA, PENALTY_AREA):
            half = GOAL_WIDTH / 2 + depth
            edge = end + direction * depth
            yield [(end, mid - half), (edge, mid - half),
                   (edge, mid + half), (end, mid + half)]
        angles = (ARC_ANGLE * i / 32 for i in range(-32, 33))
        yield [(end + direction * (PENALTY_SPOT + RADIUS * cos(a)), mid + RADIUS * sin(a))
               for a in angles]
        for side, sign in ((0, 1), (width, -1)):
            yield [(end + direction * cos(i * pi / 32), side + sign * sin(i * pi / 32))
                   for i in range(17)]
