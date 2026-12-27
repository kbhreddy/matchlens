"""Repeatable imports of already-validated evidence. No football rule is re-implemented.

Every import is one transaction and returns "inserted", "updated" or "unchanged".
"""

import json
import os
import sqlite3
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime
from hashlib import file_digest, sha256
from pathlib import Path
from xml.etree import ElementTree as ET

from football_events import _id, _name, analyze_events
from loader import find_match, load_json, load_match_with_events
from passing import _point, analyze_passes
from shots import on_target
from tracking import idsse
from tracking.loader import load_synthetic

from .connection import transaction

# Change this whenever the stored form of an unchanged input would change.
IMPORTER_VERSION = "1"

# key -> (name, is_synthetic, attribution)
SOURCES = {
    "statsbomb": ("StatsBomb Open Data", 0,
                  "Data provided by StatsBomb (Hudl StatsBomb) Open Data. Published analysis "
                  "must credit StatsBomb with its logo; the data may not be redistributed."),
    "dfl-idsse": ("DFL/IDSSE v1", 0,
                  "DFL and Bassek et al. (2025), https://doi.org/10.1038/s41597-025-04505-y, "
                  "CC BY 4.0. Metadata imported; positions clipped and converted on display."),
    "synthetic": ("MatchLens synthetic demo", 1,
                  "Synthetic demonstration data. It does not describe a real match."),
}

DFL_FIXTURE = "tracking/J03WMX"
SYNTHETIC_TRACKING = "examples/tracking/demo.json"


class ImportDataError(ValueError):
    """The input was rejected and nothing was written."""


@contextmanager
def _rejecting(base):
    """Turn any input failure into ImportDataError without local directory names."""
    try:
        yield
    except ImportDataError:
        raise
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError,
            OSError, ET.ParseError, sqlite3.IntegrityError) as exc:
        message = " ".join(str(exc).split())
        if isinstance(exc, KeyError):
            message = f"Missing field: {message}"
        for root in (str(Path(base)), str(Path(base).resolve())):
            if os.path.isabs(root):
                message = message.replace(root + os.sep, "").replace(root, ".")
        raise ImportDataError(message) from exc


def _require(condition, message):
    if not condition:
        raise ImportDataError(message)


def _hash(*parts):
    text = json.dumps(parts, sort_keys=True, separators=(",", ":"))
    return sha256(text.encode()).hexdigest()


def _count(value):
    return value if type(value) is int and value >= 0 else None


def _insert(conn, table, values):
    columns, marks = ", ".join(values), ", ".join("?" * len(values))
    return conn.execute(f"INSERT INTO {table} ({columns}) VALUES ({marks})",
                        tuple(values.values())).lastrowid


def _upsert(conn, table, keys, values):
    """Insert or refresh a reference row and return its id. NULL never replaces a value."""
    row = keys | values
    updates = ", ".join(f"{c} = coalesce(excluded.{c}, {table}.{c})" for c in values)
    conn.execute(f"INSERT INTO {table} ({', '.join(row)}) VALUES ({', '.join('?' * len(row))}) "
                 f"ON CONFLICT ({', '.join(keys)}) DO UPDATE SET {updates}", tuple(row.values()))
    where = " AND ".join(f"{c} = ?" for c in keys)
    return conn.execute(f"SELECT id FROM {table} WHERE {where}", tuple(keys.values())).fetchone()[0]


