import type { Detection, Frame } from "./vision";

function adjacent(a: Frame, b: Frame) {
  return !b.cut && !b.gap && b.ms > a.ms && b.ms - a.ms <= 150;
}

function nearby(a: Detection, b: Detection) {
  const height = Math.min(a.h, b.h);
  return (
    Math.hypot(a.x - b.x + (a.w - b.w) / 2, a.y - b.y + (a.h - b.h) / 2) <
    0.75 * height
  );
}

// One detection can cover two bodies for several frames. Correct only
// bounded bursts with a steady head path and consistent shirt at both ends.
function separateMerges(frames: Frame[]) {
  const display = frames.map((f) => ({ ...f, players: [...f.players] }));
  for (let i = 1; i < frames.length - 1; i++) {
    const start = frames[i - 1];
    for (const p of frames[i].players) {
      const a = start.players.find((q) => q.id === p.id);
      if (!a || (!a.team && !a.color) || p.h <= 1.4 * a.h) continue;
      const burst: { player: Detection; index: number }[] = [];
      for (let j = i; j < frames.length; j++) {
        const f = frames[j];
        if (!adjacent(frames[j - 1], f) || f.ms - start.ms > 180) break;
        const index = f.players.findIndex((q) => q.id === p.id);
        const b = f.players[index];
        if (!b || b.team !== a.team || b.color !== a.color) break;
        if (b.h > 1.4 * a.h) {
          burst.push({ player: b, index });
          continue;
        }
        const low = Math.min(a.h, b.h),
          high = Math.max(a.h, b.h);
        if (burst.length < 2 || high > 1.2 * low || !nearby(a, b)) break;
        const fixes = burst.map(({ player: q }, k) => {
          const t = (frames[i + k].ms - start.ms) / (f.ms - start.ms);
          const mix = (key: "x" | "y" | "w" | "h") =>
            a[key] + t * (b[key] - a[key]);
          const x = mix("x"),
            w = mix("w"),
            y = mix("y");
          if (
            q.h <= 1.4 * high ||
            Math.abs(q.y - y) > 0.18 * low ||
            Math.abs(q.x + q.w / 2 - x - w / 2) > 0.32 * low
          )
            return null;
          return { ...q, x, y, w, h: mix("h") };
        });
        if (fixes.every((q) => q !== null))
          fixes.forEach((q, k) => {
            display[i + k].players[burst[k].index] = q;
          });
        break;
      }
    }
  }
  return display;
}

// Display only. Two centred passes suppress alternating box noise without
// introducing a delay. Always gate on raw observations, even on pass two.
export function stabilize(frames: Frame[]): Frame[] {
  function pass(input: Frame[]) {
    return input.map((frame, i) => {
      const prev = input[i - 1];
      const next = input[i + 1];
      if (!prev || !next || !adjacent(prev, frame) || !adjacent(frame, next))
        return frame;

      const t = (frame.ms - prev.ms) / (next.ms - prev.ms);
      const players = frame.players.map((p, j) => {
        const left = prev.players.findIndex((d) => d.id === p.id);
        const right = next.players.findIndex((d) => d.id === p.id);
        if (left < 0 || right < 0) return p;
        const raw = frames[i].players[j];
        const before = frames[i - 1].players[left];
        const after = frames[i + 1].players[right];
        if (!nearby(raw, before) || !nearby(raw, after)) return p;

        // A steady pan or zoom has zero residual at the actual sample time.
        const a = prev.players[left];
        const b = next.players[right];
        const residual = (key: "x" | "y" | "w" | "h") =>
          a[key] + t * (b[key] - a[key]) - p[key];
        const dx = residual("x");
        const dy = residual("y");
        const dw = residual("w");
        const dh = residual("h");

        // A box can briefly include a second body below the player's head.
        // Require matching neighbours and a consistent top edge. Otherwise
        // keep both sides of an abrupt scale change independent.
        const low = Math.min(before.h, after.h);
        const high = Math.max(before.h, after.h);
        if (raw.h > 1.4 * low || high > 1.4 * raw.h) {
          const isolated =
            raw.h > 1.4 * high &&
            high <= 1.2 * low &&
            nearby(before, after) &&
            Math.abs(dy) < 0.2 * low &&
            Math.abs(dx + dw / 2) < 0.35 * low;
          if (!isolated) return p;
          return { ...p, x: p.x + dx, y: p.y + dy, w: p.w + dw, h: p.h + dh };
        }

        // Ease off when centre motion suggests a turn instead of detector
        // jitter. Scale by apparent player height to handle zoom levels.
        const error = Math.hypot(dx + dw / 2, dy + dh / 2) / raw.h;
        const blend = Math.min(0.5, Math.max(0, (0.25 - error) * 5));
        return {
          ...p,
          x: p.x + blend * dx,
          y: p.y + blend * dy,
          w: p.w + blend * dw,
          h: p.h + blend * dh,
        };
      });
      return { ...frame, players };
    });
  }
  return pass(pass(separateMerges(frames)));
}
