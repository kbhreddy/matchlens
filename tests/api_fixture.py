"""A small synthetic database for API tests, seeded with direct SQL.

Standard library only. It deliberately does not use the importers, so the API is
tested against the schema contract. Every name and number here is invented.
"""

import json
import shutil
from contextlib import closing
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from database import connect, migrate, transaction

DEMO = Path(__file__).resolve().parents[1] / "examples" / "tracking" / "demo.json"
STEP = 40_000


@dataclass
class Fixture:
    project_root: Path
    data_dir: Path
    db_path: Path
    ids: dict  # short name -> database integer id


def insert(conn, table, **values):
    """Table and column names come from this module; values are bound."""
    columns, marks = ", ".join(values), ", ".join("?" * len(values))
    return conn.execute(f"INSERT INTO {table}({columns}) VALUES ({marks})",
                        tuple(values.values())).lastrowid


def gap_tracking():
    """Two periods; period 1 starts at 1 s and has a three-second hole."""
    def frame(number, period, timestamp, gap=False):
        return dict(frame_id=number, timestamp_us=timestamp, period=period,
                    players={"N01": [10 + number / 100, 20]}, ball=[50, 34], gap_before=gap)

    frames = [frame(i, 1, 1_000_000 + i * STEP) for i in range(50)]
    frames += [frame(125 + i, 1, 6_000_000 + i * STEP, i == 0) for i in range(25)]
    frames += [frame(i, 2, i * STEP) for i in range(25)]
    return dict(tracking_version="1.0.0", source="synthetic", sequence_id="gap-test",
                pitch_m=[105, 68], teams=["Northbank FC", "Harbour United"],
                tracks={"N01": "Northbank FC"}, sample_rate_hz=25, frames=frames)


def build(root: Path) -> Fixture:
    project, data = root / "project", root / "private-data"
    tracking = project / "examples" / "tracking"
    tracking.mkdir(parents=True)
    data.mkdir()
    shutil.copyfile(DEMO, tracking / "demo.json")
    (tracking / "gap.json").write_text(json.dumps(gap_tracking()), encoding="utf-8")
    db_path = project / "data" / "local" / "matchlens.db"
    ids = {}
    with closing(connect(db_path)) as conn:
        migrate(conn)
        with transaction(conn):
            _seed(conn, ids, project)
    return Fixture(project, data, db_path, ids)


