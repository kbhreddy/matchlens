"""Single-match StatsBomb Open Data evidence, independent of Studio and V2 exports."""

from collections import Counter, defaultdict

from analysis import SHOOTOUT_PERIOD
from export import _write_document
from models import MatchDataError, MatchResult

# Competition IDs and names in the pinned StatsBomb competitions.json.
LEAGUES = {2: "Premier League", 7: "Ligue 1", 9: "1. Bundesliga", 11: "La Liga", 12: "Serie A"}
CARDS = {"Yellow Card": "yellow_cards", "Second Yellow": "second_yellows",
         "Red Card": "straight_reds"}
RESTARTS = {"Corner": "corners_taken", "Free Kick": "free_kicks_taken",
            "Throw-in": "throw_ins", "Goal Kick": "goal_kicks", "Kick Off": "kick_offs"}
SIMPLE = {"Pressure": "pressures", "Clearance": "clearances", "Foul Won": "fouls_won",
          "Foul Committed": "fouls_committed", "Offside": "offsides",
          "Interception": "interception_attempts"}
METRICS = (*SIMPLE.values(), *RESTARTS.values(), "penalties_taken", "defensive_blocks",
           "ball_recovery_attempts", "failed_recoveries", "interception_passes", "tackle_attempts",
           "tackles_successful", "tackles_lost", "tackles_unknown",
           "substitutions", "substitutes_on", *CARDS.values(), "dismissals", "unknown_cards")


def _id(obj):
    value = obj.get("id") if isinstance(obj, dict) else None
    return value if type(value) is int and value >= 0 else None


def _name(obj):
    value = obj.get("name") if isinstance(obj, dict) else None
    return value if isinstance(value, str) and value.strip() else None


def _tackle_result(outcome):
    if outcome in ("Won", "Success In Play", "Success Out"):
        return "tackles_successful"
    if outcome in ("Lost In Play", "Lost Out"):
        return "tackles_lost"
    return "tackles_unknown"


def _record(event, kind, team_id):
    """Keep one source row even when several metrics describe it."""
    if kind not in SIMPLE and kind not in ("Duel", "Block", "Ball Recovery", "Pass",
                                           "Shot", "Substitution", "Bad Behaviour"):
        return None
    key = kind.lower().replace(" ", "_")
    data = event.get(key, {})
    if not isinstance(data, dict) or (kind in ("Pass", "Shot", "Duel") and key not in event):
        raise MatchDataError(f"Invalid {key} data")
    for flag in ("offensive", "recovery_failure"):
        if flag in data and type(data[flag]) is not bool:
            raise MatchDataError(f"Invalid {flag} flag")
    subtype = _name(data.get("type"))
    outcome = _name(data.get("outcome"))
    actor = _id(event.get("player"))
    # Credits can differ from the source actor, especially on passes and substitutions.
    credits = {}
    if kind in SIMPLE:
        credits[SIMPLE[kind]] = actor
    if kind == "Duel":
        if not subtype:
            raise MatchDataError("Missing duel type")
        if subtype == "Tackle":
            credits["tackle_attempts"] = credits[_tackle_result(outcome)] = actor
    elif kind == "Block" and not data.get("offensive"):
        credits["defensive_blocks"] = actor
    elif kind == "Ball Recovery":
        credits["ball_recovery_attempts"] = actor
        if data.get("recovery_failure"):
            credits["failed_recoveries"] = actor
    elif kind in ("Pass", "Shot"):
        if "type" in data and not subtype:
            raise MatchDataError("Invalid restart type")
        if kind == "Pass" and subtype in RESTARTS:
            credits[RESTARTS[subtype]] = actor
        if kind == "Pass" and subtype == "Interception":
            credits["interception_passes"] = actor
        if kind == "Shot" and subtype in ("Free Kick", "Corner", "Penalty", "Kick Off"):
            credits["penalties_taken" if subtype == "Penalty" else RESTARTS[subtype]] = actor
        if kind == "Pass" and outcome == "Pass Offside":
            credits["offsides"] = _id(data.get("recipient"))
    elif kind == "Substitution":
        incoming = _id(data.get("replacement"))
        if actor is not None and actor == incoming:
            raise MatchDataError("Substitute cannot replace themselves")
        credits["substitutions"] = actor
        credits["substitutes_on"] = incoming

    card = None
    staff = None
    if kind in ("Foul Committed", "Bad Behaviour") and "card" in data:
        card = _name(data["card"]) or "Unknown"
        # Do not infer a staff role from a missing player ID.
        staff = event.get("manager", event.get("staff"))
        if staff is not None and (not isinstance(staff, dict) or actor is not None):
            raise MatchDataError("Ambiguous card recipient")
        metric = CARDS.get(card, "unknown_cards")
        credits[metric] = actor
        if metric in ("second_yellows", "straight_reds"):
            credits["dismissals"] = actor

    if not credits:
        return None
    for key in ("index", "minute", "second"):
        value = event.get(key)
        if value is not None and (type(value) is not int or value < 0 or (key == "second" and value >= 60)):
            raise MatchDataError(f"Invalid {key}")
    if event.get("timestamp") is not None and not isinstance(event["timestamp"], str):
        raise MatchDataError("Invalid timestamp")
    related = event.get("related_events", [])
    if not isinstance(related, list) or not all(isinstance(i, str) for i in related):
        raise MatchDataError("Invalid related events")
    return dict(event_id=event["id"], index=event.get("index"), period=event["period"],
                timestamp=event.get("timestamp"), minute=event.get("minute"),
                second=event.get("second"), team_id=team_id, player_id=actor,
                recipient_id=_id(data.get("recipient")) if kind == "Pass" else None,
                type=kind, subtype=subtype, outcome=outcome, card=card,
                staff=None if staff is None else dict(id=_id(staff), name=_name(staff)),
                related_events=list(related), credits=credits)


