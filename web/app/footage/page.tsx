"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  Aperture,
  ArrowLeft,
  ArrowRight,
  ChevronDown,
  CirclePlay,
  Clapperboard,
  Film,
  Gauge,
  HardDrive,
  ScanLine,
  Trash2,
  Upload,
} from "lucide-react";
import { continuity } from "./guides";
import { stabilize } from "./stabilize";
import {
  badgeOpacity,
  legend,
  officialShirts,
  steadyKits,
  type FixtureKits,
} from "./kits";
import { VideoPlayer } from "./VideoPlayer";
import { Overlay, VisionReview } from "./VisionReview";
import {
  fileIssue,
  previewEnd,
  rightsText,
  UNVERIFIED,
  uploadQuery,
  validStart,
} from "./upload";
import {
  frameCoverage,
  sampleAt,
  trackSpan,
  watchPresentation,
  type Analysis,
  type Frame,
  type Review,
  type Span,
} from "./vision";
import "./footage.css";

type Fixture = FixtureKits & {
  key: string;
  league: string;
  season: string;
  date: string;
  source: string;
};
type Catalogue = {
  fixtures: Fixture[];
  provider: boolean;
  demo: boolean;
  analysis: boolean;
};
type Report = {
  duration_ms: number;
  width: number;
  height: number;
  source_width?: number;
  source_height?: number;
  crop?: { top: number; bottom: number; left: number; right: number };
  rotation: number;
  frames: number;
  first_pts: number;
  last_pts: number;
  time_base: string;
  gaps: number;
  processing_ms: number;
  peak_mb: number | null;
};
type Job = {
  id: string;
  state: "queued" | "processing" | "ready" | "failed";
  progress: number;
  fixture: Fixture;
  synthetic: boolean;
  start: number;
  error?: string;
  report?: Report;
  vision?: boolean;
};

const api = "/api/footage";
async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(api + path, {
    cache: "no-store",
    ...options,
    headers: { "X-MatchLens": "1", ...options.headers },
  }).catch(() => {
    throw new Error("Could not reach the local footage service.");
  });
  const result = await response.json().catch(() => null);
  if (!response.ok || (!result && options.method !== "DELETE")) {
    throw new Error(
      result?.error || "The local footage service is unavailable.",
    );
  }
  return result;
}

function clock(seconds: number) {
  const two = (n: number) => String(n).padStart(2, "0");
  return two(Math.floor(seconds / 60)) + ":" + two(Math.floor(seconds % 60));
}

function Match({
  fixture,
  synthetic = false,
}: {
  fixture: Fixture;
  synthetic?: boolean;
}) {
  if (fixture.unverified)
    return (
      <div className="clip-match">
        <small>
          <span className="clip-badge">Unverified</span> Tracking preview only
        </small>
        <strong>
          {fixture.home} <em>v</em> {fixture.away}
        </strong>
      </div>
    );
  return (
    <div className="clip-match">
      <small>
        {synthetic ? "Synthetic demo" : fixture.league + " · " + fixture.season}
      </small>
      <strong>
        {fixture.home} <em>v</em> {fixture.away}
      </strong>
      {!synthetic && (
        <small>
          {fixture.date} · {fixture.source}
        </small>
      )}
    </div>
  );
}

function LocalPreview({
  file,
  start,
  onDuration,
}: {
  file: File;
  start: number;
  onDuration: (seconds: number) => void;
}) {
  const video = useRef<HTMLVideoElement>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const media = video.current!;
    const url = URL.createObjectURL(file);
    media.src = url;
    setFailed(false);
    return () => {
      media.removeAttribute("src");
      media.load();
      URL.revokeObjectURL(url);
    };
  }, [file]);
  useEffect(() => {
    const media = video.current!;
    function seek() {
      onDuration(media.duration);
      if (start < media.duration) media.currentTime = start;
    }
    if (media.readyState >= 1) seek();
    media.addEventListener("loadedmetadata", seek);
    return () => media.removeEventListener("loadedmetadata", seek);
  }, [file, start, onDuration]);

  return (
    <>
      <video
        ref={video}
        aria-label="Selected footage"
        className="clip-original"
        controls
        muted
        playsInline
        preload="metadata"
        hidden={failed}
        onError={() => setFailed(true)}
      />
      {failed && (
        <p role="status">
          This browser can’t preview the original. You can still try the local
          decoder.
        </p>
      )}
    </>
  );
}

