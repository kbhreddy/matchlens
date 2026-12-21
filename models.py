"""Immutable single-match records. Team pairs are always home, then away."""

from dataclasses import dataclass


class MatchDataError(ValueError):
    """A local file or provider record cannot be used for analysis."""


@dataclass(frozen=True)
class Shot:
    event_id: str
    team_id: int
    period: int
    outcome: str
    xg: float | None
    player_id: int | None
    minute: int | None
    location: tuple[float, float] | None
    event_index: int | None = None
    second: int | None = None
    player_name: str | None = None


@dataclass(frozen=True)
class TeamResult:
    team_id: int
    name: str
    official_goals: int
    shots: int
    goals: int
    xg: float
    missing_xg: int

    @property
    def coverage_warning(self) -> str | None:
        if self.missing_xg:
            return f"{self.missing_xg} shots have no xG; xG total covers the rest only."
        return None


@dataclass(frozen=True)
class MatchResult:
    competition_id: int
    season_id: int
    match_id: int
    competition: str
    season: str
    date: str
    home: TeamResult
    away: TeamResult
    total_events: int
    shootout_events: int
    shots: tuple[Shot, ...]

    @property
    def score_warning(self) -> str | None:
        return score_warning(self.home, self.away)

    @property
    def warnings(self) -> tuple[str, ...]:
        return match_warnings(self.home, self.away)


def score_warning(home: TeamResult, away: TeamResult) -> str | None:
    if (home.goals, away.goals) == (home.official_goals, away.official_goals):
        return None
    return (
        f"Note: shot goals ({home.goals}-{away.goals}) differ from the official "
        f"final score ({home.official_goals}-{away.official_goals}). "
        "The cause is not yet determined; check the event records."
    )


def match_warnings(home: TeamResult, away: TeamResult) -> tuple[str, ...]:
    messages = [f"{team.name}: {team.coverage_warning}"
                for team in (home, away) if team.coverage_warning]
    if warning := score_warning(home, away):
        messages.append(warning)
    return tuple(messages)
