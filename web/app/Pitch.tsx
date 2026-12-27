import { useState, useEffect, useMemo, useLayoutEffect, useRef } from "react";
import {
  Play,
  Pause,
  RotateCcw,
  Maximize,
  Minimize,
  StepBack,
  StepForward,
  ChevronLeft,
  ChevronRight,
  Shirt,
  Activity,
  Flag,
  Focus,
} from "lucide-react";
import type { Clip } from "./data";
import { useStudio } from "./useStudio";
import { badges, interpolate, type Badge } from "./display";
import { movement, clock } from "./motion";
function Field() {
  return (
    <g stroke="#bcebdd" strokeWidth=".2" fill="none" opacity=".7">
      <rect width="105" height="68" />
      <path d="M52.5 0v68" />
      <circle cx="52.5" cy="34" r="9.15" />
      <circle cx="52.5" cy="34" r=".25" fill="white" />
      {[false, true].map((right) => (
        <g
          key={String(right)}
          transform={right ? "translate(105 0) scale(-1 1)" : ""}
        >
          <path d="M0 13.84h16.5v40.32H0M0 24.84h5.5v18.32H0M0 30.34h-1.6v7.32H0M16.5 26.69a9.15 9.15 0 0 1 0 14.62M1 0a1 1 0 0 1-1 1M0 67a1 1 0 0 1 1 1" />
          <circle cx="11" cy="34" r=".25" fill="white" />
        </g>
      ))}
    </g>
  );
}

type Frame = Clip["replay"]["frames"][number];
type Player = Frame["players"][number];
function placed(p: Player): p is Player & { x: number; y: number } {
  return p.x !== null && p.y !== null;
}
function metric(n: number | null | undefined, unit: string) {
  return n == null ? "—" : n.toFixed(1) + " " + unit;
}
function spark(values: number[]) {
  if (values.length < 2) return null;
  const peak = Math.max(1, ...values);
  const path = values
    .map(
      (v, i) => (i * 240) / (values.length - 1) + "," + (42 - (v * 39) / peak),
    )
    .join(" ");
  return (
    <svg
      className="spark"
      viewBox="0 0 240 46"
      preserveAspectRatio="none"
      aria-label="Speed over observed interval"
    >
      <defs>
        <linearGradient id="trace" x1="0" x2="0" y1="0" y2="1">
          <stop stopColor="#75f7c4" stopOpacity=".4" />
          <stop offset="1" stopColor="#75f7c4" stopOpacity="0" />
        </linearGradient>
      </defs>
      <polygon points={"0,46 " + path + " 240,46"} fill="url(#trace)" />
      <polyline
        points={path}
        stroke="var(--mint)"
        strokeWidth="1.8"
        fill="none"
      />
    </svg>
  );
}

