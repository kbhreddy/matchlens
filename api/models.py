"""Query and response models. None/null always means unknown or not recorded."""

from datetime import date
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

MAX_ID = 2**63 - 1  # largest SQLite integer
Id = Annotated[int, Field(ge=1, le=MAX_ID)]
# Control characters are refused: SQLite ends a LIKE pattern at NUL.
Search = Annotated[str, Field(min_length=1, max_length=100, pattern=r"^[^\x00-\x1f]+$")]

EventCoverage = Literal["bounded", "partial", "unavailable", "not_imported"]
LineupCoverage = Literal["matchday_squad", "starters_and_used_substitutes", "partial",
                         "unavailable"]
Side = Literal["home", "away"]


# Query strings. Unknown names are errors, so a mistyped filter is never ignored.

class QueryString(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Paging(QueryString):
    limit: int = Field(50, ge=1, le=200)
    offset: int = Field(0, ge=0, le=MAX_ID)


class SeasonQuery(Paging):
    competition_id: Id | None = None


class MatchQuery(Paging):
    competition_id: Id | None = None
    season_id: Id | None = None
    team_id: Id | None = None
    date_from: date | None = None
    date_to: date | None = None
    synthetic: bool | None = None
    has_tracking: bool | None = None


class TeamQuery(Paging):
    q: Search | None = Field(None, description="Part of a name. Case-insensitive for ASCII.")
    competition_id: Id | None = None


class PlayerQuery(Paging):
    q: Search | None = Field(None, description="Part of a name. Case-insensitive for ASCII.")
    team_id: Id | None = None


class EventQuery(Paging):
    limit: int = Field(50, ge=1, le=500)
    type: str | None = Field(None, max_length=100, description="Provider event type.")
    team_id: Id | None = None
    player_id: Id | None = Field(None, description="The event's own player only.")
    period: int | None = Field(None, ge=1, le=5, description="5 is the penalty shootout.")


class PassingQuery(QueryString):
    period: int | None = Field(None, ge=1, le=4)
    minute_from: int | None = Field(None, ge=0, le=200, description="Inclusive.")
    minute_to: int | None = Field(None, ge=0, le=200, description="Inclusive.")


class TrackingQuery(QueryString):
    period: int | None = Field(None, ge=1, le=MAX_ID, description="Default: first available.")
    start: int = Field(0, ge=0, le=10_000_000,
                       description="Whole seconds after the period's first sample.")
    seconds: int = Field(10, ge=1, le=60)


# Responses

class Health(BaseModel):
    status: Literal["ok", "degraded"]
    api_version: str
    database: Literal["available", "unavailable"]
    schema_version: int | None


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int


class Named(BaseModel):
    id: int
    name: str | None


class Record(BaseModel):
    id: int
    source: str
    source_ref: str
    synthetic: bool


class Competition(Record):
    name: str
    country: str | None


class Season(Record):
    competition_id: int
    name: str


class Team(Record):
    name: str


class TeamDetail(Team):
    match_count: int
    competitions: list[Named]


class Player(Record):
    name: str | None


class PlayerDetail(Player):
    match_count: int
    teams: list[Named]


class MatchSummary(Record):
    match_date: str
    competition: Named
    season: Named
    home_team: Named
    away_team: Named
    home_score: int | None
    away_score: int | None
    event_coverage: EventCoverage
    lineup_coverage: LineupCoverage
    has_tracking: bool


class SequenceSummary(BaseModel):
    period: int
    duration_seconds: float
    sample_rate_hz: float | None
    synthetic: bool


class MatchDetail(MatchSummary):
    attribution: str
    source_event_count: int | None
    shootout_events: int | None
    imported_at: str
    tracking: list[SequenceSummary]


class MatchProvenance(BaseModel):
    match_id: int
    source: str
    source_ref: str
    synthetic: bool


class Passing(BaseModel):
    attempts: int | None
    completed: int | None
    incomplete: int | None
    unknown: int | None
    accuracy: float | None = Field(description="completed / (attempts - unknown)")


class StatLine(BaseModel):
    shots: int | None
    shot_goals: int | None
    xg: float | None = Field(description="Sum of the known xG values.")
    missing_xg: int | None
    shots_on_target: int | None
    unknown_shot_outcomes: int | None
    passes: Passing
    assists: int | None
    shot_assists: int | None = Field(description="Key passes to a shot; goal assists excluded.")
    counts: dict[str, int | None]


class PlayerStats(StatLine):
    player_id: int
    source_ref: str
    name: str | None
    nickname: str | None
    shirt_number: int | None


class TeamStats(StatLine):
    team_id: int
    name: str
    side: Side
    official_goals: int | None
    unattributed: dict[str, int] | None = Field(
        description="Recorded without a player. Null when events are unknown.")
    staff_sanctions: dict[str, int] | None = Field(
        description="Excluded from team and player counts. Null when events are unknown.")
    players: list[PlayerStats]


class MatchStats(MatchProvenance):
    event_coverage: EventCoverage
    warnings: list[str]
    teams: list[TeamStats]


class NetworkPlayer(Passing):
    player_id: int
    name: str | None
    nickname: str | None
    shirt_number: int | None
    position: str | None
    starter: bool | None
    received: int | None
    x: float | None = Field(description="Mean open-play pass start; null below min_located.")
    y: float | None
    located: int


class NetworkEdge(BaseModel):
    sender: int
    recipient: int
    weight: int


class TeamNetwork(Passing):
    team_id: int
    name: str
    side: Side
    network_passes: int | None = Field(description="Sum of edge weights.")
    unlinked: int | None = Field(description="completed - network_passes")
    unmapped: int | None = Field(description="Start or end location missing.")
    unattributed: int | None = Field(description="Passer unknown.")
    players: list[NetworkPlayer]
    edges: list[NetworkEdge]


class MatchPassing(MatchProvenance):
    event_coverage: EventCoverage
    coordinate_system: str
    periods: list[int] = Field(description="Periods with recorded passes, ignoring filters.")
    max_minute: int | None = Field(description="Ignoring filters.")
    min_located: int
    untimed: int = Field(description="Passes without a minute, excluded by a minute filter.")
    teams: list[TeamNetwork]


class ShotDetail(BaseModel):
    outcome: str
    xg: float | None
    on_target: bool | None


class PassDetail(BaseModel):
    recipient: Named | None
    outcome: str | None
    completed: bool | None
    end_x: float | None
    end_y: float | None
    goal_assist: bool
    shot_assist: bool


class SubstitutionDetail(BaseModel):
    player_on: Named | None


class CardDetail(BaseModel):
    card: str
    staff_ref: str | None
    staff_name: str | None
    duplicate_of: str | None


class Event(BaseModel):
    id: int
    source_ref: str
    sequence: int
    source_index: int | None
    period: int
    minute: int | None
    second: int | None
    clock: str | None
    team: Named | None
    player: Named | None
    type: str
    subtype: str | None
    outcome: str | None
    x: float | None
    y: float | None
    shot: ShotDetail | None
    pass_: PassDetail | None = Field(alias="pass")
    substitution: SubstitutionDetail | None
    card: CardDetail | None


class EventPage(MatchProvenance, Page[Event]):
    event_coverage: EventCoverage
    coordinate_system: str


class LineupPlayer(BaseModel):
    player_id: int
    source_ref: str
    name: str | None
    nickname: str | None
    shirt_number: int | None
    position: str | None
    starter: bool


class TeamLineup(BaseModel):
    team_id: int
    name: str
    side: Side
    players: list[LineupPlayer]


class Lineups(MatchProvenance):
    lineup_coverage: LineupCoverage
    teams: list[TeamLineup]


class TrackingWindow(BaseModel):
    period: int
    start: int
    seconds: int
    next_start: int | None


class ClipEventRecord(BaseModel):
    event_id: str
    source_type: str
    period: int
    timestamp_us: int
    frame_index: int | None
    label: str
    team_id: str | None
    player_id: str | None
    other_id: str | None
    change_us: int | None


class TrackingProfile(BaseModel):
    track_id: str
    name: str
    shirt: str


class ClipRestart(BaseModel):
    start: int
    index: int
    spot: tuple[float, float]
    label: str
    taker: str | None


class Tracking(MatchProvenance):
    origin_us: int = Field(description="Timestamp of the first sample of the entire period.")
    profiles: list[TrackingProfile]
    restarts: list[ClipRestart] = Field(description="Clip dead-ball intervals [start, index).")
    sequences: list[SequenceSummary]
    window: TrackingWindow
    replay: dict[str, Any] = Field(description="The web replay contract, schemaVersion 1.")
    events: list[ClipEventRecord] | None
    events_status: Literal["synchronized_clip_events", "unavailable"]
