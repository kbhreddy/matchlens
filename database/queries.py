"""Read-only queries for the API. Standard library only; every value is bound.

SQL text is assembled only from constants in this module. Functions return plain
dictionaries, or None when the requested record does not exist. NULL and None
always mean unknown.
"""

from collections import Counter
from typing import Any

from football_events import METRICS, RESTARTS
from models import TeamResult, match_warnings
from passing import PassRecord, _team_report

# Coverage values under which recorded counts may be reported at all.
RECORDED = ("bounded", "partial")
COORDINATES = "statsbomb_120x80 (attacking left to right)"
# A player's mean pass position is shown only from this many located passes.
MIN_LOCATED = 3

# Everyone who appears for a team in a match. Event roles cover periods 1-4 only,
# matching the Python analysis; a shootout-only appearance does not add a player.
APPEARANCES = """(
    SELECT match_id, team_id, player_id FROM lineups
    UNION ALL
    SELECT match_id, team_id, player_id FROM events WHERE period <= 4
    UNION ALL
    SELECT e.match_id, e.team_id, s.player_on_id FROM substitutions s
        JOIN events e ON e.id = s.event_id WHERE e.period <= 4
    UNION ALL
    SELECT e.match_id, e.team_id, c.player_id FROM event_credits c
        JOIN events e ON e.id = c.event_id WHERE e.period <= 4
    UNION ALL
    SELECT e.match_id, e.team_id, p.recipient_id FROM passes p
        JOIN events e ON e.id = p.event_id WHERE e.period <= 4 AND p.outcome = 'Pass Offside'
) AS appearance"""

MATCH_COLUMNS = """m.id, src.key AS source, m.source_ref, src.is_synthetic AS synthetic,
    m.match_date, c.id AS competition_id, c.name AS competition_name,
    s.id AS season_id, s.name AS season_name, h.id AS home_id, h.name AS home_name,
    a.id AS away_id, a.name AS away_name, m.home_score, m.away_score,
    m.event_coverage, m.lineup_coverage,
    EXISTS (SELECT 1 FROM tracking_sequences t WHERE t.match_id = m.id) AS has_tracking,
    src.attribution, m.source_event_count, m.shootout_events, m.imported_at"""
MATCH_SOURCE = """matches m
    JOIN sources src ON src.id = m.source_id
    JOIN seasons s ON s.id = m.season_id
    JOIN competitions c ON c.id = s.competition_id
    JOIN teams h ON h.id = m.home_team_id
    JOIN teams a ON a.id = m.away_team_id"""


def _rows(conn, sql, parameters=()):
    return [dict(row) for row in conn.execute(sql, parameters)]


def _page(conn, columns, source, filters, order, limit, offset):
    """filters is a list of (clause, parameters); a None value disables a filter."""
    used = [(clause, values) for clause, values in filters
            if not any(value is None for value in values)]
    where = " WHERE " + " AND ".join(clause for clause, _ in used) if used else ""
    parameters = [value for _, values in used for value in values]
    total = conn.execute(f"SELECT count(*) FROM {source}{where}", parameters).fetchone()[0]
    items = _rows(conn, f"SELECT {columns} FROM {source}{where} ORDER BY {order} "
                        "LIMIT ? OFFSET ?", [*parameters, limit, offset])
    return dict(items=items, total=total, limit=limit, offset=offset)


def _pattern(text):
    """A contains-pattern in which the user's wildcards are literal characters."""
    if text is None:
        return None
    return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _one(conn, columns, source, key, record_id):
    rows = _rows(conn, f"SELECT {columns} FROM {source} WHERE {key} = ?", (record_id,))
    return rows[0] if rows else None


# Catalogue

def competitions(conn, *, limit, offset):
    return _page(conn, "c.id, c.name, c.country, src.key AS source, c.source_ref, "
                       "src.is_synthetic AS synthetic",
                 "competitions c JOIN sources src ON src.id = c.source_id", [],
                 "c.name, c.id", limit, offset)


