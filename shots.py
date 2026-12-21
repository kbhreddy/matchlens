"""Shot evidence and cumulative known xG. No plotting dependencies."""

import csv
from dataclasses import asdict
from math import isclose
from pathlib import Path

from export import ExportError, _write_document

# https://stats-portal.statsbomb.com/glossary
ON_TARGET = {"goal", "saved", "saved to post"}
OFF_TARGET = {"off t", "blocked", "post", "wayward", "saved off target"}


def on_target(outcome):
    label = outcome.lower().replace("-", " ")
    if label in ON_TARGET:
        return True
    if label in OFF_TARGET:
        return False
    return None


def timeline(result):
    """Preserve period boundaries even when added time overlaps the next period."""
    teams = (result.home, result.away)
    totals = {t.team_id: 0.0 for t in teams}
    rows = []
    use_clock = all(s.minute is not None for s in result.shots)

    def order(s):
        seconds = s.minute * 60 + (s.second or 0) if use_clock else 0
        return s.period, seconds, s.event_index or 0

    for shot in sorted(result.shots, key=order):
        if shot.xg is not None:
            totals[shot.team_id] += shot.xg
        row = asdict(shot)
        if shot.location is not None:
            row["location"] = list(shot.location)
        row.update(on_target=on_target(shot.outcome), cumulative_xg=totals[shot.team_id])
        rows.append(row)

    summaries = []
    for team in teams:
        attempts = [r for r in rows if r["team_id"] == team.team_id]
        if not isclose(totals[team.team_id], team.xg, rel_tol=1e-12) or len(attempts) != team.shots:
            raise ExportError("Timeline disagrees with team summary")
        summaries.append({
            **asdict(team),
            "on_target": sum(r["on_target"] is True for r in attempts),
            "unknown_outcomes": sum(r["on_target"] is None for r in attempts),
            "missing_locations": sum(r["location"] is None for r in attempts),
        })
    return {
        "timeline_schema_version": "1.0.0", "competition_id": result.competition_id,
        "season_id": result.season_id, "match_id": result.match_id,
        "axis": "minute" if use_clock else "shot_order",
        "teams": summaries, "shots": rows, "warnings": list(result.warnings),
    }


def write_tables(data, directory):
    directory = Path(directory)
    _write_document(data, directory / "timeline.json")
    fields = ["event_id", "event_index", "team_id", "player_id", "player_name", "period",
              "minute", "second", "outcome", "on_target", "xg", "cumulative_xg", "x", "y"]
    with (directory / "shots.csv").open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in data["shots"]:
            values = row.copy()
            values["x"], values["y"] = values.pop("location") or (None, None)
            writer.writerow(values)
