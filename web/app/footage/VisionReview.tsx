import type { guides } from "./guides";
import { badgeOpacity, marker, ink, type Kits } from "./kits";
import { useState, type CSSProperties } from "react";
import { ChevronDown, Map as MapIcon, Shirt } from "lucide-react";
import {
  confirmedShirt,
  reviewShirt,
  type Detection,
  type Frame,
  type Review,
  type Span,
} from "./vision";

type Selection = {
  kits: Kits;
  frame: Frame | null;
  selected: Span | null;
  pick: (id: number | null) => void;
  reviews: Review[];
};

function kit(player: Detection, kits: Kits) {
  if (player.color) return "Other kit";
  return player.team ? kits[player.team].label : "Unknown kit";
}

function confirmed(reviews: Review[], id: number, ms: number) {
  return reviews.find((r) => confirmedShirt(r, id, ms) !== null)?.shirt;
}

// The SVG and video share a viewport. SVG's default xMidYMid meet matches
// object-fit: contain, including letterboxing on portrait and wide clips.
export function Overlay({
  estimates,
  kits,
  frame,
  selected,
  pick,
  reviews,
  width,
  height,
}: Selection & {
  width: number;
  height: number;
  estimates: ReturnType<typeof guides>[number];
}) {
  if (!frame) return null;
  const size = Math.min(width, height) / 540;
  const ball = frame.ball;
  return (
    <svg
      className="vision-overlay"
      viewBox={`0 0 ${width} ${height}`}
      aria-hidden="true"
    >
      {estimates?.map((p) => (
        <rect
          className="vision-estimate"
          key={p.id}
          x={p.x}
          y={p.y}
          width={p.w}
          height={p.h}
          stroke={marker(p, kits) ?? "#eff5ff"}
          vectorEffect="non-scaling-stroke"
          strokeWidth="2"
          strokeDasharray="4 3"
        />
      ))}
      {frame.players.map((p) => {
        const color = marker(p, kits);
        const contrast = ink(color);
        const active = p.id === selected?.id;
        const pad = size * (active ? 6 : 3);
        const w = p.w + pad * 2,
          h = p.h + pad * 2;
        const tip = Math.min(w / 3, h / 3, 7 * size);
        const corners = `M0 ${tip}V0H${tip} M${w - tip} 0H${w}V${tip}
          M0 ${h - tip}V${h}H${tip} M${w - tip} ${h}H${w}V${h - tip}`;
        const shirt = confirmed(reviews, p.id, frame.ms);
        const code =
          p.team && !p.color && kits.source ? kits[p.team].label : null;
        const label = shirt != null ? "#" + shirt : active ? "T" + p.id : code;
        const compact = !!code && !active && shirt == null;
        const labelSize = compact ? size * 0.72 : size;
        const offset = (label ? 14 : 7) * labelSize;
        return (
          <g
            key={p.id}
            data-track={p.id}
            data-kit={p.team ?? "unknown"}
            style={{ color }}
            data-other={!!p.color}
            transform={`translate(${p.x - pad} ${p.y - pad})`}
          >
            <rect
              width={w}
              height={h}
              stroke="currentColor"
              opacity={active ? 1 : 0.8}
              vectorEffect="non-scaling-stroke"
            />
            <path
              d={corners}
              stroke={contrast}
              strokeOpacity=".7"
              strokeWidth={active ? 5 : 3.5}
            />
            <path
              d={corners}
              stroke="currentColor"
              strokeWidth={active ? 3.1 : 2.2}
            />
            <g
              transform={`translate(${w / 2} ${p.y > 30 * size ? -offset : h + offset}) scale(${labelSize})`}
              opacity={compact ? badgeOpacity(p, frame.players, size) : 1}
              fill="currentColor"
              stroke={contrast}
            >
              {label && (
                <g className={compact ? "vision-team-label" : undefined}>
                  <rect
                    x={compact ? -20 : -30}
                    y="-10"
                    width={compact ? 40 : 60}
                    height="20"
                    rx={compact ? 3 : 6}
                    stroke={active ? "white" : "#031b27"}
                  />
                  <text
                    x={compact ? 0 : 6}
                    y="5"
                    fontSize="14"
                    fontWeight="700"
                    textAnchor="middle"
                    fill={contrast}
                    stroke="none"
                  >
                    {label}
                  </text>
                </g>
              )}
              <g
                className={compact ? "vision-team-symbol" : undefined}
                transform={label && !compact ? "translate(-21 0)" : undefined}
                fill={label && !compact ? contrast : "currentColor"}
              >
                {!p.color && p.team === "A" ? (
                  <circle r="4.5" />
                ) : (
                  <rect
                    x="-4"
                    y="-4"
                    width="8"
                    height="8"
                    rx="1"
                    transform={p.team && !p.color ? undefined : "rotate(45)"}
                  />
                )}
              </g>
            </g>
          </g>
        );
      })}
      {ball && (
        <g
          className="vision-ball"
          transform={`translate(${ball.x} ${ball.y}) scale(${size})`}
        >
          <circle r="10" stroke="#071a24" strokeWidth="4" />
          <circle r="10" stroke="currentColor" strokeWidth="2" />
          <path d="M-6 -23H6L0 -15Z" fill="currentColor" stroke="#071a24" />
        </g>
      )}
      <g className="vision-hit">
        {frame.players.map((p) => (
          <rect
            key={p.id}
            x={p.x - 5 * size}
            y={p.y - 4 * size}
            width={p.w + 10 * size}
            height={p.h + 8 * size}
            onClick={() => pick(p.id)}
          />
        ))}
      </g>
    </svg>
  );
}

