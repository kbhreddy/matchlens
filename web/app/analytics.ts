// Pure analytics logic. Erasable TypeScript only: node --test imports this file.
import type { Edge, MatchEvent, PassPlayer } from "./data";

export const show = (value: number | null | undefined, digits = 0) =>
  value == null ? "—" : value.toFixed(digits);
export const percent = (ratio: number | null | undefined) =>
  ratio == null ? "—" : Math.round(ratio * 100) + "%";
export const clockText = (e: { minute: number | null; second: number | null }) =>
  e.minute == null
    ? "—"
    : e.minute + ":" + String(e.second ?? 0).padStart(2, "0");

export const periodTag = (period: number) =>
  ["1H", "2H", "ET1", "ET2"][period - 1] ?? "P" + period;

// Same order as shots.py timeline(): period, clock, then source order.
function ordered(events: MatchEvent[]) {
  const useClock = events.every((e) => e.minute !== null);
  const seconds = (e: MatchEvent) =>
    useClock ? e.minute! * 60 + (e.second ?? 0) : 0;
  return [...events].sort(
    (a, b) =>
      a.period - b.period ||
      seconds(a) - seconds(b) ||
      (a.source_index ?? 0) - (b.source_index ?? 0),
  );
}
const inPlay = (events: MatchEvent[]) => events.filter((e) => e.period !== 5);

export function shotTimeline(events: MatchEvent[], teams: number[]) {
  const shots = inPlay(events).filter((e) => e.shot);
  const totals: Record<number, number> = {};
  for (const team of teams) totals[team] = 0;
  const rows = ordered(shots).map((e) => {
    if (e.team && e.shot!.xg !== null) totals[e.team.id] += e.shot!.xg;
    return { ...e, shot: e.shot!, cumulative: { ...totals } };
  });
  const axis = shots.every((e) => e.minute !== null) ? "minute" : "shot_order";
  return { rows, axis };
}

// Each period starts where the previous one's added time ended.
export function timeAxis(events: { period: number; minute: number | null }[]) {
  const ends = [45, 90, 105, 120];
  // Extra time always has two halves, even if only the first has a shot.
  const last = events.some((e) => e.period > 2) ? 4 : 2;
  const shift = [0];
  const breaks: { x: number; label: string }[] = [];
  for (let period = 1; period < last; period++) {
    const seen = events.flatMap((e) =>
      e.period === period && e.minute !== null ? [e.minute] : [],
    );
    const added = Math.max(0, ...seen.map((m) => m - ends[period - 1]));
    const x = ends[period - 1] + shift[period - 1] + added;
    shift.push(shift[period - 1] + added);
    breaks.push({ x, label: ["HT", "FT", "ET HT"][period - 1] });
  }
  const at = (period: number, minute: number) => minute + shift[period - 1];
  const end = Math.max(
    ends[last - 1] + shift[last - 1],
    ...events.map((e) => (e.minute === null ? 0 : at(e.period, e.minute))),
  );
  return { at, breaks, end };
}

export function moments(events: MatchEvent[]) {
  return ordered(inPlay(events)).flatMap((event) => {
    const kind =
      event.shot?.outcome === "Goal"
        ? "goal"
        : event.type === "Own Goal For"
          ? "own goal"
          : event.card && !event.card.duplicate_of
            ? "card"
            : event.type === "Substitution"
              ? "substitution"
              : null;
    return kind ? [{ kind, event }] : [];
  });
}

export function splitEdges(edges: Edge[], min: number) {
  const shown = edges.filter((e) => e.weight >= min);
  const rest = edges.filter((e) => e.weight < min);
  return {
    shown,
    hidden: rest.length,
    hiddenPasses: rest.reduce((sum, e) => sum + e.weight, 0),
  };
}

export function networkView(
  edges: Edge[],
  placed: ReadonlySet<number>,
  filtered: boolean,
  minimum: number | null,
  focus: number | null,
) {
  const canDraw = (e: Edge) => placed.has(e.sender) && placed.has(e.recipient);
  // Target up to 22 arrows on first view. Raise the minimum past the first
  // excess weight, keeping every tie at the strongest drawable weight.
  const weights = edges
    .filter(canDraw)
    .map((e) => e.weight)
    .sort((a, b) => b - a);
  const heaviest = Math.max(1, ...edges.map((e) => e.weight));
  const initial = Math.min(
    weights[0] ?? heaviest,
    Math.max(filtered ? 2 : 5, (weights[22] ?? 0) + 1),
  );
  const min = Math.min(heaviest, minimum ?? initial);
  const { shown, hidden, hiddenPasses } = splitEdges(edges, min);
  const mapped = shown.filter(canDraw);
  const drawn =
    focus === null
      ? mapped
      : mapped.filter((e) => e.sender === focus || e.recipient === focus);
  return {
    min,
    heaviest,
    hidden,
    hiddenPasses,
    drawn,
    unplaced: shown.length - mapped.length,
    sent: drawn.reduce((n, e) => n + (e.sender === focus ? e.weight : 0), 0),
    received: drawn.reduce(
      (n, e) => n + (e.recipient === focus ? e.weight : 0),
      0,
    ),
  };
}

