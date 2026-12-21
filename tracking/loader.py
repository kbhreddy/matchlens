"""Load the compact synthetic tracking format described in data/TRACKING.md."""

import json
from pathlib import Path

from .models import (BallObservation, PitchDimensions, PlayerObservation, TrackingError,
                     TrackingFrame, TrackingSequence)
from .validation import require, validate_sequence


def _unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"Duplicate JSON field: {key}")
        result[key] = value
    return result


def _fields(obj, fields):
    require(isinstance(obj, dict) and obj.keys() == set(fields.split()), f"Expected fields: {fields}")


def _sample(point):
    if point is None:
        return None, "missing"
    require(isinstance(point, list), "Expected an x/y array or null")
    return tuple(point), "synthetic"


def _frame(row, tracks):
    _fields(row, "frame_id timestamp_us period players ball gap_before")
    positions = row["players"]
    require(isinstance(positions, dict) and positions.keys() == tracks.keys(),
            "Expected an explicit position or null for every track")
    players = tuple(PlayerObservation(track, team, *_sample(positions[track]))
                    for track, team in tracks.items())
    return TrackingFrame(row["frame_id"], row["timestamp_us"], row["period"], players,
                         BallObservation(*_sample(row["ball"])), row["gap_before"])


def load_synthetic(path: str | Path) -> TrackingSequence:
    try:
        with Path(path).open(encoding="utf-8") as stream:
            doc = json.load(stream, object_pairs_hook=_unique)
        _fields(doc, "tracking_version source sequence_id pitch_m teams tracks sample_rate_hz frames")
        require(doc["tracking_version"] == "1.0.0" and doc["source"] == "synthetic",
                "Unsupported tracking version or source")
        require(isinstance(doc["pitch_m"], list) and len(doc["pitch_m"]) == 2, "Invalid pitch")
        require(isinstance(doc["teams"], list) and isinstance(doc["tracks"], dict)
                and isinstance(doc["frames"], list), "Invalid teams, tracks or frames")
        frames = tuple(_frame(row, doc["tracks"]) for row in doc["frames"])
        result = TrackingSequence(doc["sequence_id"], doc["source"], "top-left metres",
                                  PitchDimensions(*doc["pitch_m"]), tuple(doc["teams"]),
                                  frames, doc["sample_rate_hz"])
        validate_sequence(result)
        return result
    except (OSError, ValueError) as exc:
        raise TrackingError(f"{path}: {exc}") from exc