export function KitLegend({ kits }: { kits: Kits }) {
  return (
    <div className="vision-legend">
      {(["A", "B"] as ("A" | "B")[])
        .sort(
          (a, b) =>
            (kits.codes?.indexOf(kits[a].label) ?? 0) -
            (kits.codes?.indexOf(kits[b].label) ?? 0),
        )
        .map((key) => (
          <span
            key={key}
            data-kit={key}
            style={{ "--swatch": kits[key].color } as CSSProperties}
          >
            {kits[key].label}
          </span>
        ))}
      <span data-kit="unknown">Other / unsure</span>
    </div>
  );
}

function PitchMap({ frame, selected, pick, kits }: Selection) {
  const mapped = frame?.calibrated ? frame.players.filter((p) => p.pitch) : [];
  return (
    <>
      <h2>
        <MapIcon /> Pitch map{" "}
        <span aria-hidden="true">
          {frame?.calibrated ? mapped.length + " mapped" : "Unavailable"}
        </span>
      </h2>
      <div className="vision-field">
        <svg className="vision-map" viewBox="-4 -4 113 76" aria-hidden="true">
          <g
            stroke="#bbf8e6"
            strokeWidth=".34"
            opacity={frame?.calibrated ? 0.63 : 0.28}
            fill="none"
          >
            <rect width="105" height="68" />
            <path d="M52.5 0V68" />
            <circle cx="52.5" cy="34" r="9.15" />
            <circle cx="52.5" cy="34" r=".4" fill="white" />
            {[false, true].map((right) => (
              <g
                key={String(right)}
                transform={right ? "translate(105 0) scale(-1 1)" : ""}
              >
                <path d="M0 13.84H16.5V54.16H0M0 24.84H5.5V43.16H0M0 30.34H-1.6V37.66H0M16.5 26.69a9.15 9.15 0 0 1 0 14.62" />
                <circle cx="11" cy="34" r=".35" fill="white" />
              </g>
            ))}
          </g>
          {mapped.map((p) => (
            <g
              key={p.id}
              data-track={p.id}
              data-kit={p.team ?? "unknown"}
              style={{ color: marker(p, kits) }}
              data-other={!!p.color}
              onClick={() => pick(p.id)}
              transform={`translate(${p.pitch!.join(" ")})`}
              fill="currentColor"
              stroke="#061925"
              strokeWidth=".6"
            >
              <circle r="3.8" fill="transparent" stroke="none" />
              {selected?.id === p.id && (
                <circle r="3.3" fill="none" stroke="white" />
              )}
              {!p.color && p.team === "A" ? (
                <circle r="2" />
              ) : (
                <rect
                  x="-1.8"
                  y="-1.8"
                  width="3.6"
                  height="3.6"
                  rx=".52"
                  transform={p.team && !p.color ? undefined : "rotate(45)"}
                />
              )}
            </g>
          ))}
        </svg>
        {!mapped.length && (
          <strong>
            {!frame
              ? "No sample"
              : !frame.calibrated
                ? "Calibration unavailable"
                : "No projected players"}
          </strong>
        )}
      </div>
      <KitLegend kits={kits} />
      <p>
        {frame && !frame.calibrated
          ? "Mapping needs a wide view of both touchlines, the halfway line and both penalty areas. You can still review tracks on the video."
          : "The map follows the camera. Ball height is unknown."}{" "}
        {kits.source === "Scoreboard"
          ? "Team labels match the scoreboard and shirt colours."
          : kits.source === "Lineups"
            ? "Team labels use lineup colours."
            : kits.source === "Synthetic"
              ? "Fictional team colours."
              : "Kit groups are unassigned."}{" "}
        Diamonds show other shirts or uncertain readings.
      </p>
    </>
  );
}

