"""End to end: source files -> import -> HTTP API must equal the Python analysis."""

import tempfile
import unittest
from contextlib import closing
from math import isclose
from pathlib import Path

from database import connect, migrate
from database.importers import import_statsbomb_match
from football_events import analyze_events
from loader import load_json, load_match_with_events
from passing import analyze_passes
from shots import timeline

try:
    from fastapi.testclient import TestClient

    from api.app import create_app
    from api.settings import Settings
except ImportError:  # the standard-library-only environment
    TestClient = None

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
DEMOS = [(ROOT / "examples/demo", 2, 27, 1), (ROOT / "examples/events-demo", 2, 27, 2)]
FIXTURES = [(RAW, 2, 27, match_id)
            for match_id in (3754013, 3754045, 3754085, 3754174, 3754229)]
HAS_FIXTURES = all((RAW / "events" / f"{m}.json").is_file() for *_, m in FIXTURES)


@unittest.skipIf(TestClient is None, "FastAPI is not installed")
class ReconciliationTests(unittest.TestCase):
    def serve(self, selections):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        db = Path(temporary.name) / "matchlens.db"
        with closing(connect(db)) as conn:
            migrate(conn)
            for data_dir, competition, season, match in selections:
                import_statsbomb_match(conn, competition, season, match, data_dir)
        client = TestClient(create_app(Settings(db, RAW, ROOT)), base_url="http://localhost")
        self.addCleanup(client.close)
        return client

    def get(self, client, path, **params):
        response = client.get(f"/api/v1{path}", params=params)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertNotIn(str(ROOT), response.text)
        return response.json()

    def reconcile(self, client, data_dir, competition, season, match_id):
        result, events = load_match_with_events(competition, season, match_id, data_dir)
        report = analyze_events(result, events)
        passing = analyze_passes(result, events)
        shooting = timeline(result)
        source = "synthetic" if report["synthetic"] else "statsbomb"
        listed = self.get(client, "/matches", limit=200)["items"]
        found, = [m for m in listed
                  if (m["source"], m["source_ref"]) == (source, str(match_id))]
        stats = self.get(client, f"/matches/{found['id']}/stats")
        coverage = report["coverage"]
        self.assertEqual(stats["event_coverage"], coverage)
        self.assertEqual(stats["warnings"], list(result.warnings))

        def recorded(value):
            return value if coverage == "bounded" else value or None

        sides = (result.home, result.away)
        for side, team, events_team, passes_team, shots_team in zip(
                stats["teams"], sides, report["teams"], passing["teams"], shooting["teams"],
                strict=True):
            self.assertEqual(side["official_goals"], team.official_goals)
            self.assertEqual(
                [side[k] for k in ("shots", "shot_goals", "missing_xg", "shots_on_target",
                                   "unknown_shot_outcomes")],
                [recorded(v) for v in (team.shots, team.goals, team.missing_xg,
                                       shots_team["on_target"],
                                       shots_team["unknown_outcomes"])])
            if side["xg"] is not None:
                self.assertTrue(isclose(side["xg"], team.xg, rel_tol=1e-12))
            self.passes(side["passes"], passes_team, recorded)
            self.assertEqual(side["counts"], events_team["counts"])
            self.assertEqual(side["unattributed"], events_team["unattributed"])
            self.assertEqual(side["staff_sanctions"], events_team["staff_sanctions"])

            served = {p["source_ref"]: p for p in side["players"]}
            # No one missing and no one extra.
            self.assertEqual(set(served), {str(p["player_id"]) for p in events_team["players"]})
            for player in events_team["players"]:
                counts = dict(served[str(player["player_id"])]["counts"])
                counts.pop("corners_awarded", None)
                self.assertEqual(counts, player["counts"], player["name"])
            for player in passes_team["players"]:
                self.passes(served[str(player["player_id"])]["passes"], player, recorded)
            for ref, player in served.items():
                own = [s for s in result.shots
                       if str(s.player_id) == ref and s.team_id == team.team_id]
                self.assertEqual(player["shots"], recorded(len(own)))
                self.assertEqual(player["shot_goals"],
                                 recorded(sum(s.outcome == "Goal" for s in own)))

        network = self.get(client, f"/matches/{found['id']}/passing")
        self.assertEqual(network["event_coverage"], coverage)
        for team, expected, side in zip(network["teams"], passing["teams"], stats["teams"],
                                        strict=True):
            self.passes(team, expected, recorded)
            for key in ("network_passes", "unmapped", "unattributed"):
                self.assertEqual(team[key], recorded(expected[key]), key)
            self.assertEqual(team["unlinked"],
                             recorded(expected["completed"] - expected["network_passes"]))
            refs = {p["player_id"]: p["source_ref"] for p in side["players"]}
            self.assertEqual(
                {(refs[e["sender"]], refs[e["recipient"]]): e["weight"] for e in team["edges"]},
                {(str(e["sender"]), str(e["recipient"])): e["weight"] for e in expected["edges"]})
            served = {refs[p["player_id"]]: p for p in team["players"]}
            self.assertEqual(set(served), {str(p["player_id"]) for p in expected["players"]})
            for player in expected["players"]:
                self.passes(served[str(player["player_id"])], player, recorded)

        page = self.get(client, f"/matches/{found['id']}/events", limit=1)
        self.assertEqual(page["total"], len(events))
        return stats

    def passes(self, served, expected, recorded):
        keys = ("attempts", "completed", "incomplete", "unknown")
        self.assertEqual([served[k] for k in keys], [recorded(expected[k]) for k in keys])
        both_known = None not in (served["completed"], served["incomplete"])
        if both_known and expected["accuracy"] is not None:
            self.assertTrue(isclose(served["accuracy"], expected["accuracy"], rel_tol=1e-12))
        else:
            self.assertIsNone(served["accuracy"])

    def test_synthetic_demos(self):
        client = self.serve(DEMOS)
        for selection in DEMOS:
            with self.subTest(match=selection[3]):
                self.reconcile(client, *selection)

    @unittest.skipUnless(HAS_FIXTURES, "private StatsBomb fixtures are not installed")
    def test_five_local_fixtures(self):
        client = self.serve(FIXTURES)
        for selection in FIXTURES:
            data_dir, competition, season, match_id = selection
            with self.subTest(match=match_id):
                stats = self.reconcile(client, *selection)
                events = load_json(data_dir / "events" / f"{match_id}.json")
                # Independent check of assists: goal shots name their key pass.
                keyed = sum(e["type"]["name"] == "Shot" and e["period"] <= 4
                            and e["shot"]["outcome"]["name"] == "Goal"
                            and "key_pass_id" in e["shot"] for e in events)
                self.assertEqual(sum(t["assists"] or 0 for t in stats["teams"]), keyed)


if __name__ == "__main__":
    unittest.main()
