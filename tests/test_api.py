"""Read-only API contract tests. Skipped when the optional API packages are absent."""

import importlib.util
import logging
import os
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from dataclasses import asdict, replace
from pathlib import Path
from unittest import mock

if not (importlib.util.find_spec("fastapi")
        and (importlib.util.find_spec("httpx2") or importlib.util.find_spec("httpx"))):
    raise unittest.SkipTest("FastAPI test dependencies are not installed")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from api_fixture import build, insert  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from api.app import create_app  # noqa: E402
from api.settings import Settings  # noqa: E402
from database import connect, transaction  # noqa: E402
from database.migrate import SCHEMA_VERSION  # noqa: E402
from football_events import METRICS  # noqa: E402
from tracking import TrackingError, load_koln_bayern, load_synthetic  # noqa: E402
from tracking.idsse_events import ClipEvent, load_clip_events  # noqa: E402
from tracking.models import PlayerProfile  # noqa: E402
from web_replay import replay_payload  # noqa: E402

# Expected failures are exercised on purpose; keep their warnings off the test output.
logging.getLogger("matchlens.api").addHandler(logging.NullHandler())


class ApiCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.temp = Path(temporary.name).resolve()
        self.fixture = build(self.temp)
        self.ids = self.fixture.ids
        self.client = self.make_client()

    def settings(self, **changes):
        values = dict(db_path=self.fixture.db_path, data_dir=self.fixture.data_dir,
                      project_root=self.fixture.project_root)
        return Settings(**{**values, **changes})

    def make_client(self, **changes):
        client = TestClient(create_app(self.settings(**changes)), base_url="http://127.0.0.1",
                            raise_server_exceptions=False)
        self.addCleanup(client.close)
        return client

    def assert_private(self, response):
        for secret in (str(self.temp), self.temp.name, str(ROOT), "private-data", "Traceback",
                       "SELECT ", "sqlite"):
            self.assertNotIn(secret, response.text)

    def get(self, path, status=200, **params):
        response = self.client.get("/api/v1" + path, params=params)
        self.assertEqual(response.status_code, status, f"{path} {params}: {response.text}")
        self.assert_private(response)
        return response.json()

    def error(self, path, status, code, **params):
        body = self.get(path, status, **params)
        self.assertEqual(set(body), {"error"})
        self.assertEqual(set(body["error"]), {"code", "message"})
        self.assertEqual(body["error"]["code"], code)
        self.assertTrue(body["error"]["message"])
        return body["error"]["message"]

    def names(self, path, key="name", **params):
        return [item[key] for item in self.get(path, **params)["items"]]

    def sql(self, statement, *parameters):
        with closing(connect(self.fixture.db_path)) as conn, transaction(conn):
            conn.execute(statement, parameters)