def seasons(conn, *, competition_id, limit, offset):
    return _page(conn, "s.id, s.competition_id, s.name, src.key AS source, s.source_ref, "
                       "src.is_synthetic AS synthetic",
                 "seasons s JOIN competitions c ON c.id = s.competition_id "
                 "JOIN sources src ON src.id = c.source_id",
                 [("s.competition_id = ?", [competition_id])],
                 "s.competition_id, s.name, s.id", limit, offset)


def _match_item(row):
    return dict(
        id=row["id"], source=row["source"], source_ref=row["source_ref"],
        synthetic=row["synthetic"], match_date=row["match_date"],
        competition=dict(id=row["competition_id"], name=row["competition_name"]),
        season=dict(id=row["season_id"], name=row["season_name"]),
        home_team=dict(id=row["home_id"], name=row["home_name"]),
        away_team=dict(id=row["away_id"], name=row["away_name"]),
        home_score=row["home_score"], away_score=row["away_score"],
        event_coverage=row["event_coverage"], lineup_coverage=row["lineup_coverage"],
        has_tracking=row["has_tracking"],
    )


def matches(conn, *, competition_id, season_id, team_id, date_from, date_to, synthetic,
            has_tracking, limit, offset):
    tracked = "EXISTS (SELECT 1 FROM tracking_sequences t WHERE t.match_id = m.id) = ?"
    page = _page(conn, MATCH_COLUMNS, MATCH_SOURCE, [
        ("c.id = ?", [competition_id]),
        ("m.season_id = ?", [season_id]),
        ("? IN (m.home_team_id, m.away_team_id)", [team_id]),
        ("m.match_date >= ?", [date_from]),
        ("m.match_date <= ?", [date_to]),
        ("src.is_synthetic = ?", [synthetic]),
        (tracked, [has_tracking]),
    ], "m.match_date, m.id", limit, offset)
    page["items"] = [_match_item(row) for row in page["items"]]
    return page


def _match_row(conn, match_id):
    return _one(conn, MATCH_COLUMNS, MATCH_SOURCE, "m.id", match_id)


def _identity(row):
    """Provenance repeated on every per-match response."""
    return dict(match_id=row["id"], source=row["source"], source_ref=row["source_ref"],
                synthetic=row["synthetic"])


def match_identity(conn, match_id):
    row = _match_row(conn, match_id)
    return None if row is None else _identity(row)


def tracking_sequences(conn, match_id):
    return _rows(conn, "SELECT adapter, period, sample_rate_hz, duration_us, location, checksum "
                       "FROM tracking_sequences WHERE match_id = ? ORDER BY period", (match_id,))


def sequence_summary(row, synthetic):
    return dict(period=row["period"], duration_seconds=row["duration_us"] / 1_000_000,
                sample_rate_hz=row["sample_rate_hz"],
                synthetic=bool(synthetic) or row["adapter"] == "synthetic_json")


def match(conn, match_id):
    row = _match_row(conn, match_id)
    if row is None:
        return None
    return dict(_match_item(row),
                **{key: row[key] for key in ("attribution", "source_event_count",
                                             "shootout_events", "imported_at")},
                tracking=[sequence_summary(sequence, row["synthetic"])
                          for sequence in tracking_sequences(conn, match_id)])


TEAM_COLUMNS = ("t.id, t.name, src.key AS source, t.source_ref, "
                "src.is_synthetic AS synthetic")
TEAM_SOURCE = "teams t JOIN sources src ON src.id = t.source_id"
PLAYER_COLUMNS = ("p.id, p.name, src.key AS source, p.source_ref, "
                  "src.is_synthetic AS synthetic")
PLAYER_SOURCE = "players p JOIN sources src ON src.id = p.source_id"


