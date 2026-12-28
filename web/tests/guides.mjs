import test from "node:test";
import assert from "node:assert/strict";
import { guides } from "../app/footage/guides.ts";
const f = (ms, x, team = "A") => ({
  ms,
  players:
    x === null ? [] : [{ id: 2, x, y: 10, w: 16, h: 40, team, score: 0.8 }],
});
test("interpolate only a brief anchored gap, keep detections untouched", () => {
  const a = [f(0, 20), f(30, 23), f(55, null), f(100, 30), f(130, 33)];
  const g = guides(a);
  assert.equal(g[2].length, 1);
  assert.equal(g[2][0].x, 25.5);
  assert.equal(a[2].players.length, 0);
  assert.equal(g.flat().length, 1);
  for (const patch of [
    { gap: true },
    { cut: true },
    { ms: 150 },
    f(100, 30, "B"),
    f(100, 115),
    f(100, null),
  ]) {
    const raw = a.map((v, i) => (i === 3 ? { ...v, ...patch } : v));
    assert.equal(guides(raw).flat().length, 0);
  }
});
test("reject a jump on either outer anchor", () => {
  for (const a of [
    [320, 20, null, 24, 27],
    [18, 20, null, 24, 320],
  ]) {
    assert.equal(guides(a.map((x, i) => f(30 * i, x))).flat().length, 0);
  }
});
test("ambiguous overlapping estimates are suppressed", () => {
  const frames = [f(0, 13), f(30, 20), f(55, null), f(100, 30), f(130, 36)];
  for (const frame of frames)
    if (frame.players.length)
      frame.players.push({
        ...frame.players[0],
        id: 8,
        x: 50 - frame.players[0].x,
      });
  assert.equal(guides(frames).flat().length, 0);
});