def _same_recipient(a, b):
    """Compare verified identities without mixing staff and player ID spaces."""
    if a["staff"] is not None or b["staff"] is not None:
        return (a["staff"] is not None and b["staff"] is not None
                and a["staff"]["id"] is not None and a["staff"]["id"] == b["staff"]["id"])
    return a["player_id"] is not None and a["player_id"] == b["player_id"]


def _linked_evidence(rows):
    """Prefer explicit offsides and foul cards over linked duplicate descriptions."""
    by_id = {r["event_id"]: r for r in rows}
    offside_recipients = defaultdict(set)
    for row in rows:
        for eid in row["related_events"]:
            other = by_id.get(eid)
            if not other or (row["team_id"], row["period"]) != (other["team_id"], other["period"]):
                continue
            a, b = sorted((row, other), key=lambda r: r["type"])
            if (a["type"], b["type"]) == ("Offside", "Pass") and b["outcome"] == "Pass Offside":
                if b.get("duplicate_of", a["event_id"]) != a["event_id"]:
                    raise MatchDataError(f"Pass linked to multiple offsides: {b['event_id']}")
                if b["recipient_id"] is not None:
                    offside_recipients[a["event_id"]].add(b["recipient_id"])
                    if a["player_id"] is not None and a["player_id"] != b["recipient_id"]:
                        b["recipient_conflict"] = True
                b["credits"].pop("offsides", None)
                b["duplicate_of"] = a["event_id"]
            if ((a["type"], b["type"]) == ("Bad Behaviour", "Foul Committed")
                    and a["card"] in CARDS and b["card"] in CARDS and _same_recipient(a, b)):
                if a["card"] == b["card"]:
                    a["credits"].clear()
                    a["duplicate_of"] = b["event_id"]
                elif {a["card"], b["card"]} == {"Second Yellow", "Red Card"}:
                    raise MatchDataError(
                        f"Conflicting linked dismissals: {a['event_id']} and {b['event_id']}")

    for eid, recipients in offside_recipients.items():
        offside = by_id[eid]
        if offside["player_id"] is None:
            if len(recipients) == 1:
                offside["credits"]["offsides"] = next(iter(recipients))
            else:
                offside["recipient_conflict"] = True