def teams(conn, *, q, competition_id, limit, offset):
    played = ("t.id IN (SELECT m.home_team_id FROM matches m JOIN seasons s "
              "ON s.id = m.season_id WHERE s.competition_id = ? "
              "UNION SELECT m.away_team_id FROM matches m JOIN seasons s "
              "ON s.id = m.season_id WHERE s.competition_id = ?)")
    return _page(conn, TEAM_COLUMNS, TEAM_SOURCE, [
        ("t.name LIKE ? ESCAPE '\\'", [_pattern(q)]),
        (played, [competition_id, competition_id]),
    ], "t.name, t.id", limit, offset)


def team(conn, team_id):
    row = _one(conn, TEAM_COLUMNS, TEAM_SOURCE, "t.id", team_id)
    if row is None:
        return None
    row["match_count"] = conn.execute(
        "SELECT count(*) FROM matches WHERE ? IN (home_team_id, away_team_id)",
        (team_id,)).fetchone()[0]
    row["competitions"] = _rows(conn, """SELECT DISTINCT c.id, c.name FROM matches m
        JOIN seasons s ON s.id = m.season_id JOIN competitions c ON c.id = s.competition_id
        WHERE ? IN (m.home_team_id, m.away_team_id) ORDER BY c.name, c.id""", (team_id,))
    return row


def players(conn, *, q, team_id, limit, offset):
    return _page(conn, PLAYER_COLUMNS, PLAYER_SOURCE, [
        ("p.name LIKE ? ESCAPE '\\'", [_pattern(q)]),
        (f"p.id IN (SELECT player_id FROM {APPEARANCES} WHERE team_id = ?)", [team_id]),
    ], "p.name IS NULL, p.name, p.id", limit, offset)


def player(conn, player_id):
    row = _one(conn, PLAYER_COLUMNS, PLAYER_SOURCE, "p.id", player_id)
    if row is None:
        return None
    row["match_count"] = conn.execute(
        f"SELECT count(DISTINCT match_id) FROM {APPEARANCES} WHERE player_id = ?",
        (player_id,)).fetchone()[0]
    row["teams"] = _rows(conn, f"""SELECT id, name FROM teams WHERE id IN
        (SELECT team_id FROM {APPEARANCES} WHERE player_id = ?) ORDER BY name, id""",
        (player_id,))
    return row


# One match

SIDES = ("home", "away")


def lineups(conn, match_id):
    row = _match_row(conn, match_id)
    if row is None:
        return None
    entries = _rows(conn, """SELECT l.team_id, p.id AS player_id, p.source_ref, p.name,
            l.nickname, l.shirt_number, l.position, l.starter
        FROM lineups l JOIN players p ON p.id = l.player_id WHERE l.match_id = ?
        ORDER BY l.starter DESC, l.shirt_number IS NULL, l.shirt_number, p.id""", (match_id,))
    return dict(_identity(row), lineup_coverage=row["lineup_coverage"], teams=[
        dict(team_id=row[f"{side}_id"], name=row[f"{side}_name"], side=side,
             players=[entry for entry in entries if entry["team_id"] == row[f"{side}_id"]])
        for side in SIDES])


EVENT_COLUMNS = """e.id, e.source_ref, e.sequence, e.source_index, e.period, e.minute,
    e.second, e.clock, e.team_id, t.name AS team_name, e.player_id, p.name AS player_name,
    e.type, e.subtype, e.outcome, e.x, e.y,
    shot.event_id AS shot_id, shot.outcome AS shot_outcome, shot.xg, shot.on_target,
    pass.event_id AS pass_id, pass.recipient_id, receiver.name AS recipient_name,
    pass.outcome AS pass_outcome, pass.completed, pass.end_x, pass.end_y,
    pass.goal_assist, pass.shot_assist,
    sub.event_id AS sub_id, sub.player_on_id, incoming.name AS player_on_name,
    card.event_id AS card_id, card.card, card.staff_ref, card.staff_name, card.duplicate_of"""
EVENT_SOURCE = """events e
    LEFT JOIN teams t ON t.id = e.team_id
    LEFT JOIN players p ON p.id = e.player_id
    LEFT JOIN shots shot ON shot.event_id = e.id
    LEFT JOIN passes pass ON pass.event_id = e.id
    LEFT JOIN players receiver ON receiver.id = pass.recipient_id
    LEFT JOIN substitutions sub ON sub.event_id = e.id
    LEFT JOIN players incoming ON incoming.id = sub.player_on_id
    LEFT JOIN cards card ON card.event_id = e.id"""


