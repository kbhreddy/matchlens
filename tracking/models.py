"""Immutable tracking records. Positions are in pitch metres, right and down."""

from dataclasses import dataclass
from typing import Literal

type Point = tuple[float, float]
Status = Literal["observed", "estimated", "interpolated", "synthetic", "unknown", "missing"]


class TrackingError(ValueError):
    """Invalid tracking input or inconsistent sequence."""


@dataclass(frozen=True, slots=True)
class PitchDimensions:
    length: float
    width: float


@dataclass(frozen=True, slots=True)
class PlayerObservation:
    track_id: str
    team_id: str | None
    position: Point | None
    status: Status
    player_id: str | None = None
    confidence: float | None = None


@dataclass(frozen=True, slots=True)
class BallObservation:
    position: Point | None
    status: Status
    height: float | None = None
    confidence: float | None = None
    # Source ball-in-play flag. False means play is stopped and the source holds
    # the last position. None when the source does not say.
    alive: bool | None = None


@dataclass(frozen=True, slots=True)
class TrackingFrame:
    frame_id: int
    timestamp_us: int
    period: int
    players: tuple[PlayerObservation, ...]
    ball: BallObservation
    gap_before: bool = False


@dataclass(frozen=True, slots=True)
class PlayerProfile:
    player_id: str
    team_id: str
    name: str
    short_name: str
    shirt: str
    position_code: str | None


@dataclass(frozen=True, slots=True)
class TeamKit:
    team_id: str
    primary: str
    secondary: str


@dataclass(frozen=True, slots=True)
class TrackingSequence:
    sequence_id: str
    source: str
    source_coordinates: str
    pitch: PitchDimensions
    teams: tuple[str, ...]
    frames: tuple[TrackingFrame, ...]
    sample_rate_hz: float | None = None
    match_id: str | None = None
    profiles: tuple[PlayerProfile, ...] = ()
    kits: tuple[TeamKit, ...] = ()
    period_start_utc: str | None = None