class CatalogueTests(ApiCase):
    def test_health(self):
        self.assertEqual(self.get("/health"), {
            "status": "ok", "api_version": "1.0.0", "database": "available",
            "schema_version": SCHEMA_VERSION})

    def test_competitions_are_ordered_paged_and_carry_provenance(self):
        body = self.get("/competitions")
        self.assertEqual((body["total"], body["limit"], body["offset"]), (3, 50, 0))
        self.assertEqual([c["name"] for c in body["items"]],
                         ["1. Bundesliga", "Premier League", "Synthetic demo"])
        self.assertEqual(body["items"][1], {
            "id": self.ids["pl"], "name": "Premier League", "country": "England",
            "source": "statsbomb", "source_ref": "2", "synthetic": False})
        self.assertIs(body["items"][2]["synthetic"], True)
        page = self.get("/competitions", limit=1, offset=2)
        self.assertEqual((page["total"], page["limit"], page["offset"]), (3, 1, 2))
        self.assertEqual([c["name"] for c in page["items"]], ["Synthetic demo"])
        self.assertEqual(self.get("/competitions", offset=99)["items"], [])

    def test_seasons_filter_by_competition(self):
        self.assertEqual(self.get("/seasons")["total"], 3)
        body = self.get("/seasons", competition_id=self.ids["pl"])
        self.assertEqual(body["items"], [{
            "id": self.ids["pl_season"], "competition_id": self.ids["pl"], "name": "2015/2016",
            "source": "statsbomb", "source_ref": "27", "synthetic": False}])
        self.assertEqual(self.get("/seasons", competition_id=999)["total"], 0)

    def test_matches_order_and_summary(self):
        body = self.get("/matches")
        self.assertEqual([m["id"] for m in body["items"]], [self.ids[n] for n in (
            "bounded", "partial", "unavailable", "dfl_match", "demo_match", "gap_match")])
        self.assertEqual(body["items"][0], {
            "id": self.ids["bounded"], "source": "statsbomb", "source_ref": "1",
            "synthetic": False, "match_date": "2015-08-08",
            "competition": {"id": self.ids["pl"], "name": "Premier League"},
            "season": {"id": self.ids["pl_season"], "name": "2015/2016"},
            "home_team": {"id": self.ids["alpha"], "name": "Alpha"},
            "away_team": {"id": self.ids["beta"], "name": "Beta"},
            "home_score": 2, "away_score": 1, "event_coverage": "bounded",
            "lineup_coverage": "matchday_squad", "has_tracking": False})
        self.assertIsNone(body["items"][2]["home_score"])
        self.assertIs(body["items"][3]["has_tracking"], True)

    def test_match_filters(self):
        def found(**params):
            return [m["id"] for m in self.get("/matches", **params)["items"]]

        def expect(*names):
            return [self.ids[n] for n in names]

        real = ("bounded", "partial", "unavailable")
        self.assertEqual(found(competition_id=self.ids["pl"]), expect(*real))
        self.assertEqual(found(season_id=self.ids["bl_season"]), expect("dfl_match"))
        self.assertEqual(found(team_id=self.ids["beta"]), expect(*real))
        self.assertEqual(found(team_id=self.ids["harbour"]), expect("demo_match", "gap_match"))
        self.assertEqual(found(date_from="2015-08-15", date_to="2015-08-22"),
                         expect("partial", "unavailable"))
        self.assertEqual(found(synthetic="true"), expect("demo_match", "gap_match"))
        self.assertEqual(found(synthetic="false"), expect(*real, "dfl_match"))
        self.assertEqual(found(has_tracking="true"), expect("dfl_match", "demo_match", "gap_match"))
        self.assertEqual(found(has_tracking="false"), expect(*real))
        self.assertEqual(found(has_tracking="true", synthetic="false"), expect("dfl_match"))
        page = self.get("/matches", synthetic="false", limit=2, offset=2)
        self.assertEqual(page["total"], 4)
        self.assertEqual([m["id"] for m in page["items"]], expect("unavailable", "dfl_match"))

    def test_match_detail(self):
        body = self.get(f"/matches/{self.ids['dfl_match']}")
        self.assertEqual(body["attribution"], "dfl-idsse attribution")
        self.assertIsNone(body["source_event_count"])
        self.assertIsNone(body["shootout_events"])
        self.assertEqual(body["imported_at"], "2026-01-01T00:00:00+00:00")
        self.assertEqual(body["tracking"], [
            {"period": 1, "duration_seconds": 2828.32, "sample_rate_hz": 25, "synthetic": False},
            {"period": 2, "duration_seconds": 3010.36, "sample_rate_hz": 25, "synthetic": False}])
        bounded = self.get(f"/matches/{self.ids['bounded']}")
        self.assertEqual((bounded["source_event_count"], bounded["shootout_events"],
                          bounded["tracking"]), (12, 1, []))
        self.assertNotIn("content_hash", bounded)

    def test_teams_search_filter_and_detail(self):
        self.assertEqual(self.names("/teams"), [
            "1. FC Köln", "Alpha", "Beta", "FC Bayern München", "Harbour United", "Northbank FC"])
        self.assertEqual(self.names("/teams", q="bAy"), ["FC Bayern München"])
        self.assertEqual(self.names("/teams", q="Köln"), ["1. FC Köln"])
        self.assertEqual(self.names("/teams", competition_id=self.ids["pl"]), ["Alpha", "Beta"])
        self.assertEqual(self.names("/teams", competition_id=self.ids["pl"], q="lph"), ["Alpha"])
        self.assertEqual(self.get(f"/teams/{self.ids['north']}"), {
            "id": self.ids["north"], "name": "Northbank FC", "source": "synthetic",
            "source_ref": "10", "synthetic": True, "match_count": 2,
            "competitions": [{"id": self.ids["demo"], "name": "Synthetic demo"}]})

    def test_players_search_filter_and_detail(self):
        self.assertEqual(self.names("/players"), [
            "100% Effort", "Amy Mid", "Ann Striker", "Ava Sub", "Bea Keeper", "Bo_Back",
            "Syn One", None])
        self.assertEqual(self.names("/players", q="a s"), ["Ava Sub"])
        # Lineups, the substitute, the credited-only player and the offside recipient.
        self.assertEqual(self.names("/players", team_id=self.ids["alpha"]),
                         ["100% Effort", "Amy Mid", "Ann Striker", "Ava Sub", None])
        self.assertEqual(self.names("/players", team_id=self.ids["beta"], q="bo"), ["Bo_Back"])
        self.assertEqual(self.get(f"/players/{self.ids['a1']}"), {
            "id": self.ids["a1"], "name": "Ann Striker", "source": "statsbomb",
            "source_ref": "101", "synthetic": False, "match_count": 2,
            "teams": [{"id": self.ids["alpha"], "name": "Alpha"}]})
        unused = self.get(f"/players/{self.ids['s1']}")
        self.assertEqual((unused["teams"], unused["match_count"]), ([], 0))

    def test_search_text_is_data_not_sql_or_a_pattern(self):
        self.assertEqual(self.names("/players", q="%"), ["100% Effort"])
        self.assertEqual(self.names("/players", q="_"), ["Bo_Back"])
        for text in ("' OR 1=1 --", "'; DROP TABLE players; --", "\\", "%' ESCAPE '"):
            with self.subTest(text=text):
                self.assertEqual(self.get("/players", q=text)["total"], 0)
                self.assertEqual(self.get("/teams", q=text)["total"], 0)
        self.assertEqual(self.get("/players")["total"], 8)
        # SQLite stops a LIKE pattern at NUL, which would otherwise match everything.
        self.error("/players", 422, "invalid_request", q="\x00zzz")
        self.error("/teams", 422, "invalid_request", q="")
        self.error("/teams", 422, "invalid_request", q="x" * 101)

    def test_missing_records(self):
        for path in ("/matches/999", "/matches/999/stats", "/matches/999/events",
                     "/matches/999/lineups", "/matches/999/tracking", "/teams/999",
                     "/players/999"):
            with self.subTest(path=path):
                self.error(path, 404, "not_found")

    def test_invalid_input(self):
        match = f"/matches/{self.ids['bounded']}"
        huge = 10**30
        for path, params in (
            ("/competitions", {"limit": 0}), ("/competitions", {"limit": 201}),
            ("/competitions", {"limit": "ten"}), ("/competitions", {"offset": -1}),
            ("/competitions", {"offset": huge}), ("/seasons", {"competition_id": "x"}),
            ("/seasons", {"competition_id": huge}), ("/matches", {"date_from": "yesterday"}),
            ("/matches", {"synthetic": "maybe"}), ("/matches", {"team_id": ""}),
            ("/matches/abc", {}), (f"/matches/{huge}", {}), (f"/teams/{huge}", {}),
            ("/players/1.5", {}), (f"{match}/events", {"limit": 501}),
            (f"{match}/events", {"period": 6}), (f"{match}/events", {"period": 0}),
        ):
            with self.subTest(path=path, params=params):
                self.error(path, 422, "invalid_request", **params)
        self.assertEqual(self.get("/competitions", limit=200)["limit"], 200)
        self.assertEqual(self.get(f"{match}/events", limit=500)["limit"], 500)

    def test_unknown_query_parameters_are_rejected_everywhere(self):
        match = f"/matches/{self.ids['demo_match']}"
        for path in ("/health", "/competitions", "/seasons", "/matches", match, f"{match}/stats",
                     f"{match}/events", f"{match}/lineups", f"{match}/tracking", "/teams",
                     f"/teams/{self.ids['alpha']}", "/players", f"/players/{self.ids['a1']}"):
            with self.subTest(path=path):
                message = self.error(path, 422, "invalid_request", teamid="1")
                self.assertIn("teamid", message)

    def test_statement_count_does_not_grow_with_page_size(self):
        import api.app

        statements = []

        def traced(*args, **kwargs):
            conn = connect(*args, **kwargs)
            conn.set_trace_callback(statements.append)
            return conn

        with mock.patch.object(api.app, "connect", traced):
            for path in ("/competitions", "/seasons", "/matches", "/teams", "/players"):
                with self.subTest(path=path):
                    counts = []
                    for limit in (1, 50):
                        statements.clear()
                        self.get(path, limit=limit)
                        counts.append(len(statements))
                    self.assertGreater(counts[0], 0)
                    self.assertEqual(counts[0], counts[1])


