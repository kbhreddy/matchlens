"""Ephemeral, single-process local footage workspace, separate from read-only v1."""

import asyncio
import json
import os
import re
import signal
import sys
import tempfile
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from importlib.util import find_spec
from pathlib import Path
from uuid import uuid4

import anyio
from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.requests import ClientDisconnect

from api import fixtures
from api.settings import PROJECT_ROOT

LIMIT = 1024**3
UPLOAD_SECONDS = 240
TTL = 3600
HEADERS = {"Cache-Control": "private, no-store", "Cross-Origin-Resource-Policy": "same-origin",
           "X-Content-Type-Options": "nosniff"}
MESSAGES = {
    "invalid": "No readable video found. Choose an MP4 or MOV file.",
    "unsupported": "Unsupported video. Try a standard H.264 MP4.",
    "start": "No frames at that start time. Try an earlier point.",
    "limit": "Video exceeds the processing limits. Try a smaller clip.",
    "decode": "Could not decode this clip. Check the file and try again.",
}
router = APIRouter(prefix="/api/footage", include_in_schema=False)


def reply(data, status=200):
    return JSONResponse(data, status, headers=HEADERS)


def error(message, status=422):
    return reply({"error": message}, status)


def allowed(request):
    # LocalHostMiddleware also checks Host. The Next gateway checks browser Origin.
    return (request.headers.get("x-matchlens") == "1"
            and request.headers.get("origin") in (None, "http://" + request.headers["host"])
            and request.headers.get("sec-fetch-site", "same-origin") == "same-origin")


def analysis_available():
    return bool(find_spec("cv2") and find_spec("numpy") and find_spec("scipy")
                and (PROJECT_ROOT / "data/local/models/yolox.onnx").is_file())


def worker_command(module, environ):
    """Interpreter and environment for one worker. Secrets never cross over."""
    keys = ("PATH", "SYSTEMROOT", "TEMP", "TMP")
    python = sys.executable
    if module == "api.vision_worker" and environ.get("MATCHLENS_PLAYER_DETECTOR"):
        # Torch needs HOME and may live in a separate optional environment.
        keys += ("HOME", "MATCHLENS_PLAYER_DETECTOR", "MATCHLENS_RFDETR_WEIGHTS")
        if environ["MATCHLENS_PLAYER_DETECTOR"] != "yolox":
            python = environ.get("MATCHLENS_VISION_PYTHON") or python
    return python, {k: environ[k] for k in keys if k in environ}


@dataclass
class Job:
    fixture: dict
    start: int
    synthetic: bool
    id: str = field(default_factory=lambda: uuid4().hex)
    temp: tempfile.TemporaryDirectory = field(default_factory=tempfile.TemporaryDirectory)
    state: str = "queued"
    task: asyncio.Task | None = None
    expiry: asyncio.TimerHandle | None = None
    result: dict = field(default_factory=dict)
    vision: str | None = None

    @property
    def busy(self):
        return self.state in ("queued", "processing") or self.vision == "processing"

    @property
    def path(self):
        return Path(self.temp.name)

    def payload(self):
        progress = 100 if self.state == "ready" else 0
        if self.state == "processing":
            try:
                progress = min(99, max(0, int((self.path / "progress.txt").read_text())))
            except (ValueError, OSError):
                pass
        return dict(id=self.id, state=self.state, fixture=self.fixture, synthetic=self.synthetic,
                    start=self.start, progress=progress, vision=self.vision is not None,
                    **self.result)

    async def command(self, module, *args, timeout=120):
        python, env = worker_command(module, os.environ)
        process = await asyncio.create_subprocess_exec(
            python, "-m", module, self.temp.name, *args, cwd=PROJECT_ROOT, env=env,
            stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL)
        try:
            return await asyncio.wait_for(process.wait(), timeout)
        finally:
            if process.returncode is None:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
                await process.wait()

    async def analyze(self):
        try:
            mode = "demo" if self.synthetic else "broadcast"
            code = await self.command("api.vision_worker", mode, timeout=600)
            if code or not (self.path / "vision.json").is_file():
                raise ValueError
            self.vision = "ready"
        except TimeoutError:
            self.vision = "timeout"
        except (OSError, ValueError):
            self.vision = "failed"

    def start_analysis(self):
        (self.path / "vision-progress.txt").unlink(missing_ok=True)
        self.vision = "processing"
        self.task = asyncio.create_task(self.analyze())

    async def run(self, jobs, auto_analyze=False):
        self.state = "processing"
        try:
            if self.synthetic and await self.command("api.demo_video"):
                raise ValueError
            code = await self.command("api.video_worker", str(self.start), timeout=480)
            if code in (-getattr(signal, "SIGXCPU", 1000), -getattr(signal, "SIGXFSZ", 1001)):
                raise TimeoutError
            if code:
                raise ValueError
            self.result["report"] = json.loads((self.path / "report.json").read_text())
            self.state = "ready"
        except (ValueError, OSError, TimeoutError) as exc:
            self.state = "failed"
            try:
                code = (self.path / "error.txt").read_text().strip()
            except OSError:
                code = ""
            self.result["error"] = MESSAGES.get(
                "limit" if isinstance(exc, TimeoutError) else code, MESSAGES["decode"]
            )
            self.temp.cleanup()
        finally:
            (self.path / "source.mp4").unlink(missing_ok=True)
            if self.id in jobs:
                # Bound successful previews and failed status messages separately.
                # A broken upload never displaces a working video.
                previous = [j for j in jobs.values() if j.state == self.state and j is not self]
                if len(previous) >= 6:
                    previous[0].expire(jobs)
                self.expiry = asyncio.get_running_loop().call_later(TTL, self.schedule_remove, jobs)
                if auto_analyze and self.state == "ready":
                    self.start_analysis()

    def schedule_remove(self, jobs):
        # A late analysis may still own a subprocess at the one-hour boundary.
        asyncio.create_task(self.remove(jobs))

    def expire(self, jobs):
        jobs.pop(self.id, None)
        if self.expiry:
            self.expiry.cancel()
        self.temp.cleanup()

    async def remove(self, jobs):
        jobs.pop(self.id, None)
        if self.task and not self.task.done():
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
        self.expire(jobs)


