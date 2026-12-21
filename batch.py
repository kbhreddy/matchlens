"""Select local fixtures and summarize each competition, season and team separately."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from math import fsum
from pathlib import Path
from os import sep
from typing import Iterable, NamedTuple

from loader import DATA_DIR, analyze_local, load_json
from models import MatchDataError, MatchResult, TeamResult


class MatchKey(NamedTuple):
    competition_id: int
    season_id: int
    match_id: int


@dataclass(frozen=True)
class Failure:
    key: MatchKey
    reason: str


@dataclass(frozen=True)
class TeamTotals:
    competition_id: int
    season_id: int
    team_id: int
    name: str
    matches: int
    official_goals: int
    shots: int
    goals: int
    xg: float
    missing_xg: int


def aggregate(rows: Iterable[tuple[int, int, TeamResult]], team_id=None):
    groups = defaultdict(list)
    for competition, season, team in rows:
        if team_id is None or team.team_id == team_id:
            groups[competition, season, team.team_id].append(team)
    return tuple(
        TeamTotals(
            *key, teams[0].name, len(teams),
            sum(t.official_goals for t in teams), sum(t.shots for t in teams),
            sum(t.goals for t in teams), fsum(t.xg for t in teams),
            sum(t.missing_xg for t in teams),
        )
        for key, teams in sorted(groups.items())
    )


def batch_status(matches, failures):
    if not matches:
        return "failed" if failures else "empty"
    return "partial" if failures else "complete"


@dataclass(frozen=True)
class BatchResult:
    matches: tuple[MatchResult, ...]
    failures: tuple[Failure, ...]
    team_id: int | None

    @property
    def status(self):
        return batch_status(self.matches, self.failures)

    @property
    def totals(self):
        rows = ((m.competition_id, m.season_id, t)
                for m in self.matches for t in (m.home, m.away))
        return aggregate(rows, self.team_id)


def _index(root, competition, season):
    path = root / "matches" / str(competition) / f"{season}.json"
    records = load_json(path)
    if not isinstance(records, list):
        raise MatchDataError(f"{path}: expected a match list")
    index = {}
    for record in records:
        if isinstance(record, dict) and type(record.get("match_id")) is int:
            mid = record["match_id"]
            # Ambiguous metadata must never select an arbitrary first record.
            index[mid] = None if mid in index else record
    return index


def analyze_batch(keys: Iterable[MatchKey], data_dir=DATA_DIR, *, team_id=None) -> BatchResult:
    """Process explicit keys once in stable order. Invalid selections are caller errors."""
    if team_id is not None and (type(team_id) is not int or team_id < 0):
        raise MatchDataError("Invalid team ID")
    seasons = defaultdict(set)
    for competition, season, mid in keys:
        if any(type(v) is not int or v < 0 for v in (competition, season, mid)):
            raise MatchDataError("Invalid batch selection ID")
        seasons[competition, season].add(mid)

    matches, failures = [], []
    root = Path(data_dir).absolute()

    def reason(exc):
        # Keep local user directories out of portable failure reports.
        return str(exc).replace(str(root) + sep, "")

    for (competition, season), ids in sorted(seasons.items()):
        try:
            index = _index(root, competition, season)
        except MatchDataError as exc:
            failures.extend(Failure(MatchKey(competition, season, mid), reason(exc))
                            for mid in sorted(ids))
            continue
        for mid in sorted(ids):
            key = MatchKey(competition, season, mid)
            try:
                if mid not in index:
                    raise MatchDataError(f"Match {mid} not found in the match list.")
                record = index[mid]
                if record is None:
                    raise MatchDataError(f"Ambiguous metadata for match {mid}")
                if team_id is not None:
                    sides = [record.get(side) for side in ("home_team", "away_team")]
                    ids_in_match = [side.get(field) if isinstance(side, dict) else None
                                    for side, field in zip(sides, ("home_team_id", "away_team_id"))]
                    if all(type(i) is int for i in ids_in_match) and team_id not in ids_in_match:
                        continue
                result = analyze_local(record, competition, season, root)
                try:
                    if date.fromisoformat(result.date).isoformat() != result.date:
                        raise ValueError
                except ValueError as exc:
                    raise MatchDataError("Invalid match date, expected YYYY-MM-DD") from exc
                matches.append(result)
            except MatchDataError as exc:
                failures.append(Failure(key, reason(exc)))
    return BatchResult(tuple(matches), tuple(failures), team_id)


def local_keys(competition, season, data_dir=DATA_DIR):
    """Discover only season fixtures with event files present on disk."""
    root = Path(data_dir)
    return [MatchKey(competition, season, mid)
            for mid in _index(root, competition, season)
            if (root / "events" / f"{mid}.json").is_file()]