class StatsTests(ApiCase):
    def stats(self, name):
        body = self.get(f"/matches/{self.ids[name]}/stats")
        self.assertEqual(body["match_id"], self.ids[name])
        self.assertEqual([t["side"] for t in body["teams"]], ["home", "away"])
        return body

    def player(self, team, name):
        row, = [p for p in team["players"] if p["player_id"] == self.ids[name]]
        return row

    def test_bounded_coverage_reports_real_zeroes(self):
        body = self.stats("bounded")
        self.assertEqual((body["event_coverage"], body["synthetic"]), ("bounded", False))
        alpha, beta = body["teams"]
        self.assertEqual({k: alpha[k] for k in (
            "team_id", "name", "official_goals", "shots", "shot_goals", "xg", "missing_xg",
            "shots_on_target", "unknown_shot_outcomes", "assists")}, {
            "team_id": self.ids["alpha"], "name": "Alpha", "official_goals": 2, "shots": 2,
            "shot_goals": 1, "xg": 0.75, "missing_xg": 0, "shots_on_target": 1,
            "unknown_shot_outcomes": 0, "assists": 1})
        self.assertEqual(alpha["passes"], {"attempts": 4, "completed": 1, "incomplete": 2,
                                           "unknown": 1, "accuracy": 1 / 3})
        self.assertEqual(set(alpha["counts"]), {*METRICS, "corners_awarded"})
        self.assertIsNone(alpha["counts"]["corners_awarded"])
        expected = dict.fromkeys(METRICS, 0)
        expected.update(offsides=1, substitutions=1, substitutes_on=1, pressures=1, clearances=1)
        self.assertEqual(alpha["counts"], {**expected, "corners_awarded": None})
        self.assertEqual(alpha["unattributed"], {"pressures": 1})
        self.assertEqual(alpha["staff_sanctions"], {})

        self.assertEqual((beta["shots"], beta["shot_goals"], beta["xg"], beta["missing_xg"],
                          beta["assists"], beta["official_goals"]), (0, 0, 0.0, 0, 0, 1))
        self.assertEqual(beta["passes"], {"attempts": 0, "completed": 0, "incomplete": 0,
                                          "unknown": 0, "accuracy": None})

    def test_staff_cards_stay_out_of_team_and_player_totals(self):
        beta = self.stats("bounded")["teams"][1]
        self.assertEqual(beta["staff_sanctions"], {"straight_reds": 1, "dismissals": 1})
        self.assertEqual((beta["counts"]["straight_reds"], beta["counts"]["dismissals"],
                          beta["counts"]["yellow_cards"], beta["counts"]["fouls_committed"]),
                         (0, 0, 1, 1))
        self.assertEqual(beta["unattributed"], {})

    def test_players_include_everyone_who_appears_for_the_team(self):
        alpha, beta = self.stats("bounded")["teams"]
        self.assertEqual([p["player_id"] for p in alpha["players"]],
                         [self.ids[n] for n in ("a1", "a2", "a3", "a4", "a5")])
        self.assertEqual([p["player_id"] for p in beta["players"]],
                         [self.ids["b1"], self.ids["b2"]])
        striker = self.player(alpha, "a1")
        # The shootout goal (period 5) is excluded.
        self.assertEqual((striker["shots"], striker["shot_goals"], striker["xg"]), (2, 1, 0.75))
        self.assertNotIn("corners_awarded", striker["counts"])
        self.assertEqual((striker["name"], striker["source_ref"]), ("Ann Striker", "101"))
        mid = self.player(alpha, "a2")
        self.assertEqual(mid["passes"], {"attempts": 3, "completed": 1, "incomplete": 2,
                                         "unknown": 0, "accuracy": 1 / 3})
        self.assertEqual((mid["assists"], mid["xg"], mid["shots"]), (1, 0.0, 0))
        self.assertEqual(self.player(alpha, "a3")["counts"]["substitutes_on"], 1)
        self.assertEqual(self.player(alpha, "a4")["counts"]["clearances"], 1)
        offside = self.player(alpha, "a5")
        self.assertEqual((offside["name"], offside["counts"]["offsides"]), (None, 1))

    def test_partial_coverage_reports_only_positive_counts(self):
        body = self.stats("partial")
        beta, alpha = body["teams"]
        self.assertEqual({k: beta[k] for k in (
            "shots", "shot_goals", "xg", "missing_xg", "shots_on_target",
            "unknown_shot_outcomes", "assists", "official_goals")}, {
            "shots": 1, "shot_goals": None, "xg": None, "missing_xg": 1, "shots_on_target": 1,
            "unknown_shot_outcomes": None, "assists": None, "official_goals": 1})
        self.assertEqual(beta["passes"], {"attempts": 1, "completed": None, "incomplete": 1,
                                          "unknown": None, "accuracy": None})
        self.assertEqual(beta["counts"], {**dict.fromkeys(METRICS), "pressures": 1,
                                          "corners_awarded": None})
        keeper = self.player(beta, "b1")
        self.assertEqual((keeper["shots"], keeper["counts"]["pressures"],
                          keeper["counts"]["tackle_attempts"]), (1, 1, None))
        self.assert_all_null(self.player(beta, "b2"))
        self.assertEqual(alpha["official_goals"], 0)
        self.assert_all_null(alpha)
        self.assertEqual([p["player_id"] for p in alpha["players"]], [self.ids["a1"]])
        self.assert_all_null(alpha["players"][0])

    def test_accuracy_needs_both_completed_and_incomplete(self):
        # Partial coverage cannot claim 100% while the incomplete count is unknown.
        self.sql("UPDATE passes SET completed = 1, outcome = NULL WHERE event_id IN "
                 "(SELECT id FROM events WHERE match_id = ?)", self.ids["partial"])
        passes = self.stats("partial")["teams"][0]["passes"]
        self.assertEqual((passes["completed"], passes["incomplete"], passes["accuracy"]),
                         (1, None, None))

    def assert_all_null(self, row):
        for key in ("shots", "shot_goals", "xg", "missing_xg", "shots_on_target",
                    "unknown_shot_outcomes", "assists"):
            self.assertIsNone(row[key], key)
        self.assertEqual(set(row["passes"].values()), {None})
        self.assertEqual(set(row["counts"].values()), {None})

    def test_unavailable_and_not_imported_are_unknown_not_zero(self):
        for name, coverage in (("unavailable", "unavailable"), ("gap_match", "not_imported")):
            with self.subTest(coverage=coverage):
                body = self.stats(name)
                self.assertEqual((body["event_coverage"], body["warnings"]), (coverage, []))
                for team in body["teams"]:
                    self.assert_all_null(team)
                    self.assertEqual((team["unattributed"], team["staff_sanctions"],
                                      team["players"]), (None, None, []))
        self.assertIsNone(self.stats("unavailable")["teams"][0]["official_goals"])

    def test_rows_are_never_reported_for_unavailable_coverage(self):
        self.sql("UPDATE matches SET event_coverage = 'unavailable' WHERE id = ?",
                 self.ids["bounded"])
        for team in self.stats("bounded")["teams"]:
            self.assert_all_null(team)
            self.assertEqual((team["unattributed"], team["staff_sanctions"]), (None, None))

    def test_warnings(self):
        score = ("Note: shot goals (1-0) differ from the official final score (2-1). "
                 "The cause is not yet determined; check the event records.")
        self.assertEqual(self.stats("bounded")["warnings"], [score])
        partial = self.stats("partial")["warnings"]
        self.assertEqual(partial[0], "Beta: 1 shots have no xG; xG total covers the rest only.")
        self.assertIn("shot goals (0-0)", partial[1])
        self.sql("UPDATE matches SET home_score = 1, away_score = 0 WHERE id = ?",
                 self.ids["bounded"])
        self.assertEqual(self.stats("bounded")["warnings"], [])

    def test_xg_sums_the_known_values_only(self):
        self.sql("UPDATE shots SET xg = NULL WHERE xg = 0.25")
        alpha = self.stats("bounded")["teams"][0]
        self.assertEqual((alpha["xg"], alpha["missing_xg"]), (0.5, 1))


