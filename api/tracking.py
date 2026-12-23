"""Bounded replay windows read from the original tracking files.

Samples are passed through: nothing is interpolated, shifted or filled. A window
that falls entirely inside a gap has no samples and is reported as empty_window.
"""

import logging
from dataclasses import asdict, replace
from hashlib import sha256
from pathlib import Path

from api.errors import ApiError, not_found
from api.settings import Settings
from tracking import TrackingError, load_koln_bayern, load_synthetic
from tracking.idsse_events import load_clip_events
from web_replay import replay_payload

log = logging.getLogger("matchlens.api")

US = 1_000_000


def _inside(root: Path, location: str) -> Path:
    """Resolve a stored relative location without leaving its root."""
    relative = Path(location)
    if relative.is_absolute() or ".." in relative.parts:
        raise TrackingError("Stored tracking location is not a plain relative path")
    root = root.resolve()
    target = (root / relative).resolve()
    if not target.is_relative_to(root):
        raise TrackingError("Stored tracking location leaves its root")
    return target


def _synthetic(settings, location, checksum, period, start, seconds):
    path = _inside(settings.project_root, location)
    if sha256(path.read_bytes()).hexdigest() != checksum:
        raise TrackingError("Tracking file changed since it was imported")
    clip = load_synthetic(path)
    frames = [frame for frame in clip.frames if frame.period == period]
    if not frames:
        raise TrackingError("The tracking file does not contain the stored period")
    begin = frames[0].timestamp_us + start * US
    selected = tuple(f for f in frames if begin <= f.timestamp_us < begin + seconds * US)
    if not selected:
        raise ApiError(422, "empty_window", "No tracking samples in this window (source gap).")
    return replace(clip, frames=selected), None


def _dfl(settings, location, checksum, period, start, seconds):
    # The adapter itself verifies the pinned digest, which is what import stored.
    directory = _inside(settings.data_dir, location)
    clip = load_koln_bayern(directory, half=period, start=start, seconds=seconds)
    try:
        events = [asdict(event) for event in load_clip_events(directory, clip)]
    except TrackingError as exc:
        log.warning("Clip events unavailable (%s)", type(exc).__name__)
        events = None
    return clip, events


def replay_window(settings: Settings, rows: list[dict], period: int | None, start: int,
                  seconds: int) -> dict:
    """Return window, replay and events for one of a match's stored sequences."""
    if not rows:
        raise not_found("Tracking for this match")
    row = next((r for r in rows if period is None or r["period"] == period), None)
    if row is None:
        raise not_found("Tracking period")
    if start * US >= row["duration_us"]:
        raise ApiError(422, "start_out_of_range", "start is past the end of this period.")
    load = {"synthetic_json": _synthetic, "dfl_idsse": _dfl}[row["adapter"]]
    try:
        clip, events = load(settings, row["location"], row["checksum"], row["period"], start,
                            seconds)
        replay = replay_payload(clip)
    except ApiError:
        raise
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError,
            SyntaxError) as exc:  # TrackingError is a ValueError, XML errors a SyntaxError
        log.warning("Tracking unavailable (%s)", type(exc).__name__)
        raise ApiError(503, "tracking_unavailable",
                       "Tracking files for this match are not available.") from exc
    following = start + seconds
    return dict(
        window=dict(period=row["period"], start=start, seconds=seconds,
                    next_start=following if following * US < row["duration_us"] else None),
        replay=replay,
        events=events,
        events_status="unavailable" if events is None else "synchronized_clip_events",
    )
