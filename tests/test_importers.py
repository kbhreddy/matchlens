"""Importer and database CLI behaviour. Portable; private-data tests skip when absent."""

import json
import os
import shutil
import subprocess
import sys
import unittest
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from database import connect, migrate
from database.importers import (
    ImportDataError,
    import_dfl_match,
    import_statsbomb_match,
    import_synthetic_tracking,
)
from database.migrate import SCHEMA_VERSION, _migrations
from football_events import METRICS, analyze_events
from loader import load_match_with_events
from tracking import idsse

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"
DEMO = ROOT / "examples/demo"
EVENTS_DEMO = ROOT / "examples/events-demo"
TABLES = ("sources", "competitions", "seasons", "teams", "players", "matches", "lineups",
          "events", "shots", "passes", "cards", "substitutions", "event_credits",
          "tracking_sequences")


def event(eid, kind, player=10, team=1, **fields):
    row = dict(id=eid, period=1, type=dict(name=kind), team=dict(id=team), minute=4, second=1)
    if player is not None:
        row["player"] = dict(id=player, name=f"Player {player}")
    return dict(row, **fields)


def starting_xi(eid, team, first):
    lineup = [dict(player=dict(id=first + i, name=f"Player {first + i}"), jersey_number=i + 1,
                   position=dict(id=1, name="Goalkeeper")) for i in range(11)]
    return event(eid, "Starting XI", None, team, tactics=dict(lineup=lineup))


def record(match_id=7, competition="Premier League", competition_id=2, **overrides):
    match = dict(
        match_id=match_id, match_date="2016-01-02",
        competition=dict(competition_id=competition_id, competition_name=competition,
                         country_name="England"),
        season=dict(season_id=27, season_name="2015/2016"),
        home_team=dict(home_team_id=1, home_team_name="Home"),
        away_team=dict(away_team_id=2, away_team_name="Away"),
        home_score=1, away_score=0)
    match.update(overrides)
    return match


def rows(conn, sql, *args):
    return [tuple(row) for row in conn.execute(sql, args)]


def counts(conn):
    return {table: conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
            for table in TABLES}