def _save_match(conn, source_key, source_ref, *, content_hash, competition, season, teams,
                players, columns, write_children):
    """Write one match and everything it owns, or nothing when the input is unchanged.

    competition is (ref, name, country); season is (ref, name); teams is home then
    away as (ref, name); players maps ref to name or None.
    """
    with transaction(conn):
        existing = conn.execute(
            "SELECT m.id, m.content_hash FROM matches m JOIN sources s ON s.id = m.source_id "
            "WHERE s.key = ? AND m.source_ref = ?", (source_key, source_ref)).fetchone()
        if existing and existing[1] == content_hash:
            return "unchanged"

        name, synthetic, attribution = SOURCES[source_key]
        source_id = _upsert(conn, "sources", {"key": source_key},
                            dict(name=name, is_synthetic=synthetic, attribution=attribution))
        ref, name, country = competition
        competition_id = _upsert(conn, "competitions", dict(source_id=source_id, source_ref=ref),
                                 dict(name=name, country=country))
        ref, name = season
        season_id = _upsert(conn, "seasons",
                            dict(competition_id=competition_id, source_ref=ref), dict(name=name))
        team_ids = {}
        for ref, name in teams:
            stored = conn.execute("SELECT name FROM teams WHERE source_id = ? AND source_ref = ?",
                                  (source_id, ref)).fetchone()
            _require(stored is None or stored[0] == name,
                     f"Team identity conflict: team {ref} has a different stored name")
            team_ids[ref] = _upsert(conn, "teams", dict(source_id=source_id, source_ref=ref),
                                    dict(name=name))
        player_ids = {ref: _upsert(conn, "players", dict(source_id=source_id, source_ref=ref),
                                   dict(name=name))
                      for ref, name in players.items()}

        row = dict(columns, season_id=season_id, home_team_id=team_ids[teams[0][0]],
                   away_team_id=team_ids[teams[1][0]], content_hash=content_hash,
                   imported_at=datetime.now(UTC).isoformat())
        if existing:
            match_id = existing[0]
            assignments = ", ".join(f"{column} = ?" for column in row)
            conn.execute(f"UPDATE matches SET {assignments} WHERE id = ?",
                         (*row.values(), match_id))
            # Cascades to every event child. Tracking references are kept.
            conn.execute("DELETE FROM events WHERE match_id = ?", (match_id,))
            conn.execute("DELETE FROM lineups WHERE match_id = ?", (match_id,))
        else:
            match_id = _insert(conn, "matches",
                               dict(row, source_id=source_id, source_ref=source_ref))
        write_children(match_id, team_ids, player_ids)
        if existing:
            _prune(conn)
        return "updated" if existing else "inserted"


# Children before parents. A corrected source may stop naming someone.
_PRUNE = (
    "DELETE FROM players WHERE id NOT IN (SELECT player_id FROM lineups) "
    "AND id NOT IN (SELECT player_id FROM events WHERE player_id IS NOT NULL) "
    "AND id NOT IN (SELECT recipient_id FROM passes WHERE recipient_id IS NOT NULL) "
    "AND id NOT IN (SELECT player_on_id FROM substitutions WHERE player_on_id IS NOT NULL) "
    "AND id NOT IN (SELECT player_id FROM event_credits WHERE player_id IS NOT NULL)",
    "DELETE FROM teams WHERE id NOT IN (SELECT home_team_id FROM matches) "
    "AND id NOT IN (SELECT away_team_id FROM matches)",
    "DELETE FROM seasons WHERE id NOT IN (SELECT season_id FROM matches)",
    "DELETE FROM competitions WHERE id NOT IN (SELECT competition_id FROM seasons)",
)


def _prune(conn):
    for statement in _PRUNE:
        conn.execute(statement)


def _save_tracking(conn, match_id, sequences):
    """Make the match's tracking references equal to `sequences`, keeping row ids."""
    columns = tuple(sequences[0])
    stored = conn.execute(f"SELECT {', '.join(columns)} FROM tracking_sequences "
                          "WHERE match_id = ? ORDER BY period", (match_id,)).fetchall()
    if [tuple(row) for row in stored] == [tuple(s.values()) for s in sequences]:
        return "unchanged"
    periods = [s["period"] for s in sequences]
    conn.execute("DELETE FROM tracking_sequences WHERE match_id = ? AND period NOT IN "
                 f"({', '.join('?' * len(periods))})", (match_id, *periods))
    for sequence in sequences:
        row = dict(sequence, match_id=match_id)
        updates = ", ".join(f"{c} = excluded.{c}" for c in columns if c != "period")
        conn.execute(f"INSERT INTO tracking_sequences ({', '.join(row)}) "
                     f"VALUES ({', '.join('?' * len(row))}) "
                     f"ON CONFLICT (match_id, period) DO UPDATE SET {updates}",
                     tuple(row.values()))
    return "updated" if stored else "inserted"


def _person(players, value):
    """Remember a referenced player, keeping the first recorded name."""
    pid = _id(value)
    if pid is None:
        return None
    ref = str(pid)
    players[ref] = players.get(ref) or _name(value)
    return ref


def _details(event, kind):
    """The provider's nested object for this event type, when there is one."""
    key = kind.lower().rstrip("*").replace(" ", "_").replace("/", "_")
    data = event.get("goalkeeper" if key == "goal_keeper" else key)
    return data if isinstance(data, dict) else {}


@dataclass
class _LineupEntry:
    team: str
    shirt: int | None
    position: str | None
    starter: int
    nickname: str | None = None
    lineup_shirt: int | None = None