export function partners(edges: Edge[], player: number) {
  const byWeight = (a: Edge, b: Edge) => b.weight - a.weight;
  const outgoing = edges.filter((e) => e.sender === player).sort(byWeight);
  const incoming = edges.filter((e) => e.recipient === player).sort(byWeight);
  const totals = new Map<number, number>();
  for (const e of outgoing)
    totals.set(e.recipient, (totals.get(e.recipient) ?? 0) + e.weight);
  for (const e of incoming)
    totals.set(e.sender, (totals.get(e.sender) ?? 0) + e.weight);
  const total = Math.max(0, ...totals.values());
  const ids = [...totals].filter(([, n]) => n === total).map(([id]) => id);
  return {
    outgoing,
    incoming,
    top: total ? { ids: ids.sort((a, b) => a - b), total } : null,
  };
}

export function combinations(edges: Edge[]) {
  const pairs = new Map<
    string,
    { a: number; b: number; forward: number; back: number; total: number }
  >();
  for (const { sender, recipient, weight } of edges) {
    const a = Math.min(sender, recipient);
    const b = Math.max(sender, recipient);
    const pair = pairs.get(a + "-" + b) ?? {
      a,
      b,
      forward: 0,
      back: 0,
      total: 0,
    };
    pair[sender === a ? "forward" : "back"] += weight;
    pair.total += weight;
    pairs.set(a + "-" + b, pair);
  }
  return [...pairs.values()].sort(
    (x, y) => y.total - x.total || x.a - y.a || x.b - y.b,
  );
}

// Display only: push overlapping nodes apart on copies; the data is untouched.
export function nudge<T extends { id: number; x: number; y: number }>(
  nodes: T[],
  gap: number,
) {
  const placed = nodes.map((n) => ({ ...n, moved: false }));
  const clamp = (v: number, max: number) => Math.min(max, Math.max(0, v));
  for (let pass = 0; pass < 60; pass++) {
    let overlapped = false;
    for (const [i, a] of placed.entries())
      for (const b of placed.slice(i + 1)) {
        let dx = b.x - a.x,
          dy = b.y - a.y,
          d = Math.hypot(dx, dy);
        if (d >= gap - 0.01) continue;
        if (!d) [dx, dy, d] = [0.6, 0.8, 1];
        const push = (gap - Math.hypot(b.x - a.x, b.y - a.y)) / 2;
        a.x = clamp(a.x - (dx / d) * push, 120);
        a.y = clamp(a.y - (dy / d) * push, 80);
        b.x = clamp(b.x + (dx / d) * push, 120);
        b.y = clamp(b.y + (dy / d) * push, 80);
        a.moved = b.moved = overlapped = true;
      }
    if (!overlapped) break;
  }
  return placed;
}

// Offset to the right of travel, so A→B and B→A never share a line.
export function arrow(
  a: { x: number; y: number },
  b: { x: number; y: number },
  offset: number,
  trim: number,
  width = 1,
) {
  const length = Math.hypot(b.x - a.x, b.y - a.y) || 1;
  const ux = (b.x - a.x) / length,
    uy = (b.y - a.y) / length;
  const x1 = a.x + ux * trim - uy * offset,
    y1 = a.y + uy * trim + ux * offset;
  const x2 = b.x - ux * trim - uy * offset,
    y2 = b.y - uy * trim + ux * offset;
  const n = (v: number) => Math.round(v * 100) / 100;
  const half = 0.5 + width * 0.7;
  const bx = x2 - ux * half * 2,
    by = y2 - uy * half * 2;
  const corner = (side: number) =>
    n(bx - uy * side) + "," + n(by + ux * side);
  return {
    x1,
    y1,
    x2: bx,
    y2: by,
    head: n(x2) + "," + n(y2) + " " + corner(half) + " " + corner(-half),
  };
}

export function sortRows<T>(
  rows: T[],
  value: (row: T) => number | string | null | undefined,
  descending: boolean,
) {
  return [...rows].sort((a, b) => {
    const x = value(a),
      y = value(b);
    if (x == null || y == null)
      return Number(x == null) - Number(y == null);
    const order =
      typeof x === "string" ? x.localeCompare(String(y)) : x - Number(y);
    return descending ? -order : order;
  });
}

export function passingQuery(filter: {
  period?: number;
  minute_from?: number;
  minute_to?: number;
}) {
  const query = new URLSearchParams(
    Object.entries(filter).flatMap(([k, v]) =>
      v === undefined ? [] : [[k, String(v)]],
    ),
  ).toString();
  return query && "?" + query;
}

export function passLabel(
  player: Pick<PassPlayer, "shirt_number" | "name" | "nickname">,
  full = false,
) {
  const { shirt_number, name, nickname } = player;
  const label = full
    ? name?.trim() || nickname?.trim()
    : nickname?.trim() || name?.trim();
  const shirt = shirt_number == null ? "" : "#" + shirt_number + " ";
  return shirt + (label || "Unnamed player");
}

// Provider names are full legal names, so a "surname" guess mislabels real players.
export function marker(shirt: number | null, name: string | null) {
  if (shirt !== null) return String(shirt);
  const words = name?.split(/\s+/).filter(Boolean) ?? [];
  const last = words.length > 1 ? words[words.length - 1][0] : "";
  return words.length ? words[0][0] + last : "\u2013";
}