@asynccontextmanager
async def lifespan(app):
    try:
        yield
    finally:
        for job in list(app.state.jobs.values()):
            await job.remove(app.state.jobs)


@router.get("/catalogue")
def catalogue(request: Request):
    return reply(dict(fixtures=fixtures.upload_fixtures(request.app.state.settings.db_path),
                      analysis=analysis_available(),
                      provider=fixtures.configured(),
                      demo=bool(find_spec("av") and find_spec("PIL"))))


@router.post("/lookup")
async def lookup(request: Request):
    if not allowed(request):
        return error("Use the local footage workspace.", 403)
    try:
        length = int(request.headers.get("content-length", "0"))
        if not 1 <= length <= 128:
            raise ValueError
        body = await request.json()
        if not isinstance(body, dict) or set(body) != {"id"}:
            raise ValueError
        fixture = await asyncio.to_thread(fixtures.lookup, body["id"])
    except fixtures.FixtureError as exc:
        return error(str(exc))
    except (TypeError, ValueError):
        return error("Enter a numeric fixture ID.")
    cache = request.app.state.verified
    if len(cache) >= 50:
        cache.pop(next(iter(cache)))
    cache[fixture["key"]] = fixture
    return reply(fixture)


@router.post("/jobs")
async def submit(request: Request):
    return await _submit(request, preflight=False)


@router.post("/preflight")
async def preflight(request: Request):
    return await _submit(request, preflight=True)


async def _submit(request: Request, *, preflight: bool):
    if not allowed(request):
        return error("Use the local footage workspace.", 403)
    if not find_spec("av"):
        return error("Install the local video dependencies and restart the API.", 503)
    params = request.query_params
    if len(params.multi_items()) != len(params):
        return error("Repeated parameters.")
    demo = dict(params) == {"demo": "1"}
    auto = params.get("analyze") == "1"
    start = 0
    length = request.headers.get("content-length", "0")
    if not re.fullmatch(r"[0-9]{1,12}", length) or int(length) > LIMIT:
        return error("Choose a clip up to 1 GiB.", 413)
    if preflight and (demo or int(length) or "transfer-encoding" in request.headers):
        return error("Check one upload without sending a file.")
    if demo:
        if int(length) or "transfer-encoding" in request.headers:
            return error("The synthetic demo does not accept files.")
        fixture = fixtures.DEMO
    else:
        required = {"rights", "fixture", "start"}
        if auto:
            required.add("analyze")
        if set(params) != required or params["rights"] != "1":
            return error("Confirm the match and permission to process this footage.")
        if not re.fullmatch(r"[0-9]{1,3}", params["start"]) or int(params["start"]) > 600:
            return error("Choose a start from 0 to 600 seconds.")
        start = int(params["start"])
        fixture = (fixtures.UNVERIFIED if params["fixture"] == "unverified"
                   else request.app.state.verified.get(params["fixture"]))
        if not fixture:
            local = await asyncio.to_thread(fixtures.upload_fixtures,
                                            request.app.state.settings.db_path)
            fixture = next((x for x in local if x["key"] == params["fixture"]), None)
        if not fixture:
            return error("Choose a verified top-five league match.")
        if not preflight and int(length) < 12:
            return error(MESSAGES["invalid"])
        if auto and not analysis_available():
            return error("Local analysis is unavailable. Upload a preview only or install "
                         "the video dependencies and YOLOX model.", 503)
    jobs = request.app.state.jobs
    if any(j.busy for j in jobs.values()):
        return error("Another clip is processing. Wait for it to finish.", 409)
    if preflight:
        # Advisory only. The upload repeats every check before accepting bytes.
        return reply({"available": True})
    job = Job(fixture, start, demo)
    jobs[job.id] = job
    try:
        if not demo:
            total = 0
            async with asyncio.timeout(UPLOAD_SECONDS):
                async with await anyio.open_file(job.path / "source.mp4", "xb") as target:
                    async for chunk in request.stream():
                        total += len(chunk)
                        if total > int(length):
                            return error("Unexpected upload length.")
                        await target.write(chunk)
            if total != int(length):
                return error("Incomplete upload.")
        job.task = asyncio.create_task(job.run(jobs, auto))
        return reply(job.payload(), 202)
    except TimeoutError:
        return error("Upload timed out. Try a shorter clip.", 408)
    except (OSError, ClientDisconnect):
        return error("Could not save the local clip.", 503)
    finally:
        if not job.task:
            job.expire(jobs)


