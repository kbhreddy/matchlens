import type { Clip } from "./data";
type Frame = Clip["replay"]["frames"][number];
type Point = { x: number | null; y: number | null };
type Position = { x: number; y: number };
const measured = new Set(["observed", "unknown", "synthetic"]);

function mix<T extends Point & { status: string }>(p: T, q: T, f: number): T {
  if (
    p.x == null ||
    p.y == null ||
    q.x == null ||
    q.y == null ||
    p.status !== q.status ||
    !measured.has(p.status)
  )
    return p;
  return { ...p, x: p.x + f * (q.x - p.x), y: p.y + f * (q.y - p.y) };
}

// Presentation only. Analytics, event indices and seeking use the original frame.
export function interpolate(a: Frame, b: Frame | null, f: number): Frame {
  if (
    !b ||
    !(f > 0 && f <= 1) ||
    a.period !== b.period ||
    b.gapBefore ||
    b.timestampUs <= a.timestampUs ||
    b.timestampUs - a.timestampUs > 40000
  )
    return a;
  const next = new Map(b.players.map((p) => [p.trackId, p]));
  const players = a.players.map((p) => {
    const q = next.get(p.trackId);
    return q && q.teamId === p.teamId ? mix(p, q, f) : p;
  });
  let ball = a.ball;
  if (ball.alive !== false && b.ball.alive === ball.alive) {
    ball = mix(ball, b.ball, f);
    if (ball !== a.ball && ball.height !== null && b.ball.height !== null)
      ball.height += f * (b.ball.height - ball.height);
  }
  return { ...a, players, ball };
}

export type Badge = Position & { trackId: string; anchor: Position };
// Relax overlapping badges around the measured anchors. Previous offsets decay
// back to zero over time, so two players crossing don't exchange labels.
export function badges(
  people: readonly (Position & { trackId: string })[],
  ball: Point,
  r: number,
  previous?: Badge[],
  decay = 0,
) {
  const list = people.map((anchor) => {
    const prior = previous?.find((p) => p.trackId === anchor.trackId);
    return {
      trackId: anchor.trackId,
      anchor,
      x: anchor.x + (prior ? (prior.x - prior.anchor.x) * decay : 0),
      y: anchor.y + (prior ? (prior.y - prior.anchor.y) * decay : 0),
    };
  });
  const limit = 2 * r + 0.18;
  for (let pass = 0; pass < 160; pass++) {
    let change = 0;
    for (let i = 0; i < list.length; i++) {
      const a = list[i];
      for (let j = i + 1; j < list.length; j++) {
        const b = list[j];
        const x = a.x - b.x,
          y = a.y - b.y;
        const d = Math.sqrt(x * x + y * y);
        if (d >= limit) continue;
        const delta = (limit - d) / 2;
        const dx = delta * (d ? x / d : Math.cos(i)),
          dy =
            delta * (d ? y / d : Math.sin(i)) +
            (d < 0.5 ? 0.08 * Math.cos(j) : 0);
        a.x += dx;
        a.y += dy;
        b.x -= dx;
        b.y -= dy;
        change = Math.max(change, delta);
      }
      if (ball.x !== null && ball.y !== null) {
        const x = a.x - ball.x,
          y = a.y - ball.y,
          d = Math.hypot(x, y);
        const delta = r + 1.65 - d;
        if (delta > 0) {
          a.x += delta * (d ? x / d : 1);
          a.y += delta * (d ? y / d : 0);
          change = Math.max(change, delta);
        }
      }
      const cx = Math.max(-3.8 + r, Math.min(108.8 - r, a.x)),
        cy = Math.max(-2.8 + r, Math.min(70.8 - r, a.y));
      change = Math.max(change, Math.abs(cx - a.x), Math.abs(cy - a.y));
      a.x = cx;
      a.y = cy;
    }
    if (change < 0.01) break;
  }
  return list;
}
