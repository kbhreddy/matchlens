"""Synthetic pass fixtures exercise evidence, eligibility and output boundaries."""

import json
import subprocess
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

from analysis import analyze_match
from export import ExportError
from models import MatchDataError
from passing import analyze_passes, write_pass_json
from test_engine import fixture, shot


def attempt(eid="p", sender=10, target=11, team=1, period=1):
    return {
        "id": eid, "type": {"name": "Pass"}, "period": period, "minute": 3,
        "team": {"id": team}, "player": {"id": sender, "name": "Sam"},
        "location": [10, 20],
        "pass": {"recipient": {"id": target, "name": "Sam"}, "end_location": [40, 30]},
    }


def report(*events):
    return analyze_passes(analyze_match(fixture(), list(events)), events)


class PassingTests(unittest.TestCase):
    def test_known_outcomes_and_denominator(self):
        events = [attempt()]
        for name in ("Incomplete", "Pass Offside", "Out", "Injury Clearance", "Unknown", "Other"):
            event = attempt(name)
            event["pass"]["outcome"] = {"name": name}
            events.append(event)
        home, away = report(*events)["teams"]
        self.assertEqual((home["attempts"], home["completed"], home["incomplete"]), (7, 1, 4))
        self.assertEqual((home["unknown"], home["denominator"], home["accuracy"]), (2, 5, .2))
        self.assertEqual(home["network_passes"], 1)
        self.assertIsNone(away["accuracy"])

    def test_null_and_empty_outcomes(self):
        a, b = attempt(), attempt("b")
        a["pass"]["outcome"] = None
        b["pass"]["outcome"] = {}
        team = report(a, b)["teams"][0]
        self.assertEqual(team["unknown"], 2)
        self.assertIsNone(team["accuracy"])
        self.assertEqual(team["edges"], [])

    def test_missing_ids_and_self_pass(self):
        a, b = attempt(), attempt("b")
        del a["pass"]["recipient"], b["player"]
        team = report(a, b, attempt("c", target=10))["teams"][0]
        self.assertEqual(team["completed"], 3)
        self.assertEqual(team["unattributed"], 1)
        self.assertEqual(team["edges"], [])
        self.assertEqual(team["players"][0]["attempts"], 2)

    def test_direction_identity_and_team_boundaries(self):
        home, away = report(attempt(), attempt("b"), attempt("c", 11, 10),
                            attempt("d", team=2))["teams"]
        self.assertEqual(home["edges"], [
            {"sender": 10, "recipient": 11, "weight": 2},
            {"sender": 11, "recipient": 10, "weight": 1}])
        self.assertEqual(away["network_passes"], 1)
        self.assertEqual([p["completed"] for p in home["players"]], [2, 1])
        self.assertIsNone(away["players"][1]["accuracy"])

    def test_unmapped_keeps_network_and_totals(self):
        event = attempt()
        del event["location"]
        event["pass"]["end_location"] = [121, 80]
        doc = report(event)
        self.assertEqual(doc["teams"][0]["unmapped"], 1)
        self.assertEqual(doc["teams"][0]["network_passes"], 1)
        self.assertIsNone(doc["passes"][0]["end"])

    def test_period_and_event_selection(self):
        doc = report(shot(), attempt(period=4), attempt("b", period=5))
        self.assertEqual([r["event_id"] for r in doc["passes"]], ["p"])

    def test_malformed_input_is_not_a_completion(self):
        invalid = attempt()
        del invalid["pass"]
        for events in [(invalid,), (attempt(), attempt()), (attempt(team=3),)]:
            with self.assertRaises(MatchDataError):
                report(*events)

    def test_roundtrip_and_exclusive_write(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.json"
            doc = report(attempt())
            write_pass_json(doc, path)
            self.assertEqual(json.loads(path.read_text()), doc)
            with self.assertRaises(ExportError):
                write_pass_json(doc, path)

    def test_core_cli(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, records in [("matches/7/8.json", [fixture()]), ("events/99.json", [attempt()])]:
                path = root / name
                path.parent.mkdir(parents=True)
                path.write_text(json.dumps(records))
            script = Path(__file__).resolve().parents[1] / "match_analysis.py"
            run = subprocess.run([sys.executable, "-B", "-S", str(script), "--competition-id", "7",
                                  "--season-id", "8", "--match-id", "99", "--data-dir", tmp,
                                  "--pass-json", "passes.json", "--export-json", "single.json"],
                                 cwd=tmp, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(json.loads((root / "passes.json").read_text()), report(attempt()))
            self.assertNotIn("passes", json.loads((root / "single.json").read_text()))

    @unittest.skipUnless(find_spec("mplsoccer") and find_spec("matplotlib"), "optional graphics")
    def test_map_network_and_empty_side(self):
        from pass_plots import pass_figure, write_pass_report
        events = [attempt()]
        result = analyze_match(fixture(), events)
        doc = analyze_passes(result, events)
        fig = pass_figure(result, doc)
        self.assertEqual(fig.axes[1].images[0].get_array().tolist(), [[0, 1], [0, 0]])
        self.assertEqual(list(fig.axes[0].collections[-1].get_offsets()[0]), [40, 30])
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "out"
            write_pass_report(result, doc, path)
            self.assertTrue((path / "passing.png").read_bytes().startswith(b"\x89PNG"))
            with self.assertRaises(ExportError):
                write_pass_report(result, doc, path)