def _named(record_id, name):
    return None if record_id is None else dict(id=record_id, name=name)


def _event_item(row):
    item = {key: row[key] for key in (
        "id", "source_ref", "sequence", "source_index", "period", "minute", "second",
        "clock", "type", "subtype", "outcome", "x", "y")}
    item["team"] = _named(row["team_id"], row["team_name"])
    item["player"] = _named(row["player_id"], row["player_name"])
    item["shot"] = None if row["shot_id"] is None else dict(
        outcome=row["shot_outcome"], xg=row["xg"], on_target=row["on_target"])
    item["pass"] = None if row["pass_id"] is None else dict(
        recipient=_named(row["recipient_id"], row["recipient_name"]),
        outcome=row["pass_outcome"],
        **{key: row[key] for key in ("completed", "end_x", "end_y", "goal_assist",
                                     "shot_assist")})
    item["substitution"] = None if row["sub_id"] is None else dict(
        player_on=_named(row["player_on_id"], row["player_on_name"]))
    item["card"] = None if row["card_id"] is None else {
        key: row[key] for key in ("card", "staff_ref", "staff_name", "duplicate_of")}
    return item


def events(conn, match_id, *, type, team_id, player_id, period, limit, offset):
    row = _match_row(conn, match_id)
    if row is None:
        return None
    page = _page(conn, EVENT_COLUMNS, EVENT_SOURCE, [
        ("e.match_id = ?", [match_id]),
        ("e.type = ?", [type]),
        ("e.team_id = ?", [team_id]),
        ("e.player_id = ?", [player_id]),
        ("e.period = ?", [period]),
    ], "e.sequence", limit, offset)
    page["items"] = [_event_item(item) for item in page["items"]]
    return dict(_identity(row), event_coverage=row["event_coverage"],
                coordinate_system=COORDINATES, **page)


# Statistics

def _reporter(coverage):
    """Apply the coverage rule to one recorded count."""
    if coverage == "bounded":
        return lambda recorded: recorded
    if coverage == "partial":
        return lambda recorded: recorded or None
    return lambda recorded: None


type Recorded = tuple[list[dict], list[dict], list[dict]]  # shots, passes, credits


def _matching(recorded: Recorded, key: str, value: int) -> Recorded:
    shots, passes, credits = ([row for row in rows if row[key] == value] for rows in recorded)
    return shots, passes, credits


def _pass_figures(summary, report):
    """Apply the coverage rule to one passing summary."""
    completed, incomplete = report(summary["completed"]), report(summary["incomplete"])
    return dict(
        attempts=report(summary["attempts"]), completed=completed, incomplete=incomplete,
        unknown=report(summary["unknown"]),
        # A ratio implies both sides of the split, so both must be known.
        accuracy=summary["accuracy"] if None not in (completed, incomplete) else None)


def _line(shots, passes, credits, report) -> dict[str, Any]:
    """Statistics for one team or player from its recorded rows."""
    xg, known = 0.0, 0
    for shot in shots:
        if shot["xg"] is not None:
            xg += shot["xg"]  # added in event order, as analysis.py does
            known += 1
    completed = sum(row["completed"] == 1 for row in passes)
    unknown = sum(row["completed"] is None for row in passes)
    denominator = len(passes) - unknown
    counted = Counter(row["metric"] for row in credits if not row["is_staff"])
    return dict(
        shots=report(len(shots)),
        shot_goals=report(sum(shot["outcome"] == "Goal" for shot in shots)),
        xg=None if report(len(shots)) is None or (shots and not known) else xg,
        missing_xg=report(len(shots) - known),
        shots_on_target=report(sum(shot["on_target"] == 1 for shot in shots)),
        unknown_shot_outcomes=report(sum(shot["on_target"] is None for shot in shots)),
        passes=_pass_figures(dict(
            attempts=len(passes), completed=completed, incomplete=denominator - completed,
            unknown=unknown, accuracy=completed / denominator if denominator else None), report),
        assists=report(sum(row["goal_assist"] == 1 for row in passes)),
        shot_assists=report(sum(row["shot_assist"] == 1 for row in passes)),
        counts={metric: report(counted[metric]) for metric in METRICS},
    )


