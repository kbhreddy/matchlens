"""Synthetic fixtures for the public engine and CLI. No downloaded files needed."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from analysis import analyze_match
from loader import load_match
from models import MatchDataError


def fixture():
    return {
        "match_id": 99, "match_date": "2020-01-02",
        "competition": {"competition_id": 7, "competition_name": "Cup"},
        "season": {"season_id": 8, "season_name": "2020"},
        "home_team": {"home_team_id": 1, "home_team_name": "Home"},
        "away_team": {"away_team_id": 2, "away_team_name": "Away"},
        "home_score": 1, "away_score": 0,
    }


def shot(event_id="a", team=1, period=1, xg=0.321, outcome="Goal"):
    return {
        "id": event_id, "period": period, "type": {"name": "Shot"},
        "team": {"id": team}, "player": {"id": 22}, "minute": 12,
        "location": [100, 40],
        "shot": {"outcome": {"name": outcome}, "statsbomb_xg": xg},
    }


class EngineTests(unittest.TestCase):
    def test_identity_and_evidence(self):
        match = fixture()
        match["away_team"]["away_team_name"] = "Home"
        events = [shot(), shot("b", 2, outcome="Saved", xg=0.1)]
        result = analyze_match(match, events)
        self.assertEqual((result.home.goals, result.away.goals), (1, 0))
        self.assertEqual(result.away.xg, 0.1)
        self.assertEqual(result.home.xg, 0.321)
        self.assertEqual(result.warnings, ())
        events[0]["location"][0] = 0
        first = result.shots[0]
        self.assertEqual((first.event_id, first.player_id, first.minute), ("a", 22, 12))
        self.assertEqual(first.location, (100, 40))

    def test_absent_null_zero_and_score_warning(self):
        missing = shot()
        del missing["shot"]["statsbomb_xg"], missing["location"]
        result = analyze_match(fixture(), [missing, shot("b", xg=None), shot("c", xg=0)])
        self.assertEqual([s.xg for s in result.shots], [None, None, 0])
        self.assertIsNone(result.shots[0].location)
        self.assertEqual((result.home.missing_xg, result.home.shots), (2, 3))
        self.assertIn("2 shots have no xG", result.home.coverage_warning)
        self.assertIn("shot goals (3-0)", result.score_warning)
        self.assertEqual(len(result.warnings), 2)

    def test_periods_and_non_shots(self):
        events = [shot(period=4), shot("b", period=5),
                  {"period": 5, "type": {"name": "Pass"}},
                  {"period": 1, "type": {"name": "Own Goal Against"}}]
        result = analyze_match(fixture(), events)
        self.assertEqual((result.total_events, result.shootout_events), (4, 2))
        self.assertEqual((result.home.shots, result.away.shots), (1, 0))
        self.assertEqual([s.period for s in result.shots], [4])

    def test_invalid_events_fail_with_context(self):
        for event in [shot(), shot("b", team=3), {}, shot("b", xg=-1),
                      shot("b", period=0), shot("b", xg=float("nan")), shot("b", xg="0.5")]:
            with self.subTest(event=event), self.assertRaisesRegex(MatchDataError, "index 1"):
                analyze_match(fixture(), [shot(), event])

    def test_invalid_metadata_and_event_list(self):
        match = fixture()
        match["away_team"]["away_team_id"] = 1
        for data, events in [(match, []), ({}, []), (fixture(), {})]:
            with self.assertRaises(MatchDataError):
                analyze_match(data, events)


class FileAndCliTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.matches = self.root / "matches/7/8.json"
        self.events = self.root / "events/99.json"
        for path, records in [(self.matches, [fixture()]), (self.events, [shot()])]:
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(records), encoding="utf-8")

    def cli(self):
        script = Path(__file__).resolve().parents[1] / "match_analysis.py"
        return subprocess.run(
            [sys.executable, "-B", str(script), "--competition-id", "7",
             "--season-id", "8", "--match-id", "99", "--data-dir", str(self.root)],
            cwd=self.root, capture_output=True, text=True,
        )

    def test_alternate_selection_and_exact_report(self):
        result = load_match(7, 8, 99, self.root)
        self.assertEqual((result.competition_id, result.season_id, result.match_id), (7, 8, 99))
        run = self.cli()
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout, """MatchLens: match analysis
Cup 2020, 2020-01-02
Final score: Home 1-0 Away
Total events: 1
Shootout events excluded: 0

Home: 1 shots, 1 shot goals, xG 0.32
Away: 0 shots, 0 shot goals, xG 0.00
""")

    def test_cli_warnings(self):
        self.events.write_text(json.dumps([shot(xg=None, outcome="Saved")]), encoding="utf-8")
        run = self.cli()
        self.assertIn("Warning: 1 shots have no xG", run.stdout)
        self.assertIn("Note: shot goals (0-0) differ", run.stdout)

    def test_missing_file_and_cli_failure(self):
        self.events.unlink()
        with self.assertRaisesRegex(MatchDataError, "99.json"):
            load_match(7, 8, 99, self.root)
        run = self.cli()
        self.assertNotEqual(run.returncode, 0)
        self.assertEqual(run.stdout, "")
        self.assertIn("Missing data file", run.stderr)
        self.assertNotIn("Traceback", run.stderr)

    def test_unknown_match(self):
        with self.assertRaisesRegex(MatchDataError, "Match 100 not found"):
            load_match(7, 8, 100, self.root)

    def test_bad_json(self):
        self.events.write_text("{", encoding="utf-8")
        with self.assertRaisesRegex(MatchDataError, "99.json"):
            load_match(7, 8, 99, self.root)

    def test_wrong_season(self):
        match = fixture()
        match["season"]["season_id"] = 10
        self.matches.write_text(json.dumps([match]), encoding="utf-8")
        with self.assertRaisesRegex(MatchDataError, "season"):
            load_match(7, 8, 99, self.root)

    def test_duplicate_metadata_never_picks_first(self):
        self.matches.write_text(json.dumps([fixture(), fixture()]), encoding="utf-8")
        with self.assertRaisesRegex(MatchDataError, "Ambiguous metadata"):
            load_match(7, 8, 99, self.root)

    def test_boolean_is_not_a_match_id(self):
        self.matches.write_text('[{"match_id": true}]', encoding="utf-8")
        with self.assertRaisesRegex(MatchDataError, "Invalid match list"):
            load_match(7, 8, 1, self.root)