class DatabaseCase(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.tmp = Path(directory.name)
        self.data = self.tmp / "data"
        self.conn = connect(self.tmp / "test.db")
        self.addCleanup(self.conn.close)
        migrate(self.conn)

    def tearDown(self):
        self.assertEqual(rows(self.conn, "PRAGMA foreign_key_check"), [])

    def put(self, events, match=None):
        match = match or record()
        competition = match["competition"]["competition_id"]
        season = match["season"]["season_id"]
        path = self.data / "matches" / str(competition) / f"{season}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps([match]), encoding="utf-8")
        (self.data / "events").mkdir(exist_ok=True)
        (self.data / "events" / f"{match['match_id']}.json").write_text(
            json.dumps(events), encoding="utf-8")
        return competition, season, match["match_id"]

    def load(self, events, match=None):
        return import_statsbomb_match(self.conn, *self.put(events, match), self.data)

    def assert_rejected(self, call):
        before = list(self.conn.iterdump())
        with self.assertRaises(ImportDataError) as caught:
            call()
        self.assertEqual(list(self.conn.iterdump()), before)
        message = str(caught.exception)
        for private in (str(self.tmp), str(self.tmp.resolve()), str(ROOT)):
            self.assertNotIn(private, message)
        self.assertNotIn("\n", message)
        return message


class StatsBombTests(DatabaseCase):
    def demo(self):
        return import_statsbomb_match(self.conn, 2, 27, 2, EVENTS_DEMO)

    def test_repeat_import_writes_nothing(self):
        self.assertEqual(self.demo(), "inserted")
        before, changes = counts(self.conn), self.conn.total_changes
        self.assertEqual(self.demo(), "unchanged")
        self.assertEqual(counts(self.conn), before)
        self.assertEqual(self.conn.total_changes, changes)

    def test_stored_rows_reconcile_with_analysis(self):
        self.demo()
        result, events = load_match_with_events(2, 27, 2, EVENTS_DEMO)
        report = analyze_events(result, events)
        self.assertEqual(
            rows(self.conn, "SELECT event_coverage, source_event_count, shootout_events, "
                            "home_score, away_score, match_date FROM matches"),
            [(report["coverage"], len(events), 0, 0, 0, "2026-01-01")])
        self.assertEqual(rows(self.conn, "SELECT sequence, source_ref FROM events ORDER BY 1"),
                         [(i, e["id"]) for i, e in enumerate(events)])
        for team in report["teams"]:
            stored = dict(rows(self.conn, """
                SELECT c.metric, count(*) FROM event_credits c
                JOIN events e ON e.id = c.event_id JOIN teams t ON t.id = e.team_id
                WHERE c.is_staff = 0 AND t.source_ref = ? GROUP BY c.metric""",
                               str(team["team_id"])))
            for metric in METRICS:
                self.assertEqual(stored.get(metric, 0), team["counts"][metric], metric)
        self.assertEqual(rows(self.conn, """
            SELECT p.source_ref, q.source_ref FROM substitutions s
            JOIN events e ON e.id = s.event_id JOIN players p ON p.id = e.player_id
            JOIN players q ON q.id = s.player_on_id"""), [("21", "23")])
        self.assertEqual(rows(self.conn, "SELECT key, is_synthetic FROM sources"),
                         [("synthetic", 1)])

    def test_shots_passes_and_shootout(self):
        shot = dict(outcome=dict(name="Saved"), statsbomb_xg=0.25)
        self.load([
            event("s", "Shot", location=[100, 40], shot=shot),
            event("u", "Shot", shot=dict(outcome=dict(name="Mystery"))),
            event("p", "Pass", location=[1, 2], timestamp="00:04:01.000",
                  **{"pass": dict(recipient=dict(id=11, name="Eleven"), end_location=[3, 4],
                                  goal_assist=True, type=dict(name="Corner"))}),
            event("q", "Pass", location=[1, 2, 3], **{"pass": dict(
                shot_assist=True, outcome=dict(name="Unknown"))}),
            event("g", "Goal Keeper", goalkeeper=dict(type=dict(name="Shot Saved"),
                                                      outcome=dict(name="Success"))),
            event("so", "Shot", period=5, shot=shot),
        ])
        self.assertEqual(rows(self.conn, """
            SELECT e.source_ref, s.outcome, s.xg, s.on_target FROM shots s
            JOIN events e ON e.id = s.event_id ORDER BY e.sequence"""),
            [("s", "Saved", 0.25, 1), ("u", "Mystery", None, None)])
        self.assertEqual(rows(self.conn, """
            SELECT r.name, p.outcome, p.completed, p.end_x, p.end_y, p.goal_assist,
                   p.shot_assist FROM passes p JOIN events e ON e.id = p.event_id
            LEFT JOIN players r ON r.id = p.recipient_id ORDER BY e.sequence"""),
            [("Eleven", None, 1, 3.0, 4.0, 1, 0), (None, "Unknown", None, None, None, 0, 1)])
        self.assertEqual(rows(self.conn, "SELECT source_ref, period, subtype, outcome, x, y, "
                                         "clock FROM events WHERE source_ref IN ('p','q','g','so') "
                                         "ORDER BY sequence"),
                         [("p", 1, "Corner", None, 1.0, 2.0, "00:04:01.000"),
                          ("q", 1, None, "Unknown", None, None, None),
                          ("g", 1, "Shot Saved", "Success", None, None, None),
                          ("so", 5, None, "Saved", None, None, None)])
        self.assertEqual(rows(self.conn, "SELECT source_event_count, shootout_events, "
                                         "event_coverage FROM matches"), [(6, 1, "partial")])

    def test_staff_duplicate_cards_and_offsides_follow_analysis(self):
        def card(name):
            return dict(card=dict(name=name))

        events = [
            event("b", "Bad Behaviour", bad_behaviour=card("Yellow Card"), related_events=["f"]),
            event("f", "Foul Committed", foul_committed=card("Yellow Card"), related_events=["b"]),
            event("m", "Bad Behaviour", None, manager=dict(id=10, name="Coach"),
                  bad_behaviour=card("Red Card")),
            event("o", "Offside", None, related_events=["p"]),
            event("p", "Pass", 11, related_events=["o"], **{"pass": dict(
                outcome=dict(name="Pass Offside"), recipient=dict(id=12, name="Twelve"))}),
        ]
        self.load(events)
        self.assertEqual(rows(self.conn, """
            SELECT e.source_ref, c.card, c.staff_ref, c.staff_name, c.duplicate_of FROM cards c
            JOIN events e ON e.id = c.event_id ORDER BY e.sequence"""),
            [("b", "Yellow Card", None, None, "f"), ("f", "Yellow Card", None, None, None),
             ("m", "Red Card", "10", "Coach", None)])
        self.assertEqual(rows(self.conn, """
            SELECT e.source_ref, c.metric, p.name, c.is_staff FROM event_credits c
            JOIN events e ON e.id = c.event_id LEFT JOIN players p ON p.id = c.player_id
            ORDER BY e.sequence, c.metric"""),
            [("f", "fouls_committed", "Player 10", 0), ("f", "yellow_cards", "Player 10", 0),
             ("m", "dismissals", None, 1), ("m", "straight_reds", None, 1),
             ("o", "offsides", "Twelve", 0)])

    def test_lineup_coverage(self):
        xi = [starting_xi("h", 1, 100), starting_xi("a", 2, 200)]
        replacement = dict(replacement=dict(id=150, name="Sub"))
        sub = event("s", "Substitution", 101, substitution=replacement)
        self.load(xi + [sub])
        self.assertEqual(rows(self.conn, "SELECT lineup_coverage FROM matches"),
                         [("starters_and_used_substitutes",)])
        self.assertEqual(rows(self.conn, """
            SELECT p.source_ref, l.shirt_number, l.position, l.starter FROM lineups l
            JOIN players p ON p.id = l.player_id WHERE p.source_ref IN ('100', '150')
            ORDER BY 1"""), [("100", 1, "Goalkeeper", 1), ("150", None, None, 0)])
        self.assertEqual(self.load(xi[:1]), "updated")
        self.assertEqual(rows(self.conn, "SELECT lineup_coverage, event_coverage FROM matches"),
                         [("partial", "partial")])
        self.assertEqual(counts(self.conn)["lineups"], 11)
        self.assertEqual(self.load([]), "updated")
        self.assertEqual(rows(self.conn, "SELECT lineup_coverage, event_coverage FROM matches"),
                         [("unavailable", "unavailable")])

    def test_changed_source_replaces_rows_and_keeps_match_id(self):
        first = [event("a", "Clearance"), event("b", "Pressure")]
        self.assertEqual(self.load(first), "inserted")
        match_id = rows(self.conn, "SELECT id FROM matches")
        self.conn.execute(
            "INSERT INTO tracking_sequences (match_id, adapter, period, frame_count, duration_us, "
            "pitch_length, pitch_width, location, checksum) VALUES "
            "(?, 'synthetic_json', 1, 1, 1, 105, 68, 'x', 'y')", match_id[0])
        before = counts(self.conn)
        self.assertEqual(self.load(first + [event("c", "Pressure")], record(home_score=3)),
                         "updated")
        self.assertEqual(rows(self.conn, "SELECT id FROM matches"), match_id)
        self.assertEqual(rows(self.conn, "SELECT home_score FROM matches"), [(3,)])
        self.assertEqual(counts(self.conn),
                         dict(before, events=3, event_credits=before["event_credits"] + 1))

    def test_update_leaves_no_orphaned_people(self):
        self.load([event("a", "Clearance", player=10), event("b", "Pressure", player=11)])
        self.assertEqual(self.load([event("a", "Clearance", player=10)]), "updated")
        self.assertEqual(rows(self.conn, "SELECT source_ref FROM players"), [("10",)])
        moved = record(season=dict(season_id=28, season_name="2016/2017"))
        self.load([event("a", "Clearance", player=10)], moved)
        self.assertEqual(rows(self.conn, "SELECT source_ref FROM seasons"), [("28",)])

    def test_known_names_are_never_cleared(self):
        self.load([event("a", "Clearance")])
        self.load([event("a", "Clearance", player=None) | dict(player=dict(id=10))])
        self.assertEqual(rows(self.conn, "SELECT source_ref, name FROM players"),
                         [("10", "Player 10")])

    def test_synthetic_and_statsbomb_ids_stay_separate(self):
        self.demo()
        real = record(match_id=2, home_team=dict(home_team_id=1, home_team_name="Real One"))
        self.assertEqual(self.load([event("synthetic-1", "Clearance")], real), "inserted")
        self.assertEqual(rows(self.conn, """
            SELECT s.key, m.source_ref, t.source_ref, t.name FROM matches m
            JOIN sources s ON s.id = m.source_id JOIN teams t ON t.id = m.home_team_id
            ORDER BY s.key"""),
            [("statsbomb", "2", "1", "Real One"), ("synthetic", "2", "1", "Northbank FC")])
        self.assertEqual(counts(self.conn)["competitions"], 2)
        self.assertEqual(counts(self.conn)["seasons"], 2)
        self.assertEqual(rows(self.conn, "SELECT country FROM competitions ORDER BY country"),
                         [(None,), ("England",)])
        self.assertEqual(self.demo(), "unchanged")

    def test_rejected_inputs_write_nothing(self):
        shot = dict(outcome=dict(name="Goal"), statsbomb_xg=1.5)
        good = event("a", "Clearance")
        cases = {
            "league": ([good], record(competition="Championship", competition_id=3)),
            "xg": ([good, event("s", "Shot", shot=shot)], None),
            "duplicate": ([good, good], None),
            "shootout duplicate": ([good, event("a", "Shot", period=5)], None),
            "shootout team": ([event("z", "Shot", team=9, period=5)], None),
            "assist flag": ([event("p", "Pass", **{"pass": dict(goal_assist=1)})], None),
            "twice in lineups": ([starting_xi("h", 1, 100), starting_xi("a", 2, 100)], None),
            "date": ([good], record(match_date="yesterday")),
            "malformed": ([dict(period=1)], None),
        }
        for name, (events, match) in cases.items():
            with self.subTest(name):
                self.assert_rejected(lambda e=events, m=match: self.load(e, m))
        self.assertEqual(sum(counts(self.conn).values()), 0)

    def test_rejected_update_keeps_previous_rows(self):
        self.load([event("a", "Clearance")])
        self.assert_rejected(lambda: self.load([event("a", "Clearance")] * 2))
        renamed = record(match_id=8, home_team=dict(home_team_id=1, home_team_name="Other"))
        self.assertIn("identity", self.assert_rejected(
            lambda: self.load([event("b", "Clearance")], renamed)))

    def test_missing_and_unreadable_files_report_no_paths(self):
        call = lambda: import_statsbomb_match(self.conn, 2, 27, 7, self.data)  # noqa: E731
        self.assertIn("matches/2/27.json", self.assert_rejected(call).replace(os.sep, "/"))
        self.put([])
        (self.data / "events/7.json").write_text("{", encoding="utf-8")
        self.assert_rejected(call)


class LineupFileTests(DatabaseCase):
    def setUp(self):
        super().setUp()
        self.path = self.data / "lineups/7.json"
        self.path.parent.mkdir(parents=True)
        self.events = [
            starting_xi("h", 1, 100), starting_xi("a", 2, 200),
            event("s", "Substitution", 101,
                  substitution=dict(replacement=dict(id=150, name="Sub")))]
        self.sub = dict(player_id=150, player_name="Sub", player_nickname="Álex", jersey_number=19)
        self.home = dict(team_id=1, team_name="Home", lineup=[
            dict(player_id=100, player_name="Player 100", player_nickname="Keeper"),
            dict(player_id=101, player_nickname=None, jersey_number=2),
            self.sub, dict(player_id=151, player_name="Unused", jersey_number=21)])
        self.away = dict(team_id=2, team_name="Away", lineup=[dict(player_id=200)])

    def save(self, data):
        self.path.write_text(json.dumps(data), encoding="utf-8")

    def test_only_event_lineups_are_enriched_and_reimport_tracks_changes(self):
        self.assertEqual(self.load(self.events), "inserted")
        identities = rows(self.conn, "SELECT match_id, player_id FROM lineups ORDER BY 2")
        self.save([self.away, self.home])
        self.assertEqual(self.load(self.events), "updated")
        changes = self.conn.total_changes
        self.assertEqual(self.load(self.events), "unchanged")
        self.assertEqual(self.conn.total_changes, changes)
        self.assertEqual(rows(self.conn, "SELECT match_id, player_id FROM lineups ORDER BY 2"),
                         identities)
        self.assertEqual(counts(self.conn)["players"], 23)
        self.assertEqual(rows(self.conn, "SELECT lineup_coverage FROM matches"),
                         [("starters_and_used_substitutes",)])
        self.assertEqual(rows(self.conn, """
            SELECT p.name, l.nickname, l.shirt_number, l.starter FROM lineups l
            JOIN players p ON p.id = l.player_id WHERE p.source_ref IN ('100','101','150')
            ORDER BY p.source_ref"""),
            [("Player 100", "Keeper", 1, 1), ("Player 101", None, 2, 1), ("Sub", "Álex", 19, 0)])

        self.sub.update(player_nickname="  ", jersey_number=18)
        self.save([self.away, self.home])
        self.assertEqual(self.load(self.events), "updated")
        query = "SELECT nickname, shirt_number FROM lineups WHERE starter = 0"
        self.assertEqual(rows(self.conn, query), [(None, 18)])
        self.path.unlink()
        self.assertEqual(self.load(self.events), "updated")
        self.assertEqual(rows(self.conn, query), [(None, None)])

    def test_nickname_and_shirt_are_match_specific(self):
        self.save([self.home, self.away])
        self.load(self.events)
        self.load(self.events, record(match_id=8))
        self.assertEqual(rows(self.conn, """
            SELECT m.source_ref, l.nickname, l.shirt_number FROM lineups l
            JOIN matches m ON m.id = l.match_id WHERE l.starter = 0 ORDER BY 1"""),
            [("7", "Álex", 19), ("8", None, None)])

    def test_disputed_shirt_is_unknown_without_losing_the_player_or_nickname(self):
        self.home["lineup"][0]["jersey_number"] = 17
        self.save([self.home, self.away])
        self.assertEqual(self.load(self.events), "inserted")
        self.assertEqual(self.load(self.events), "unchanged")
        self.assertEqual(rows(self.conn, """
            SELECT p.name, l.nickname, l.shirt_number, l.position, l.starter FROM lineups l
            JOIN players p ON p.id = l.player_id WHERE p.source_ref = '100'"""),
            [("Player 100", "Keeper", None, "Goalkeeper", 1)])
        self.assertEqual(rows(self.conn, "SELECT count(*) FROM lineups WHERE shirt_number IS NULL"),
                         [(1,)])

    def test_duplicate_shirts_are_unknown_only_for_participants_on_the_same_team(self):
        self.sub["jersey_number"] = 2
        self.home["lineup"][-1]["jersey_number"] = 1  # Unused bench player.
        self.save([self.home, self.away])
        self.load(self.events)
        self.assertEqual(rows(self.conn, """
            SELECT p.source_ref, l.shirt_number FROM lineups l
            JOIN players p ON p.id = l.player_id WHERE p.source_ref IN ('100','101','150','201')
            ORDER BY p.source_ref"""), [("100", 1), ("101", None), ("150", None), ("201", 2)])

    def test_duplicate_shirts_without_optional_file_and_cross_file_disputes(self):
        query = """SELECT p.source_ref, l.shirt_number FROM lineups l
            JOIN players p ON p.id = l.player_id WHERE p.source_ref IN ('100','101','201')
            ORDER BY p.source_ref"""
        keeper = self.events[0]["tactics"]["lineup"][0]
        keeper["jersey_number"] = 2
        self.assertEqual(self.load(self.events), "inserted")
        self.assertEqual(rows(self.conn, query), [("100", None), ("101", None), ("201", 2)])
        self.assertEqual(self.load(self.events), "unchanged")
        keeper["jersey_number"] = 1
        self.home["lineup"][0]["jersey_number"] = 2
        self.save([self.home, self.away])
        self.assertEqual(self.load(self.events), "updated")
        self.assertEqual(rows(self.conn, query), [("100", None), ("101", None), ("201", 2)])

    def test_conflicts_and_malformed_files_leave_previous_import_intact(self):
        self.save([self.home, self.away])
        self.load(self.events)
        invalid = [
            None, {}, [self.home, self.home], [self.home, dict(self.away, team_id=3)],
            [self.home, dict(self.away, team_name="Home")],
            [dict(self.home, lineup=[]), dict(self.away, lineup=[self.sub])],
            [self.home, dict(self.away, lineup=[self.sub])],
        ]
        for edit in (dict(player_id=True), dict(player_name="Other"), dict(jersey_number=-1),
                     dict(jersey_number=True), dict(player_nickname=7)):
            invalid.append([dict(self.home, lineup=[self.sub | edit]), self.away])
        for index, data in enumerate(invalid):
            with self.subTest(index=index):
                self.save(data)
                self.assert_rejected(lambda: self.load(self.events))
        self.path.write_text("{", encoding="utf-8")
        self.assert_rejected(lambda: self.load(self.events))


class SyntheticTrackingTests(DatabaseCase):
    def test_requires_the_synthetic_match(self):
        self.assert_rejected(lambda: import_synthetic_tracking(self.conn, ROOT))

    def test_links_the_demo_sequence_once(self):
        import_statsbomb_match(self.conn, 2, 27, 1, DEMO)
        self.assertEqual(import_synthetic_tracking(self.conn, ROOT), "inserted")
        self.assertEqual(import_synthetic_tracking(self.conn, ROOT), "unchanged")
        path = ROOT / "examples/tracking/demo.json"
        frames = json.loads(path.read_text(encoding="utf-8"))["frames"]
        duration = frames[-1]["timestamp_us"] - frames[0]["timestamp_us"] + 40_000
        self.assertEqual(rows(self.conn, """
            SELECT m.source_ref, t.adapter, t.period, t.sample_rate_hz, t.frame_count,
                   t.duration_us, t.pitch_length, t.pitch_width, t.location, t.checksum
            FROM tracking_sequences t JOIN matches m ON m.id = t.match_id"""),
            [("1", "synthetic_json", 1, 25.0, len(frames), duration, 105.0, 68.0,
              "examples/tracking/demo.json", sha256(path.read_bytes()).hexdigest())])

    def test_changed_file_updates_in_place(self):
        import_statsbomb_match(self.conn, 2, 27, 1, DEMO)
        target = self.tmp / "examples/tracking/demo.json"
        target.parent.mkdir(parents=True)
        shutil.copy(ROOT / "examples/tracking/demo.json", target)
        import_synthetic_tracking(self.conn, self.tmp)
        before = rows(self.conn, "SELECT id FROM tracking_sequences")
        document = json.loads(target.read_text(encoding="utf-8"))
        del document["frames"][-1]
        target.write_text(json.dumps(document), encoding="utf-8")
        self.assertEqual(import_synthetic_tracking(self.conn, self.tmp), "updated")
        self.assertEqual(rows(self.conn, "SELECT id FROM tracking_sequences"), before)
        target.write_text("{}", encoding="utf-8")
        self.assert_rejected(lambda: import_synthetic_tracking(self.conn, self.tmp))


def dfl_xml():
    """Fabricated metadata in the DFL shape: two starters and one unused player."""
    def team(key, name, prefix):
        players = "".join(
            f'<Player PersonId="{prefix}{i}" FirstName="First" LastName="{prefix}{i}" '
            f'ShirtNumber="{i}" Starting="{str(i < 3).lower()}"'
            + (' PlayingPosition="TW"' if i == 1 else "") + "/>" for i in (1, 2, 3))
        return (f'<Team TeamId="{key}" TeamName="{name}" PlayerShirtMainColor="#000000" '
                f'PlayerShirtSecondaryColor="#ffffff"><Players>{players}</Players></Team>')

    return (
        '<PutDataRequest><MatchInformation><General CompetitionId="DFL-COM-000001" '
        f'MatchId="{idsse.MATCH}" Season="2022/2023" SeasonId="SEASON" '
        'KickoffTime="2023-05-27T13:30:12.220+00:00" Result="1:2" HomeTeamId="H" '
        'HomeTeamName="Home" GuestTeamId="G" GuestTeamName="Guest"/>'
        '<Environment PitchX="105.00" PitchY="68.00"/>'
        f'<Teams>{team("H", "Home", "h")}{team("G", "Guest", "g")}</Teams>'
        '</MatchInformation></PutDataRequest>').encode()


class DflTests(DatabaseCase):
    def setUp(self):
        super().setUp()
        directory = self.data / "tracking/J03WMX"
        directory.mkdir(parents=True)
        (directory / "match.xml").write_bytes(dfl_xml())
        (directory / "positions.xml").write_bytes(b"fabricated")
        for name, content in (("METADATA_SHA", dfl_xml()), ("POSITIONS_SHA", b"fabricated")):
            patcher = patch.object(idsse, name, sha256(content).hexdigest())
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_migration_preserves_existing_lineups(self):
        with closing(connect(self.tmp / "old.db")) as conn:
            with patch("database.migrate._migrations", return_value=_migrations()[:2]):
                self.assertEqual(migrate(conn), [1, 2])
            self.assertEqual(import_dfl_match(conn, self.data), "inserted")
            previous = rows(conn, "SELECT * FROM lineups ORDER BY player_id")
            self.assertIn(3, migrate(conn))
            self.assertEqual(rows(conn, "SELECT * FROM lineups ORDER BY player_id"),
                             [row + (None,) for row in previous])
            self.assertEqual(import_dfl_match(conn, self.data), "unchanged")

    def test_metadata_squads_and_halves(self):
        self.assertEqual(import_dfl_match(self.conn, self.data), "inserted")
        before, changes = counts(self.conn), self.conn.total_changes
        self.assertEqual(import_dfl_match(self.conn, self.data), "unchanged")
        self.assertEqual((counts(self.conn), self.conn.total_changes), (before, changes))
        self.assertEqual(rows(self.conn, """
            SELECT s.key, m.source_ref, m.match_date, m.home_score, m.away_score,
                   m.event_coverage, m.lineup_coverage, m.source_event_count, m.shootout_events,
                   c.source_ref, c.name, c.country, n.source_ref, n.name
            FROM matches m JOIN sources s ON s.id = m.source_id
            JOIN seasons n ON n.id = m.season_id JOIN competitions c ON c.id = n.competition_id"""),
            [("dfl-idsse", idsse.MATCH, "2023-05-27", 1, 2, "not_imported", "matchday_squad",
              None, None, "DFL-COM-000001", "Bundesliga", "Germany", "SEASON", "2022/2023")])
        self.assertEqual(rows(self.conn, """
            SELECT p.source_ref, p.name, t.source_ref, l.shirt_number, l.position, l.starter
            FROM lineups l JOIN players p ON p.id = l.player_id JOIN teams t ON t.id = l.team_id
            WHERE p.source_ref IN ('h1', 'g3') ORDER BY p.source_ref"""),
            [("g3", "First g3", "G", 3, None, 0), ("h1", "First h1", "H", 1, "TW", 1)])
        self.assertEqual(counts(self.conn)["lineups"], 6)
        self.assertEqual(counts(self.conn)["events"], 0)
        expected = [(half, last - base + 1, (last - base + 1) * 40_000, 25.0, "dfl_idsse",
                     "tracking/J03WMX", idsse.POSITIONS_SHA)
                    for half, (_, base, last) in idsse.HALVES.items()]
        self.assertEqual(rows(self.conn, "SELECT period, frame_count, duration_us, "
                                         "sample_rate_hz, adapter, location, checksum "
                                         "FROM tracking_sequences ORDER BY period"), expected)

    def test_wrong_or_missing_files_are_rejected(self):
        (self.data / "tracking/J03WMX/positions.xml").write_bytes(b"edited")
        self.assert_rejected(lambda: import_dfl_match(self.conn, self.data))
        (self.data / "tracking/J03WMX/positions.xml").unlink()
        self.assert_rejected(lambda: import_dfl_match(self.conn, self.data))


@unittest.skipUnless((RAW / "tracking/J03WMX/positions.xml").is_file()
                     and (RAW / "tracking/J03WMX/match.xml").is_file(), "Private DFL files absent")
class LocalDflTests(DatabaseCase):
    def test_official_fixture(self):
        self.assertEqual(import_dfl_match(self.conn, RAW), "inserted")
        self.assertEqual(rows(self.conn, "SELECT home_score, away_score, match_date FROM matches"),
                         [(1, 2, "2023-05-27")])
        self.assertEqual(rows(self.conn, "SELECT count(*), sum(starter) FROM lineups"), [(40, 22)])
        self.assertEqual(rows(self.conn, "SELECT sum(frame_count) FROM tracking_sequences"),
                         [(145967,)])


@unittest.skipUnless((RAW / "events/3754013.json").is_file()
                     and (RAW / "matches/2/27.json").is_file(), "Private StatsBomb files absent")
class LocalStatsBombTests(DatabaseCase):
    def test_official_match(self):
        self.assertEqual(import_statsbomb_match(self.conn, 2, 27, 3754013, RAW), "inserted")
        self.assertEqual(import_statsbomb_match(self.conn, 2, 27, 3754013, RAW), "unchanged")
        self.assertEqual(rows(self.conn, "SELECT lineup_coverage FROM matches"),
                         [("starters_and_used_substitutes",)])


class CommandLineTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.tmp = Path(directory.name)
        self.db = self.tmp / "cli.db"

    def run_cli(self, *args, **env):
        environment = {k: v for k, v in os.environ.items() if not k.startswith("MATCHLENS_")}
        done = subprocess.run([sys.executable, "-m", "database", *args], cwd=ROOT,
                              capture_output=True, text=True, env=environment | env)
        self.assertNotIn("Traceback", done.stderr)
        return done

    def table_counts(self):
        with closing(connect(self.db, read_only=True)) as conn:
            self.assertEqual(rows(conn, "PRAGMA foreign_key_check"), [])
            return counts(conn)

    def test_import_demo_is_repeatable_without_private_data(self):
        first = self.run_cli("--db", str(self.db), "import-demo",
                             MATCHLENS_DATA_DIR=str(self.tmp / "none"))
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(first.stdout.count("inserted"), 3)
        before = self.table_counts()
        second = self.run_cli("import-demo", MATCHLENS_DB=str(self.db))
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(second.stdout.count("unchanged"), 3)
        self.assertEqual(self.table_counts(), before)
        self.assertEqual((before["matches"], before["tracking_sequences"]), (2, 1))
        status = self.run_cli("--db", str(self.db), "status")
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertIn(f"schema version: {SCHEMA_VERSION}", status.stdout)
        self.assertIn("matches: 2", status.stdout)

    def test_init_and_expected_errors(self):
        missing = self.run_cli("--db", str(self.db), "status")
        self.assertEqual(missing.returncode, 1)
        self.assertEqual(len(missing.stderr.strip().splitlines()), 1)
        self.assertNotIn(str(self.tmp), missing.stderr)
        self.assertFalse(self.db.exists())
        self.assertEqual(self.run_cli("--db", str(self.db), "init").returncode, 0)
        self.assertEqual(self.table_counts()["matches"], 0)
        self.db.write_bytes(b"not a database" * 100)
        for command in ("init", "status", "import-demo"):
            done = self.run_cli("--db", str(self.db), command)
            self.assertEqual(done.returncode, 1, command)
            self.assertEqual(len(done.stderr.strip().splitlines()), 1, done.stderr)

    def test_import_local_continues_past_a_bad_match(self):
        data = self.tmp / "data"
        (data / "matches/2").mkdir(parents=True)
        (data / "events").mkdir()
        matches = [record(match_id=i) for i in (1, 2, 3)]
        (data / "matches/2/27.json").write_text(json.dumps(matches), encoding="utf-8")
        (data / "events/1.json").write_text("{", encoding="utf-8")
        (data / "events/2.json").write_text(json.dumps([event("a", "Clearance")]),
                                            encoding="utf-8")
        done = self.run_cli("--db", str(self.db), "import-local", MATCHLENS_DATA_DIR=str(data))
        self.assertEqual(done.returncode, 1)
        output = done.stdout + done.stderr
        self.assertIn("2/27/1: failed", output)
        self.assertIn("2/27/2: inserted", output)
        self.assertNotIn("2/27/3", output)
        self.assertNotIn(str(self.tmp), output)
        self.assertEqual(self.table_counts()["matches"], 1)
        (data / "events/1.json").unlink()
        again = self.run_cli("--db", str(self.db), "import-local", MATCHLENS_DATA_DIR=str(data))
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertIn("2/27/2: unchanged", again.stdout)

    def test_import_local_with_no_data_fails_clearly(self):
        done = self.run_cli("--db", str(self.db), "import-local",
                            MATCHLENS_DATA_DIR=str(self.tmp / "none"))
        self.assertEqual(done.returncode, 1)
        self.assertEqual(len(done.stderr.strip().splitlines()), 1)


if __name__ == "__main__":
    unittest.main()
