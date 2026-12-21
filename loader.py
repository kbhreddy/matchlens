"""Local StatsBomb file selection and error handling."""

import json
from pathlib import Path

from analysis import analyze_match
from models import MatchDataError, MatchResult

DATA_DIR = Path(__file__).resolve().parent / "data" / "raw"


def load_json(path):
    try:
        with path.open(encoding="utf-8") as file:
            return json.load(file)
    except FileNotFoundError as exc:
        raise MatchDataError(f"Missing data file: {path}\nDownload it first (see data/SOURCE.md).") from exc
    except (OSError, ValueError) as exc:
        raise MatchDataError(f"Cannot read {path}: {exc}") from exc


def find_match(matches, match_id):
    if not isinstance(matches, list):
        raise MatchDataError("Expected a match list")
    selected = None
    for match in matches:
        if not isinstance(match, dict) or type(match.get("match_id")) is not int:
            raise MatchDataError("Invalid match list entry")
        if match["match_id"] == match_id:
            if selected is not None:
                raise MatchDataError(f"Ambiguous metadata for match {match_id}")
            selected = match
    if selected is not None:
        return selected
    raise MatchDataError(f"Match {match_id} not found in the match list.")


def load_match(competition_id: int, season_id: int, match_id: int,
               data_dir: Path = DATA_DIR) -> MatchResult:
    """Resolve a local match and return its analysis without printing or exiting."""
    result, _ = load_match_with_events(competition_id, season_id, match_id, data_dir)
    return result


def load_match_with_events(competition_id, season_id, match_id, data_dir=DATA_DIR):
    """Share one input snapshot across optional event analyses."""
    for value in (competition_id, season_id, match_id):
        if type(value) is not int or value < 0:
            raise MatchDataError(f"Invalid selection ID: {value!r}")
    path = Path(data_dir) / "matches" / str(competition_id) / f"{season_id}.json"
    matches = load_json(path)
    try:
        match = find_match(matches, match_id)
    except MatchDataError as exc:
        raise MatchDataError(f"{path}: {exc}") from exc
    return _local_snapshot(match, competition_id, season_id, data_dir)


def analyze_local(match, competition_id, season_id, data_dir):
    """Analyze a resolved fixture so batches can reuse a season's match list."""
    result, _ = _local_snapshot(match, competition_id, season_id, data_dir)
    return result


def _local_snapshot(match, competition_id, season_id, data_dir):
    match_id = match["match_id"]
    if type(match_id) is not int or match_id < 0:
        raise MatchDataError("Invalid match ID")
    events = load_json(Path(data_dir) / "events" / f"{match_id}.json")
    try:
        result = analyze_match(match, events)
        if (result.competition_id, result.season_id) != (competition_id, season_id):
            raise MatchDataError("Competition or season does not match selection")
        return result, events
    except MatchDataError as exc:
        raise MatchDataError(f"Match {match_id}: {exc}") from exc
