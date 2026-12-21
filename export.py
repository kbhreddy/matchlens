"""MatchLens single-match JSON contract, independent of the CLI."""

import json
import math
from datetime import date
from pathlib import Path

from models import MatchResult, TeamResult, match_warnings

SCHEMA_VERSION = "1.0.0"


class ExportError(ValueError):
    """Invalid export or unavailable destination."""


def _team(team):
    return {
        "team_id": team.team_id, "name": team.name,
        "official_goals": team.official_goals, "shots": team.shots,
        "goals": team.goals, "xg": team.xg, "missing_xg": team.missing_xg,
    }


def build_export(result: MatchResult, *, source_revision=None) -> dict:
    """Return a validated, JSON-native snapshot without rounding xG."""
    doc = {
        "schema_version": SCHEMA_VERSION,
        "source": {"provider": "StatsBomb", "revision": source_revision},
        "match": {
            "competition_id": result.competition_id, "competition": result.competition,
            "season_id": result.season_id, "season": result.season,
            "match_id": result.match_id, "date": result.date,
            "total_events": result.total_events, "shootout_events": result.shootout_events,
        },
        "home": _team(result.home),
        "away": _team(result.away),
        "shots": [
            {
                "event_id": s.event_id, "team_id": s.team_id, "period": s.period,
                "outcome": s.outcome, "xg": s.xg, "player_id": s.player_id,
                "minute": s.minute,
                "location": list(s.location) if s.location is not None else None,
            }
            for s in result.shots
        ],
        "warnings": list(result.warnings),
    }
    validate_export(doc)
    return doc


def _require(condition, message):
    if not condition:
        raise ExportError(message)


def _fields(obj, path, keys):
    _require(isinstance(obj, dict) and set(obj) == set(keys.split()),
             f"{path} must contain exactly these fields: {keys}")


def _text(value, path):
    _require(isinstance(value, str) and value.strip(), f"{path} must be nonempty text")


def _counts(obj, path, keys):
    for key in keys.split():
        _require(type(obj[key]) is int and obj[key] >= 0,
                 f"{path}.{key} must be a nonnegative integer")


def _bounded(value, maximum, path):
    _require(type(value) in (float, int) and 0 <= value <= maximum,
             f"{path} must be a number between 0 and {maximum}")


def validate_export(doc: dict) -> None:
    """Validate a parsed document, including relationships across records."""
    _fields(doc, "document", "schema_version source match home away shots warnings")
    _require(doc["schema_version"] == SCHEMA_VERSION, "Unsupported schema_version")
    source = doc["source"]
    _fields(source, "source", "provider revision")
    _require(source["provider"] == "StatsBomb", "Unsupported source.provider")
    if source["revision"] is not None:
        _text(source["revision"], "source.revision")

    match = doc["match"]
    ids = "competition_id season_id match_id total_events shootout_events"
    _fields(match, "match", ids + " competition season date")
    _counts(match, "match", ids)
    for key in ("competition", "season", "date"):
        _text(match[key], f"match.{key}")
    try:
        parsed = date.fromisoformat(match["date"])
    except ValueError as exc:
        raise ExportError("Invalid match.date") from exc
    _require(parsed.isoformat() == match["date"], "Expected YYYY-MM-DD in match.date")

    teams = {}
    for side in ("home", "away"):
        team = doc[side]
        counts = "team_id official_goals shots goals missing_xg"
        _fields(team, side, counts + " name xg")
        _counts(team, side, counts)
        _text(team["name"], f"{side}.name")
        _require(team["team_id"] not in teams, "Duplicate team ID")
        teams[team["team_id"]] = []

    shots = doc["shots"]
    _require(isinstance(shots, list), "shots must be an array")
    _require(len(shots) + match["shootout_events"] <= match["total_events"],
             "Shot and shootout counts exceed total_events")
    seen = set()
    for i, shot in enumerate(shots):
        path = f"shots[{i}]"
        _fields(shot, path, "event_id team_id period outcome xg player_id minute location")
        _text(shot["event_id"], path + ".event_id")
        _text(shot["outcome"], path + ".outcome")
        _require(shot["event_id"] not in seen, f"{path} duplicate event_id")
        seen.add(shot["event_id"])
        _counts(shot, path, "team_id period")
        _require(shot["team_id"] in teams, f"{path} unknown team_id")
        _require(1 <= shot["period"] <= 4, f"{path} invalid period")
        for key in ("minute", "player_id"):
            if shot[key] is not None:
                _counts(shot, path, key)
        if shot["xg"] is not None:
            _bounded(shot["xg"], 1, path + ".xg")
        loc = shot["location"]
        if loc is not None:
            _require(isinstance(loc, list) and len(loc) == 2, f"{path} invalid location")
            _bounded(loc[0], 120, path + ".location[0]")
            _bounded(loc[1], 80, path + ".location[1]")
        teams[shot["team_id"]].append(shot)

    for side in ("home", "away"):
        team = doc[side]
        rows = teams[team["team_id"]]
        known = [s["xg"] for s in rows if s["xg"] is not None]
        goals = sum(s["outcome"] == "Goal" for s in rows)
        _require(team["shots"] == len(rows) and team["goals"] == goals
                 and team["missing_xg"] == len(rows) - len(known),
                 f"{side} counts disagree with shots")
        _bounded(team["xg"], len(known), side + ".xg")
        _require(math.isclose(team["xg"], math.fsum(known), rel_tol=1e-12),
                 f"{side}.xg disagrees with shots")

    expected = match_warnings(TeamResult(**doc["home"]), TeamResult(**doc["away"]))
    _require(doc["warnings"] == list(expected), "warnings disagree with coverage or score")