export default function Pitch({
  id,
  synthetic,
}: {
  id: number;
  synthetic: boolean;
}) {
  const s = useStudio(id);
  const { clip, index, playing, time, duration, period } = s;
  const [wide, expand] = useState(false),
    [focus, pick] = useState(""),
    [numbers, show] = useState(true);
  useEffect(() => {
    expand(location.hash === "#studio");
    function exit(e: KeyboardEvent) {
      if (e.key === "Escape") expand(false);
    }
    window.addEventListener("keydown", exit);
    return () => window.removeEventListener("keydown", exit);
  }, []);
  const [jump, setJump] = useState("");
  const roster = useMemo(
    () => new Map(clip?.profiles.map((p) => [p.track_id, p])),
    [clip],
  );
  const frame = clip?.replay.frames[index];
  const display = frame && interpolate(frame, s.following, s.fraction);
  const visible = display?.players.filter(placed) ?? [];
  const radius = numbers ? 1.52 : 1;
  const previous = useRef<{
    positions: Badge[];
    time: number;
    period: number;
  } | null>(null);
  const historyFrame = previous.current;
  const dt =
    display && s.following
      ? s.fraction * (s.following.timestampUs - display.timestampUs)
      : 0;
  const instant = (display?.timestampUs ?? 0) + dt;
  const elapsed = instant - (historyFrame?.time ?? 0);
  const continuous =
    historyFrame?.period === period &&
    elapsed >= 0 &&
    elapsed <= 100000 &&
    !frame?.gapBefore;
  const positions =
    display && numbers
      ? badges(
          visible,
          display.ball,
          radius,
          continuous ? historyFrame?.positions : undefined,
          Math.exp(-Math.max(0, elapsed) / 85000),
        )
      : null;
  useLayoutEffect(() => {
    previous.current = positions ? { positions, time: instant, period } : null;
  });
  const selected =
    focus ||
    clip?.replay.frames[0].players.find(
      (p) => roster.get(p.trackId)?.shirt === "10",
    )?.trackId ||
    clip?.replay.frames[0].players[0]?.trackId ||
    "";
  const stats = useMemo(
    () =>
      clip && frame ? movement(clip.replay.frames, index, selected) : null,
    [clip, index, selected, frame],
  );
  if (!clip)
    return (
      <div className="empty" role="status">
        {s.failed ? (
          <>
            Tracking unavailable<button onClick={s.retry}>Try again</button>
          </>
        ) : (
          "Loading tracking…"
        )}
      </div>
    );
  const { teams, frames, pitch } = clip.replay;
  if (
    pitch.length !== 105 ||
    pitch.width !== 68 ||
    !frame ||
    !display ||
    !stats
  )
    return <div className="empty">No compatible pitch for this sequence.</div>;
  const { ball } = frame,
    shownBall = display.ball;
  const players = frame.players.filter(placed);
  const track = selected;
  const current = players.find((p) => p.trackId === track);
  const profile = roster.get(track);
  const color = (p: Player) =>
    p.teamId === teams[0]
      ? synthetic
        ? "#57dacf"
        : "#f7ffff"
      : p.teamId === teams[1]
        ? synthetic
          ? "#fe9556"
          : "#ff6666"
        : "#a5b6c3";
  const name = (key: string) => roster.get(key)?.name ?? key;

  const rivals = current?.teamId
    ? players
        .filter((p) => p.teamId && p.teamId !== current.teamId)
        .map((p) => Math.hypot(p.x - current.x, p.y - current.y))
    : [];
  const restart = clip.restarts.find(
    (r) => index >= r.start && index < r.index,
  );
  const events = clip.events ?? [];
  const active = events
    .filter((e) => e.frame_index !== null && e.frame_index <= index)
    .at(-1);
  const go = (i: number) =>
    s.seek((frames[i].timestampUs - clip.origin_us) / 1e6);
  const status =
    ball.x === null
      ? "Ball unavailable"
      : ball.alive === false
        ? "Play stopped · held position"
        : ball.alive === true
          ? "Ball in play"
          : "Ball status unknown";
  return (
    <section
      className={wide ? "studio focused" : "studio"}
      aria-label="Tactical Studio"
    >
      <div className="studioBar">
        <button
          className="openStudio"
          aria-label={wide ? "Exit expanded view" : "Expand pitch"}
          onClick={() => {
            expand(!wide);
            if (wide && location.hash === "#studio")
              history.replaceState(
                null,
                "",
                location.pathname + location.search,
              );
            window.scrollTo(0, 0);
          }}
        >
          {wide ? <Minimize /> : <Maximize />}
          {wide ? "Match centre" : "Open Studio"}
        </button>
        <div className="segments">
          {clip.sequences.map((seq) => (
            <button
              key={seq.period}
              aria-pressed={period === seq.period}
              onClick={() => {
                pick("");
                setJump("");
                s.setPeriod(seq.period);
              }}
            >
              H{seq.period}
            </button>
          ))}
        </div>
        <button
          className="numbers"
          aria-pressed={numbers}
          onClick={() => show(!numbers)}
        >
          <Shirt /> Numbers
        </button>
      </div>
      <div className="studioGrid">
        <div className="screen">
          <div className="pitch">
            <svg viewBox="-4 -3 113 74" aria-label="Tracking pitch">
              <Field />
              {stats.trail.length > 1 && (
                <polyline
                  fill="none"
                  stroke="#f4ffba"
                  strokeOpacity=".8"
                  strokeWidth=".5"
                  strokeLinecap="round"
                  points={stats.trail
                    .map((p) => [p.x, p.y].join(","))
                    .join(" ")}
                />
              )}
              {restart && (
                <circle
                  cx={restart.spot[0]}
                  cy={restart.spot[1]}
                  r="2.1"
                  fill="none"
                  stroke="#ffcd74"
                  strokeDasharray=".8 .5"
                  strokeWidth=".35"
                />
              )}
              {positions?.map(({ anchor, x, y, trackId }) =>
                Math.hypot(x - anchor.x, y - anchor.y) > 0.1 ? (
                  <g key={trackId} pointerEvents="none">
                    <line
                      x1={anchor.x}
                      y1={anchor.y}
                      x2={x}
                      y2={y}
                      stroke="#dffbef"
                      strokeWidth=".16"
                    />
                    <circle
                      cx={anchor.x}
                      cy={anchor.y}
                      r=".42"
                      fill={color(visible.find((p) => p.trackId === trackId)!)}
                      stroke="#062e31"
                      strokeWidth=".12"
                    />
                  </g>
                ) : null,
              )}
              {visible.map((p, i) => {
                const selected = p.trackId === track;
                const shirt =
                  roster.get(p.trackId)?.shirt ??
                  (synthetic ? p.trackId.slice(-2) : "");
                const badge = positions?.[i] ?? p;
                return (
                  <g
                    key={p.trackId}
                    className="marker"
                    transform={`translate(${p.x} ${p.y})`}
                    role="button"
                    tabIndex={0}
                    onKeyDown={(e) => {
                      if (["Enter", " "].includes(e.key)) {
                        e.preventDefault();
                        pick(p.trackId);
                      }
                    }}
                    aria-label={"Select " + name(p.trackId)}
                    onClick={() => pick(p.trackId)}
                  >
                    <title>{name(p.trackId)}</title>
                    <g
                      className="badge"
                      transform={`translate(${badge.x - p.x} ${badge.y - p.y})`}
                    >
                      {selected && (
                        <circle
                          r="2.25"
                          fill="#7dfad42b"
                          stroke="#88ffcc"
                          strokeWidth=".37"
                        />
                      )}
                      <circle
                        r={radius}
                        stroke="#062e31"
                        strokeWidth=".2"
                        fill={color(p)}
                      />
                      {numbers && (
                        <text
                          y=".56"
                          textAnchor="middle"
                          fill="#081829"
                          fontSize="1.55"
                          fontWeight="750"
                        >
                          {shirt}
                        </text>
                      )}
                    </g>
                  </g>
                );
              })}
              {shownBall.x !== null && shownBall.y !== null && (
                <g
                  pointerEvents="none"
                  transform={`translate(${shownBall.x} ${shownBall.y})`}
                >
                  <circle
                    r="1.45"
                    fill="none"
                    stroke="#ffed80"
                    strokeWidth=".19"
                  />
                  <circle
                    r=".78"
                    stroke="#193130"
                    strokeWidth=".23"
                    fill={ball.alive === false ? "none" : "#ffe878"}
                  />
                </g>
              )}
            </svg>
          </div>
          <div className="signal">
            <span>
              {s.failed ? "Load failed" : s.loading ? "Loading…" : status}
              {frame.gapBefore ? " · Gap before sample" : ""}
            </span>
            {s.failed ? (
              <button onClick={s.retry}>Try again</button>
            ) : restart ? (
              <button onClick={() => go(restart.index)}>
                {restart.label} ↗
              </button>
            ) : (
              <span>
                {ball.alive === true && ball.height != null
                  ? "Height " + metric(ball.height, "m")
                  : players.length + " visible"}
              </span>
            )}
          </div>
          <div className="scrub">
            <output>{clock(time)}</output>
            <input
              aria-label="Clip frame"
              aria-valuetext={clock(time)}
              type="range"
              min="0"
              max={duration}
              value={Math.min(time, duration)}
              step="any"
              onChange={(e) => s.seek(+e.target.value)}
              onKeyDown={(e) => {
                if (
                  ["ArrowLeft", "ArrowRight", "End", "Home"].includes(e.key)
                ) {
                  e.preventDefault();
                  if (e.key === "End" || e.key === "Home")
                    s.seek(e.key === "End" ? duration : 0);
                  else s.step(e.key === "ArrowLeft" ? -1 : 1);
                }
              }}
            />
            <output>{clock(duration)}</output>
          </div>
          <div className="deck">
            <button
              aria-label="Back 10 seconds"
              onClick={() => s.seek(Math.max(0, time - 10))}
            >
              <ChevronLeft />
              10
            </button>
            <button aria-label="Previous frame" onClick={() => s.step(-1)}>
              <StepBack />
            </button>
            <button
              className="go"
              aria-label={
                playing ? "Pause" : time >= duration ? "Replay" : "Play"
              }
              onClick={s.toggle}
            >
              {playing ? (
                <Pause />
              ) : time >= duration ? (
                <RotateCcw />
              ) : (
                <Play fill="currentColor" />
              )}
            </button>
            <button aria-label="Next frame" onClick={() => s.step(1)}>
              <StepForward />
            </button>
            <button
              aria-label="Forward 10 seconds"
              onClick={() => s.seek(Math.min(duration, time + 10))}
            >
              10
              <ChevronRight />
            </button>
            <select
              aria-label="Speed"
              value={s.speed}
              onChange={(e) => s.setSpeed(+e.target.value)}
            >
              {[0.25, 0.5, 1, 1.5, 2].map((v) => (
                <option key={v} value={v}>
                  {v}×
                </option>
              ))}
            </select>
          </div>
        </div>
        <section className="inspector">
          <div className="eyebrow">
            <Focus />
            Player focus
          </div>
          <div className="who">
            <Shirt fill={current ? color(current) : "none"} />
            <div>
              <strong>{profile?.name ?? track}</strong>
              <small>
                {current?.teamId ?? "Outside this sample"}{" "}
                {profile?.shirt && " · #" + profile.shirt}
              </small>
            </div>
          </div>
          <select
            aria-label="Focused player"
            value={track}
            onChange={(e) => pick(e.target.value)}
          >
            {!current && <option value={track}>Select a visible player</option>}
            {teams.map((team) => (
              <optgroup label={team} key={team}>
                {players
                  .filter((p) => p.teamId === team)
                  .map((p) => (
                    <option key={p.trackId} value={p.trackId}>
                      {roster.get(p.trackId)?.shirt} {name(p.trackId)}
                    </option>
                  ))}
              </optgroup>
            ))}
          </select>
          <div className="eyebrow">
            <Activity />
            Speed · {stats.elapsed.toFixed(1)} s observed
          </div>
          {spark(stats.speeds)}
          <div className="metrics">
            <div>
              Speed<strong>{metric(stats.speeds.at(-1), "km/h")}</strong>
            </div>
            <div>
              Distance<strong>{metric(stats.distance, "m")}</strong>
            </div>
            <div>
              Nearest rival
              <strong>
                {metric(rivals.length ? Math.min(...rivals) : null, "m")}
              </strong>
            </div>
            <div>
              To ball · 2D
              <strong>
                {metric(
                  current &&
                    ball.x !== null &&
                    ball.y !== null &&
                    ball.alive === true
                    ? Math.hypot(ball.x - current.x, ball.y - current.y)
                    : null,
                  "m",
                )}
              </strong>
            </div>
          </div>
          <p>Window estimates · Reset at gaps and clip boundaries</p>
          <form
            className="jump"
            onSubmit={(e) => {
              e.preventDefault();
              const [mm, ss] = jump.split(":").map(Number);
              s.seek(mm * 60 + ss);
              setJump("");
            }}
          >
            <input
              type="text"
              aria-label="Half time in minutes and seconds"
              placeholder="mm:ss"
              pattern="[0-9]{1,2}:[0-5][0-9]"
              required
              value={jump}
              onChange={(e) => {
                e.target.setCustomValidity("");
                setJump(e.target.value);
                const [m, sec] = e.target.value.split(":").map(Number);
                if (m * 60 + sec > duration)
                  e.target.setCustomValidity("Time is beyond this half.");
              }}
            />
            <button type="submit">Jump to time</button>
          </form>
        </section>
      </div>
      <div className="eventStrip" aria-label="Events in this window">
        <div className="eyebrow">
          <Flag />
          Selected events · {clock(clip.window.start).slice(0, 5)} –{" "}
          {clock(
            Math.min(clip.window.start + clip.window.seconds, duration),
          ).slice(0, 5)}
        </div>
        <div className="actions">
          {events.length ? (
            events.map((e) => (
              <button
                key={e.event_id}
                aria-pressed={active === e}
                disabled={e.frame_index === null}
                onClick={() => {
                  if (e.frame_index !== null) go(e.frame_index);
                  if (e.player_id) pick(e.player_id);
                }}
              >
                <small>
                  {e.frame_index === null
                    ? "Before tracking"
                    : clock(e.timestamp_us / 1e6)}
                </small>
                <strong>{e.label}</strong>
                {e.player_id && <span>{name(e.player_id)}</span>}
              </button>
            ))
          ) : (
            <p>
              {clip.events === null
                ? "No synchronized event feed."
                : "No supported events in this window."}
            </p>
          )}
        </div>
      </div>
    </section>
  );
}
