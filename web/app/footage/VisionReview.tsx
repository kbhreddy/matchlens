import {
  overlayColor,
  OVERLAY,
  ink,
  footRing,
  holdSpots,
  pills,
  type Kits,
} from "./kits";
import { useCallback, useMemo, useState, type CSSProperties } from "react";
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

// A glass rim without filters: a dark seat below, a tinted rim with a faint
// fill, and one glint from the upper left. Open at the back so it reads as lying
// behind the boots. The path starts at three o'clock and runs clockwise.
// Widths are in source pixels: dashes and non-scaling strokes do not mix.
function FootRing({
  player,
  unit,
  selected,
}: {
  player: Detection;
  unit: number;
  selected: boolean;
}) {
  const ring = footRing(player, unit);
  const width = (selected ? 3.5 : 2.75) * unit;
  const back = selected ? undefined : "62 26 12";
  return (
    <>
      <ellipse
        {...ring}
        cy={ring.cy + 0.75 * unit}
        className="vision-ring-edge"
        strokeWidth={width + 1.75 * unit}
        pathLength={100}
        strokeDasharray={back}
      />
      <ellipse
        {...ring}
        className="vision-ring"
        fill="currentColor"
        stroke="currentColor"
        strokeWidth={width}
        strokeOpacity={selected ? 1 : 0.85}
        pathLength={100}
        strokeDasharray={back}
      />
      <ellipse
        {...ring}
        cy={ring.cy - 0.5 * unit}
        className="vision-glint"
        strokeWidth={unit}
        pathLength={100}
        strokeDasharray="0 40 20 40"
      />
      {selected && (
        <ellipse
          cx={ring.cx}
          cy={ring.cy}
          rx={ring.rx + 5 * unit}
          ry={ring.ry + 3 * unit}
          className="vision-select"
          stroke="white"
          strokeWidth={1.25 * unit}
        />
      )}
    </>
  );
}

// The SVG and video share a viewport. SVG's default xMidYMid meet matches
// object-fit: contain, including letterboxing on portrait and wide clips.
// Only measured boxes are drawn: a gap in the evidence stays empty.
export function Overlay({
  kits,
  frames,
  frame,
  selected,
  pick,
  reviews,
  width,
  height,
  raw,
  letters,
}: Selection & {
  frames: Frame[];
  width: number;
  height: number;
  raw: boolean;
  letters: boolean;
}) {
  const [screen, setScreen] = useState({ width: 0, height: 0 });
  const measure = useCallback((svg: SVGSVGElement | null) => {
    if (!svg) return;
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      setScreen({ width, height });
    });
    observer.observe(svg);
    return () => observer.disconnect();
  }, []);
  const scale = Math.min(screen.width / width, screen.height / height);
  const compact = screen.width < 710;
  const quiet = !raw && !letters;
  const held = useMemo(
    () =>
      scale
        ? holdSpots(frames, kits, { width, unit: 1 / scale, compact, quiet })
        : null,
    [frames, kits, width, scale, compact, quiet],
  );
  if (!frame) return null;
  const size = Math.min(width, height) / 540;
  const ball = frame.ball;
  const players = new Map(frame.players.map((p) => [p.id, p]));
  const labels = scale
    ? pills(frame.players, kits, {
        width,
        unit: 1 / scale,
        compact,
        quiet,
        prefer: held?.get(frame.ms),
        selected: selected?.id,
        shirt: (id) => confirmed(reviews, id, frame.ms),
      })
    : [];
  const alpha = (p: Detection) =>
    p.id === selected?.id ? 1 : (p.opacity ?? 1);
  const style = (p: Detection) => ({ color: overlayColor(p) });
  return (
    <svg
      ref={measure}
      className="vision-overlay"
      viewBox={`0 0 ${width} ${height}`}
      aria-hidden="true"
    >
      {frame.players.map((p) => (
        <g
          key={p.id}
          data-track={p.id}
          data-kit={p.team ?? "unknown"}
          data-other={!!p.color}
          style={style(p)}
          opacity={alpha(p)}
        >
          {raw ? (
            <rect
              className="vision-outline"
              x={p.x}
              y={p.y}
              width={p.w}
              height={p.h}
              stroke="currentColor"
              strokeWidth={p.id === selected?.id ? 2 : 1}
              vectorEffect="non-scaling-stroke"
            />
          ) : (
            <FootRing
              player={p}
              unit={scale ? 1 / scale : 1}
              selected={p.id === selected?.id}
            />
          )}
        </g>
      ))}
      {labels.map((label) => {
        const p = players.get(label.id)!;
        return (
          <g
            key={label.id}
            className="vision-pill"
            data-pill={label.id}
            data-kit={p.team ?? "unknown"}
            style={style(p)}
            opacity={alpha(p)}
          >
            <rect
              x={label.x}
              y={label.y}
              width={label.w}
              height={label.h}
              rx={3 / scale}
              fill="currentColor"
              stroke={label.id === selected?.id ? "white" : "none"}
              vectorEffect="non-scaling-stroke"
            />
            <text
              x={label.x + label.w / 2}
              y={label.y + label.h / 2}
              dy="0.35em"
              fontSize={(screen.width < 710 ? 8 : 10) / scale}
              fill={ink(overlayColor(p))}
              textAnchor="middle"
            >
              {label.text}
            </text>
          </g>
        );
      })}
      {ball && (
        <circle
          className="vision-ball"
          cx={ball.x}
          cy={ball.y}
          r={Math.max(
            8 * size,
            (ball.radius ?? 0) + (scale ? 2 / scale : 0),
            scale ? 5 / scale : 0,
          )}
          fill="none"
          stroke="currentColor"
          strokeWidth={1.5}
          vectorEffect="non-scaling-stroke"
        />
      )}
      <g className="vision-hit">
        {/* Ring edges select too. Drawn first so a player's body wins. */}
        {!raw &&
          frame.players.map((p) => (
            <ellipse
              key={`ring-${p.id}`}
              data-hit={p.id}
              {...footRing(p, scale ? 1 / scale : 1)}
              strokeWidth={scale ? 10 / scale : 10}
              onClick={() => pick(p.id)}
            />
          ))}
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
            style={{ "--swatch": OVERLAY[key] } as CSSProperties}
          >
            {kits[key].label}
          </span>
        ))}
      <span style={{ "--swatch": OVERLAY.keeper } as CSSProperties}>GK</span>
      <span data-kit="unknown" style={{ "--swatch": OVERLAY.neutral } as CSSProperties}>
        REF / unsure
      </span>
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
              style={{ color: overlayColor(p) }}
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
        Diamonds show other shirts or uncertain readings. On the video,{" "}
        <b>?</b> marks an unsure shirt.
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
        {player.recovered && "Recovered low-confidence box · "}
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