def _read_events(events, team_refs):
    """Columns for every source event, plus the players and lineups they name."""
    records, players, lineups, seen = [], {}, {}, set()

    def line_up(ref, team, shirt, position, starter):
        _require(ref not in lineups, f"Player {ref} is listed twice in the lineups")
        lineups[ref] = _LineupEntry(team, shirt, position, starter)

    for sequence, event in enumerate(events):
        eid, kind = event["id"], _name(event["type"])
        _require(isinstance(eid, str) and eid.strip() and eid not in seen and kind,
                 f"Event at index {sequence}: invalid type or missing/duplicate event ID")
        seen.add(eid)
        tid = _id(event.get("team"))
        team = None if tid is None else str(tid)
        _require(team is None or team in team_refs, f"Event at index {sequence}: unknown team")
        data = _details(event, kind)
        player = _person(players, event.get("player"))
        if kind == "Pass":
            _person(players, data.get("recipient"))
            for flag in ("goal_assist", "shot_assist"):
                _require(type(data.get(flag, False)) is bool,
                         f"Event at index {sequence}: invalid {flag} flag")
        elif kind == "Substitution":
            incoming = _person(players, data.get("replacement"))
            if incoming is not None and event["period"] != 5:
                _require(team is not None, f"Event at index {sequence}: missing team")
                line_up(incoming, team, None, None, 0)
        elif kind == "Starting XI":
            _require(team is not None, f"Event at index {sequence}: missing team")
            for entry in event["tactics"]["lineup"]:
                ref = _person(players, entry["player"])
                _require(ref is not None, f"Event at index {sequence}: lineup player has no ID")
                line_up(ref, team, _count(entry.get("jersey_number")),
                        _name(entry.get("position")), 1)
        x, y = _point(event.get("location")) or (None, None)
        clock = event.get("timestamp")
        records.append((dict(
            source_ref=eid, sequence=sequence, source_index=_count(event.get("index")),
            period=event["period"], minute=_count(event.get("minute")),
            second=_count(event.get("second")),
            clock=clock if isinstance(clock, str) else None, type=kind,
            subtype=_name(data.get("type")), outcome=_name(data.get("outcome")), x=x, y=y),
            team, player, data))
    return records, players, lineups


def _enrich_lineups(squads, teams, players, lineups):
    """Only the event feed establishes starters and used substitutes."""
    remaining = dict(teams)
    seen = set()
    _require(isinstance(squads, list) and len(squads) == len(remaining),
             "Expected lineups for both teams")
    for squad in squads:
        team = str(_count(squad["team_id"]))
        _require(team in remaining, "Unknown or duplicate lineup team")
        name = remaining.pop(team)
        _require(squad.get("team_name", name) == name, "Lineup team name conflict")
        _require(isinstance(squad["lineup"], list), "Expected a lineup list")
        for person in squad["lineup"]:
            pid = _count(person["player_id"])
            _require(pid is not None and pid not in seen, "Invalid or duplicate lineup player")
            seen.add(pid)
            ref = str(pid)
            if ref not in lineups:
                continue
            entry = lineups[ref]
            _require(entry.team == team, f"Lineup team conflict for player {ref}")
            full_name = person.get("player_name")
            _require(full_name is None or players[ref] is None or full_name == players[ref],
                     f"Lineup name conflict for player {ref}")
            shirt = person.get("jersey_number")
            if shirt is not None:
                _require(_count(shirt) is not None, f"Invalid shirt number for player {ref}")
                entry.lineup_shirt = shirt
            nickname = person.get("player_nickname")
            if nickname is not None:
                _require(isinstance(nickname, str), f"Invalid nickname for player {ref}")
                entry.nickname = nickname.strip() or None


def _resolve_shirts(lineups):
    """Check every claim before discarding any conflicting number."""
    claims = defaultdict(set)
    for ref, player in lineups.items():
        for number in (player.shirt, player.lineup_shirt):
            if number is not None:
                claims[player.team, number].add(ref)
        if player.shirt is None:
            player.shirt = player.lineup_shirt
        elif player.lineup_shirt not in (None, player.shirt):
            player.shirt = None

    duplicates = False
    for (_, number), refs in claims.items():
        if len(refs) > 1:
            duplicates = True
            for ref in refs:
                if lineups[ref].shirt == number:
                    lineups[ref].shirt = None
    return duplicates


