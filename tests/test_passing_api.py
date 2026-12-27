"""Passing endpoint contract. Skipped when the optional API packages are absent."""

import sys
import unittest
from contextlib import closing, contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from api_fixture import insert  # noqa: E402
from test_api import ApiCase  # noqa: E402  (raises SkipTest without FastAPI)

from database import connect, transaction  # noqa: E402


@contextmanager
def writing(path):
    with closing(connect(path)) as conn, transaction(conn):
        yield conn


class PassingCase(ApiCase):
    """Each test states its own passes; the fixture's are removed."""

    def setUp(self):
        super().setUp()
        self.sql("DELETE FROM passes")
        self.sequence = 100

    def add(self, sender, recipient=None, completed: int | None = 1, *, match="bounded",
            team="alpha", period=1, minute: int | None = 10, start=(60.0, 40.0), end=(70.0, 40.0),
            subtype=None):
        self.sequence += 1
        with writing(self.fixture.db_path) as conn:
            event = insert(
                conn, "events", match_id=self.ids[match], source_ref=f"p-{self.sequence}",
                sequence=self.sequence, period=period, minute=minute, type="Pass", subtype=subtype,
                team_id=self.ids[team], player_id=self.ids[sender] if sender else None,
                x=start and start[0], y=start and start[1])
            insert(conn, "passes", event_id=event,
                   recipient_id=self.ids[recipient] if recipient else None, completed=completed,
                   end_x=end and end[0], end_y=end and end[1], goal_assist=0, shot_assist=0)

    def passing(self, match="bounded", **params):
        body = self.get(f"/matches/{self.ids[match]}/passing", **params)
        self.assertEqual(body["match_id"], self.ids[match])
        return body

    def team(self, match="bounded", side=0, **params):
        return self.passing(match, **params)["teams"][side]

    def player(self, team, name):
        found, = [p for p in team["players"] if p["player_id"] == self.ids[name]]
        return found

    def edges(self, team):
        names = {value: key for key, value in self.ids.items() if key[0] in "ab" and len(key) == 2}
        return [(names[e["sender"]], names[e["recipient"]], e["weight"]) for e in team["edges"]]


class NetworkTests(PassingCase):
    def test_lineups_and_passing_share_nickname_only_for_same_match_and_team(self):
        self.sql("UPDATE lineups SET nickname = ? WHERE match_id = ? AND player_id = ?",
                 "Ace", self.ids["bounded"], self.ids["a1"])
        self.add("a2", "a1")
        self.add("b1", "a1", team="beta")
        self.add("a1", match="partial")
        lineup = self.get(f"/matches/{self.ids['bounded']}/lineups")["teams"][0]
        stats = self.get(f"/matches/{self.ids['bounded']}/stats")["teams"][0]
        for team in (lineup, self.team(), stats):
            player = self.player(team, "a1")
            self.assertEqual((player["name"], player["nickname"]), ("Ann Striker", "Ace"))
            self.assertEqual(player["shirt_number"], self.player(lineup, "a1")["shirt_number"])
        self.assertIsNone(self.player(self.team("partial", side=1), "a1")["nickname"])
        other_team = self.player(self.team(side=1), "a1")
        self.assertEqual((other_team["nickname"], other_team["shirt_number"]), (None, None))

    def test_edges_are_directed_and_ordered(self):
        for _ in range(2):
            self.add("a1", "a2")
        self.add("a2", "a1")
        team = self.team()
        self.assertEqual(self.edges(team), [("a1", "a2", 2), ("a2", "a1", 1)])
        self.assertEqual((team["completed"], team["network_passes"], team["unlinked"]), (3, 3, 0))
        self.assertEqual(self.player(team, "a1")["received"], 1)
        self.assertEqual(self.player(team, "a2")["received"], 2)

    def test_incomplete_evidence_never_forms_an_edge(self):
        self.add("a1", "a2")
        self.add(None, "a2")                  # no passer
        self.add("a1")                        # no recipient
        self.add("a2", "a2")                  # self pass
        self.add("a1", "a2", completed=None)  # unknown outcome
        self.add("a1", "a2", completed=0, end=None)
        team = self.team()
        self.assertEqual(self.edges(team), [("a1", "a2", 1)])
        self.assertEqual(
            [team[k] for k in ("attempts", "completed", "incomplete", "unknown",
                               "network_passes", "unlinked", "unmapped", "unattributed")],
            [6, 4, 1, 1, 1, 3, 1, 1])
        self.assertEqual(team["completed"], team["network_passes"] + team["unlinked"])
        self.assertEqual(team["accuracy"], 4 / 5)
        sender = self.player(team, "a1")
        self.assertEqual((sender["attempts"], sender["completed"], sender["incomplete"],
                          sender["unknown"], sender["accuracy"]), (4, 2, 1, 1, 2 / 3))

    def test_players_carry_the_lineup_and_substitutes_keep_their_own_node(self):
        self.add("a2", "a3")
        self.add("a3", "a1")
        team = self.team()
        self.assertEqual([p["player_id"] for p in team["players"]],
                         sorted(self.ids[n] for n in ("a1", "a2", "a3")))
        starter = self.player(team, "a2")
        self.assertEqual(
            [starter[k] for k in ("name", "shirt_number", "position", "starter")],
            ["Amy Mid", 8, "Center Midfield", True])
        substitute = self.player(team, "a3")  # no lineup row in the fixture
        self.assertEqual(
            [substitute[k] for k in ("name", "shirt_number", "position", "starter",
                                     "attempts", "received")],
            ["Ava Sub", None, None, None, 1, 1])

    def test_position_needs_three_located_passes(self):
        self.add("a1", start=(10.0, 20.0))
        self.add("a1", start=(20.0, 30.0))
        self.add("a1", start=None)
        player = self.player(self.team(), "a1")
        self.assertEqual((player["x"], player["y"], player["located"]), (None, None, 2))
        self.add("a1", completed=0, start=(60.0, 40.0))
        body = self.passing()
        self.assertEqual(body["min_located"], 3)
        player = self.player(body["teams"][0], "a1")
        self.assertEqual((player["x"], player["y"], player["located"]), (30.0, 30.0, 3))
        self.assertEqual(body["teams"][0]["unmapped"], 1)

    def test_teams_are_home_then_away_with_provenance(self):
        body = self.passing()
        self.assertEqual([(t["team_id"], t["name"], t["side"]) for t in body["teams"]],
                         [(self.ids["alpha"], "Alpha", "home"),
                          (self.ids["beta"], "Beta", "away")])
        self.assertEqual(
            [body[k] for k in ("source", "source_ref", "synthetic", "event_coverage",
                               "coordinate_system")],
            ["statsbomb", "1", False, "bounded",
             "statsbomb_120x80 (attacking left to right)"])
        empty = body["teams"][1]
        self.assertEqual((empty["attempts"], empty["accuracy"], empty["players"], empty["edges"]),
                         (0, None, [], []))


