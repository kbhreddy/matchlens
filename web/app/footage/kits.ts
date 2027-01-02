import type { Detection, Frame } from "./vision";

export type Palette = Partial<Record<"A" | "B", string>>;
export type FixtureKits = {
  home: string;
  away: string;
  unverified?: boolean;
  shirts?: { home: string; away: string };
};
export type Kits = {
  A: { color?: string; label: string };
  B: { color?: string; label: string };
  source?: "Scoreboard" | "Lineups" | "Synthetic";
  codes?: string[];
  officials?: string[];
};

const aliases: Record<string, string> = {
  "manchester united": "MUN",
  "manchester city": "MCI",
  "nottingham forest": "NFO",
  "tottenham hotspur": "TOT",
  "newcastle united": "NEW",
  "west ham united": "WHU",
  "brighton and hove albion": "BHA",
  "leicester city": "LEI",
  "swansea city": "SWA",
  "bayern munich": "BAY",
  "1. fc köln": "KOE",
  "real madrid": "RMA",
  "paris saint germain": "PSG",
};

function accepts(team: string, code: string) {
  const key = team.toLowerCase().replaceAll("-", " ").trim();
  if (Object.hasOwn(aliases, key)) return aliases[key] === code;
  const words = key.toUpperCase().split(/\s+/);
  return (
    words[0].slice(0, 3) === code || words.map((w) => w[0]).join("") === code
  );
}