def _lineup_coverage(lineups, team_refs):
    if all(sum(p.team == team and p.starter for p in lineups.values()) == 11
           for team in team_refs):
        return "starters_and_used_substitutes"
    return "partial" if lineups else "unavailable"


def import_statsbomb_match(conn, competition_id, season_id, match_id, data_dir) -> str:
    """Import one StatsBomb-format match, including the synthetic demos."""
    with _rejecting(data_dir):
        result, events = load_match_with_events(competition_id, season_id, match_id, data_dir)
        passes = {p["event_id"]: p for p in analyze_passes(result, events)["passes"]}
        report = analyze_events(result, events)
        shots = {s.event_id: s for s in result.shots}
        rows = {r["event_id"]: r for r in report["events"]}
        match = find_match(
            load_json(Path(data_dir) / "matches" / str(competition_id) / f"{season_id}.json"),
            match_id)
        sides = (result.home, result.away)
        teams = [(str(t.team_id), t.name) for t in sides]
        team_refs = [ref for ref, _ in teams]
        records, players, lineups = _read_events(events, team_refs)
        path = Path(data_dir) / "lineups" / f"{match_id}.json"
        extra = []
        if path.exists():
            squads = load_json(path)
            _enrich_lineups(squads, teams, players, lineups)
            extra.append(squads)
        if _resolve_shirts(lineups):
            # Reimport old duplicate shirts without invalidating clean event-only data.
            extra.append("ambiguous-shirts-v1")
        content_hash = _hash(IMPORTER_VERSION, match, events, *extra)
        for row in rows.values():
            for pid in row["credits"].values():
                if pid is not None:
                    players.setdefault(str(pid), None)

        def write_children(stored_match, team_ids, player_ids):
            def player_id(value):
                return None if value is None else player_ids[str(value)]

            for ref, entry in lineups.items():
                _insert(conn, "lineups", dict(
                    match_id=stored_match, player_id=player_ids[ref], team_id=team_ids[entry.team],
                    nickname=entry.nickname, shirt_number=entry.shirt, position=entry.position,
                    starter=entry.starter))
            for columns, team, player, data in records:
                eid = columns["source_ref"]
                event_id = _insert(conn, "events", dict(
                    columns, match_id=stored_match,
                    team_id=None if team is None else team_ids[team],
                    player_id=player_id(player)))
                if shot := shots.get(eid):
                    target = on_target(shot.outcome)
                    _insert(conn, "shots", dict(
                        event_id=event_id, outcome=shot.outcome, xg=shot.xg,
                        on_target=None if target is None else int(target)))
                if record := passes.get(eid):
                    end_x, end_y = record["end"] or (None, None)
                    completed = record["completed"]
                    _insert(conn, "passes", dict(
                        event_id=event_id, recipient_id=player_id(record["recipient_id"]),
                        outcome=record["outcome"],
                        completed=None if completed is None else int(completed),
                        end_x=end_x, end_y=end_y,
                        goal_assist=int(data.get("goal_assist", False)),
                        shot_assist=int(data.get("shot_assist", False))))
                if row := rows.get(eid):
                    write_evidence(event_id, row, player_id)

        def write_evidence(event_id, row, player_id):
            for metric, pid in row["credits"].items():
                # The same test football_events._summary uses for a staff sanction.
                staff = row["staff"] is not None and metric != "fouls_committed"
                _insert(conn, "event_credits", dict(
                    event_id=event_id, metric=metric, player_id=player_id(pid),
                    is_staff=int(staff)))
            if row["card"] is not None:
                staff = row["staff"] or {}
                _insert(conn, "cards", dict(
                    event_id=event_id, card=row["card"],
                    staff_ref=None if staff.get("id") is None else str(staff["id"]),
                    staff_name=staff.get("name"), duplicate_of=row.get("duplicate_of")))
            if row["type"] == "Substitution":
                _insert(conn, "substitutions", dict(
                    event_id=event_id,
                    player_on_id=player_id(row["credits"].get("substitutes_on"))))

        return _save_match(
            conn, "synthetic" if result.competition == "Synthetic demo" else "statsbomb",
            str(result.match_id), content_hash=content_hash,
            competition=(str(result.competition_id), result.competition,
                         _name({"name": match["competition"].get("country_name")})),
            season=(str(result.season_id), result.season), teams=teams, players=players,
            columns=dict(
                match_date=date.fromisoformat(result.date).isoformat(),
                home_score=result.home.official_goals, away_score=result.away.official_goals,
                event_coverage=report["coverage"],
                lineup_coverage=_lineup_coverage(lineups, team_refs),
                source_event_count=len(events), shootout_events=result.shootout_events),
            write_children=write_children)