def _seed(conn, ids, project):
    for name, key, synthetic in (("sb", "statsbomb", 0), ("syn", "synthetic", 1),
                                 ("dfl", "dfl-idsse", 0)):
        ids[name] = insert(conn, "sources", key=key, name=key.title(), is_synthetic=synthetic,
                           attribution=f"{key} attribution")

    for name, source, ref, title, country in (
        ("pl", "sb", "2", "Premier League", "England"),
        ("demo", "syn", "2", "Synthetic demo", None),
        ("bl", "dfl", "DFL-COM-000001", "1. Bundesliga", "Germany"),
    ):
        ids[name] = insert(conn, "competitions", source_id=ids[source], source_ref=ref,
                           name=title, country=country)
    for name, competition, ref, title in (("pl_season", "pl", "27", "2015/2016"),
                                          ("demo_season", "demo", "27", "Synthetic"),
                                          ("bl_season", "bl", "2022", "2022/2023")):
        ids[name] = insert(conn, "seasons", competition_id=ids[competition], source_ref=ref,
                           name=title)

    for name, source, ref, title in (
        ("alpha", "sb", "10", "Alpha"), ("beta", "sb", "11", "Beta"),
        ("north", "syn", "10", "Northbank FC"), ("harbour", "syn", "11", "Harbour United"),
        ("koln", "dfl", "K", "1. FC Köln"), ("bayern", "dfl", "B", "FC Bayern München"),
    ):
        ids[name] = insert(conn, "teams", source_id=ids[source], source_ref=ref, name=title)

    for name, source, ref, title in (
        ("a1", "sb", "101", "Ann Striker"), ("a2", "sb", "102", "Amy Mid"),
        ("a3", "sb", "103", "Ava Sub"), ("a4", "sb", "104", "100% Effort"),
        ("a5", "sb", "105", None), ("b1", "sb", "201", "Bea Keeper"),
        ("b2", "sb", "202", "Bo_Back"), ("s1", "syn", "101", "Syn One"),
    ):
        ids[name] = insert(conn, "players", source_id=ids[source], source_ref=ref, name=title)

    def match(name, source, ref, season, date, home, away, score, coverage, lineup, **extra):
        ids[name] = insert(conn, "matches", source_id=ids[source], source_ref=ref,
                           season_id=ids[season], match_date=date, home_team_id=ids[home],
                           away_team_id=ids[away], home_score=score[0], away_score=score[1],
                           event_coverage=coverage, lineup_coverage=lineup,
                           content_hash="hash-" + name, imported_at="2026-01-01T00:00:00+00:00",
                           **extra)

    match("bounded", "sb", "1", "pl_season", "2015-08-08", "alpha", "beta", (2, 1), "bounded",
          "matchday_squad", source_event_count=12, shootout_events=1)
    match("partial", "sb", "2", "pl_season", "2015-08-15", "beta", "alpha", (1, 0), "partial",
          "partial", source_event_count=4, shootout_events=0)
    match("unavailable", "sb", "3", "pl_season", "2015-08-22", "alpha", "beta", (None, None),
          "unavailable", "unavailable", source_event_count=0, shootout_events=0)
    match("dfl_match", "dfl", "DFL-MAT-J03WMX", "bl_season", "2023-05-27", "koln", "bayern",
          (1, 2), "not_imported", "matchday_squad")
    match("demo_match", "syn", "1", "demo_season", "2024-01-01", "north", "harbour", (0, 0),
          "unavailable", "unavailable")
    match("gap_match", "syn", "2", "demo_season", "2024-01-02", "north", "harbour", (0, 0),
          "not_imported", "unavailable")

    for match_name, player, team, shirt, position, starter in (
        ("bounded", "a1", "alpha", 9, "Center Forward", 1),
        ("bounded", "a2", "alpha", 8, "Center Midfield", 1),
        ("bounded", "b1", "beta", 1, "Goalkeeper", 1),
        ("bounded", "b2", "beta", None, None, 0),
        ("partial", "a1", "alpha", 9, "Center Forward", 1),
        ("partial", "b1", "beta", 1, "Goalkeeper", 1),
        ("partial", "b2", "beta", 2, "Left Back", 1),
    ):
        insert(conn, "lineups", match_id=ids[match_name], player_id=ids[player],
               team_id=ids[team], shirt_number=shirt, position=position, starter=starter)

    def event(match_name, sequence, period, kind, team, player, credits=(), staff=0, **extra):
        event_id = insert(conn, "events", match_id=ids[match_name],
                          source_ref=f"{match_name}-{sequence}", sequence=sequence,
                          source_index=sequence + 1, period=period, minute=sequence,
                          second=0, clock=f"00:{sequence:02}:00.000", team_id=ids[team],
                          player_id=ids[player] if player else None, type=kind, **extra)
        for metric, credited in credits:
            insert(conn, "event_credits", event_id=event_id, metric=metric,
                   player_id=ids[credited] if credited else None, is_staff=staff)
        return event_id

    def shot(event_id, outcome, xg, on_target):
        insert(conn, "shots", event_id=event_id, outcome=outcome, xg=xg, on_target=on_target)

    def pass_(event_id, completed, outcome=None, recipient=None, goal_assist=0):
        insert(conn, "passes", event_id=event_id,
               recipient_id=ids[recipient] if recipient else None,
               outcome=outcome, completed=completed, end_x=100.0, end_y=40.0,
               goal_assist=goal_assist, shot_assist=0)

    m = "bounded"
    # Inserted out of order on purpose: responses must follow sequence, not rowid.
    shot(event(m, 1, 1, "Shot", "alpha", "a1", outcome="Goal", x=108.0, y=40.0), "Goal", 0.5, 1)
    pass_(event(m, 0, 1, "Pass", "alpha", "a2", x=60.0, y=40.0), 1, recipient="a1", goal_assist=1)
    shot(event(m, 2, 1, "Shot", "alpha", "a1", outcome="Off T"), "Off T", 0.25, 0)
    pass_(event(m, 3, 1, "Pass", "alpha", "a2", outcome="Incomplete"), 0, "Incomplete")
    pass_(event(m, 4, 1, "Pass", "alpha", "a2", [("offsides", "a5")], outcome="Pass Offside"),
          0, "Pass Offside", recipient="a5")
    pass_(event(m, 5, 2, "Pass", "alpha", None, outcome="Unknown"), None, "Unknown")
    sub = event(m, 6, 2, "Substitution", "alpha", "a2",
                [("substitutions", "a2"), ("substitutes_on", "a3")])
    insert(conn, "substitutions", event_id=sub, player_on_id=ids["a3"])
    foul = event(m, 7, 2, "Foul Committed", "beta", "b1",
                 [("fouls_committed", "b1"), ("yellow_cards", "b1")])
    insert(conn, "cards", event_id=foul, card="Yellow Card")
    bench = event(m, 8, 2, "Bad Behaviour", "beta", None,
                  [("straight_reds", None), ("dismissals", None)], staff=1)
    insert(conn, "cards", event_id=bench, card="Red Card", staff_ref="99", staff_name="Coach Beta")
    event(m, 9, 2, "Pressure", "alpha", None, [("pressures", None)])
    event(m, 10, 2, "Clearance", "alpha", "a4", [("clearances", "a4")])
    event(m, 11, 5, "Shot", "alpha", "a1", outcome="Goal")

    m = "partial"
    shot(event(m, 0, 1, "Shot", "beta", "b1", outcome="Saved"), "Saved", None, 1)
    pass_(event(m, 1, 1, "Pass", "beta", "b1", outcome="Incomplete"), 0, "Incomplete")
    event(m, 2, 1, "Pressure", "beta", "b1", [("pressures", "b1")])

    def digest(location):
        path = project / location
        return sha256(path.read_bytes()).hexdigest() if path.is_file() else "0" * 64

    def sequence(match_name, adapter, period, location, frames, duration, length=105.0):
        insert(conn, "tracking_sequences", match_id=ids[match_name], adapter=adapter,
               period=period, sample_rate_hz=25, frame_count=frames, duration_us=duration,
               pitch_length=length, pitch_width=68.0, location=location, checksum=digest(location))

    sequence("demo_match", "synthetic_json", 1, "examples/tracking/demo.json", 375, 15_000_000)
    sequence("gap_match", "synthetic_json", 2, "examples/tracking/gap.json", 25, 1_000_000)
    sequence("gap_match", "synthetic_json", 1, "examples/tracking/gap.json", 75, 6_000_000)
    sequence("dfl_match", "dfl_idsse", 1, "tracking/J03WMX", 70708, 70708 * STEP)
    sequence("dfl_match", "dfl_idsse", 2, "tracking/J03WMX", 75259, 75259 * STEP)