class EventAndLineupTests(ApiCase):
    def events(self, name="bounded", **params):
        return self.get(f"/matches/{self.ids[name]}/events", **params)

    def test_events_are_ordered_and_nest_detail(self):
        body = self.events()
        self.assertEqual((body["total"], body["limit"], body["offset"]), (12, 50, 0))
        self.assertEqual((body["match_id"], body["source"], body["synthetic"]),
                         (self.ids["bounded"], "statsbomb", False))
        self.assertEqual(body["event_coverage"], "bounded")
        self.assertEqual(body["coordinate_system"],
                         "statsbomb_120x80 (attacking left to right)")
        items = body["items"]
        self.assertEqual([e["sequence"] for e in items], list(range(12)))
        first = items[0]
        self.assertEqual((first["team"], first["player"]), (
            {"id": self.ids["alpha"], "name": "Alpha"},
            {"id": self.ids["a2"], "name": "Amy Mid"}))
        self.assertEqual(first["pass"], {
            "recipient": {"id": self.ids["a1"], "name": "Ann Striker"}, "outcome": None,
            "completed": True, "end_x": 100.0, "end_y": 40.0, "goal_assist": True,
            "shot_assist": False})
        self.assertEqual((first["shot"], first["substitution"], first["card"]), (None, None, None))
        self.assertEqual((first["source_ref"], first["source_index"], first["period"],
                          first["minute"], first["second"], first["clock"], first["x"]),
                         ("bounded-0", 1, 1, 0, 0, "00:00:00.000", 60.0))
        self.assertEqual(items[1]["shot"], {"outcome": "Goal", "xg": 0.5, "on_target": True})
        self.assertIsNone(items[5]["pass"]["completed"])
        self.assertIsNone(items[5]["player"])
        self.assertEqual(items[6]["substitution"],
                         {"player_on": {"id": self.ids["a3"], "name": "Ava Sub"}})
        self.assertEqual(items[8]["card"], {"card": "Red Card", "staff_ref": "99",
                                            "staff_name": "Coach Beta", "duplicate_of": None})
        self.assertEqual((items[11]["period"], items[11]["shot"]), (5, None))

    def test_event_filters_and_paging(self):
        def sequences(**params):
            return [e["sequence"] for e in self.events(**params)["items"]]

        self.assertEqual(sequences(type="Shot"), [1, 2, 11])
        self.assertEqual(sequences(team_id=self.ids["beta"]), [7, 8])
        self.assertEqual(sequences(player_id=self.ids["a2"]), [0, 3, 4, 6])
        self.assertEqual(sequences(period=5), [11])
        self.assertEqual(sequences(type="Shot", period=1, player_id=self.ids["a1"]), [1, 2])
        self.assertEqual(sequences(type="' OR 1=1 --"), [])
        page = self.events(limit=2, offset=10)
        self.assertEqual((page["total"], [e["sequence"] for e in page["items"]]), (12, [10, 11]))

    def test_empty_list_says_whether_events_were_imported(self):
        body = self.events("gap_match")
        self.assertEqual((body["items"], body["total"], body["event_coverage"]),
                         ([], 0, "not_imported"))

    def test_lineups(self):
        body = self.get(f"/matches/{self.ids['bounded']}/lineups")
        self.assertEqual((body["match_id"], body["lineup_coverage"]),
                         (self.ids["bounded"], "matchday_squad"))
        alpha, beta = body["teams"]
        self.assertEqual((alpha["team_id"], alpha["name"], alpha["side"]),
                         (self.ids["alpha"], "Alpha", "home"))
        self.assertEqual(alpha["players"][0], {
            "player_id": self.ids["a2"], "source_ref": "102", "name": "Amy Mid",
            "nickname": None, "shirt_number": 8, "position": "Center Midfield", "starter": True})
        self.assertEqual([p["player_id"] for p in alpha["players"]],
                         [self.ids["a2"], self.ids["a1"]])
        self.assertEqual((beta["players"][1]["shirt_number"], beta["players"][1]["position"],
                          beta["players"][1]["starter"]), (None, None, False))
        empty = self.get(f"/matches/{self.ids['gap_match']}/lineups")
        self.assertEqual(empty["lineup_coverage"], "unavailable")
        self.assertEqual([t["players"] for t in empty["teams"]], [[], []])