class FilterTests(PassingCase):
    def test_period_and_minute_filters_are_inclusive(self):
        self.add("a1", "a2", period=1, minute=10)
        self.add("a1", "a2", period=1, minute=20)
        self.add("a1", "a2", period=2, minute=50)
        self.add("a1", "a2", period=2, minute=None)
        self.add("a1", "a2", period=5, minute=130)  # shootout rows are never read
        for params, attempts, untimed in (
            ({}, 4, 0), ({"period": 1}, 2, 0), ({"period": 2}, 2, 0),
            ({"minute_from": 20}, 2, 1), ({"minute_to": 20}, 2, 1),
            ({"minute_from": 10, "minute_to": 10}, 1, 1),
            ({"period": 1, "minute_from": 11}, 1, 0), ({"period": 4}, 0, 0),
        ):
            with self.subTest(**params):
                body = self.passing("bounded", **params)
                self.assertEqual(body["teams"][0]["attempts"], attempts)
                self.assertEqual(body["untimed"], untimed)
                self.assertEqual((body["periods"], body["max_minute"]), ([1, 2], 50))

    def test_restarts_count_as_passes_but_do_not_move_the_node(self):
        for _ in range(3):
            self.add("a1", "a2", start=(60.0, 40.0))
        for subtype in ("Throw-in", "Corner", "Free Kick", "Goal Kick", "Kick Off"):
            self.add("a1", "a2", start=(1.0, 1.0), subtype=subtype)
        player = self.player(self.team(), "a1")
        self.assertEqual((player["x"], player["y"], player["located"]), (60.0, 40.0, 3))
        self.assertEqual(player["completed"], 8)

    def test_a_self_pass_is_not_a_reception(self):
        self.add("a1", "a1")
        self.assertEqual(self.player(self.team(), "a1")["received"], 0)

    def test_no_passes_has_no_maximum_minute(self):
        body = self.passing()
        self.assertEqual((body["periods"], body["max_minute"]), ([], None))

    def test_bad_filters(self):
        path = f"/matches/{self.ids['bounded']}/passing"
        for params in ({"period": 0}, {"period": 5}, {"minute_from": -1}, {"minute_to": 201},
                       {"minute_from": 30, "minute_to": 29}, {"minutes": 3},
                       {"period": "first"}):
            with self.subTest(**params):
                self.error(path, 422, "invalid_request", **params)
        self.error("/matches/999/passing", 404, "not_found")


class CoverageTests(PassingCase):
    def test_partial_coverage_reports_unobserved_counts_as_null(self):
        self.add("b1", "b2", match="partial", team="beta")
        team = self.team("partial")
        self.assertEqual(
            [team[k] for k in ("attempts", "completed", "incomplete", "unknown", "accuracy",
                               "network_passes", "unlinked", "unmapped", "unattributed")],
            [1, 1, None, None, None, 1, None, None, None])
        self.assertEqual(self.player(team, "b1")["received"], None)
        self.assertEqual(self.player(team, "b2")["received"], 1)
        self.assertEqual(self.player(team, "b2")["attempts"], None)
        other = self.team("partial", side=1)
        self.assertEqual({other[k] for k in ("attempts", "completed", "network_passes")}, {None})

    def test_unknown_coverage_has_no_teams(self):
        self.add("b1", "b2", match="unavailable", team="beta")
        for match, coverage in (("unavailable", "unavailable"), ("dfl_match", "not_imported")):
            with self.subTest(match=match):
                body = self.passing(match)
                self.assertEqual(
                    [body[k] for k in ("event_coverage", "teams", "periods", "max_minute",
                                       "untimed")],
                    [coverage, [], [], None, 0])


class ShotAssistTests(PassingCase):
    def test_stats_count_shot_assists(self):
        self.add("a1", "a2")
        self.sql("UPDATE passes SET shot_assist = 1")
        alpha, beta = self.get(f"/matches/{self.ids['bounded']}/stats")["teams"]
        self.assertEqual((alpha["shot_assists"], alpha["assists"], beta["shot_assists"]), (1, 0, 0))
        counts = {p["player_id"]: p["shot_assists"] for p in alpha["players"]}
        self.assertEqual((counts[self.ids["a1"]], counts[self.ids["a2"]]), (1, 0))
        partial = self.get(f"/matches/{self.ids['partial']}/stats")["teams"][0]
        self.assertIsNone(partial["shot_assists"])


if __name__ == "__main__":
    unittest.main()