def _warnings(row, coverage, shots):
    """The analysis warnings, only where there is shot data to compare."""
    if coverage != "bounded" and not (coverage == "partial" and shots):
        return []
    teams = []
    for side in SIDES:
        own = [shot for shot in shots if shot["team_id"] == row[f"{side}_id"]]
        teams.append(TeamResult(
            row[f"{side}_id"], row[f"{side}_name"], row[f"{side}_score"], len(own),
            sum(shot["outcome"] == "Goal" for shot in own),
            sum((shot["xg"] for shot in own if shot["xg"] is not None), 0.0),
            sum(shot["xg"] is None for shot in own)))
    if any(team.official_goals is None for team in teams):
        return [f"{team.name}: {team.coverage_warning}" for team in teams
                if team.coverage_warning]
    return list(match_warnings(*teams))


def stats(conn, match_id):
    row = _match_row(conn, match_id)
    if row is None:
        return None
    coverage = row["event_coverage"]
    shots, passes, credits = [], [], []
    if coverage in RECORDED:
        def recorded(columns, table):
            return _rows(conn, f"SELECT e.team_id, {columns} FROM {table} "
                               "JOIN events e ON e.id = r.event_id "
                               "WHERE e.match_id = ? AND e.period <= 4 ORDER BY e.sequence",
                         (match_id,))

        shots = recorded("e.player_id, r.outcome, r.xg, r.on_target", "shots r")
        passes = recorded("e.player_id, r.completed, r.goal_assist, r.shot_assist", "passes r")
        credits = recorded("r.player_id, r.metric, r.is_staff", "event_credits r")
    squad = _rows(conn, f"""SELECT DISTINCT appearance.team_id, p.id AS player_id,
            p.source_ref, p.name, l.nickname, l.shirt_number
        FROM {APPEARANCES} JOIN players p ON p.id = appearance.player_id
        LEFT JOIN lineups l ON l.match_id = appearance.match_id
            AND l.team_id = appearance.team_id AND l.player_id = appearance.player_id
        WHERE appearance.match_id = ? ORDER BY p.id""", (match_id,))
    report = _reporter(coverage)

    teams = []
    for side in SIDES:
        team_id = row[f"{side}_id"]
        own = _matching((shots, passes, credits), "team_id", team_id)
        own_credits = own[2]
        line = _line(*own, report)
        line["counts"]["corners_awarded"] = None  # the event data does not record awards
        players = []
        for person in (p for p in squad if p["team_id"] == team_id):
            theirs = _matching(own, "player_id", person["player_id"])
            players.append(dict(
                {key: person[key] for key in
                 ("player_id", "source_ref", "name", "nickname", "shirt_number")},
                **_line(*theirs, report)))
        teams.append(dict(
            team_id=team_id, name=row[f"{side}_name"], side=side,
            official_goals=row[f"{side}_score"], **line,
            unattributed=dict(Counter(
                c["metric"] for c in own_credits
                if not c["is_staff"] and c["player_id"] is None))
            if coverage in RECORDED else None,
            staff_sanctions=dict(Counter(c["metric"] for c in own_credits if c["is_staff"]))
            if coverage in RECORDED else None,
            players=players))
    return dict(_identity(row), event_coverage=coverage,
                warnings=_warnings(row, coverage, shots), teams=teams)


# Passing network

def _location(x, y):
    return None if x is None or y is None else (x, y)