class TrackingTests(ApiCase):
    def tracking(self, name="demo_match", status=200, **params):
        return self.get(f"/matches/{self.ids[name]}/tracking", status, **params)

    def tracking_error(self, name, status, code, **params):
        return self.error(f"/matches/{self.ids[name]}/tracking", status, code, **params)

    def clip(self, file="demo.json"):
        return load_synthetic(self.fixture.project_root / "examples/tracking" / file)

    def test_default_window_equals_the_adapter_replay(self):
        body = self.tracking()
        clip = self.clip()
        self.assertEqual((body["origin_us"], body["profiles"], body["restarts"]), (0, [], []))
        expected = replace(clip, frames=tuple(f for f in clip.frames
                                              if f.timestamp_us < 10_000_000))
        self.assertEqual(body["replay"], replay_payload(expected))
        self.assertEqual(body["window"], {"period": 1, "start": 0, "seconds": 10,
                                          "next_start": 10})
        self.assertEqual(body["sequences"], [{"period": 1, "duration_seconds": 15.0,
                                              "sample_rate_hz": 25, "synthetic": True}])
        self.assertEqual((body["match_id"], body["source"], body["synthetic"], body["events"],
                          body["events_status"]),
                         (self.ids["demo_match"], "synthetic", True, None, "unavailable"))
        self.assertEqual(self.tracking(seconds=60)["replay"], replay_payload(clip))

    def test_window_boundaries(self):
        frames = self.tracking(start=1, seconds=1)["replay"]["frames"]
        self.assertEqual((len(frames), frames[0]["timestampUs"], frames[-1]["timestampUs"]),
                         (25, 1_000_000, 1_960_000))
        last = self.tracking(start=14, seconds=1)
        self.assertIsNone(last["window"]["next_start"])
        self.assertEqual(len(last["replay"]["frames"]), 25)
        self.assertEqual(self.tracking(start=13, seconds=1)["window"]["next_start"], 14)
        for start in (15, 16, 10**6):
            self.tracking_error("demo_match", 422, "start_out_of_range", start=start)
        for params in ({"start": -1}, {"start": 1.5}, {"seconds": 0}, {"seconds": 61},
                       {"period": 0}, {"start": 10**30}):
            with self.subTest(params=params):
                self.tracking_error("demo_match", 422, "invalid_request", **params)

    def test_periods_gaps_and_relative_time(self):
        body = self.tracking("gap_match")
        self.assertEqual(body["window"]["period"], 1)
        self.assertEqual([s["period"] for s in body["sequences"]], [1, 2])
        clip = self.clip("gap.json")
        first = replace(clip, frames=tuple(f for f in clip.frames if f.period == 1))
        self.assertEqual(body["replay"], replay_payload(first))
        # Window seconds are relative to the period's first sample (here 1 s).
        later = self.tracking("gap_match", start=5, seconds=1)
        self.assertEqual((body["origin_us"], later["origin_us"]), (1_000_000, 1_000_000))
        window = later["replay"]["frames"]
        self.assertEqual((window[0]["timestampUs"], window[0]["gapBefore"], len(window)),
                         (6_000_000, True, 25))
        self.tracking_error("gap_match", 422, "empty_window", start=3, seconds=1)
        second = self.tracking("gap_match", period=2)
        self.assertEqual({f["period"] for f in second["replay"]["frames"]}, {2})
        self.assertEqual(second["origin_us"], 0)
        self.assertIsNone(second["window"]["next_start"])

    def test_no_tracking_or_unknown_period(self):
        self.tracking_error("bounded", 404, "not_found")
        self.tracking_error("demo_match", 404, "not_found", period=2)
        self.tracking_error("demo_match", 404, "not_found", period=99)

    def test_stored_locations_cannot_escape_their_root(self):
        outside = self.temp / "outside.json"
        outside.write_bytes((self.fixture.project_root / "examples/tracking/demo.json")
                            .read_bytes())
        (self.fixture.project_root / "link.json").symlink_to(outside)
        for location in ("../outside.json", "examples/../../outside.json", str(outside),
                         "link.json", "examples/tracking/demo.json\x00"):
            with self.subTest(location=location):
                self.sql("UPDATE tracking_sequences SET location = ? WHERE match_id = ?",
                         location, self.ids["demo_match"])
                self.tracking_error("demo_match", 503, "tracking_unavailable")
        for location in ("../private-data", str(self.fixture.data_dir), ".."):
            with self.subTest(location=location), mock.patch(
                    "api.tracking.load_koln_bayern") as loader:
                self.sql("UPDATE tracking_sequences SET location = ? WHERE match_id = ?",
                         location, self.ids["dfl_match"])
                self.tracking_error("dfl_match", 503, "tracking_unavailable")
                loader.assert_not_called()

    def test_synthetic_file_changed_after_import_is_not_served(self):
        path = self.fixture.project_root / "examples/tracking/demo.json"
        path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        self.tracking_error("demo_match", 503, "tracking_unavailable")

    def test_missing_or_invalid_tracking_files(self):
        self.tracking_error("dfl_match", 503, "tracking_unavailable")
        path = self.fixture.project_root / "examples/tracking/demo.json"
        path.write_text("{not json", encoding="utf-8")
        self.tracking_error("demo_match", 503, "tracking_unavailable")
        path.unlink()
        self.tracking_error("demo_match", 503, "tracking_unavailable")

    def test_dfl_adapter_receives_the_window_and_returns_clip_events(self):
        clip = self.clip()
        event = ClipEvent("e1", "ShotAtGoal", 1, 1_000_000, 25, "Goal", "Northbank FC", "N09")
        with mock.patch("api.tracking.load_koln_bayern", return_value=clip) as load, \
                mock.patch("api.tracking.load_clip_events", return_value=(event,)) as events:
            body = self.tracking("dfl_match", period=2, start=30, seconds=5)
        folder = self.fixture.data_dir / "tracking/J03WMX"
        load.assert_called_once_with(folder, half=2, start=30, seconds=5)
        events.assert_called_once_with(folder, clip)
        self.assertEqual(body["replay"], replay_payload(clip))
        self.assertEqual(body["events"], [asdict(event)])
        self.assertEqual((body["events_status"], body["synthetic"], body["window"]),
                         ("synchronized_clip_events", False,
                          {"period": 2, "start": 30, "seconds": 5, "next_start": 35}))

    def test_dfl_profiles_and_restart_use_clip_indices_and_source_time(self):
        clip = self.clip()
        a, b = clip.frames[25:27]
        player = replace(b.players[0], player_id="p1", track_id="p1", position=(4, 12))
        profile = PlayerProfile("p1", clip.teams[0], "Test Player", "Test", "07", None)
        dead = replace(a, ball=replace(a.ball, alive=False))
        live = replace(b, players=(player, *b.players[1:]),
                       ball=replace(b.ball, position=(4, 12), alive=True))
        clip = replace(clip, frames=(dead, live), profiles=(profile,))
        event = ClipEvent("e2", "ThrowIn", 1, 1_050_000, 1, "Throw-in", clip.teams[0], "p1")
        with mock.patch("api.tracking.load_koln_bayern", return_value=clip), \
                mock.patch("api.tracking.load_clip_events", return_value=(event,)):
            body = self.tracking("dfl_match", period=1, start=1)
        self.assertEqual(body["origin_us"], 0)
        self.assertEqual(body["profiles"],
                         [{"track_id": "p1", "name": "Test Player", "shirt": "07"}])
        self.assertEqual(body["restarts"], [{"start": 0, "index": 1, "spot": [4, 12],
                                             "label": "Throw-in", "taker": "p1"}])
        self.assertEqual(body["events"], [asdict(event)])
        self.assertEqual(body["replay"], replay_payload(clip))

    def test_dfl_tracking_survives_missing_or_rejected_events(self):
        with mock.patch("api.tracking.load_koln_bayern", return_value=self.clip()), \
                mock.patch("api.tracking.load_clip_events",
                           side_effect=TrackingError(f"bad {self.temp}")):
            body = self.tracking("dfl_match")
        self.assertEqual((body["events"], body["events_status"]), (None, "unavailable"))
        self.assertTrue(body["replay"]["frames"])