function Importer({ open }: { open: (job: Job) => void }) {
  const [catalogue, setCatalogue] = useState<Catalogue>();
  const [error, setError] = useState("");
  const [fileError, setFileError] = useState("");
  const [file, setFile] = useState<File>();
  const [duration, setDuration] = useState<number>();
  const [fixture, setFixture] = useState<Fixture>();
  const [providerId, setProviderId] = useState("");
  const [start, setStart] = useState("0");
  const [rights, setRights] = useState(false);
  const [autoAnalyze, setAutoAnalyze] = useState(true);
  const [progress, setProgress] = useState<number>();
  const upload = useRef<XMLHttpRequest | null>(null);
  const preflight = useRef<AbortController | null>(null);
  const progressRegion = useRef<HTMLDivElement>(null);
  const submitButton = useRef<HTMLButtonElement>(null);
  const uploading = progress !== undefined;
  const sent = progress === 100;
  const restore = useRef(false);
  const [busy, setBusy] = useState("");
  const [attempt, retry] = useState(0);
  const offset = Number(start);
  const end = previewEnd(start, duration);
  const valid = end !== null;
  const analyze = !!catalogue?.analysis && autoAnalyze;
  const query = valid
    ? uploadQuery(fixture?.key, start, rights, analyze)
    : null;

  useEffect(
    () => () => {
      preflight.current?.abort();
      upload.current?.abort();
    },
    [],
  );

  useEffect(() => {
    if (uploading) {
      progressRegion.current?.focus();
    } else if (restore.current) {
      submitButton.current?.focus();
      restore.current = false;
    }
  }, [uploading, sent, error]);

  useEffect(() => {
    const controller = new AbortController();
    request<Catalogue>("/catalogue", { signal: controller.signal })
      .then(setCatalogue)
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message);
      });
    return () => controller.abort();
  }, [attempt]);

  if (!catalogue) {
    return (
      <section className="glass empty">
        {error ? (
          <>
            <div role="alert">{error}</div>
            <button
              onClick={() => {
                setError("");
                retry(attempt + 1);
              }}
            >
              Retry
            </button>
          </>
        ) : (
          <div role="status">Loading local fixtures…</div>
        )}
      </section>
    );
  }

  function choose(next?: Fixture) {
    setRights(false);
    setFixture(next);
    setError("");
  }

  function selectFile(next: File) {
    setRights(false);
    setDuration(undefined);
    setError("");
    const message = fileIssue(next);
    setFile(message ? undefined : next);
    setFileError(message);
  }

  async function lookup() {
    choose();
    setBusy("Checking fixture…");
    try {
      choose(
        await request<Fixture>("/lookup", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ id: Number(providerId) }),
        }),
      );
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy("");
    }
  }

  async function demo() {
    if (busy) return;
    setError("");
    setBusy("Preparing synthetic demo…");
    try {
      open(await request<Job>("/jobs?demo=1", { method: "POST" }));
    } catch (e) {
      setError((e as Error).message);
      setBusy("");
    }
  }

  async function submit() {
    if (busy || !file || !query) return;
    setError("");
    setBusy("Checking availability…");
    setProgress(0);
    function stop(message: string) {
      restore.current = true;
      upload.current = null;
      setBusy("");
      setProgress(undefined);
      setError(message);
    }
    const check = new AbortController();
    preflight.current = check;
    try {
      await request("/preflight?" + query, {
        method: "POST",
        signal: check.signal,
      });
    } catch (error) {
      stop(
        check.signal.aborted ? "Upload cancelled." : (error as Error).message,
      );
      return;
    } finally {
      preflight.current = null;
    }
    if (check.signal.aborted) return stop("Upload cancelled.");
    const xhr = new XMLHttpRequest();
    upload.current = xhr;
    setBusy("Uploading to this device…");
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && event.total)
        setProgress(Math.floor((event.loaded / event.total) * 100));
    };
    xhr.upload.onload = () => {
      setProgress(100);
      setBusy("Starting preview…");
    };
    xhr.onerror = () => stop("Could not reach the local footage service.");
    xhr.onabort = () => stop("Upload cancelled.");
    xhr.onload = () => {
      if (xhr.status < 200 || xhr.status >= 300 || !xhr.response?.id) {
        stop(xhr.response?.error || "Upload failed. Check the local service.");
        return;
      }
      upload.current = null;
      open(xhr.response);
    };
    xhr.open("POST", api + "/jobs?" + query);
    xhr.responseType = "json";
    xhr.setRequestHeader("X-MatchLens", "1");
    xhr.setRequestHeader("Content-Type", "application/octet-stream");
    xhr.send(file);
  }

  const fixtures =
    fixture &&
    !fixture.unverified &&
    !catalogue.fixtures.some((f) => f.key === fixture.key)
      ? [fixture, ...catalogue.fixtures]
      : catalogue.fixtures;
  return (
    <div className="clip-grid" role="group" aria-label="Import footage">
      <fieldset className="glass clip-source" disabled={!!busy}>
        <h2>
          <Film /> Broadcast footage
        </h2>
        {file && (
          <LocalPreview
            file={file}
            start={valid ? offset : 0}
            onDuration={setDuration}
          />
        )}
        <label
          className={file ? "clip-drop clip-selected" : "clip-drop"}
          onDragOver={(event) => event.preventDefault()}
          onDrop={(event) => {
            event.preventDefault();
            const files = event.dataTransfer.files;
            if (busy) return;
            if (files.length === 1) selectFile(files[0]);
            else {
              setFile(undefined);
              setDuration(undefined);
              setRights(false);
              setFileError("Drop one file at a time.");
            }
          }}
        >
          <input
            type="file"
            accept=".mp4,.mov,video/mp4,video/quicktime"
            aria-label="Choose footage"
            onChange={(e) => {
              if (e.target.files?.[0]) selectFile(e.target.files[0]);
              e.target.value = "";
            }}
          />
          {!file && (
            <span className="clip-icon">
              <Upload />
            </span>
          )}
          <strong>{file ? file.name : "Drop your broadcast here"}</strong>
          <span>
            {file
              ? (file.size / 1048576).toFixed(1) + " MiB"
              : "MP4 or MOV · Up to 1 GiB"}
          </span>
          <span className="clip-browse">
            {file ? "Change file" : "Choose file"}
          </span>
          {!file && (
            <span className="clip-pitch" aria-hidden="true">
              <svg
                viewBox="0 0 800 500"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
              >
                <rect x="1" y="1" width="798" height="498" />
                <path d="M400 0V500 M0 100H126V400H0 M0 177H42V323H0 M800 100H674V400H800 M800 177H758V323H800" />
                <circle cx="400" cy="250" r="68" />
                <path d="M126 196a68 68 0 0 1 0 108 M674 196a68 68 0 0 0 0 108" />
              </svg>
            </span>
          )}
        </label>
        {fileError && <p role="alert">{fileError}</p>}
        <p className="clip-optimization">
          MatchLens scales large videos and trims dark borders automatically.
          Your original stays on this device, unchanged.
        </p>
        {catalogue.demo ? (
          <div className="clip-demo">
            <div>
              <strong>Try a sample clip</strong>
              <p>60 seconds of fictional play</p>
            </div>
            <button onClick={demo}>
              <CirclePlay />
              Run synthetic demo
            </button>
          </div>
        ) : (
          <p>The synthetic demo requires the local video dependencies.</p>
        )}
      </fieldset>
      <section className="glass clip-options">
        <fieldset disabled={!!busy}>
          <h2>
            <Clapperboard /> Set up clip
          </h2>
          <label htmlFor="fixture">Match fixture</label>
          <div className="clip-select">
            <select
              id="fixture"
              value={fixture?.key ?? ""}
              onChange={(e) =>
                choose(
                  [...fixtures, UNVERIFIED].find(
                    (f) => f.key === e.target.value,
                  ),
                )
              }
            >
              <option value="">Choose a verified match</option>
              {fixtures.map((f) => (
                <option key={f.key} value={f.key}>
                  {f.home} v {f.away} · {f.date} · {f.league} {f.season}
                </option>
              ))}
              <option value={UNVERIFIED.key}>
                Unverified clip (tracking preview only)
              </option>
            </select>
            <ChevronDown />
          </div>
          {fixture ? (
            <Match fixture={fixture} />
          ) : (
            <p>
              {fixtures.length
                ? "Verified matches come from Europe’s top five leagues."
                : "No verified fixtures in the local catalogue."}{" "}
              Any other permitted clip can run as an unverified tracking
              preview.
            </p>
          )}
          {catalogue.provider ? (
            <details>
              <summary>Find a match via API-Football</summary>
              <p>
                Look up the match and available kit colours. Only the fixture ID
                is sent to API-Football.
              </p>
              <div className="clip-row">
                <input
                  id="provider-id"
                  type="text"
                  inputMode="numeric"
                  aria-label="API-Football fixture ID"
                  placeholder="Fixture ID"
                  value={providerId}
                  onChange={(e) => {
                    setProviderId(e.target.value);
                    choose();
                  }}
                />
                <button
                  onClick={lookup}
                  disabled={!/^[1-9]\d{0,8}$/.test(providerId)}
                >
                  Look up
                </button>
              </div>
            </details>
          ) : (
            <details>
              <summary>Connect API-Football</summary>
              <p>
                Set <code>API_FOOTBALL_KEY</code> in the FastAPI server
                environment and restart the server to look up fixtures by ID.
                Local matches work offline.
              </p>
            </details>
          )}
          <div className="clip-window">
            <div>
              <label htmlFor="start">Start (seconds)</label>
              <input
                id="start"
                type="number"
                inputMode="numeric"
                min="0"
                max="600"
                value={start}
                required
                aria-invalid={!valid}
                onChange={(e) => {
                  setStart(e.target.value);
                  setRights(false);
                }}
              />
            </div>
            <div>
              <span>Preview range</span>
              <strong>
                {valid ? clock(offset) + " – " + clock(end) : "—"}
              </strong>
            </div>
          </div>
          <p>
            {valid
              ? "Choose a wide shot of live play. The silent preview lasts up to 60 seconds."
              : validStart(start)
                ? "Choose a start before the end of this recording."
                : "Enter a whole number from 0 to 600."}
          </p>
          <label className="clip-check clip-analysis">
            <input
              id="analyze"
              type="checkbox"
              disabled={!catalogue.analysis}
              checked={analyze}
              onChange={(e) => setAutoAnalyze(e.target.checked)}
            />
            Analyze after upload
          </label>
          {!catalogue.analysis && (
            <p>
              Install the local analysis tools to detect players and the ball.
              Preview is available separately.
            </p>
          )}
          <label className="clip-check">
            <input
              id="rights"
              type="checkbox"
              checked={rights}
              onChange={(e) => setRights(e.target.checked)}
            />
            {rightsText(fixture)}
          </label>
        </fieldset>
        {error && <p role="alert">{error}</p>}
        {busy && (
          <p role="status">
            {busy}
            {progress !== undefined && progress > 0 && progress < 100
              ? " " + Math.floor(progress / 10) * 10 + "%"
              : ""}
          </p>
        )}
        {progress !== undefined ? (
          <div
            className="clip-upload"
            ref={progressRegion}
            tabIndex={-1}
            role="group"
            aria-label={busy}
          >
            <progress aria-label="Upload progress" value={progress} max="100" />
            <span>{progress}%</span>
            {progress < 100 && (
              <button
                onClick={() => {
                  preflight.current?.abort();
                  upload.current?.abort();
                }}
              >
                Cancel upload
              </button>
            )}
          </div>
        ) : (
          <button
            ref={submitButton}
            className="clip-primary"
            disabled={!!busy || !file || !query}
            onClick={submit}
          >
            {analyze ? "Upload and analyze" : "Upload preview"} <ArrowRight />
          </button>
        )}
      </section>
    </div>
  );
}

