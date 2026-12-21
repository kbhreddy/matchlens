"""Pure StatsBomb event analysis. No file access or console output."""

from models import MatchDataError, MatchResult, Shot, TeamResult

SHOOTOUT_PERIOD = 5


def _integer(value):
    if type(value) is not int or value < 0:
        raise MatchDataError(f"Expected a nonnegative integer, got {value!r}")
    return value


def _text(value):
    if not isinstance(value, str) or not value.strip():
        raise MatchDataError(f"Expected nonempty text, got {value!r}")
    return value


def _shot_values(event):
    data = event["shot"]
    xg = data.get("statsbomb_xg")
    if xg is not None and (type(xg) not in (int, float) or not 0 <= xg <= 1):
        raise MatchDataError(f"Invalid xG: {xg!r}")
    return _text(data["outcome"]["name"]), xg


def _empty_totals():
    return dict(shots=0, goals=0, xg=0.0, missing_xg=0)


def _count(team, outcome, xg):
    team["shots"] += 1
    team["goals"] += int(outcome == "Goal")
    if xg is None:
        team["missing_xg"] += 1
    else:
        team["xg"] += xg


def summarize_shots(events, team_names):
    """V1 compatibility for callers with name-only events."""
    stats = {name: _empty_totals() for name in team_names}
    for event in events:
        if event["period"] != SHOOTOUT_PERIOD and event["type"]["name"] == "Shot":
            _count(stats[event["team"]["name"]], *_shot_values(event))
    return stats


def _read_shot(event, period, index):
    outcome, xg = _shot_values(event)
    location = event.get("location")
    if location is not None:
        if not isinstance(location, list) or len(location) != 2 or any(
            type(v) not in (int, float) or not 0 <= v <= limit
            for v, limit in zip(location, (120, 80))
        ):
            raise MatchDataError(f"Invalid shot location: {location!r}")
        location = tuple(location)
    player_id = (event.get("player") or {}).get("id")
    minute = event.get("minute")
    source_index = event.get("index")
    second = event.get("second")
    player_name = (event.get("player") or {}).get("name")
    return Shot(
        _text(event["id"]), _integer(event["team"]["id"]), period, outcome, xg,
        _integer(player_id) if player_id is not None else None,
        _integer(minute) if minute is not None else None, location,
        source_index if type(source_index) is int and source_index >= 0 else index,
        second if type(second) is int and 0 <= second < 60 else None,
        player_name if isinstance(player_name, str) else None,
    )


def _team(match, side):
    key = f"{side}_team"
    team = match[key]
    return (_integer(team[key + "_id"]), _text(team[key + "_name"]),
            _integer(match[side + "_score"]))


def analyze_match(match, events):
    """Analyze one match dictionary and its ordered list of source events."""
    try:
        competition = match["competition"]
        season = match["season"]
        identity = dict(
            competition_id=_integer(competition["competition_id"]),
            season_id=_integer(season["season_id"]),
            match_id=_integer(match["match_id"]),
            competition=_text(competition["competition_name"]),
            season=_text(season["season_name"]),
            date=_text(match["match_date"]),
        )
        teams = [_team(match, side) for side in ("home", "away")]
    except (KeyError, TypeError, MatchDataError) as exc:
        raise MatchDataError(f"Invalid match metadata: {exc}") from exc

    totals = {team_id: _empty_totals() for team_id, _, _ in teams}
    if len(totals) != 2:
        raise MatchDataError("Home and away team IDs must differ")
    if not isinstance(events, list):
        raise MatchDataError("Expected an event list")

    shots = []
    seen = set()
    excluded = 0
    for index, event in enumerate(events):
        try:
            period = _integer(event["period"])
            if not 1 <= period <= SHOOTOUT_PERIOD:
                raise MatchDataError(f"Invalid period {period}")
            if period == SHOOTOUT_PERIOD:
                excluded += 1
                continue
            if _text(event["type"]["name"]) != "Shot":
                continue
            shot = _read_shot(event, period, index)
            if shot.team_id not in totals:
                raise MatchDataError(f"Unknown team ID {shot.team_id}")
            if shot.event_id in seen:
                raise MatchDataError(f"Duplicate shot ID {shot.event_id}")
            seen.add(shot.event_id)
            shots.append(shot)
            _count(totals[shot.team_id], shot.outcome, shot.xg)
        except (KeyError, TypeError, AttributeError, MatchDataError) as exc:
            raise MatchDataError(f"Event at index {index}: {exc}") from exc

    home, away = [TeamResult(i, name, score, **totals[i]) for i, name, score in teams]
    return MatchResult(**identity, home=home, away=away, total_events=len(events),
                       shootout_events=excluded, shots=tuple(shots))