RAW = ROOT / "data" / "raw"


@unittest.skipUnless(all((RAW / "tracking/J03WMX" / f).is_file()
                         for f in ("events.xml", "match.xml", "positions.xml")),
                     "Optional J03WMX files unavailable")
class LocalDflTests(ApiCase):
    def test_real_clip_matches_the_adapters(self):
        client = self.make_client(data_dir=RAW)
        response = client.get(f"/api/v1/matches/{self.ids['dfl_match']}/tracking",
                              params={"start": 450, "seconds": 30})
        self.assertEqual(response.status_code, 200, response.text)
        self.assert_private(response)
        clip = load_koln_bayern(RAW / "tracking/J03WMX", half=1, start=450, seconds=30)
        body = response.json()
        self.assertEqual(body["replay"], replay_payload(clip))
        self.assertEqual(body["events"],
                         [asdict(e) for e in load_clip_events(RAW / "tracking/J03WMX", clip)])
        self.assertEqual(body["events_status"], "synchronized_clip_events")

    def test_real_tracking_without_events_file(self):
        folder = self.fixture.data_dir / "tracking/J03WMX"
        folder.mkdir(parents=True)
        for name in ("match.xml", "positions.xml"):
            (folder / name).symlink_to(RAW / "tracking/J03WMX" / name)
        body = self.get(f"/matches/{self.ids['dfl_match']}/tracking", seconds=1)
        self.assertEqual((len(body["replay"]["frames"]), body["events"], body["events_status"]),
                         (25, None, "unavailable"))