function useAnalysis(job: Job) {
  const [analysis, setAnalysis] = useState<Analysis>();
  const [attempt, start] = useState<{ method: "POST" | "DELETE" }>();
  useEffect(() => {
    if (!attempt && !job.vision) return;
    const controller = new AbortController();
    const signal = controller.signal;
    let timer: ReturnType<typeof setTimeout>;
    async function poll(method: "GET" | "POST" | "DELETE") {
      try {
        const next = await request<Analysis>("/jobs/" + job.id + "/vision", {
          method,
          signal,
        });
        if (signal.aborted) return;
        setAnalysis(next);
        if (next.state === "processing")
          timer = setTimeout(() => poll("GET"), 850);
      } catch (error) {
        if (!signal.aborted)
          setAnalysis({ state: "failed", error: (error as Error).message });
      }
    }
    poll(attempt?.method ?? "GET");
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [job.id, job.vision, attempt]);
  return {
    analysis,
    busy:
      analysis?.state === "processing" ||
      (!analysis && !!(attempt || job.vision)),
    analyze: () => {
      setAnalysis(undefined);
      start({ method: "POST" });
    },
    cancel: () => start({ method: "DELETE" }),
  };
}

function Coverage({ frames }: { frames: Frame[] }) {
  const counts = useMemo(() => frameCoverage(frames), [frames]);
  if (!counts) return null;
  const number = (n: number) => n.toLocaleString("en-GB");
  const readings = [
    ["Person detected", counts.players],
    ["Ball detected", counts.ball],
    ["Pitch position", counts.mapped],
  ] as const;
  return (
    <div className="vision-coverage">
      <div>
        <h3>Frame coverage</h3>
        <span>
          {number(counts.total)} analyzed frames · {number(counts.cuts)} flagged{" "}
          {counts.cuts === 1 ? "cut" : "cuts"}
        </span>
      </div>
      <dl>
        {readings.map(([label, count]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd data-empty={!count}>
              {number(count)}{" "}
              <span>{number(counts.total - count)} missing</span>
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

function Player({ job, report }: { job: Job; report: Report }) {
  const video = useRef<HTMLVideoElement>(null);
  useEffect(() => {
    video.current?.focus({ preventScroll: true });
  }, []);
  const { analysis, busy, analyze, cancel } = useAnalysis(job);
  const ready = analysis?.state === "ready" ? analysis : null;
  const [ms, setMs] = useState<number | null>(null);
  const [selected, setSelected] = useState<Span | null>(null);
  const [reviews, setReviews] = useState<Review[]>([]);
  useEffect(() => {
    if (ready && video.current)
      return watchPresentation(video.current, setMs, ready.frames);
  }, [ready]);
  const [rawBoxes, setRawBoxes] = useState(false);
  const [letters, setLetters] = useState(false);
  const timeline = useMemo(() => {
    if (!ready) return null;
    const size = Math.min(ready.width, ready.height) / 540;
    return continuity(
      ready.frames,
      steadyKits(stabilize(ready.frames)),
      (p, others) => badgeOpacity(p, others, size),
    );
  }, [ready]);
  const kits = useMemo(
    () => ({
      ...legend(job.fixture, ready?.palette, ready?.scoreboard, job.synthetic),
      officials: officialShirts(ready?.frames ?? []),
    }),
    [job.fixture, job.synthetic, ready],
  );
  const { frame, index } = sampleAt(ready?.frames ?? [], ms);
  function pick(id: number | null) {
    video.current?.pause();
    setSelected(
      ready && id !== null ? trackSpan(ready.frames, index, id) : null,
    );
  }
  const selection = {
    kits,
    frame,
    pick,
    reviews,
    selected:
      selected &&
      frame &&
      frame.ms >= selected.start &&
      frame.ms <= selected.end
        ? selected
        : null,
  };
  // Keep review selections visible even on a brief, filtered detection.
  let shown = rawBoxes ? frame : (timeline?.frames[index] ?? null);
  if (
    shown &&
    selection.selected &&
    !shown.players.some((p) => p.id === selection.selected?.id)
  ) {
    const reviewed = frame?.players.find(
      (p) => p.id === selection.selected?.id,
    );
    if (reviewed) shown = { ...shown, players: [...shown.players, reviewed] };
  }
  const [failed, setFailed] = useState(false);

  return (
    <>
      <section className="glass clip-player">
        <div className="vision-heading">
          <Match fixture={job.fixture} synthetic={job.synthetic} />
          {kits.codes && (
            <div className="vision-codes" aria-label="Scoreboard readings">
              {kits.codes.map((code) => (
                <span key={code}>{code}</span>
              ))}
            </div>
          )}
          <span className="vision-offset">
            Clip starts at {clock(job.start)}
          </span>
          {ready ? null : busy ? (
            <div className="vision-progress">
              <strong role="status">Analyzing footage…</strong>
              {analysis?.state === "processing" && (
                <>
                  <progress
                    aria-label="Analysis progress"
                    max="100"
                    value={analysis.progress}
                  />{" "}
                  {analysis.progress}%
                  <button onClick={cancel}>Cancel analysis</button>
                </>
              )}
            </div>
          ) : (
            <button className="clip-primary" onClick={analyze}>
              <ScanLine />
              Analyze footage
            </button>
          )}
        </div>
        {analysis?.state === "failed" && (
          <p role="alert">{analysis.error || "Analysis failed. Try again."}</p>
        )}
        <VideoPlayer
          video={video}
          source={api + "/jobs/" + job.id + "/preview"}
          width={report.width}
          height={report.height}
          duration={report.duration_ms / 1000}
          label={
            job.synthetic
              ? "Synthetic demo preview"
              : job.fixture.unverified
                ? "Unverified clip preview"
                : "Broadcast preview"
          }
          kits={kits}
          analyzed={!!ready}
          onError={() => setFailed(true)}
          overlay={
            ready &&
            !failed && (
              <Overlay
                {...selection}
                frames={(rawBoxes ? ready : timeline)?.frames ?? ready.frames}
                frame={shown}
                raw={rawBoxes}
                letters={letters}
                width={ready.width}
                height={ready.height}
              />
            )
          }
        />
        {failed && (
          <p role="alert">
            This browser couldn’t play the preview. Check the local service or
            try another browser.
          </p>
        )}
        {ready ? (
          <>
            <div className="vision-sample">
              {frame ? (
                <>
                  <strong>
                    {frame.ms} ms · PTS {frame.pts}
                  </strong>
                  {frame.cut && <b>Camera cut</b>}
                  {frame.gap && <b>Gap before frame</b>}
                  <span>
                    {frame.players.length}{" "}
                    {frame.players.length === 1 ? "person" : "people"}
                  </span>
                  <span className={frame.ball ? "vision-ball" : ""}>
                    {frame.ball?.source === "appearance"
                      ? "Ball · colour match"
                      : frame.ball
                        ? "Ball score " + frame.ball.score.toFixed(2)
                        : "Ball unknown"}
                  </span>
                </>
              ) : (
                <strong>
                  {!ready.frames.length
                    ? "No samples available"
                    : "Gap or no current sample"}
                </strong>
              )}
            </div>
            <label className="clip-check clip-analysis">
              <input
                type="checkbox"
                checked={rawBoxes}
                onChange={(e) => setRawBoxes(e.target.checked)}
              />
              Show raw detections
            </label>
            {!rawBoxes && (
              <label className="clip-check clip-analysis">
                <input
                  type="checkbox"
                  checked={letters}
                  onChange={(e) => setLetters(e.target.checked)}
                />
                Team letters
              </label>
            )}
            <Coverage frames={ready.frames} />
            <p>
              {ready.method} · Each count shows frames with at least one
              observation.{" "}
              {job.synthetic ? "" : "Detections may include officials. "}
              {rawBoxes
                ? "Showing every detection without smoothing."
                : "Brief detections are filtered. Gaps stay empty."}{" "}
              Focus the player and press F for fullscreen.
            </p>
          </>
        ) : (
          <p>
            Analyze this clip locally to see player and ball detections, check
            pitch positions and review shirt numbers.
          </p>
        )}
      </section>
      {ready && (
        <VisionReview
          {...selection}
          observed={frame}
          selected={selected}
          frames={ready.frames}
          setReviews={setReviews}
        />
      )}
    </>
  );
}

function Measurements({ report: r }: { report: Report }) {
  const cropped = Object.entries(r.crop ?? {})
    .filter(([, pixels]) => pixels > 0)
    .map(([side, pixels]) => `${side} ${pixels} px`);
  const measurements = [
    ...(r.source_width && r.source_height
      ? [["Source size", r.source_width + " × " + r.source_height]]
      : []),
    ["Preview size", r.width + " × " + r.height],
    ...(r.crop
      ? [["Source borders removed", cropped.join(", ") || "None"]]
      : []),
    ["Source rotation", r.rotation + "°"],
    ["Duration", (r.duration_ms / 1000).toFixed(3) + " s"],
    ["Frames", r.frames.toLocaleString("en-GB")],
    ["Timestamp gaps", r.gaps],
    ["First PTS", r.first_pts],
    ["Last PTS", r.last_pts],
    ["Time base", r.time_base],
    ["Processing time", (r.processing_ms / 1000).toFixed(2) + " s"],
    [
      "Peak memory",
      r.peak_mb == null ? "Unavailable" : r.peak_mb.toFixed(1) + " MiB",
    ],
  ];
  return (
    <div className="clip-report">
      <h2>
        <Gauge />
        Decode report
      </h2>
      <dl>
        {measurements.map(([label, value]) => (
          <div
            key={label}
            className={
              label === "Timestamp gaps" && r.gaps ? "clip-warning" : ""
            }
          >
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <p>
        Source presentation timestamps (PTS) use the time base above. Gaps flag
        intervals over 1.5× the median, except short ones that repeat
        throughout the recording.
      </p>
    </div>
  );
}

function Preview({
  id,
  initial,
  close,
}: {
  id: string;
  initial?: Job;
  close: () => void;
}) {
  const [job, setJob] = useState(initial);
  const [error, setError] = useState("");
  const [attempt, retry] = useState(0);
  const [confirm, setConfirm] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const done = job?.state === "ready" || job?.state === "failed";

  useEffect(() => {
    if (done || deleting) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const update = await request<Job>("/jobs/" + id, {
          signal: controller.signal,
        });
        if (!controller.signal.aborted) {
          setJob(update);
          if (update.state === "queued" || update.state === "processing") {
            timer = setTimeout(poll, 800);
          }
        }
      } catch (e) {
        if (!controller.signal.aborted) setError((e as Error).message);
      }
    }
    poll();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [id, done, attempt, deleting]);

  async function remove() {
    setDeleting(true);
    setError("");
    try {
      await request("/jobs/" + id, { method: "DELETE" });
      close();
    } catch (e) {
      setError((e as Error).message);
      setDeleting(false);
    }
  }

  return (
    <div className="clip-grid">
      {job?.state === "ready" && job.report ? (
        <Player job={job} report={job.report} />
      ) : (
        <section className="glass empty">
          {job && <Match fixture={job.fixture} synthetic={job.synthetic} />}
          {job?.state === "failed" ? (
            <p role="alert">{job.error || "Processing failed."}</p>
          ) : (
            !error && (
              <>
                <strong role="status">
                  {!job
                    ? "Opening preview…"
                    : job.state === "queued"
                      ? "Queued"
                      : "Processing footage…"}
                </strong>
                {job && (
                  <>
                    <progress
                      max="100"
                      value={job.progress}
                      aria-label="Processing progress"
                    />
                    {job.progress}%
                  </>
                )}
              </>
            )
          )}
        </section>
      )}
      <section className="glass clip-options">
        {job?.report ? (
          <Measurements report={job.report} />
        ) : (
          <p>
            {job?.state === "failed"
              ? "Delete this job to try another clip."
              : "Processing runs locally. Keep the local service running until the preview is ready."}
          </p>
        )}
        {job?.state === "ready" && (
          <p>
            The six most recent previews stay on this device for up to one hour.
          </p>
        )}
        {error && (
          <>
            <p role="alert">{error}</p>
            {!done && (
              <button
                onClick={() => {
                  setError("");
                  retry(attempt + 1);
                }}
              >
                Retry
              </button>
            )}
            {!job && <button onClick={close}>Back to import</button>}
          </>
        )}
        {job &&
          (confirm ? (
            <div>
              <p>
                Remove this local job and its files? Your original video stays
                untouched.
              </p>
              <div className="clip-row">
                <button disabled={deleting} onClick={() => setConfirm(false)}>
                  Cancel
                </button>
                <button disabled={deleting} onClick={remove}>
                  Confirm delete
                </button>
              </div>
            </div>
          ) : (
            <button onClick={() => setConfirm(true)}>
              <Trash2 />
              Delete preview
            </button>
          ))}
      </section>
    </div>
  );
}

function locationId() {
  const hash = window.location.hash.slice(1);
  return /^[0-9a-f]{32}$/i.test(hash) ? hash.toLowerCase() : "";
}

export default function Footage() {
  const [view, setView] = useState<{ id: string; job?: Job }>();
  useEffect(() => {
    const update = () => setView({ id: locationId() });
    update();
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);

  function navigate(job?: Job) {
    const id = job?.id ?? "";
    history.replaceState(
      history.state,
      "",
      location.pathname + (id ? "#" + id : ""),
    );
    setView({ id, job });
    window.scrollTo(0, 0);
  }

  return (
    <main className="footage">
      <header>
        <Aperture />
        <strong>
          Match<span>Lens</span>
        </strong>
        <a href="/">
          <ArrowLeft />
          Match centre
        </a>
      </header>
      <div className="clip-title">
        <h1>Footage studio</h1>
        <small>
          <HardDrive />
          Local processing
        </small>
      </div>
      {view &&
        (view.id ? (
          <Preview
            key={view.id}
            id={view.id}
            initial={view.job}
            close={navigate}
          />
        ) : (
          <Importer open={navigate} />
        ))}
    </main>
  );
}