def write_export(result: MatchResult, path: Path, *, source_revision=None) -> None:
    """Validate before opening the destination. Never overwrite existing files."""
    doc = build_export(result, source_revision=source_revision)
    _write_document(doc, path)


def _write_document(doc, path):
    payload = json.dumps(doc, allow_nan=False, indent=2, ensure_ascii=False) + "\n"
    try:
        with Path(path).open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(payload)
    except (OSError, UnicodeError) as exc:
        raise ExportError(f"Cannot write {path}: {exc}") from exc


def _total_row(t):
    return {
        "competition_id": t.competition_id, "season_id": t.season_id,
        "team_id": t.team_id, "name": t.name, "matches": t.matches,
        "official_goals": t.official_goals, "shots": t.shots, "goals": t.goals,
        "xg": t.xg, "missing_xg": t.missing_xg,
    }


def build_batch_export(result, *, source_revision=None):
    """Wrap complete single-match documents in a separately versioned batch."""
    doc = {
        "batch_schema_version": "1.0.0", "status": result.status,
        "team_id": result.team_id,
        "matches": [build_export(m, source_revision=source_revision) for m in result.matches],
        "totals": [_total_row(t) for t in result.totals],
        "failures": [dict(f.key._asdict(), reason=f.reason) for f in result.failures],
    }
    validate_batch_export(doc)
    return doc


def validate_batch_export(doc):
    from batch import aggregate, batch_status

    _fields(doc, "batch", "batch_schema_version status team_id matches totals failures")
    _require(doc["batch_schema_version"] == "1.0.0", "Unsupported batch_schema_version")
    if doc["team_id"] is not None:
        _counts(doc, "batch", "team_id")
    for field in ("matches", "failures", "totals"):
        _require(isinstance(doc[field], list), f"{field} must be an array")
    _require(doc["status"] == batch_status(doc["matches"], doc["failures"]), "Invalid status")
    seen = set()
    rows = []
    for match in doc["matches"]:
        validate_export(match)
        meta = match["match"]
        key = (meta["competition_id"], meta["season_id"], meta["match_id"])
        _require(key not in seen, "Duplicate match key")
        seen.add(key)
        teams = [TeamResult(**match[side]) for side in ("home", "away")]
        _require(doc["team_id"] is None or any(t.team_id == doc["team_id"] for t in teams),
                 "Match outside team filter")
        rows.extend((key[0], key[1], team) for team in teams)
    for failure in doc["failures"]:
        _fields(failure, "failure", "competition_id season_id match_id reason")
        _counts(failure, "failure", "competition_id season_id match_id")
        _text(failure["reason"], "failure.reason")
        key = (failure["competition_id"], failure["season_id"], failure["match_id"])
        _require(key not in seen, "Duplicate failure or match key")
        seen.add(key)
    expected = [_total_row(t) for t in aggregate(rows, doc["team_id"])]
    for row in doc["totals"]:
        _fields(row, "total", "competition_id season_id team_id name matches official_goals shots goals xg missing_xg")
        _counts(row, "total", "competition_id season_id team_id matches official_goals shots goals missing_xg")
        _bounded(row["xg"], row["shots"], "total.xg")
    _require(doc["totals"] == expected, "Totals disagree with match reports")


def write_batch_export(result, path, *, source_revision=None):
    _write_document(build_batch_export(result, source_revision=source_revision), path)