def _coverage(events, teams):
    """Conservative structural check for a continuous, bounded match snapshot."""
    if not events:
        return "unavailable"
    markers = defaultdict(list)
    last = 1
    for i, event in enumerate(events, 1):
        period = event["period"]
        if period < last or type(event.get("index")) is not int or event["index"] != i:
            return "partial"
        last = period
        kind = event["type"]["name"]
        if kind in ("Half Start", "Half End"):
            flags = event.get("half_start" if kind == "Half Start" else "half_end", {})
            incomplete = ("late_video_start", "early_video_end", "match_suspended")
            if not isinstance(flags, dict) or any(flags.get(k, False) is not False for k in incomplete):
                return "partial"
            markers[period, _id(event.get("team"))].append(kind)
    expected_periods = (1, 2, 3, 4) if last > 2 else (1, 2)
    for period in expected_periods:
        if any(markers[period, t] != ["Half Start", "Half End"] for t in teams):
            return "partial"
    return "bounded"


def _summary(team, rows, names, coverage):
    totals, missing, staff = Counter(), Counter(), Counter()
    players = defaultdict(Counter)
    for row in rows:
        for metric, pid in row["credits"].items():
            if row["staff"] is not None and metric != "fouls_committed":
                staff[metric] += 1
                continue
            totals[metric] += 1
            if pid is None:
                missing[metric] += 1
            else:
                players[pid][metric] += 1

    def counts(counter):
        absent = 0 if coverage == "bounded" else None
        return {key: counter.get(key, absent) for key in METRICS}

    return dict(team_id=team.team_id, name=team.name,
                counts=dict(counts(totals), corners_awarded=None),
                unattributed=dict(missing), staff_sanctions=dict(staff),
                players=[dict(player_id=pid, name=names[pid], counts=counts(players[pid]))
                         for pid in sorted(names)])


def analyze_events(result: MatchResult, events) -> dict:
    """Use the ordered snapshot returned by loader.load_match_with_events."""
    synthetic = result.competition == "Synthetic demo"
    if not synthetic and LEAGUES.get(result.competition_id) != result.competition:
        raise MatchDataError("Event reports require a supported Big Five league or Synthetic demo")
    if len(events) != result.total_events:
        raise MatchDataError("Event snapshot length differs from match")
    teams = (result.home, result.away)
    names = {team.team_id: {} for team in teams}
    seen, rows = set(), []
    for index, event in enumerate(events):
        try:
            period = event["period"]
            if type(period) is not int or period not in range(1, 6):
                raise MatchDataError("Invalid period")
            if period == SHOOTOUT_PERIOD:
                continue
            eid, kind = event["id"], _name(event["type"])
            if not isinstance(eid, str) or not eid.strip() or eid in seen or not kind:
                raise MatchDataError("Invalid type or missing/duplicate event ID")
            seen.add(eid)
            tid = _id(event.get("team"))
            if tid is not None and tid not in names:
                raise MatchDataError("Unknown team")
            row = _record(event, kind, tid)
            if row:
                if tid is None:
                    raise MatchDataError("Missing team")
                rows.append(row)
            if tid is not None:
                people = [event.get("player")]
                if kind == "Substitution":
                    people.append(event.get("substitution", {}).get("replacement"))
                if kind == "Pass" and row and "offsides" in row["credits"]:
                    people.append(event["pass"].get("recipient"))
                if kind == "Starting XI":
                    people.extend(p.get("player") for p in event["tactics"]["lineup"])
                for person in people:
                    pid = _id(person)
                    if pid is not None and not names[tid].get(pid):
                        names[tid][pid] = _name(person)
        except (AttributeError, KeyError, TypeError, MatchDataError) as exc:
            raise MatchDataError(f"Football event at index {index}: {exc}") from exc

    _linked_evidence(rows)
    coverage = _coverage([e for e in events if e["period"] != SHOOTOUT_PERIOD], names)
    return dict(events_schema_version="1.0.0", provider="StatsBomb Open Data",
                synthetic=synthetic, competition_id=result.competition_id,
                competition=result.competition, season_id=result.season_id, season=result.season,
                match_id=result.match_id, coverage=coverage, source_events=len(events),
                shootout_events=result.shootout_events, events=rows,
                teams=[_summary(t, [r for r in rows if r["team_id"] == t.team_id],
                                names[t.team_id], coverage) for t in teams])


def write_events_json(report, path):
    _write_document(report, path)
