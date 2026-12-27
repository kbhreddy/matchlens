import type { Clip } from "./data";

export function clock(seconds: number) {
  const ticks = Math.round(seconds * 100);
  return (
    String(Math.floor(ticks / 6000)).padStart(2, "0") +
    ":" +
    ((ticks % 6000) / 100).toFixed(2).padStart(5, "0")
  );
}

// Only use contiguous samples from the current window. A substitution,
// missing point or gap breaks the path. Never extrapolate to the match.
export function movement(
  frames: Clip["replay"]["frames"],
  index: number,
  id: string,
) {
  const path: { x: number; y: number; t: number }[] = [];
  for (let i = index; i >= 0; i--) {
    const f = frames[i],
      p = f.players.find((p) => p.trackId === id);
    if (!p || p.x === null || p.y === null) break;
    path.push({ x: p.x, y: p.y, t: f.timestampUs });
    if (f.gapBefore) break;
  }
  path.reverse();
  let distance = 0;
  const speeds: number[] = [];
  let j = 0;
  for (let i = 1; i < path.length; i++) {
    const p = path[i],
      prev = path[i - 1];
    distance += Math.hypot(p.x - prev.x, p.y - prev.y);
    // Half-second rolling displacement, in km/h.
    while (j + 1 < i && p.t - path[j + 1].t >= 500000) j++;
    const start = path[j],
      dt = p.t - start.t;
    if (dt >= 500000)
      speeds.push((Math.hypot(p.x - start.x, p.y - start.y) * 3.6e6) / dt);
  }
  const elapsed = path.length ? (path.at(-1)!.t - path[0].t) / 1e6 : 0;
  const trail = path.filter((p) => p.t >= frames[index].timestampUs - 2500000);
  return { distance: elapsed ? distance : null, speeds, elapsed, trail };
}
