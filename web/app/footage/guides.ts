import type { Detection, Frame } from "./vision";

// A dashed, non-interactive guide is never a track, a pitch point, or an
// input to shirt review. Require two stable observations on each side.
type Guide = Pick<Detection, "id" | "x" | "y" | "w" | "h" | "team" | "color">;
export function guides(frames: Frame[]): Guide[][] {
  const result = frames.map(() => [] as Guide[]);
  const last = new Map<number, number>();
  for (let i = 0; i < frames.length; i++) {
    const f = frames[i];
    if (f.cut || f.gap || (i && f.ms <= frames[i - 1].ms)) last.clear();
    for (const p of f.players) {
      const j = last.get(p.id);
      last.set(p.id, i);
      if (j === undefined || j === 0 || j === i - 1 || i + 1 >= frames.length)
        continue;
      const a = frames[j],
        b = frames[i + 1],
        dt = f.ms - a.ms;
      if (
        dt > 100 ||
        dt <= 0 ||
        a.cut ||
        a.gap ||
        b.cut ||
        b.gap ||
        a.ms - frames[j - 1].ms > 100 ||
        b.ms - f.ms > 100
      )
        continue;
      const l = a.players.find((t) => t.id === p.id)!;
      const before = frames[j - 1].players.find((t) => t.id === p.id);
      const after = b.players.find((t) => t.id === p.id);
      if (!before || !after || (!p.team && !p.color)) continue;
      if (
        [before, after, l, p].some(
          (t) => t.team !== p.team || t.color !== p.color || t.score < 0.4,
        )
      )
        continue;
      function stable(a: Detection, b: Detection) {
        const h = Math.min(a.h, b.h);
        return (
          Math.max(a.h, b.h) <= 1.25 * h &&
          Math.hypot(a.x - b.x, a.y - b.y) <= h * 0.68
        );
      }
      if (
        !stable(before, l) ||
        !stable(p, after) ||
        frames[j - 1].ms >= a.ms ||
        b.ms <= f.ms
      )
        continue;
      const scale = Math.min(l.h, p.h);
      if (
        Math.max(l.h, p.h) > 1.25 * scale ||
        Math.hypot(l.x - p.x, l.y - p.y) > scale * 0.68
      )
        continue;
      const bridge: Guide[] = [];
      for (let k = j + 1; k < i; k++) {
        const t = (frames[k].ms - a.ms) / dt;
        const mix = (key: "x" | "y" | "w" | "h") =>
          l[key] + (p[key] - l[key]) * t;
        const x = mix("x"),
          y = mix("y"),
          w = mix("w"),
          h = mix("h");
        // Avoid duplicate marks after a possible re-identification.
        if (
          frames[k].players.some(
            (q) =>
              Math.abs(x + w / 2 - q.x - q.w / 2) < w * 0.8 &&
              Math.abs(y - q.y) < h * 0.6,
          )
        )
          break;
        bridge.push({ id: p.id, x, y, w, h, team: p.team, color: p.color });
      }
      if (bridge.length === i - j - 1)
        bridge.forEach((g, k) => result[j + k + 1].push(g));
    }
  }
  return result.map((row) =>
    row.filter(
      (p) =>
        !row.some(
          (q) =>
            q !== p &&
            Math.abs(p.x + p.w / 2 - q.x - q.w / 2) <
              Math.max(p.w, q.w) * 0.8 &&
            Math.abs(p.y - q.y) < Math.max(p.h, q.h) * 0.6,
        ),
    ),
  );
}