function valid(value?: string): value is string {
  return !!value && /^#[0-9a-f]{6}$/i.test(value);
}
function rgb(hex: string) {
  return [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
}
function swatch(shirt: string, tile?: string) {
  if (!tile || distance(shirt, tile) > 65) return shirt;
  const chroma = (hex: string) => Math.max(...rgb(hex)) - Math.min(...rgb(hex));
  return chroma(tile) > chroma(shirt) + 20 ? tile : shirt;
}

function distance(first: string, second: string) {
  const other = rgb(second);
  const diff = rgb(first).map((v, i) => v - other[i]);
  return Math.hypot(...diff);
}

// Match both sides independently. Never infer a club from screen position,
// fixture order, or a single team colour.
export function legend(
  fixture: FixtureKits,
  palette: Palette = {},
  tiles?: Record<string, string> | null,
  synthetic = false,
): Kits {
  const { A, B } = palette;
  const result: Kits = {
    A: { color: valid(A) ? A : undefined, label: "Kit A" },
    B: { color: valid(B) ? B : undefined, label: "Kit B" },
  };
  // Placeholder side names must never be matched to scoreboard codes.
  if (!valid(A) || !valid(B) || fixture.unverified) return result;
  const entries = Object.entries(tiles ?? {}).filter(
    ([key, value]) => /^[A-Z]{3}$/.test(key) && valid(value),
  );
  const evidence: {
    home: string;
    away: string;
    source: NonNullable<Kits["source"]>;
  }[] = [];
  let names = ["Home", "Away"];
  if (synthetic) {
    names = ["NBK", "HBR"];
    evidence.push({ home: "#fffaf0", away: "#ff6741", source: "Synthetic" });
  } else {
    if (entries.length === 2) {
      const home = entries.filter(
        ([code]) => accepts(fixture.home, code) && !accepts(fixture.away, code),
      );
      const away = entries.filter(
        ([code]) => accepts(fixture.away, code) && !accepts(fixture.home, code),
      );
      if (home.length !== 1 || away.length !== 1) return result;
      names = [home[0][0], away[0][0]];
      result.codes = names;
      evidence.push({
        home: home[0][1],
        away: away[0][1],
        source: "Scoreboard",
      });
    }
    if (
      fixture.shirts &&
      valid(fixture.shirts.home) &&
      valid(fixture.shirts.away)
    )
      evidence.push({ ...fixture.shirts, source: "Lineups" });
  }
  let homeA: boolean | undefined;
  for (const { home, away, source } of evidence) {
    const a = distance(A, home),
      b = distance(A, away),
      c = distance(B, home),
      d = distance(B, away);
    const direct = a + 35 < b && d + 35 < c && Math.max(a, d) < 125;
    const reverse = b + 35 < a && c + 35 < d && Math.max(b, c) < 125;
    if (!direct && !reverse) continue;
    if (homeA !== undefined && homeA !== direct)
      return { ...result, source: undefined };
    homeA = direct;
    result.source = source;
  }
  if (homeA !== undefined) {
    const score = evidence.find((e) => e.source === "Scoreboard");
    if (score) {
      result.A.color = swatch(A, homeA ? score.home : score.away);
      result.B.color = swatch(B, homeA ? score.away : score.home);
    }
    result.A.label = names[homeA ? 0 : 1];
    result.B.label = names[homeA ? 1 : 0];
  }
  return result;
}

// Undefined means neutral: officials and anyone without a supported shirt.
export function marker(
  player: Pick<Detection, "team" | "color" | "consensus">,
  kits: Kits,
) {
  const role = player.consensus?.role;
  if (
    role !== "goalkeeper" &&
    (role === "official" || kits.officials?.includes(player.color ?? ""))
  )
    return;
  if (valid(player.color)) return player.color;
  return player.team ? kits[player.team].color : undefined;
}

export const OVERLAY = {
  A: "#45efff",
  B: "#ff6699",
  keeper: "#ffb347",
  neutral: "#b6c5d5",
} as const;

export function overlayColor(
  player: Pick<Detection, "team" | "color" | "consensus">,
) {
  const role = player.consensus?.role;
  if (role === "goalkeeper") return OVERLAY.keeper;
  const team = displayTeam(player);
  return team ? OVERLAY[team] : OVERLAY.neutral;
}

function displayTeam(player: Pick<Detection, "team" | "color" | "consensus">) {
  if (player.consensus) return player.consensus.team;
  return player.color ? null : player.team;
}

// The same kit can be voted official on one track and left unknown on another.
export function officialShirts(frames: Frame[]) {
  const colors = new Set<string>();
  for (const f of frames)
    for (const { consensus } of f.players)
      if (consensus?.role === "official" && consensus.color)
        colors.add(consensus.color);
  return [...colors];
}

export function ink(color?: string) {
  if (!valid(color)) return "#031b27";
  const [r, g, b] = rgb(color)
    .map((c) => c / 255)
    .map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.18 ? "#000" : "#fff";
}

function trackletKits(frames: Frame[]): Frame[] {
  const display = frames.map((frame) => ({
    ...frame,
    players: frame.players.map((p) => ({ ...p })),
  }));
  const supported = new Map<number, Detection["consensus"]>();
  for (const f of display) {
    if (f.gap || f.cut || !f.players.length) supported.clear();
    for (const p of f.players) {
      if (!p.recovered) supported.set(p.id, p.consensus);
      const vote = supported.get(p.id);
      if (!vote) continue;
      p.consensus = vote;
      p.team = vote.team;
      p.color = vote.color ?? undefined;
    }
  }
  return display;
}

// Colour hints are display metadata only. Both sides of a brief ambiguous
// reading must agree. Never cross missing people, cuts, jumps or new IDs.
export function steadyKits(frames: Frame[]): Frame[] {
  if (frames.some((f) => f.players.some((p) => p.consensus)))
    return trackletKits(frames);
  const display = frames.map((f, i) => ({
    ...f,
    players: f.players.map((p) => {
      if (p.color) return p;
      function adjacent(step: number) {
        let last = p;
        for (let k = i + step; k >= 0 && k < frames.length; k += step) {
          const boundary = frames[Math.max(k, k - step)];
          if (
            boundary.cut ||
            boundary.gap ||
            boundary.ms <= frames[Math.min(k, k - step)].ms ||
            boundary.ms - frames[Math.min(k, k - step)].ms > 150 ||
            Math.abs(frames[k].ms - f.ms) > 250
          )
            return;
          const other = frames[k].players.find((v) => v.id === p.id);
          if (
            !other ||
            Math.hypot(other.x - last.x, other.y - last.y) >
              0.75 * Math.min(other.h, last.h)
          )
            return;
          if (other.color || other.team) return { ...other, ms: frames[k].ms };
          last = other;
        }
      }
      const before = adjacent(-1),
        after = adjacent(1);
      if (
        !before ||
        !after ||
        // A per-side timeout can flash a swatch only in the middle.
        after.ms - before.ms > 250 ||
        before.team !== after.team ||
        before.color !== after.color ||
        (p.team && p.team !== before.team)
      )
        return p;
      if (before.color) return { ...p, color: before.color };
      return !p.team && before.team ? { ...p, team: before.team } : p;
    }),
  }));

  // A distinct keeper or official shirt can overlap a main kit under
  // changing light. Require sustained agreement on a continuous track.
  type Run = {
    team: Detection["team"];
    last: Detection;
    members: Detection[];
    votes: Map<string, number>;
    overlap: Set<string>;
  };
  const runs = new Map<number, Run>();
  function finish({ votes, members, overlap }: Run) {
    const winner = [...votes].find(
      ([, n]) => n >= 5 && n >= members.length * 0.65,
    );
    // A different person can inherit a track during a crossing. A third
    // colour can override team readings only if the detector actually
    // observed that team and that alternate swatch together.
    if (!winner || !overlap.has(winner[0])) return;
    for (const p of members) if (!p.color && p.team) p.color = winner[0];
  }
  for (const [i, f] of frames.entries()) {
    const seen = new Set<number>();
    for (const [j, p] of f.players.entries()) {
      seen.add(p.id);
      let run = runs.get(p.id);
      if (
        run &&
        (f.gap ||
          f.cut ||
          f.ms <= frames[i - 1].ms ||
          f.ms - frames[i - 1].ms > 150 ||
          Math.hypot(p.x - run.last.x, p.y - run.last.y) >
            0.75 * Math.min(p.h, run.last.h) ||
          (p.team && run.team && p.team !== run.team))
      ) {
        finish(run);
        run = undefined;
      }
      if (!run) {
        run = {
          team: null,
          last: p,
          members: [],
          votes: new Map(),
          overlap: new Set(),
        };
        runs.set(p.id, run);
      }
      const copy = { ...display[i].players[j] };
      display[i].players[j] = copy;
      run.members.push(copy);
      run.team = p.team ?? run.team;
      run.last = p;
      if (p.team && p.color) run.overlap.add(p.color);
      if (p.color) run.votes.set(p.color, (run.votes.get(p.color) ?? 0) + 1);
    }
    for (const [id, run] of runs)
      if (!seen.has(id)) {
        finish(run);
        runs.delete(id);
      }
  }
  runs.forEach(finish);
  // A track can briefly straddle a second person or an advertising board.
  // After a distinct shirt, wait for two real team readings before adding
  // a club badge. Never use a filled-in reading as the second vote.
  const others = new Map<
    number,
    { ms: number; color: string; last: Detection }
  >();
  for (const [i, f] of frames.entries()) {
    if (f.cut || f.gap || (i && f.ms <= frames[i - 1].ms)) others.clear();
    const seen = new Set<number>();
    for (const [j, p] of f.players.entries()) {
      seen.add(p.id);
      const old = others.get(p.id);
      const shown = display[i].players[j];
      const continuous =
        old &&
        f.ms - old.ms <= 150 &&
        Math.hypot(old.last.x - p.x, old.last.y - p.y) <
          0.75 * Math.min(old.last.h, p.h);
      if (continuous && shown.color && distance(shown.color, old.color) < 70)
        shown.color = old.color;
      if (shown.color) {
        others.set(p.id, { ms: f.ms, color: shown.color, last: p });
      } else if (
        continuous &&
        !(p.team && p.team === old.last.team && !old.last.color)
      ) {
        if (!shown.color) shown.team = null;
        old.last = p;
      } else others.delete(p.id);
    }
    for (const id of others.keys()) if (!seen.has(id)) others.delete(id);
  }
  return display;
}

// How close a label above this box would come to another player. A measure for
// the tracking ledger only: the video stacks labels instead of fading them.
export function badgeOpacity(
  player: Detection,
  players: Detection[],
  size: number,
) {
  const x = player.x + player.w / 2;
  const y =
    player.y > 30 * size
      ? player.y - 13 * size
      : player.y + player.h + 13 * size;
  let opacity = 1;
  for (const p of players) {
    if (p.id === player.id) continue;
    const dx = Math.abs(x - p.x - p.w / 2) - p.w / 2 - 15 * size;
    const dy = Math.abs(y - p.y - p.h / 2) - p.h / 2 - 8 * size;
    opacity = Math.min(opacity, Math.max(0, dx, dy) / (9 * size));
  }
  return opacity;
}

// An image-space approximation of a ring on the grass, in source pixels. It is
// centred on the measured foot anchor and sized by apparent height, which stays
// steadier than width through a stride. `unit` is source pixels per screen pixel.
export function footRing(
  p: Pick<Detection, "x" | "y" | "w" | "h">,
  unit: number,
) {
  const rx = Math.min(30 * unit, Math.max(7 * unit, 0.27 * p.h));
  return { cx: p.x + p.w / 2, cy: p.y + p.h, rx, ry: 0.36 * rx };
}

export type Pill = {
  id: number;
  text: string;
  x: number;
  y: number;
  w: number;
  h: number;
  spot: number;
  // Whether the centred spot above the box was free.
  home: boolean;
};

export type Spots = Map<number, number>;

// Sizes are screen pixels times `unit` (source pixels per screen pixel), so
// labels look the same inline and fullscreen. Every player gets one unless `quiet`
// drops the team codes that the ring colour already says. A label
// that would cover a higher priority one moves up, or below the box, so it
// stays readable. `prefer` keeps a label where `holdSpots` had it.
export function pills(
  players: Detection[],
  kits: Kits,
  {
    width,
    unit,
    compact,
    selected,
    shirt,
    prefer,
    quiet,
  }: {
    width: number;
    unit: number;
    compact: boolean;
    selected?: number;
    shirt?: (id: number) => number | undefined;
    prefer?: Spots;
    quiet?: boolean;
  },
): Pill[] {
  const wanted = players.map((p) => {
    const number = shirt?.(p.id);
    const role = p.consensus?.role;
    const active = p.id === selected;
    const team = displayTeam(p);
    const text =
      number != null
        ? "#" + number
        : active
          ? "T" + p.id
          : role === "goalkeeper"
            ? "GK"
            : role === "official"
              ? "REF"
              : !team
                ? "?"
                : kits.source
                  ? kits[team].label
                  : team;
    const rank = active
      ? 0
      : number != null
        ? 1
        : role === "goalkeeper" || role === "official"
          ? 2
          : team
            ? 3
            : 4;
    return { p, text, rank };
  });
  if (quiet) wanted.splice(0, Infinity, ...wanted.filter((l) => l.rank !== 3));
  wanted.sort((a, b) => a.rank - b.rank || a.p.id - b.p.id);
  const placed: Pill[] = [];
  const h = (compact ? 11 : 14) * unit;
  for (const { p, text } of wanted) {
    const w = (text.length * (compact ? 5 : 6.5) + (compact ? 4 : 8)) * unit;
    const inside = (x: number) => Math.min(width - w, Math.max(0, x));
    const x = inside(p.x + p.w / 2 - w / 2);
    const above = p.y - h - 3 * unit;
    const below = p.y + p.h + 3 * unit;
    // Stay close: nudge sideways first, then one row up, then below the box.
    // Any further and a label reads as someone else's.
    const [left, right] = [inside(x - 0.6 * w), inside(x + 0.6 * w)];
    const spots = [
      [x, above],
      [left, above],
      [right, above],
      [x, above - h - unit],
      [x, below],
      [left, below],
      [right, below],
    ];
    const free = ([x, y]: number[]) =>
      y >= 0 &&
      !placed.some(
        (o) => x < o.x + o.w && o.x < x + w && y < o.y + o.h && o.y < y + h,
      );
    const held = prefer?.get(p.id);
    let spot = held != null && free(spots[held]) ? held : spots.findIndex(free);
    // Nowhere is free: stay put rather than jump between covered spots.
    if (spot < 0) spot = held ?? (above < 0 ? 4 : 0);
    const [at, y] = spots[spot];
    const home = free(spots[0]);
    placed.push({ id: p.id, text, x: at, y, w, h, spot, home });
  }
  return placed;
}

const SETTLE_MS = 600;

// Walk the whole timeline once so that a label moves only when it is blocked,
// and goes back above its player only after that space has stayed free. The
// result depends on the clip and screen size alone, so seeking matches playback.
export function holdSpots(
  frames: (Pick<Frame, "ms" | "players"> & { cut?: boolean; gap?: boolean })[],
  kits: Kits,
  options: { width: number; unit: number; compact: boolean; quiet?: boolean },
): Map<number, Spots> {
  const result = new Map<number, Spots>();
  let held: Spots = new Map();
  let free = new Map<number, number>();
  for (const f of frames) {
    if (f.cut || f.gap) {
      held = new Map();
      free = new Map();
    }
    result.set(f.ms, held);
    const next: Spots = new Map();
    const since = new Map<number, number>();
    for (const l of pills(f.players, kits, { ...options, prefer: held })) {
      let spot = l.spot;
      if (spot && l.home) {
        const start = free.get(l.id) ?? f.ms;
        if (f.ms - start >= SETTLE_MS) spot = 0;
        else since.set(l.id, start);
      }
      next.set(l.id, spot);
    }
    held = next;
    free = since;
  }
  return result;
}
