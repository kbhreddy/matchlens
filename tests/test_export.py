"""Contract tests against JSON-native values and the actual command line."""

import json
import subprocess
import sys
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from analysis import analyze_match
from export import ExportError, build_export, validate_export, write_export
from test_engine import fixture, shot

ROOT = Path(__file__).resolve().parents[1]


def sample():
    match = fixture()
    match["home_team"]["home_team_name"] = "Atlético"
    return analyze_match(match, [
        shot(xg=0.123456789), shot("b", xg=None, outcome="Saved"),
        shot("c", team=2, xg=0, outcome="Off T"), shot("d", period=5),
    ])


class ExportTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "report.json"

    def test_round_trip_and_documented_example(self):
        write_export(sample(), self.path)
        doc = json.loads(self.path.read_text(encoding="utf-8"))
        validate_export(doc)
        self.assertEqual(doc["schema_version"], "1.0.0")
        self.assertIsNone(doc["source"]["revision"])
        self.assertEqual(doc["home"]["xg"], 0.123456789)
        self.assertEqual([s["xg"] for s in doc["shots"]], [0.123456789, None, 0])
        self.assertEqual(doc["match"]["shootout_events"], 1)
        example = ROOT / "examples/match-v1.json"
        self.assertEqual(doc, json.loads(example.read_text(encoding="utf-8")))

    def test_missing_zero_and_empty(self):
        doc = build_export(analyze_match(fixture(), [
            shot(xg=None), shot("b", team=2, xg=0, outcome="Saved")]))
        self.assertEqual(doc["home"]["xg"], doc["away"]["xg"])
        self.assertEqual(doc["home"]["missing_xg"], 1)
        self.assertEqual(doc["away"]["missing_xg"], 0)
        empty = build_export(analyze_match(fixture(), []))
        self.assertEqual(empty["shots"], [])
        self.assertIn("shot goals", empty["warnings"][0])

    def test_running_sum_preserved_despite_float_roundoff(self):
        result = analyze_match(fixture(), [shot(str(i), xg=0.1) for i in range(10)])
        doc = build_export(result)
        self.assertEqual(doc["home"]["xg"], result.home.xg)
        self.assertAlmostEqual(doc["home"]["xg"], 1.0)
        doc["home"]["xg"] = 1.000001
        with self.assertRaises(ExportError):
            validate_export(doc)

    def test_corrupt_documents(self):
        for path, value in [
            ("schema_version", "2.0.0"), ("source.revision", ""),
            ("match.match_id", True), ("match.date", "2026-02-30"),
            ("match.total_events", 3), ("home.team_id", 2), ("away.goals", 1),
            ("home.shots", 1), ("home.missing_xg", 0), ("home.xg", 0.12),
            ("home.xg", float("inf")), ("shots.0.xg", float("nan")),
            ("shots.0.team_id", 55), ("shots.0.period", 5), ("shots.0.player_id", -1),
            ("shots.0.location", [121, 5]), ("shots.1.event_id", "a"),
            ("shots.0.xg", False), ("shots.0.minute", "12"), ("warnings", ["wrong"]),
        ]:
            with self.subTest(path=path, value=value):
                doc = build_export(sample())
                obj = doc
                *parents, key = path.split(".")
                for part in parents:
                    obj = obj[int(part) if part.isdigit() else part]
                obj[key] = value
                with self.assertRaises(ExportError):
                    validate_export(doc)

    def test_closed_schema(self):
        doc = build_export(sample())
        doc["extra"] = 1
        with self.assertRaises(ExportError):
            validate_export(doc)
        del doc["extra"], doc["shots"][0]["xg"]
        with self.assertRaises(ExportError):
            validate_export(doc)

    def test_invalid_result_creates_no_file(self):
        with self.assertRaises(ExportError):
            write_export(replace(sample(), total_events=0), self.path)
        self.assertFalse(self.path.exists())

    def test_cli_export_and_no_overwrite(self):
        for name, records in [("matches/7/8.json", [fixture()]), ("events/99.json", [shot()])]:
            path = self.root / name
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(records), encoding="utf-8")

        def run(*args):
            return subprocess.run(
                [sys.executable, "-B", str(ROOT / "match_analysis.py"),
                 "--competition-id", "7", "--season-id", "8", "--match-id", "99",
                 "--data-dir", str(self.root), *args],
                capture_output=True, text=True, cwd=self.root,
            )

        args = ("--export-json", self.path.name, "--source-revision", "synthetic")
        result = run(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, run().stdout)
        doc = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(doc["source"]["revision"], "synthetic")
        self.path.write_text("keep me", encoding="utf-8")
        failure = run(*args)
        self.assertNotEqual(failure.returncode, 0)
        self.assertIn("Cannot write", failure.stderr)
        self.assertEqual(self.path.read_text(encoding="utf-8"), "keep me")
        self.assertNotEqual(run("--source-revision", "unused").returncode, 0)