function ShirtEditor({
  span,
  player,
  review,
  save,
  frames,
}: {
  span: Span;
  player: Detection;
  review?: Review;
  save: (review: Review | null) => void;
  frames: Frame[];
}) {
  const [number, setNumber] = useState(review?.shirt.toString() ?? "");
  const [start, setStart] = useState(String(review?.start ?? span.start));
  const [end, setEnd] = useState(String(review?.end ?? span.end));
  const next = reviewShirt(span, number, start, end);
  const valid =
    next && frames.some((f) => f.ms >= next.start && f.ms <= next.end);
  return (
    <form
      className="vision-editor"
      autoComplete="off"
      onSubmit={(event) => {
        event.preventDefault();
        if (valid) save(next);
      }}
    >
      <p>
        Detection score {player.score.toFixed(2)} · Shirt OCR{" "}
        {player.shirt == null ? "unknown" : "suggests #" + player.shirt}
      </p>
      <p>
        Track {span.id} · {span.start}–{span.end} ms of this preview
      </p>
      <div className="vision-inputs">
        <label>
          Shirt
          <input
            aria-label="Shirt number"
            inputMode="numeric"
            value={number}
            placeholder="—"
            maxLength={2}
            onChange={(e) => setNumber(e.target.value)}
          />
        </label>
        <label>
          From (ms)
          <input
            inputMode="numeric"
            value={start}
            onChange={(e) => setStart(e.target.value)}
          />
        </label>
        <label>
          To (ms)
          <input
            inputMode="numeric"
            value={end}
            onChange={(e) => setEnd(e.target.value)}
          />
        </label>
      </div>
      {number && !valid && (
        <p role="alert">
          Use one or two digits and include a sample within this track’s time
          range.
        </p>
      )}
      <div className="clip-row">
        <button className="clip-primary" disabled={!valid}>
          Confirm shirt
        </button>
        {review && (
          <button type="button" onClick={() => save(null)}>
            Clear review
          </button>
        )}
      </div>
      {review && (
        <p role="status">
          Confirmed #{review.shirt} · {review.start}–{review.end} ms
        </p>
      )}
      <p>One correction per continuous track. Edits clear on reload.</p>
    </form>
  );
}

export function VisionReview(
  props: Selection & {
    observed: Frame | null;
    frames: Frame[];
    setReviews: (reviews: Review[]) => void;
  },
) {
  const {
    frames,
    observed: frame,
    selected,
    pick,
    reviews,
    setReviews,
  } = props;
  const current =
    selected && frame && frame.ms >= selected.start && frame.ms <= selected.end
      ? frame.players.find((p) => p.id === selected.id)
      : null;
  const review =
    selected &&
    reviews.find(
      (r) =>
        r.id === selected.id &&
        r.start >= selected.start &&
        r.end <= selected.end,
    );
  return (
    <section className="glass clip-options vision-review">
      <PitchMap {...props} selected={current ? selected : null} />
      <h2>
        <Shirt /> Shirt review
      </h2>
      <div className="clip-select">
        <select
          aria-label="Player track"
          value={current?.id ?? ""}
          onChange={(e) => pick(e.target.value ? Number(e.target.value) : null)}
        >
          <option value="">Select a visible track</option>
          {frame?.players.map((p) => {
            const shirt = confirmed(reviews, p.id, frame.ms);
            return (
              <option key={p.id} value={p.id}>
                Track {p.id} · {kit(p, props.kits)}
                {shirt != null ? " · #" + shirt : ""}
              </option>
            );
          })}
        </select>
        <ChevronDown />
      </div>
      {selected && current ? (
        <ShirtEditor
          key={selected.id + "/" + selected.start + "/" + Boolean(review)}
          frames={frames}
          player={current}
          span={selected}
          review={review ?? undefined}
          save={(next) => {
            const others = reviews.filter((r) => r !== review);
            setReviews(next ? [...others, next] : others);
          }}
        />
      ) : (
        <p>
          {selected
            ? "Track " + selected.id + " is outside this sample."
            : "Pick a player on the video or map to pause and check their shirt number. Track IDs are temporary."}
        </p>
      )}
    </section>
  );
}