class ServiceTests(ApiCase):
    PATHS = ("/competitions", "/seasons", "/matches", "/matches/1", "/matches/1/stats",
             "/matches/1/events", "/matches/1/lineups", "/matches/1/tracking", "/teams",
             "/teams/1", "/players", "/players/1")

    def assert_unavailable(self, db_path, schema_version):
        self.client = self.make_client(db_path=db_path)
        self.assertEqual(self.get("/health"), {
            "status": "degraded", "api_version": "1.0.0", "database": "unavailable",
            "schema_version": schema_version})
        for path in self.PATHS:
            with self.subTest(path=path):
                self.error(path, 503, "database_unavailable")

    def test_missing_database(self):
        missing = self.temp / "nowhere" / "none.db"
        self.assert_unavailable(missing, None)
        self.assertFalse(missing.parent.exists())

    def test_unmigrated_database(self):
        empty = self.temp / "empty.db"
        empty.touch()
        self.assert_unavailable(empty, 0)

    def test_newer_database(self):
        with closing(connect(self.fixture.db_path)) as conn:
            insert(conn, "schema_migrations", version=999, name="future", checksum="x",
                   applied_at="now")
        self.assert_unavailable(self.fixture.db_path, 999)

    def test_corrupt_database(self):
        garbage = self.temp / "garbage.db"
        garbage.write_bytes(b"not a database" * 200)
        self.assert_unavailable(garbage, None)

    def test_database_is_opened_read_only(self):
        import api.app

        opened = []

        def traced(*args, **kwargs):
            opened.append(kwargs.get("read_only"))
            return connect(*args, **kwargs)

        with mock.patch.object(api.app, "connect", traced):
            self.get("/matches")
        self.assertEqual(opened, [True])

    def test_unknown_route_and_wrong_method(self):
        for path in ("/nothing", "/matches/1/nothing"):
            self.error(path, 404, "not_found")
        for method in ("post", "put", "delete", "patch"):
            with self.subTest(method=method):
                response = getattr(self.client, method)("/api/v1/matches")
                self.assertEqual(response.status_code, 405)
                self.assertEqual(response.json()["error"]["code"], "method_not_allowed")
                self.assertEqual(response.headers["allow"], "GET")

    def test_unexpected_errors_are_generic(self):
        secret = f"SELECT * FROM {self.temp}"
        with mock.patch("database.queries.competitions", side_effect=RuntimeError(secret)):
            message = self.error("/competitions", 500, "internal_error")
        self.assertNotIn("RuntimeError", message)
        # A value the response model refuses must not be echoed either.
        with mock.patch("database.queries.competitions", return_value={"items": secret}):
            self.error("/competitions", 500, "internal_error")

    def test_a_query_bug_is_not_reported_as_a_missing_database(self):
        def broken(conn, **_):
            conn.execute("SELECT no_such_column FROM matches")

        with mock.patch("database.queries.competitions", broken):
            self.error("/competitions", 500, "internal_error")
        busy = sqlite3.OperationalError("database is locked")
        busy.sqlite_errorcode = sqlite3.SQLITE_BUSY
        with mock.patch("database.queries.competitions", side_effect=busy):
            self.error("/competitions", 503, "database_unavailable")

    def test_a_replay_bug_is_not_reported_as_missing_files(self):
        with mock.patch("api.tracking.replay_payload", side_effect=KeyError("frames")):
            self.error(f"/matches/{self.ids['demo_match']}/tracking", 500, "internal_error")

    def test_only_local_hosts_are_served(self):
        for host in ("127.0.0.1", "localhost:8000", "LOCALHOST"):
            with self.subTest(host=host):
                response = self.client.get("/api/v1/health", headers={"host": host})
                self.assertEqual(response.status_code, 200)
        for host in ("example.com", "127.0.0.1.example.com", "testserver", ""):
            with self.subTest(host=host):
                response = self.client.get("/api/v1/health", headers={"host": host})
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["error"]["code"], "invalid_host")

    def test_large_responses_are_compressed_and_cors_is_absent(self):
        response = self.client.get(f"/api/v1/matches/{self.ids['demo_match']}/tracking",
                                   headers={"origin": "http://example.com",
                                            "accept-encoding": "gzip"})
        self.assertEqual(response.headers["content-encoding"], "gzip")
        self.assertNotIn("access-control-allow-origin", response.headers)

    def test_openapi_documents_the_contract(self):
        response = self.client.get("/openapi.json")
        self.assert_private_document(response)
        document = response.json()
        for suffix in ("health", "competitions", "seasons", "matches", "matches/{match_id}",
                       "matches/{match_id}/stats", "matches/{match_id}/events",
                       "matches/{match_id}/lineups", "matches/{match_id}/tracking", "teams",
                       "teams/{team_id}", "players", "players/{player_id}"):
            operations = document["paths"][f"/api/v1/{suffix}"]
            self.assertEqual(set(operations), {"get"})
            responses = operations["get"]["responses"]
            self.assertIn("ErrorResponse",
                          str(responses["422"]["content"]["application/json"]["schema"]))
        self.assertNotIn("HTTPValidationError", response.text)
        description = document["info"]["description"]
        for word in ("StatsBomb", "DFL", "synthetic", "null"):
            self.assertIn(word, description)
        self.assertEqual(self.client.get("/docs").status_code, 200)

    def assert_private_document(self, response):
        self.assertEqual(response.status_code, 200)
        for secret in (self.temp.name, str(ROOT)):
            self.assertNotIn(secret, response.text)


