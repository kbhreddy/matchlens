"""Portable event evidence and CLI regressions. No provider files required."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from analysis import analyze_match
from football_events import analyze_events
from loader import load_match_with_events
from models import MatchDataError
from test_engine import fixture, shot

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples/events-demo"


def event(eid, kind, player=10, team=1, **fields):
    return dict(id=eid, period=1, type=dict(name=kind), team=dict(id=team),
                player=dict(id=player), minute=4, second=1, timestamp="00:04:01.123", **fields)


def analyze(*events):
    match = fixture()
    match["competition"]["competition_name"] = "Synthetic demo"
    return analyze_events(analyze_match(match, list(events)), events)


def credits(team, pid):
    return next(p["counts"] for p in team["players"] if p["player_id"] == pid)


class FootballEventTests(unittest.TestCase):
    def test_synthetic_match_dismissals_and_zeros(self):
        report = analyze_events(*load_match_with_events(2, 27, 2, DEMO))
        self.assertTrue(report["synthetic"])
        self.assertEqual(report["coverage"], "bounded")
        home, away = report["teams"]
        first = credits(home, 10)
        self.assertEqual([first[k] for k in ("yellow_cards", "second_yellows",
                                            "straight_reds", "dismissals")], [1, 1, 0, 1])
        self.assertEqual(away["counts"]["straight_reds"], 1)
        self.assertEqual(away["counts"]["dismissals"], 1)
        self.assertEqual(home["counts"]["corners_taken"], 0)
        self.assertIsNone(away["counts"]["corners_awarded"])
        self.assertEqual(credits(away, 21)["substitutions"], 1)
        self.assertEqual(credits(away, 23)["substitutes_on"], 1)
        self.assertEqual(away["counts"]["substitutions"], 1)

    def test_linked_card_and_opposing_foul_are_not_extra_infractions(self):
        card = dict(card=dict(name="Second Yellow"))
        doc = analyze(event("b", "Bad Behaviour", bad_behaviour=card, related_events=["a"]),
                      event("a", "Foul Committed", foul_committed=card, related_events=["b", "c"]),
                      event("c", "Foul Won", team=2, related_events=["a"]))
        self.assertEqual(doc["events"][0]["duplicate_of"], "a")
        a, b = doc["teams"]
        self.assertEqual(a["counts"]["dismissals"], 1)
        self.assertEqual(a["counts"]["second_yellows"], 1)
        self.assertEqual(a["counts"]["fouls_committed"], 1)
        self.assertEqual(b["counts"]["fouls_won"], 1)

    def test_unknown_and_staff_sanctions(self):
        team = analyze(event("a", "Bad Behaviour", None, manager=dict(id=10, name="Coach"),
                             bad_behaviour=dict(card=dict(name="Red Card"))),
                       event("b", "Foul Committed", None,
                             foul_committed=dict(card=dict(name="Yellow Card"))),
                       event("c", "Bad Behaviour", bad_behaviour=dict(card=dict(name="Other"))),
                       event("d", "Foul Committed", foul_committed=dict(card=dict(name="Red Card"))),
                       )["teams"][0]
        self.assertEqual(team["staff_sanctions"], dict(straight_reds=1, dismissals=1))
        self.assertEqual(team["unattributed"], dict(fouls_committed=1, yellow_cards=1))
        self.assertEqual(team["counts"]["dismissals"], 1)
        self.assertEqual(credits(team, 10)["unknown_cards"], 1)
        self.assertIsNone(credits(team, 10)["yellow_cards"])

    def test_linked_sanctions_require_identifiable_recipient_and_card(self):
        def pair(first, second, player=10, **details):
            return (event("a", "Foul Committed", player, **details,
                          foul_committed=dict(card=dict(name=first))),
                    event("b", "Bad Behaviour", player, related_events=["a"], **details,
                          bad_behaviour=dict(card=dict(name=second))))

        with self.assertRaisesRegex(MatchDataError, "Conflicting linked dismissals"):
            analyze(*pair("Second Yellow", "Red Card"))
        staff = analyze(*pair("Red Card", "Red Card", None, manager=dict(id=8)))
        self.assertEqual(staff["teams"][0]["staff_sanctions"], dict(straight_reds=1, dismissals=1))
        unknown = analyze(*pair(None, None))
        self.assertEqual(unknown["teams"][0]["counts"]["unknown_cards"], 2)
        player, coach = pair("Red Card", "Red Card")
        coach.update(player=None, manager=dict(id=10))
        team = analyze(player, coach)["teams"][0]
        self.assertEqual(team["staff_sanctions"]["dismissals"], 1)
        self.assertEqual(credits(team, 10)["dismissals"], 1)

    def test_attempts_outcomes_and_defensive_actions(self):
        duels = [event(str(i), "Duel", duel=dict(type=dict(name="Tackle"), outcome=dict(name=o)))
                 for i, o in enumerate(("Won", "Success In Play", "Success Out", "Lost In Play",
                                        "Lost Out", None, "Unrecognized"))]
        rows = analyze(*duels, event("a", "Duel", duel=dict(type=dict(name="Aerial Lost"))),
                       event("b", "Block", block=dict(offensive=True)), event("c", "Block"),
                       event("d", "Ball Recovery", ball_recovery=dict(recovery_failure=True)),
                       event("e", "Pressure"), event("f", "Interception"), event("g", "Clearance"),
                       event("h", "Pass", **{"pass": dict(type=dict(name="Interception"))}))
        counts = rows["teams"][0]["counts"]
        self.assertEqual([counts[k] for k in ("tackle_attempts", "tackles_successful",
                                              "tackles_lost", "tackles_unknown")], [7, 3, 2, 2])
        for k in ("defensive_blocks", "ball_recovery_attempts", "failed_recoveries",
                  "pressures", "interception_attempts", "interception_passes", "clearances"):
            self.assertEqual(counts[k], 1)
        self.assertEqual(rows["events"][0]["timestamp"], "00:04:01.123")
        self.assertEqual(rows["events"][0]["outcome"], "Won")

    def test_restarts_pass_and_direct_shot_without_shootouts_or_play_pattern(self):
        passes = [event(kind, "Pass", **{"pass": dict(type=dict(name=kind))})
                  for kind in ("Free Kick", "Throw-in", "Corner", "Goal Kick", "Kick Off")]
        shots = []
        for i, kind in enumerate(("Free Kick", "Penalty", "Corner", "Penalty")):
            row = shot(str(i), period=(1, 2, 3, 5)[i])
            row["shot"]["type"] = dict(name=kind)
            shots.append(row)
        doc = analyze(*passes, *shots, event("open", "Pass", play_pattern=dict(name="From Corner"),
                                           **{"pass": {}}))
        counts = doc["teams"][0]["counts"]
        self.assertEqual([counts[k] for k in ("corners_taken", "free_kicks_taken", "penalties_taken",
                                              "throw_ins", "goal_kicks", "kick_offs")], [2, 2, 1, 1, 1, 1])
        self.assertEqual(doc["shootout_events"], 1)
        self.assertEqual(len(doc["events"]), 8)

    def test_offside_recipient_unlinked_linked_and_missing(self):
        data = dict(outcome=dict(name="Pass Offside"), recipient=dict(id=11))
        doc = analyze(event("a", "Pass", **{"pass": data}),
                      event("b", "Offside", 12, related_events=["c"]),
                      event("c", "Pass", **{"pass": data}),
                      event("d", "Pass", **{"pass": dict(outcome=data["outcome"])}))
        team = doc["teams"][0]
        self.assertEqual(team["counts"]["offsides"], 3)
        self.assertIsNone(credits(team, 10)["offsides"])
        self.assertEqual(credits(team, 11)["offsides"], 1)
        self.assertEqual(credits(team, 12)["offsides"], 1)
        self.assertEqual(team["unattributed"]["offsides"], 1)
        self.assertEqual(doc["events"][2]["duplicate_of"], "b")
        self.assertEqual(doc["events"][2]["recipient_id"], 11)
        self.assertTrue(doc["events"][2]["recipient_conflict"])

    def test_excluded_shootout_does_not_change_coverage_or_require_fields(self):
        _, events = load_match_with_events(2, 27, 2, DEMO)
        excluded = dict(period=5, index=len(events) + 1)
        self.assertEqual(analyze(excluded)["coverage"], "unavailable")
        report = analyze(*events, excluded)
        self.assertEqual(report["coverage"], "bounded")
        self.assertEqual(report["teams"], analyze(*events)["teams"])
        self.assertEqual(report["shootout_events"], 1)

    def test_multiple_offside_links_preserve_evidence_regardless_of_order(self):
        def offside_pass(eid, pid):
            data = dict(outcome=dict(name="Pass Offside"), recipient=dict(id=pid))
            return event(eid, "Pass", **{"pass": data})

        for links in (["a", "b"], ["b", "a"]):
            offside = event("o", "Offside", None, related_events=links)
            known = offside_pass("a", 11)
            team = analyze(offside, known, offside_pass("b", None))["teams"][0]
            self.assertEqual(credits(team, 11)["offsides"], 1)
            conflict = analyze(offside, known, offside_pass("b", 12))
            self.assertTrue(conflict["events"][0]["recipient_conflict"])
            self.assertEqual(conflict["teams"][0]["unattributed"], {"offsides": 1})
            other = event("other", "Offside", 11, related_events=["a"])
            with self.assertRaisesRegex(MatchDataError, "multiple offsides"):
                analyze(offside, known, other)

    def test_half_flags_override_complete_looking_indexes(self):
        for i, key, flag in ((0, "half_start", "late_video_start"),
                             (-1, "half_end", "early_video_end"),
                             (-1, "half_end", "match_suspended")):
            with self.subTest(flag=flag):
                match, events = load_match_with_events(2, 27, 2, DEMO)
                events[i][key] = {flag: True}
                report = analyze_events(match, events)
                self.assertEqual(report["coverage"], "partial")
                self.assertIsNone(report["teams"][0]["counts"]["corners_taken"])
                self.assertEqual(report["teams"][1]["counts"]["corners_taken"], 1)

    def test_direct_kickoff_shot(self):
        kickoff = shot()
        kickoff["shot"]["type"] = dict(name="Kick Off")
        self.assertEqual(analyze(kickoff)["teams"][0]["counts"]["kick_offs"], 1)

    def test_empty_partial_gaps_and_unknown_players(self):
        self.assertEqual(analyze()["coverage"], "unavailable")
        self.assertIsNone(analyze()["teams"][0]["counts"]["pressures"])
        match, events = load_match_with_events(2, 27, 2, DEMO)
        events[3]["index"] += 1
        doc = analyze_events(match, events)
        self.assertEqual(doc["coverage"], "partial")
        self.assertIsNone(doc["teams"][0]["counts"]["corners_taken"])
        self.assertEqual(doc["teams"][1]["counts"]["corners_taken"], 1)
        doc = analyze(event("a", "Substitution", None, substitution={}))
        self.assertEqual(doc["teams"][0]["players"], [])
        self.assertEqual(doc["teams"][0]["unattributed"], dict(substitutions=1, substitutes_on=1))

    def test_reject_invalid_and_duplicate_records(self):
        a = event("a", "Pressure")
        for events in ((a, a), (a, event("a", "Clearance")), (event("", "Clearance"),),
                       (event("a", "Pressure", team=True),), (event("a", "Pressure", team=3),),
                       (event("a", "Duel", duel={}),), (event("a", "Pass"),),
                       (event("a", "Substitution", substitution=dict(replacement=dict(id=10))),)):
            with self.subTest(events=events), self.assertRaises(MatchDataError):
                analyze(*events)

    def test_scope_and_snapshot(self):
        m = fixture()
        for cid, name in ((2, "Premier League"), (7, "Ligue 1"), (9, "1. Bundesliga"),
                          (11, "La Liga"), (12, "Serie A"), (16, "Champions League"),
                          (99, "La Liga"), (2, "Cup")):
            m["competition"].update(competition_id=cid, competition_name=name)
            match = analyze_match(m, [])
            if cid in (16, 99) or name == "Cup":
                with self.assertRaises(MatchDataError):
                    analyze_events(match, [])
            else:
                self.assertFalse(analyze_events(match, [])["synthetic"])
                with self.assertRaises(MatchDataError):
                    analyze_events(match, [event("a", "Pressure")])

    def test_single_match_cli_core_compatibility_and_no_overwrite(self):
        def run(*flags):
            return subprocess.run([sys.executable, "-S", str(ROOT / "match_analysis.py"),
                                   "--data-dir", str(DEMO), "--match-id", "2", *flags],
                                  capture_output=True, text=True)
        with TemporaryDirectory() as tmp:
            path, original = Path(tmp) / "events.json", Path(tmp) / "v2.json"
            output = run("--events-json", path, "--export-json", original)
            self.assertEqual(output.returncode, 0, output.stderr)
            self.assertEqual(output.stdout, run().stdout)
            self.assertEqual(json.loads(original.read_text())["schema_version"], "1.0.0")
            self.assertEqual(json.loads(path.read_text()), analyze_events(*load_match_with_events(2, 27, 2, DEMO)))
            self.assertEqual(run("--events-json", path).returncode, 1)
            self.assertEqual(run("--events-json", path, "--batch").returncode, 2)