def import_dfl_match(conn, data_dir) -> str:
    """Import the verified Köln-Bayern metadata and references to its position file."""
    with _rejecting(data_dir):
        directory = Path(data_dir) / DFL_FIXTURE
        try:
            xml = (directory / "match.xml").read_bytes()
            with (directory / "positions.xml").open("rb") as file:
                positions = file_digest(file, "sha256").hexdigest()
        except OSError as exc:
            raise ImportDataError(
                "Cannot read the J03WMX files. See data/TRACKING.md for setup.") from exc
        _require(sha256(xml).hexdigest() == idsse.METADATA_SHA,
                 "Expected original J03WMX match.xml")
        _require(positions == idsse.POSITIONS_SHA, "Expected original J03WMX positions.xml")

        pitch, names, profiles, _ = idsse._metadata(xml)
        root = ET.fromstring(xml)  # digest-verified above; _metadata checked the fixture
        general = next(root.iter("General")).attrib
        home_score, away_score = (int(v) for v in general["Result"].split(":"))
        squad = []
        for team in root.iter("Team"):
            team_ref = team.attrib["TeamId"]
            for entry in team.findall("Players/Player") if team_ref in names else ():
                starting = entry.get("Starting")
                _require(starting in ("true", "false"), "Missing Starting flag")
                squad.append((profiles[entry.attrib["PersonId"]], team_ref, starting == "true"))

        def write_children(match_id, team_ids, player_ids):
            for profile, team_ref, starter in squad:
                _insert(conn, "lineups", dict(
                    match_id=match_id, player_id=player_ids[profile.player_id],
                    team_id=team_ids[team_ref], shirt_number=int(profile.shirt),
                    position=profile.position_code, starter=int(starter)))
            _save_tracking(conn, match_id, [dict(
                adapter="dfl_idsse", period=period, sample_rate_hz=idsse.RATE,
                frame_count=last - base + 1,
                duration_us=(last - base + 1) * (1_000_000 // idsse.RATE),
                pitch_length=pitch.length, pitch_width=pitch.width, location=DFL_FIXTURE,
                checksum=idsse.POSITIONS_SHA)
                for period, (_, base, last) in idsse.HALVES.items()])

        return _save_match(
            conn, "dfl-idsse", idsse.MATCH,
            content_hash=_hash(IMPORTER_VERSION, idsse.METADATA_SHA, idsse.POSITIONS_SHA,
                               idsse.HALVES),
            competition=("DFL-COM-000001", "Bundesliga", "Germany"),
            season=(general["SeasonId"], general["Season"]), teams=list(names.items()),
            players={p.player_id: p.name for p, _, _ in squad},
            columns=dict(
                match_date=datetime.fromisoformat(general["KickoffTime"]).date().isoformat(),
                home_score=home_score, away_score=away_score, event_coverage="not_imported",
                lineup_coverage="matchday_squad", source_event_count=None, shootout_events=None),
            write_children=write_children)


def import_synthetic_tracking(conn, root) -> str:
    """Link the demo tracking file to the already imported synthetic match 1."""
    with _rejecting(root):
        path = Path(root) / SYNTHETIC_TRACKING
        sequence = load_synthetic(path)
        rate = sequence.sample_rate_hz
        if rate is None:
            raise ImportDataError("Synthetic tracking needs a sample rate")
        checksum = sha256(path.read_bytes()).hexdigest()
        sequences = []
        for period in sorted({f.period for f in sequence.frames}):
            stamps = [f.timestamp_us for f in sequence.frames if f.period == period]
            sequences.append(dict(
                adapter="synthetic_json", period=period, sample_rate_hz=rate,
                frame_count=len(stamps),
                duration_us=stamps[-1] - stamps[0] + round(1_000_000 / rate),
                pitch_length=sequence.pitch.length, pitch_width=sequence.pitch.width,
                location=SYNTHETIC_TRACKING, checksum=checksum))
        with transaction(conn):
            match = conn.execute(
                "SELECT m.id FROM matches m JOIN sources s ON s.id = m.source_id "
                "WHERE s.key = 'synthetic' AND m.source_ref = '1'").fetchone()
            _require(match is not None, "Import synthetic match 1 before its tracking")
            return _save_tracking(conn, match[0], sequences)