@router.get("/jobs/{job_id}")
async def status(job_id: str, request: Request):
    job = request.app.state.jobs.get(job_id)
    return reply(job.payload()) if job else error("Preview expired or deleted.", 404)


@router.api_route("/jobs/{job_id}/vision", methods=["GET", "POST", "DELETE"])
async def vision(job_id: str, request: Request):
    jobs = request.app.state.jobs
    job: Job | None = jobs.get(job_id)
    if not job or job.state != "ready":
        return error("No preview available.", 404)
    if request.method != "GET":
        if not allowed(request):
            return error("Use the local footage workspace.", 403)
        if (request.headers.get("content-length", "0") != "0"
                or "transfer-encoding" in request.headers):
            return error("Analysis takes no additional data.")
    if request.method == "DELETE" and job.vision == "processing" and job.task:
        task = job.task
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        if job.task is task and job.vision == "processing":
            job.vision = "cancelled"
            (job.path / "vision.json").unlink(missing_ok=True)
    if request.method == "POST":
        if not find_spec("cv2") or not find_spec("numpy") or not find_spec("scipy"):
            return error("Install the local video dependencies.", 503)
        if not job.synthetic and not (PROJECT_ROOT / "data/local/models/yolox.onnx").is_file():
            return error("Install the local YOLOX model as described in the README.", 503)
        if job.vision in (None, "failed", "timeout", "cancelled"):
            if any(j.busy for j in jobs.values()):
                return error("Another job is processing. Try again shortly.", 409)
            job.start_analysis()
    if job.vision == "ready":
        return FileResponse(job.path / "vision.json", media_type="application/json",
                            headers=HEADERS)
    if job.vision == "processing":
        try:
            progress = int((job.path / "vision-progress.txt").read_text())
        except (OSError, ValueError):
            progress = 0
        return reply(dict(state="processing", progress=progress), 202)
    if job.vision == "failed":
        return reply(dict(state="failed", error="Analysis failed. Check the model and clip."))
    if job.vision == "timeout":
        return reply(dict(state="failed", error="Analysis exceeded 10 minutes. "
                          "Try a shorter clip. Your preview is still available."))
    if job.vision == "cancelled":
        return reply(dict(state="cancelled"))
    return error("Start analysis first.", 404)


@router.delete("/jobs/{job_id}")
async def delete(job_id: str, request: Request):
    if not allowed(request):
        return error("Use the local footage workspace.", 403)
    job = request.app.state.jobs.get(job_id)
    if job:
        await job.remove(request.app.state.jobs)
    return reply({"deleted": True})


@router.get("/jobs/{job_id}/preview")
async def preview(job_id: str, request: Request):
    job = request.app.state.jobs.get(job_id)
    if not job or job.state != "ready":
        return error("No preview available.", 404)
    if not re.fullmatch(r"bytes=\d{0,12}-\d{0,12}", request.headers.get("range", "bytes=0-")):
        return error("Use one byte range.", 416)
    return FileResponse(job.path / "preview.mp4", media_type="video/mp4",
                        headers={**HEADERS, "Content-Encoding": "identity"})