def _network(team, records, names, lineup, restarts, report):
    """passing.py decides edges, totals and accuracy; this adds coverage and positions."""
    reduced: dict[str, Any] = _team_report(team, records, names)

    players = []
    for player in reduced["players"]:
        pid = player["player_id"]
        entry = lineup.get((team.team_id, pid), {})
        # Set pieces would drag takers to the flags and touchlines, so they do not place nodes.
        starts = [r.start for r in records
                  if r.player_id == pid and r.start and r.event_id not in restarts]
        x, y = ((sum(axis) / len(starts) for axis in zip(*starts, strict=True))
                if len(starts) >= MIN_LOCATED else (None, None))
        players.append(dict(
            player_id=pid, name=player["name"], nickname=entry.get("nickname"),
            shirt_number=entry.get("shirt_number"), position=entry.get("position"),
            starter=entry.get("starter"),
            **_pass_figures(player, report),
            received=report(sum(r.completed is True and r.player_id is not None
                                and r.recipient_id == pid != r.player_id for r in records)),
            x=x, y=y, located=len(starts)))

    return dict(
        team_id=team.team_id, name=team.name, **_pass_figures(reduced, report),
        network_passes=report(reduced["network_passes"]),
        unlinked=report(reduced["completed"] - reduced["network_passes"]),
        unmapped=report(reduced["unmapped"]), unattributed=report(reduced["unattributed"]),
        players=players, edges=reduced["edges"])


def passing(conn, match_id, *, period, minute_from, minute_to):
    row = _match_row(conn, match_id)
    if row is None:
        return None
    coverage = row["event_coverage"]
    rows = [] if coverage not in RECORDED else _rows(conn, """SELECT e.source_ref, e.team_id,
            e.period, e.minute, e.player_id, p.name AS player_name, r.recipient_id, e.subtype,
            receiver.name AS recipient_name, r.outcome, r.completed, e.x, e.y, r.end_x, r.end_y
        FROM passes r JOIN events e ON e.id = r.event_id
        LEFT JOIN players p ON p.id = e.player_id
        LEFT JOIN players receiver ON receiver.id = r.recipient_id
        WHERE e.match_id = ? AND e.period <= 4 ORDER BY e.sequence""", (match_id,))

    selected = [r for r in rows if period is None or r["period"] == period]
    untimed = 0
    if (minute_from, minute_to) != (None, None):
        timed = [r for r in selected if r["minute"] is not None]
        untimed = len(selected) - len(timed)
        selected = [r for r in timed
                    if (minute_from is None or r["minute"] >= minute_from)
                    and (minute_to is None or r["minute"] <= minute_to)]

    names = {r["player_id"]: r["player_name"] for r in selected}
    names.update((r["recipient_id"], r["recipient_name"]) for r in selected)
    records = [PassRecord(
        r["source_ref"], r["team_id"], r["period"], r["minute"], r["player_id"],
        r["recipient_id"], r["outcome"],
        None if r["completed"] is None else bool(r["completed"]),
        _location(r["x"], r["y"]), _location(r["end_x"], r["end_y"])) for r in selected]
    lineup = {(entry["team_id"], entry["player_id"]): entry for entry in _rows(conn,
              """SELECT team_id, player_id, nickname, shirt_number, position, starter
                 FROM lineups WHERE match_id = ?""", (match_id,))}

    restarts = {r["source_ref"] for r in selected if r["subtype"] in RESTARTS}
    teams = []
    for side in SIDES if coverage in RECORDED else ():
        team = TeamResult(row[f"{side}_id"], row[f"{side}_name"], row[f"{side}_score"],
                          0, 0, 0.0, 0)  # the reducer reads only the id and name
        own = [record for record in records if record.team_id == team.team_id]
        network = _network(team, own, names, lineup, restarts, _reporter(coverage))
        teams.append(dict(network, side=side))

    return dict(
        _identity(row), event_coverage=coverage, coordinate_system=COORDINATES,
        periods=sorted({r["period"] for r in rows}),
        max_minute=max((r["minute"] for r in rows if r["minute"] is not None), default=None),
        min_located=MIN_LOCATED, untimed=untimed, teams=teams)
