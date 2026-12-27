"use client";

import { useEffect, useRef, useState } from "react";
import {
  Aperture,
  ArrowLeft,
  ArrowRight,
  ChevronDown,
  CirclePlay,
  Clapperboard,
  FileVideo,
  Film,
  Gauge,
  HardDrive,
  Layers,
  ScanLine,
  RotateCcw,
  RotateCw,
  Trash2,
  Upload,
} from "lucide-react";
import { Overlay, VisionReview } from "./VisionReview";
import {
  sampleAt,
  trackSpan,
  watchPresentation,
  type Analysis,
  type Review,
  type Span,
} from "./vision";
import "./footage.css";

type Fixture = {
  key: string;
  league: string;
  season: string;
  home: string;
  away: string;
  date: string;
  source: string;
};
type Catalogue = { fixtures: Fixture[]; provider: boolean; demo: boolean };
type Report = {
  duration_ms: number;
  width: number;
  height: number;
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

function Importer({ open }: { open: (job: Job) => void }) {
  const [catalogue, setCatalogue] = useState<Catalogue>();
  const [error, setError] = useState("");
  const [fileError, setFileError] = useState("");
  const [file, setFile] = useState<File>();
  const [fixture, setFixture] = useState<Fixture>();
  const [providerId, setProviderId] = useState("");
  const [start, setStart] = useState("0");
  const [rights, setRights] = useState(false);
  const [busy, setBusy] = useState("");
  const [attempt, retry] = useState(0);
  const offset = Number(start);
  const valid =
    start !== "" && Number.isInteger(offset) && offset >= 0 && offset <= 600;
  const canImport = file && fixture && valid && rights;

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
    setError("");
    const message = !/\.(mp4|mov)$/i.test(next.name)
      ? "Choose an MP4 or MOV file."
      : next.size === 0 || next.size > 256 * 1024 * 1024
        ? "Choose a non-empty video up to 256 MiB."
        : "";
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

  async function submit(demo: boolean) {
    if (busy || (!demo && !canImport)) return;
    setError("");
    setBusy(demo ? "Preparing synthetic demo…" : "Importing on this device…");
    const query = demo
      ? "demo=1"
      : new URLSearchParams({
          fixture: fixture!.key,
          start: String(offset),
          rights: "1",
        });
    try {
      open(
        await request<Job>("/jobs?" + query, {
          method: "POST",
          body: demo ? undefined : file,
        }),
      );
    } catch (e) {
      setError((e as Error).message);
      setBusy("");
    }
  }

  const fixtures =
    fixture && !catalogue.fixtures.some((f) => f.key === fixture.key)
      ? [fixture, ...catalogue.fixtures]
      : catalogue.fixtures;
  return (
    <fieldset
      className="clip-grid"
      aria-label="Import footage"
      disabled={!!busy}
    >
      <section className="glass clip-source">
        <h2>
          <Film /> Broadcast footage
        </h2>
        <label
          className="clip-drop"
          onDragOver={(event) => event.preventDefault()}
          onDrop={(event) => {
            event.preventDefault();
            const files = event.dataTransfer.files;
            if (busy) return;
            if (files.length === 1) selectFile(files[0]);
            else {
              setFile(undefined);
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
          <span className="clip-icon">{file ? <FileVideo /> : <Upload />}</span>
          <strong>{file ? file.name : "Drop your broadcast here"}</strong>
          <span>
            {file
              ? (file.size / 1048576).toFixed(1) + " MiB"
              : "MP4 or MOV · Up to 256 MiB"}
          </span>
          <span className="clip-browse">
            {file ? "Change file" : "Choose file"}
          </span>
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
        </label>
        {fileError && <p role="alert">{fileError}</p>}
        {catalogue.demo ? (
          <div className="clip-demo">
            <div>
              <strong>Try a sample clip</strong>
              <p>60 seconds of fictional play</p>
            </div>
            <button onClick={() => submit(true)}>
              <CirclePlay />
              Run synthetic demo
            </button>
          </div>
        ) : (
          <p>The synthetic demo requires the local video dependencies.</p>
        )}
      </section>
      <section className="glass clip-options">
        <h2>
          <Clapperboard /> Set up clip
        </h2>
        <label htmlFor="fixture">Match fixture</label>
        <div className="clip-select">
          <select
            id="fixture"
            value={fixture?.key ?? ""}
            onChange={(e) =>
              choose(fixtures.find((f) => f.key === e.target.value))
            }
          >
            <option value="">Choose a verified match</option>
            {fixtures.map((f) => (
              <option key={f.key} value={f.key}>
                {f.home} v {f.away} · {f.date} · {f.league} {f.season}
              </option>
            ))}
          </select>
          <ChevronDown />
        </div>
        {fixture ? (
          <Match fixture={fixture} />
        ) : (
          <p>
            {fixtures.length
              ? "Only verified matches from Europe’s top five leagues are eligible."
              : "No eligible fixtures in the local catalogue."}
          </p>
        )}
        {catalogue.provider ? (
          <details>
            <summary>Find a match via API-Football</summary>
            <p>Only the fixture ID is sent to API-Football.</p>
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
              {valid ? clock(offset) + " – " + clock(offset + 60) : "—"}
            </strong>
          </div>
        </div>
        <p>
          {valid
            ? "Choose a continuous wide shot of live play. The preview omits audio and ends early for shorter clips."
            : "Enter a whole number from 0 to 600."}
        </p>
        <label className="clip-check">
          <input
            id="rights"
            type="checkbox"
            checked={rights}
            onChange={(e) => setRights(e.target.checked)}
          />
          I confirm this footage matches the selected fixture and I have
          permission to process it.
        </label>
        {error && <p role="alert">{error}</p>}
        {busy && <p role="status">{busy}</p>}
        <button
          className="clip-primary"
          disabled={!canImport}
          onClick={() => submit(false)}
        >
          Import 60 seconds <ArrowRight />
        </button>
      </section>
    </fieldset>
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
    busy: analysis?.state === "processing" || (!analysis && !!(attempt || job.vision)),
    analyze: () => {
      setAnalysis(undefined);
      start({ method: "POST" });
    },
    cancel: () => start({ method: "DELETE" }),
  };
}

function Player({ job, report }: { job: Job; report: Report }) {
  const video = useRef<HTMLVideoElement>(null);
  useEffect(() => {
    video.current?.focus({ preventScroll: true });
  }, []);
  const { analysis, busy, analyze, cancel } = useAnalysis(job);
  const ready = analysis?.state === "ready" ? analysis : null;
  const [ms, setMs] = useState<number | null>(null);
  const [show, setShow] = useState(true);
  const [selected, setSelected] = useState<Span | null>(null);
  const [reviews, setReviews] = useState<Review[]>([]);
  useEffect(() => {
    if (ready && video.current)
      return watchPresentation(video.current, setMs, ready.frames);
  }, [ready]);
  const { frame, index } = sampleAt(ready?.frames ?? [], ms);
  function pick(id: number | null) {
    video.current?.pause();
    setSelected(
      ready && id !== null ? trackSpan(ready.frames, index, id) : null,
    );
  }
  const selection = {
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
  const [elapsed, setElapsed] = useState(0);
  const [failed, setFailed] = useState(false);
  function jump(seconds: number) {
    const media = video.current;
    if (media && Number.isFinite(media.duration)) {
      media.currentTime = Math.max(
        0,
        Math.min(media.currentTime + seconds, media.duration),
      );
    }
  }

  return (
    <>
      <section className="glass clip-player">
        <div className="vision-heading">
          <Match fixture={job.fixture} synthetic={job.synthetic} />
          {ready ? (
            <button aria-pressed={show} onClick={() => setShow(!show)}>
              <Layers /> Overlay
            </button>
          ) : busy ? (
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
        <div className="vision-stage">
          <video
            style={{ aspectRatio: report.width + " / " + report.height }}
            ref={video}
            controls
            playsInline
            preload="auto"
            aria-label={
              job.synthetic ? "Synthetic demo preview" : "Broadcast preview"
            }
            src={api + "/jobs/" + job.id + "/preview"}
            onTimeUpdate={(e) => setElapsed(e.currentTarget.currentTime)}
            onError={() => setFailed(true)}
          />
          {ready && show && !failed && (
            <Overlay {...selection} width={ready.width} height={ready.height} />
          )}
        </div>
        {failed && (
          <p role="alert">
            This browser couldn’t play the preview. Check the local service or
            try another browser.
          </p>
        )}
        <div className="clip-transport">
          <span>
            <strong>{clock(elapsed)}</strong> /{" "}
            {clock(report.duration_ms / 1000)}
          </span>
          <button aria-label="Back 5 seconds" onClick={() => jump(-5)}>
            <RotateCcw />
            5s
          </button>
          <button aria-label="Forward 5 seconds" onClick={() => jump(5)}>
            5s
            <RotateCw />
          </button>
          <span>
            Requested {clock(job.start)} – {clock(job.start + 60)}
          </span>
        </div>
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
                  <span>{frame.players.length} players</span>
                  <span className={frame.ball ? "vision-ball" : ""}>
                    {frame.ball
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
            <p>
              {ready.method} · Detection scores run from 0 to 1. Accuracy is
              unverified. Fullscreen shows the original preview.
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
          selected={selected}
          frames={ready.frames}
          setReviews={setReviews}
        />
      )}
    </>
  );
}

function Measurements({ report: r }: { report: Report }) {
  const measurements = [
    ["Preview size", r.width + " × " + r.height],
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
        intervals over 1.5× the median frame interval.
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
    document.title = "MatchLens · Footage studio";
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
