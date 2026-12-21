"""Multi-match acceptance tests, using only synthetic local files."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from batch import MatchKey, analyze_batch
from export import ExportError, build_batch_export, build_export, validate_batch_export
from loader import load_match
from test_engine import fixture, shot

A = MatchKey(7, 8, 99)
B = MatchKey(7, 8, 100)
BAD = MatchKey(7, 8, 101)


def record(key):
    data = fixture()
    data["competition"]["competition_id"] = key.competition_id
    data["season"]["season_id"] = key.season_id
    data["match_id"] = key.match_id
    return data


class BatchTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        second = record(B)
        second["home_team"] = {"home_team_id": 3, "home_team_name": "Home"}
        second["away_team"] = {"away_team_id": 1, "away_team_name": "Home"}
        second["away_score"] = 2
        self.save("matches/7/8.json", [record(A), second, record(BAD)])
        self.save("events/99.json", [shot(xg=0.25), shot("b", period=5)])
        self.save("events/100.json", [shot(xg=0.4), shot("b", xg=None, outcome="Saved")])
        self.save("events/101.json", [])
        (self.root / "events/101.json").write_text("{", encoding="utf-8")

    def save(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, "-B", str(Path(__file__).resolve().parents[1] / "match_analysis.py"),
             "--data-dir", str(self.root), "--competition-id", "7", "--season-id", "8", *args],
            cwd=self.root, capture_output=True, text=True,
        )

    def test_partial_deduplicated_order_independent(self):
        keys = [B, A, BAD, A, BAD]
        result = analyze_batch(keys, self.root)
        self.assertEqual(result, analyze_batch(reversed(keys), self.root))
        self.assertEqual(result.status, "partial")
        self.assertEqual([f.key for f in result.failures], [BAD])
        self.assertNotIn(str(self.root), result.failures[0].reason)
        self.assertEqual([t.team_id for t in result.totals], [1, 2, 3])
        team = result.totals[0]
        self.assertEqual((team.matches, team.shots, team.goals, team.official_goals), (2, 3, 2, 3))
        self.assertAlmostEqual(team.xg, 0.65)
        self.assertEqual(team.missing_xg, 1)
        self.assertEqual(result.totals[1].shots, 0)

    def test_seasons_and_competitions_stay_separate(self):
        keys = [A, MatchKey(7, 9, 99), MatchKey(8, 8, 99)]
        for key in keys[1:]:
            self.save(f"matches/{key.competition_id}/{key.season_id}.json", [record(key)])
        result = analyze_batch(keys, self.root, team_id=1)
        self.assertEqual([(t.competition_id, t.season_id, t.matches) for t in result.totals],
                         [(7, 8, 1), (7, 9, 1), (8, 8, 1)])

    def test_filtered_export_matches_individual_reports(self):
        doc = build_batch_export(analyze_batch([B, A], self.root, team_id=1))
        reports = [build_export(load_match(*key, self.root)) for key in (A, B)]
        self.assertEqual(doc["matches"], reports)
        self.assertEqual(len(doc["totals"]), 1)
        for field in ("shots", "goals", "official_goals", "missing_xg", "xg"):
            self.assertEqual(doc["totals"][0][field], reports[0]["home"][field] + reports[1]["away"][field])

    def test_reject_invalid_batch_documents(self):
        for change in ("duplicate", "total", "nested", "status", "version"):
            doc = build_batch_export(analyze_batch([A, BAD], self.root))
            if change == "duplicate":
                doc["matches"].append(doc["matches"][0])
            elif change == "total":
                doc["totals"][0]["shots"] += 1
            elif change == "nested":
                doc["matches"][0]["home"]["xg"] = 0
            elif change == "status":
                doc["status"] = "complete"
            else:
                doc["batch_schema_version"] = "2"
            with self.subTest(change=change), self.assertRaises(ExportError):
                validate_batch_export(doc)

    def test_failed_and_empty(self):
        missing = MatchKey(9, 8, 22)
        result = analyze_batch([missing, BAD], self.root)
        self.assertEqual(result.status, "failed")
        self.assertEqual(len(result.failures), 2)
        self.assertEqual(result.totals, ())
        self.assertEqual(analyze_batch([A], self.root, team_id=555).status, "empty")

    def test_invalid_date_does_not_block_valid_export(self):
        invalid = record(B)
        invalid["match_date"] = "bad"
        self.save("matches/7/8.json", [record(A), invalid])
        doc = build_batch_export(analyze_batch([A, B], self.root))
        self.assertEqual(doc["status"], "partial")
        self.assertEqual(doc["failures"][0]["match_id"], 100)

    def test_cli_partial_report(self):
        run = self.cli("--match-id", "99", "--match-id", "101", "--export-json", "out.json")
        self.assertEqual(run.returncode, 3, run.stderr)
        self.assertIn("Batch partial", run.stdout)
        self.assertIn("101.json", run.stderr)
        doc = json.loads((self.root / "out.json").read_text(encoding="utf-8"))
        validate_batch_export(doc)
        self.assertEqual(doc["status"], "partial")
        self.assertEqual(len(doc["matches"]), 1)

    def test_cli_team_discovery_skips_unrelated_bad_events(self):
        run = self.cli("--team-id", "3")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("Fixture 7:8:100", run.stdout)
        self.assertNotIn("Fixture 7:8:99", run.stdout)
        self.assertNotIn("(ID 1)", run.stdout)

    def test_cli_explicit_keys(self):
        run = self.cli("--fixture", "7:8:100", "--fixture", "7:8:99")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("Batch complete: 2 matches", run.stdout)
        self.assertEqual(self.cli("--batch", "--match-id", "101").returncode, 1)
        self.assertEqual(self.cli("--team-id", "555").returncode, 1)
