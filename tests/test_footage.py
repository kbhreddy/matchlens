"""Local job boundary, offline provider contract and private video lifetime."""

import json
import os
import sys
import tempfile
import time
import unittest
from contextlib import closing
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

if not (find_spec("fastapi") and (find_spec("httpx2") or find_spec("httpx"))):
    raise unittest.SkipTest("Optional API dependencies are missing")

sys.path.insert(0, str(Path(__file__).resolve().parent))

from api_fixture import build  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from api import fixtures  # noqa: E402
from api.app import create_app  # noqa: E402
from api.settings import Settings  # noqa: E402
from database import connect  # noqa: E402

ROOT = "/api/footage"
HEADERS = {"X-MatchLens": "1"}


def provider_payload():
    return {"errors": [], "response": [{
        "fixture": {"id": 42, "date": "2023-01-07T17:30:00+00:00", "status": {"short": "FT"}},
        "league": {"id": 39, "name": "Premier League", "country": "England", "season": 2022},
        "teams": {"home": {"name": "Red"}, "away": {"name": "Green"}},
    }]}


class WorkerCommandTests(unittest.TestCase):
    ENV = {"PATH": "/bin", "HOME": "/home/x", "API_FOOTBALL_KEY": "secret",
           "MATCHLENS_VISION_PYTHON": "/opt/rf/bin/python"}

    def test_default_workers_keep_the_api_interpreter_and_a_bare_environment(self):
        from api.footage import worker_command

        python, env = worker_command("api.vision_worker", self.ENV)
        self.assertEqual((python, env), (sys.executable, {"PATH": "/bin"}))

    def test_only_the_selected_vision_worker_gets_the_optional_interpreter(self):
        from api.footage import worker_command

        chosen = dict(self.ENV, MATCHLENS_PLAYER_DETECTOR="rfdetr")
        python, env = worker_command("api.vision_worker", chosen)
        self.assertEqual(python, "/opt/rf/bin/python")
        self.assertEqual(env["MATCHLENS_PLAYER_DETECTOR"], "rfdetr")
        self.assertNotIn("API_FOOTBALL_KEY", env)
        self.assertEqual(worker_command("api.video_worker", chosen)[0], sys.executable)
        explicit = dict(self.ENV, MATCHLENS_PLAYER_DETECTOR="yolox")
        self.assertEqual(worker_command("api.vision_worker", explicit)[0], sys.executable)


