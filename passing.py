"""Single-match passing evidence. Independent of the shot and plotting code."""

from collections import Counter
from dataclasses import asdict, dataclass

from export import _write_document
from models import MatchDataError


@dataclass(frozen=True)
class PassRecord:
    event_id: str
    team_id: int
    period: int
    minute: int | None
    player_id: int | None
    recipient_id: int | None
    outcome: str | None
    completed: bool | None
    start: tuple | None
    end: tuple | None


def classify(data):
    # StatsBomb Open Data Specification v1.1, p. 28. Explicit null is ambiguous.
    if "outcome" not in data:
        return None, True
    outcome = data["outcome"]
    name = outcome.get("name") if isinstance(outcome, dict) else None
    if name in ("Incomplete", "Out", "Pass Offside", "Injury Clearance"):
        return name, False
    return name if isinstance(name, str) else "Unknown", None


def _point(value):
    if isinstance(value, list) and len(value) == 2 and all(
        type(v) in (int, float) and 0 <= v <= limit for v, limit in zip(value, (120, 80))
    ):
        return tuple(value)
    return None


def _identify(person, names):
    if not isinstance(person, dict):
        return None
    pid = person.get("id")
    if type(pid) is not int or pid < 0:
        return None
    name = person.get("name")
    if isinstance(name, str) and name.strip():
        names.setdefault(pid, name)
    return pid


def _summary(rows):
    completed = sum(r.completed is True for r in rows)
    unknown = sum(r.completed is None for r in rows)
    denominator = len(rows) - unknown
    return dict(attempts=len(rows), completed=completed, incomplete=denominator-completed,
                unknown=unknown, denominator=denominator,
                accuracy=completed / denominator if denominator else None)


def _team_report(team, rows, names):
    edges = Counter()
    for r in rows:
        if (r.completed and r.player_id is not None and r.recipient_id is not None
                and r.player_id != r.recipient_id):
            edges[r.player_id, r.recipient_id] += 1
    ids = {r.player_id for r in rows if r.player_id is not None}
    ids.update(target for _, target in edges)
    players = [
        dict(player_id=pid, name=names.get(pid), **_summary([r for r in rows if r.player_id == pid]))
        for pid in sorted(ids)
    ]
    return dict(
        team_id=team.team_id, name=team.name, **_summary(rows),
        unmapped=sum(r.start is None or r.end is None for r in rows),
        unattributed=sum(r.player_id is None for r in rows),
        network_passes=sum(edges.values()), players=players,
        edges=[dict(sender=a, recipient=b, weight=n)
               for (a, b), n in sorted(edges.items(), key=lambda item: (-item[1], item[0]))],
    )


def analyze_passes(result, events):
    """Return a JSON-ready report for the same ordered events used by analyze_match."""
    teams = (result.home, result.away)
    names = {team.team_id: {} for team in teams}
    seen = set()
    records = []
    for index, event in enumerate(events):
        try:
            if event["period"] == 5 or event["type"]["name"] != "Pass":
                continue
            period = event["period"]
            eid = event["id"]
            tid = event["team"]["id"]
            data = event["pass"]
            if type(period) is not int or period not in range(1, 5):
                raise MatchDataError("Invalid period")
            if not isinstance(eid, str) or not eid.strip() or eid in seen:
                raise MatchDataError("Invalid or duplicate pass ID")
            if type(tid) is not int or tid not in names or not isinstance(data, dict):
                raise MatchDataError("Invalid team or pass data")
            seen.add(eid)
            minute = event.get("minute")
            records.append(PassRecord(
                eid, tid, period, minute if type(minute) is int and minute >= 0 else None,
                _identify(event.get("player"), names[tid]),
                _identify(data.get("recipient"), names[tid]), *classify(data),
                _point(event.get("location")), _point(data.get("end_location")),
            ))
        except (KeyError, TypeError, MatchDataError) as exc:
            raise MatchDataError(f"Pass at event index {index}: {exc}") from exc

    return {
        "passing_schema_version": "1.0.0",
        "competition_id": result.competition_id, "season_id": result.season_id,
        "match_id": result.match_id,
        "teams": [_team_report(t, [r for r in records if r.team_id == t.team_id],
                               names[t.team_id]) for t in teams],
        "passes": [dict(asdict(r), start=list(r.start) if r.start else None,
                        end=list(r.end) if r.end else None) for r in records],
    }


def write_pass_json(report, path):
    _write_document(report, path)
