"""Test-only CSV adapter. The anonymous competition is ineligible for MatchLens demos."""

import csv
import re
from itertools import islice, zip_longest
from sys import maxsize
from pathlib import Path

from .coordinates import normalized_to_metres
from .models import (BallObservation, PitchDimensions, PlayerObservation, TrackingError,
                     TrackingFrame, TrackingSequence)
from .validation import require, validate_sequence

PITCH = PitchDimensions(105, 68)


def _header(reader, side):
    teams, numbers, labels = (next(reader, None) for _ in range(3))
    require(labels and teams and numbers and len(teams) == len(numbers) == len(labels)
            and len(labels) >= 7 and len(labels) % 2 == 1
            and labels[:3] == ["Period", "Frame", "Time [s]"] and labels[-2:] == ["Ball", ""],
            f"Invalid {side} tracking header")
    ids = []
    for i in range(3, len(labels) - 2, 2):
        label = labels[i]
        require(teams[i] == side and numbers[i].isdigit()
                and [label, ""] == labels[i:i+2] and label == "Player" + numbers[i]
                and label not in ids, f"Invalid {side} player column {i}")
        ids.append(label)
    return tuple(f"{side}:{label}" for label in ids)


def _point(x, y):
    if x == y == "NaN":
        return None
    return normalized_to_metres(float(x), float(y), PITCH)


def _parse(row, ids, side):
    require(len(row) == 5 + 2 * len(ids), f"Wrong {side} row width")
    # Decimal seconds are converted exactly, never reconstructed from frame count.
    require(re.fullmatch(r"[0-9]+(?:[.][0-9]{1,6})?", row[2]), "Invalid match timestamp")
    seconds, _, fraction = row[2].partition(".")
    us = int(seconds) * 1_000_000 + int(fraction.ljust(6, "0"))
    key = int(row[0]), int(row[1]), us
    players = []
    for i, track in enumerate(ids):
        offset = 3 + 2*i
        point = _point(*row[offset:offset+2])
        players.append(PlayerObservation(track, side, point, "unknown" if point is not None else "missing"))
    return key, tuple(players), _point(*row[-2:])


def load_metrica(home: str | Path, away: str | Path, *, start: int = 0,
                 limit: int = 375) -> TrackingSequence:
    """Read up to limit paired samples from zero-based row offset start."""
    require(type(start) is int and start >= 0 and type(limit) is int and limit > 0
            and start + limit <= maxsize,
            "Invalid sample window")
    frames = []
    line = 1
    try:
        with Path(home).open(encoding="utf-8-sig", newline="") as h, \
                Path(away).open(encoding="utf-8-sig", newline="") as a:
            left, right = csv.reader(h, strict=True), csv.reader(a, strict=True)
            home_ids, away_ids = _header(left, "Home"), _header(right, "Away")
            rows = islice(zip_longest(left, right), start, start + limit)
            for line, (first, second) in enumerate(rows, start + 4):
                require(first is not None and second is not None, "Unpaired tracking rows")
                key, hosts, ball = _parse(first, home_ids, "Home")
                other, guests, duplicate = _parse(second, away_ids, "Away")
                require(key == other, "Period, frame or timestamp mismatch")
                require(ball == duplicate, "Ball mismatch")
                period, fid, us = key
                gap = bool(frames and frames[-1].period == period and
                           (fid != frames[-1].frame_id + 1 or us - frames[-1].timestamp_us > 40000))
                frames.append(TrackingFrame(fid, us, period, hosts + guests,
                                            BallObservation(ball, "unknown" if ball is not None else "missing"), gap))
    except (OSError, ValueError, csv.Error) as exc:
        raise TrackingError(f"Metrica row {line}: {exc}") from exc
    result = TrackingSequence(f"{Path(home).stem}:{Path(away).stem}:{start}:{len(frames)}",
                              "Metrica Sports", "top-left normalized", PITCH,
                              ("Home", "Away"), tuple(frames), 25)
    validate_sequence(result)
    return result
