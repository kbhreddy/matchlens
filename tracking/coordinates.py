"""Source conversion only. Screen projection belongs to the desktop studio."""

from .models import PitchDimensions, Point
from .validation import number, require, validate_pitch


def normalized_to_metres(x: float, y: float, pitch: PitchDimensions) -> Point:
    """Scale top-left normalized coordinates, preserving positions beyond the lines."""
    validate_pitch(pitch)
    require(number(x) and number(y), "Expected finite normalized coordinates")
    point = x * pitch.length, y * pitch.width
    require(all(map(number, point)), "Non-finite converted coordinates")
    return point
