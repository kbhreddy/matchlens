import { useState, useEffect } from "react";
import {
  Play,
  Pause,
  RotateCcw,
  Maximize,
  Minimize,
  SkipBack,
} from "lucide-react";
import type { Clip } from "./data";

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
function clock(us: number) {
  return "00:" + (us / 1e6).toFixed(2).padStart(5, "0");
}
export default function Pitch({ replay: { frames, teams } }: Clip) {
  const [index, seek] = useState(0),
    [playing, play] = useState(false),
    [wide, expand] = useState(false);
  const frame = frames[index],
    last = frames.length - 1;
  useEffect(() => {
    if (!wide) return;
    function exit(e: KeyboardEvent) {
      if (e.key === "Escape") expand(false);
    }
    window.addEventListener("keydown", exit);
    return () => window.removeEventListener("keydown", exit);
  }, [wide]);
  useEffect(() => {
    if (!playing) return;
    let id: number,
      i = index;
    const start = performance.now() - frames[i].timestampUs / 1000;
    function tick(now: number) {
      while (i < last) {
        // Skip unsupported time immediately, then wait for an explicit resume.
        if (frames[i + 1].gapBefore) {
          seek(i + 1);
          play(false);
          return;
        }
        if (frames[i + 1].timestampUs > (now - start) * 1000) break;
        i++;
      }
      seek(i);
      if (i === last) play(false);
      else id = requestAnimationFrame(tick);
    }
    id = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(id);
  }, [playing, frames, last]);
  const { ball } = frame;
  const synthetic = frame.ball.status === "synthetic";
  return (
    <div className={wide ? "cinema" : ""}>
      <div className="pitch">
        <svg
          viewBox="-4 -3 113 74"
          role="img"
          aria-label={
            synthetic
              ? "Tactical pitch, home in teal and away in orange"
              : "Tactical pitch, home in white and away in coral"
          }
        >
          <Field />
          {frame.players.map((p) =>
            p.x === null || p.y === null ? null : (
              <circle
                key={p.trackId}
                cx={p.x}
                cy={p.y}
                r="1.16"
                stroke="#082c30"
                strokeWidth=".25"
                fill={
                  p.teamId === teams[0]
                    ? synthetic
                      ? "#57dacf"
                      : "#f7ffff"
                    : p.teamId === teams[1]
                      ? synthetic
                        ? "#fe9556"
                        : "#ff6666"
                      : "#a5b6c3"
                }
              />
            ),
          )}
          {ball.x !== null && ball.y !== null && (
            <g transform={`translate(${ball.x} ${ball.y})`}>
              <circle r="1.6" fill="none" stroke="#ffed80" strokeWidth=".2" />
              <circle
                r=".82"
                stroke="#193130"
                strokeWidth=".23"
                fill={ball.alive === false ? "none" : "#ffe878"}
              />
            </g>
          )}
        </svg>
      </div>
      <div className="controls">
        <button
          className="go"
          aria-label={playing ? "Pause" : index === last ? "Replay" : "Play"}
          onClick={() => {
            if (index === last) seek(0);
            play(!playing);
          }}
        >
          {playing ? (
            <Pause fill="currentColor" />
          ) : index === last ? (
            <RotateCcw />
          ) : (
            <Play fill="currentColor" />
          )}
        </button>
        <button
          aria-label="Start of clip"
          onClick={() => {
            play(false);
            seek(0);
          }}
        >
          <SkipBack />
        </button>
        <output>{clock(frame.timestampUs - frames[0].timestampUs)}</output>
        <input
          aria-label="Clip frame"
          type="range"
          max={last}
          value={index}
          onChange={(e) => {
            play(false);
            seek(+e.target.value);
          }}
        />
        <output>
          {clock(frames[last].timestampUs - frames[0].timestampUs)}
        </output>
        <button
          aria-label={wide ? "Exit expanded view" : "Expand pitch"}
          onClick={() => expand(!wide)}
        >
          {wide ? <Minimize /> : <Maximize />}
        </button>
      </div>
      <div className="note">
        Opening clip · First half ·{" "}
        {ball.x === null
          ? "Ball unavailable"
          : ball.alive === false
            ? "Play stopped · held position"
            : ball.alive === true
              ? "Ball in play"
              : "Ball status unknown"}
        {frame.gapBefore ? " · Gap before sample" : ""}
      </div>
    </div>
  );
}