class SettingsTests(unittest.TestCase):
    def test_defaults_are_under_the_project_root(self):
        with mock.patch.dict(os.environ, clear=True):
            settings = Settings.from_env()
        self.assertEqual(settings.project_root, ROOT)
        self.assertEqual(settings.db_path, ROOT / "data/local/matchlens.db")
        self.assertEqual(settings.data_dir, ROOT / "data/raw")

    def test_environment_overrides(self):
        with mock.patch.dict(os.environ, {"MATCHLENS_DB": "/x/y.db",
                                          "MATCHLENS_DATA_DIR": "/x/raw"}):
            settings = Settings.from_env()
        self.assertEqual((settings.db_path, settings.data_dir), (Path("/x/y.db"), Path("/x/raw")))

    def test_server_binds_loopback_only(self):
        from api.__main__ import main

        for argv, port in (([], 8000), (["--port", "8765"], 8765)):
            # This machine's private detector file must not leak into the other tests.
            with mock.patch("uvicorn.run") as run, \
                    mock.patch("api.__main__.local_defaults") as local:
                main(argv)
            self.assertEqual(local.call_args.args[0].name, "detector.env")
            self.assertEqual((run.call_args.kwargs["host"], run.call_args.kwargs["port"]),
                             ("127.0.0.1", port))
        with mock.patch("uvicorn.run"), self.assertRaises(SystemExit), \
                mock.patch("sys.stderr"):
            main(["--host", "0.0.0.0"])


if __name__ == "__main__":
    unittest.main()