class FootageCase(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"API_FOOTBALL_KEY": ""}))
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        db = build(self.root)
        self.db = db.db_path
        self.app = create_app(Settings(self.db, db.data_dir, db.project_root))
        self.client = self.enterContext(TestClient(self.app, base_url="http://localhost"))
        self.key = "local-" + str(db.ids["bounded"])
        self.params = f"?fixture={self.key}&start=0&rights=1"

    def post(self, query, data=b""):
        return self.client.post(ROOT + "/jobs" + query, content=data, headers=HEADERS)

    def test_eligibility_excludes_synthetic_and_ambiguous_fixtures(self):
        with patch("api.fixtures.REVIEWED", ()):
            info = self.client.get(ROOT + "/catalogue").json()
        self.assertFalse(info["provider"])
        self.assertEqual(len(info["fixtures"]), 4)
        self.assertEqual({f["source"] for f in info["fixtures"]}, {"StatsBomb", "DFL"})
        with closing(connect(self.db)) as db:
            db.execute("UPDATE competitions SET country='Other' WHERE country='England'")
            db.execute("UPDATE seasons SET name='2015/2016' WHERE name='2022/2023'")
        self.assertEqual(fixtures.local_fixtures(self.db), [])

    def test_provider_only_sends_the_fixture_id_and_server_header(self):
        with patch.dict(os.environ, API_FOOTBALL_KEY="synthetic-only"), \
             patch("api.fixtures.HTTPSConnection") as factory:
            conn = factory.return_value
            response = conn.getresponse.return_value
            response.status = 200
            response.read.return_value = json.dumps(provider_payload()).encode()
            found = self.client.post(ROOT + "/lookup", json={"id": 42}, headers=HEADERS)
            self.assertEqual(found.json()["season"], "2022/2023")
            self.assertNotIn("synthetic-only", found.text)
            self.assertIn("football-42", self.app.state.verified)
            factory.assert_called_once_with("v3.football.api-sports.io", timeout=8)
            conn.request.assert_called_once_with("GET", "/fixtures?id=42",
                                                headers={"x-apisports-key": "synthetic-only"})
            response.status = 302
            with self.assertRaises(fixtures.FixtureError):
                fixtures.lookup(42)
            self.assertEqual(conn.request.call_count, 2)

    def test_match_kit_lookup_uses_team_ids_and_omits_unverified_colours(self):
        data = provider_payload()
        teams = data["response"][0]["teams"]
        teams["home"]["id"], teams["away"]["id"] = 12, 17
        def row(team, color):
            return {"team": {"id": team, "colors": {"player": {"primary": color}}}}
        with patch.dict(os.environ, API_FOOTBALL_KEY="synthetic-only"), \
             patch("api.fixtures.HTTPSConnection") as factory:
            conn = factory.return_value
            response = conn.getresponse.return_value
            response.status = 200
            for rows, expected in [
                ([row(17, "ad023b"), row(12, "8090ff")], {"home":"#8090ff", "away":"#ad023b"}),
                ([row(17, "ad023b"), row(13, "8090ff")], None),
                ([row(17, "ad023b"), row(12, "private")], None),
                ([], None),
            ]:
                response.read.side_effect = [json.dumps(obj).encode()
                                             for obj in (data, {"response": rows})]
                result = fixtures.lookup(42)
                self.assertEqual(result.get("shirts"), expected)
                conn.request.assert_called_with("GET", "/fixtures/lineups?fixture=42",
                                                headers={"x-apisports-key": "synthetic-only"})

    def test_provider_rejects_cups_wrong_season_or_wrong_fixture(self):
        with patch.dict(os.environ, API_FOOTBALL_KEY="synthetic-only"), \
             patch("api.fixtures.HTTPSConnection") as factory:
            response = factory.return_value.getresponse.return_value
            response.status = 200
            for part, change in (("league", {"id": 2}), ("league", {"season": 2020}),
                                 ("fixture", {"id": 1}), ("fixture", {"status": {"short": "NS"}}),
                                 ("league", {"country": "Italy"})):
                payload = provider_payload()
                payload["response"][0][part].update(change)
                response.read.return_value = json.dumps(payload).encode()
                with self.assertRaises(fixtures.FixtureError):
                    fixtures.lookup(42)
            for invalid in (True, "../", -1, 0, 1.5):
                with self.assertRaises(fixtures.FixtureError):
                    fixtures.lookup(invalid)

    def test_requires_local_intent(self):
        for headers in ({}, HEADERS | {"origin": "http://other.test"},
                        HEADERS | {"sec-fetch-site": "cross-site"}):
            result = self.client.post(ROOT + "/jobs?demo=1", headers=headers)
            self.assertEqual(result.status_code, 403)
        self.assertFalse(self.app.state.jobs)

    @unittest.skipUnless(find_spec("av"), "video dependencies missing")
    def test_rejects_unverified_import_before_decode(self):
        for query in ("?demo=1", self.params.replace("rights=1", "rights=0"),
                      self.params + "&rights=1", self.params.replace("start=0", "start=601"),
                      self.params.replace(self.key, "football-42"),
                      self.params.replace(self.key, "demo")):
            result = self.post(query, b"untrusted clip")
            self.assertEqual(result.status_code, 422, query)
        with patch("api.footage.LIMIT", 12):
            self.assertEqual(self.post(self.params, b"untrusted clip").status_code, 413)
        self.assertFalse(self.app.state.jobs)

    def finish(self, response):
        self.assertEqual(response.status_code, 202, response.text)
        path = ROOT + "/jobs/" + response.json()["id"]
        for _ in range(180):
            status = self.client.get(path).json()
            if status["state"] in ("ready", "failed"):
                return path, status
            time.sleep(0.05)
        self.fail("Background job did not finish")

    @unittest.skipUnless(find_spec("av"), "video dependencies missing")
    def test_failed_upload_never_leaks_file_or_temporary_path(self):
        path, status = self.finish(self.post(self.params, b"private bad upload"))
        self.assertEqual(status["state"], "failed")
        self.assertNotIn("private bad upload", str(status))
        self.assertFalse(self.app.state.jobs[status["id"]].path.exists())
        self.assertEqual(self.client.get(path + "/preview").status_code, 404)

    @unittest.skipUnless(find_spec("av") and find_spec("PIL"), "demo dependencies missing")
    def test_real_decode_range_seek_cleanup_and_delete(self):
        from api.demo_video import generate

        clip = self.root / "fictional.mp4"
        generate(clip, seconds=2)
        path, status = self.finish(self.post(self.params.replace("start=0", "start=1"),
                                             clip.read_bytes()))
        self.assertEqual(status["state"], "ready", status)
        self.assertEqual(status["report"]["duration_ms"], 1000)
        directory = self.app.state.jobs[status["id"]].path
        self.assertFalse((directory / "source.mp4").exists())
        self.assertTrue((directory / "frames.json").exists())
        response = self.client.get(path + "/preview", headers={"Range": "bytes=3-20"})
        self.assertEqual(response.status_code, 206)
        self.assertEqual(len(response.content), 18)
        self.assertIn("no-store", response.headers["cache-control"])
        self.assertEqual(self.client.delete(path).status_code, 403)
        self.assertEqual(self.client.delete(path, headers=HEADERS).status_code, 200)
        self.assertFalse(directory.exists())
        self.assertTrue(clip.is_file())
        self.assertEqual(self.client.get(path).status_code, 404)

    @unittest.skipUnless(find_spec("av") and find_spec("PIL"), "demo dependencies missing")
    def test_cancel_while_busy(self):
        result = self.post("?demo=1")
        job = self.app.state.jobs[result.json()["id"]]
        self.assertEqual(self.post("?demo=1").status_code, 409)
        self.client.delete(ROOT + "/jobs/" + job.id, headers=HEADERS)
        self.assertFalse(job.path.exists())
        self.assertFalse(self.app.state.jobs)

    @unittest.skipUnless(find_spec("av"), "video dependencies missing")
    def test_failed_previews_do_not_exhaust_slots(self):
        for _ in range(7):
            _, status = self.finish(self.post(self.params, b"broken example"))
            self.assertEqual(status["state"], "failed")
        self.assertLessEqual(len(self.app.state.jobs), 6)

    @unittest.skipUnless(find_spec("cv2") and find_spec("av") and find_spec("PIL"),
                         "video dependencies missing")
    def test_vision_lifecycle_and_timestamps(self):
        from api.demo_video import generate

        clip = self.root / "fictional.mp4"
        generate(clip, seconds=1)
        path, status = self.finish(self.post(self.params, clip.read_bytes()))
        job = self.app.state.jobs[status["id"]]
        url = path + "/vision"
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url).status_code, 403)
        self.assertEqual(self.client.post(url, headers=HEADERS, content=b"file").status_code, 422)
        with patch("api.footage.PROJECT_ROOT", self.root):
            self.assertEqual(self.client.post(url, headers=HEADERS).status_code, 503)
        # The test clip is generated locally. A client cannot select this mode.
        job.synthetic = True
        self.assertEqual(self.client.post(url, headers=HEADERS).status_code, 202)
        for _ in range(180):
            result = self.client.get(url)
            if result.status_code != 202:
                break
            time.sleep(0.05)
        self.assertEqual(result.status_code, 200)
        self.assertIn("no-store", result.headers["cache-control"])
        frames = result.json()["frames"]
        ledger = json.loads((job.path / "frames.json").read_text())
        self.assertEqual([f["pts"] for f in frames], ledger["pts"])
        self.assertEqual([f["ms"] for f in frames], list(range(0, 1000, 50)))
        self.assertTrue(all(f["calibrated"] and f["ball"] for f in frames))
        self.assertTrue(all(len(f["players"]) >= 20 for f in frames))
        self.client.delete(path, headers=HEADERS)
        self.assertFalse(job.path.exists())
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_vision_timeout_cancel_and_retry_keep_preview(self):
        import asyncio

        from api.footage import Job

        job = Job(fixtures.DEMO, 0, True, state="ready")
        self.app.state.jobs[job.id] = job
        path = ROOT + "/jobs/" + job.id + "/vision"

        async def slow(*args, **kwargs):
            await asyncio.sleep(60)

        with patch("api.footage.find_spec", return_value=True), patch.object(Job, "command", slow):
            self.assertEqual(self.client.post(path, headers=HEADERS).status_code, 202)
            self.assertEqual(self.client.delete(path).status_code, 403)
            self.assertEqual(self.client.delete(path, headers=HEADERS).json()["state"], "cancelled")
            self.assertFalse(job.busy)
            self.assertTrue(job.path.exists())
        with patch("api.footage.find_spec", return_value=True), patch.object(
            Job, "command", side_effect=TimeoutError
        ):
            self.assertEqual(self.client.post(path, headers=HEADERS).status_code, 202)
            self.assertIn("10 minutes", self.client.get(path).json()["error"])
            self.assertFalse(job.busy)
            self.assertTrue(job.path.exists())

    @unittest.skipUnless(find_spec("cv2") and find_spec("av") and find_spec("PIL")
                         and (Path(__file__).parents[1] / "data/local/models/yolox.onnx").is_file(),
                         "optional local YOLOX weights and video dependencies required")
    def test_uploaded_pixels_use_the_network_even_for_generated_content(self):
        from api.demo_video import generate

        clip = self.root / "fictional.mp4"
        generate(clip, seconds=2)
        path, status = self.finish(self.post(self.params.replace("start=0", "start=1"),
                                             clip.read_bytes()))
        self.assertFalse(status["synthetic"])
        url = path + "/vision"
        self.assertEqual(self.client.post(url, headers=HEADERS).status_code, 202)
        for _ in range(600):
            result = self.client.get(url)
            if result.status_code != 202:
                break
            time.sleep(0.05)
        data = result.json()
        self.assertEqual(data["state"], "ready", data.get("error"))
        self.assertEqual(data["method"], "YOLOX + OpenCV")
        frames = data["frames"]
        self.assertEqual(len(frames), 20)
        self.assertEqual(frames[0]["pts"], status["report"]["first_pts"])
        self.assertEqual(frames[0]["ms"], 0)
        self.assertTrue(any(f["players"] for f in frames))

    @unittest.skipUnless(find_spec("av"), "video dependencies missing")
    def test_verified_fixture_and_one_step_job(self):
        reviewed = (("official-1", 39, "2022/2023", "2023-01-07", "Red", "Green"),
                    ("cup-2", 2, "2022/2023", "2023-01-07", "Red", "Green"),
                    ("wrong-3", 39, "2020/2021", "2023-01-07", "Red", "Green"))
        self.enterContext(patch("api.fixtures.REVIEWED", reviewed))
        self.enterContext(patch("api.footage.analysis_available", return_value=True))
        info = self.client.get(ROOT + "/catalogue").json()
        self.assertTrue(info["analysis"])
        self.assertEqual(len(info["fixtures"]), 5)
        fixture = next(f for f in info["fixtures"] if f["key"] == "official-1")
        self.assertEqual(fixture["league"], "Premier League")
        params = self.params.replace(self.key, "official-1") + "&analyze=1"
        for bad in (params.replace("rights=1", "rights=0"), params + "&analyze=1",
                    params.replace("official-1", "cup-2"), params.replace("analyze=1", "analyze=0"),
                    "?demo=1&analyze=1", params + "&home=Red"):
            self.assertEqual(self.post(bad, b"fake clip data").status_code, 422, bad)
        calls = []

        async def simulate(job, module, *args, **kwargs):
            calls.append((module, args[0]))
            if module == "api.video_worker":
                (job.path / "report.json").write_text("{}")
            else:
                assert not (job.path / "source.mp4").exists()
                (job.path / "vision.json").write_text('{"state":"ready"}')
            return 0

        with patch("api.footage.Job.command", simulate):
            path, state = self.finish(self.post(params, b"fake clip data"))
            self.assertTrue(state["vision"])
            self.assertEqual(state["fixture"], fixture)
            self.assertEqual(self.client.get(path + "/vision").json()["state"], "ready")
        self.assertEqual(calls, [("api.video_worker", "0"), ("api.vision_worker", "broadcast")])

    @unittest.skipUnless(find_spec("av"), "video dependencies missing")
    def test_unverified_clip_gets_neutral_metadata_without_lookups(self):
        listed = self.client.get(ROOT + "/catalogue").json()["fixtures"]
        self.assertNotIn("unverified", [f["key"] for f in listed])
        refuse = AssertionError("Unverified clips must not look up a fixture")
        self.enterContext(patch("api.fixtures.upload_fixtures", side_effect=refuse))
        self.enterContext(patch("api.fixtures.lookup", side_effect=refuse))
        params = self.params.replace(self.key, "unverified")
        url = ROOT + "/preflight" + params
        self.assertEqual(self.client.post(url, headers=HEADERS).status_code, 200)
        for bad in (params.replace("rights=1", "rights=0"), params + "&home=Red"):
            self.assertEqual(self.post(bad, b"fake clip data").status_code, 422, bad)

        async def simulate(job, module, *args, **kwargs):
            (job.path / "report.json").write_text("{}")
            return 0

        with patch("api.footage.Job.command", simulate):
            _, state = self.finish(self.post(params, b"fake clip data"))
        self.assertFalse(state["synthetic"])
        self.assertEqual(state["fixture"], dict(
            key="unverified", unverified=True, league="", season="", date="",
            home="HOME", away="AWAY", source="Unverified"))

    @unittest.skipUnless(find_spec("av"), "video dependencies missing")
    def test_preflight_and_size_boundaries(self):
        with patch("api.footage.PROJECT_ROOT", self.root):
            self.assertFalse(self.client.get(ROOT + "/catalogue").json()["analysis"])
            self.assertEqual(self.post(self.params + "&analyze=1", b"fake clip data").status_code,
                             503)
        for size, status in [(1024**3, 422), (1024**3 + 1, 413)]:
            r = self.client.post(ROOT + "/jobs" + self.params, content=b"incomplete",
                                 headers=HEADERS | {"Content-Length": str(size)})
            self.assertEqual(r.status_code, status)
        self.assertFalse(self.app.state.jobs)

    @unittest.skipUnless(find_spec("av"), "video dependencies missing")
    def test_preflight_guards_before_transfer_without_reserving(self):
        from api.footage import Job

        url = ROOT + "/preflight" + self.params
        self.assertEqual(self.client.post(url).status_code, 403)
        self.assertEqual(self.client.post(url, headers=HEADERS, content=b"x").status_code, 422)
        for bad in [url.replace("rights=1", "rights=0"), url.replace(self.key, "demo"),
                    ROOT + "/preflight?demo=1"]:
            self.assertEqual(self.client.post(bad, headers=HEADERS).status_code, 422)
        self.assertEqual(self.client.post(url, headers=HEADERS).status_code, 200)
        self.assertFalse(self.app.state.jobs)
        job = Job(fixtures.DEMO, 0, True, state="ready", vision="processing")
        self.app.state.jobs[job.id] = job
        self.assertEqual(self.client.post(url, headers=HEADERS).status_code, 409)
        self.assertEqual(self.post(self.params, b"fake clip data").status_code, 409)

    @unittest.skipUnless(find_spec("av"), "video dependencies missing")
    def test_decode_limit_and_stalled_transfer_are_explained(self):
        with patch("api.footage.Job.command", side_effect=TimeoutError):
            _, result = self.finish(self.post(self.params, b"fake clip data"))
            self.assertIn("limit", result["error"])
        with patch("api.footage.UPLOAD_SECONDS", 0):
            result = self.post(self.params, b"another clip data")
            self.assertEqual(result.status_code, 408)
            self.assertIn("timed out", result.json()["error"])
        self.assertFalse(any(job.busy for job in self.app.state.jobs.values()))
