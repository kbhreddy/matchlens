import test from "node:test";
import assert from "node:assert/strict";
import { interpolate, badges } from "../app/display.ts";
const player = (trackId, x, y = 10) => ({
  trackId,
  teamId: "A",
  status: "observed",
  x,
  y,
});
const a = {
  period: 1,
  timestampUs: 0,
  players: [player("A", 10), player("B", 15)],
  ball: { x: 3, y: 4, height: 2, status: "observed", alive: true },
};
const b = {
  ...a,
  timestampUs: 40000,
  players: [player("B", 14), player("A", 11)],
  ball: { ...a.ball, x: 5, height: 3 },
};
test("midpoint follows identities and live ball, without editing samples", () => {
  const view = interpolate(a, b, 0.5);
  assert.deepEqual(
    view.players.map((p) => p.x),
    [10.5, 14.5],
  );
  assert.equal(view.ball.x, 4);
  assert.equal(view.ball.height, 2.5);
  assert.equal(a.players[0].x, 10);
  assert.equal(interpolate(a, b, 0), a);
});
test("no invented motion across discontinuities", () => {
  for (const extra of [
    { period: 2 },
    { gapBefore: true },
    { timestampUs: 40001 },
  ]) {
    assert.equal(interpolate(a, { ...b, ...extra }, 0.5), a);
  }
  for (const extra of [
    { status: "estimated" },
    { x: null },
    { teamId: "B" },
    { trackId: "sub" },
  ]) {
    assert.equal(
      interpolate(a, { ...b, players: [{ ...b.players[1], ...extra }] }, 0.5)
        .players[0].x,
      10,
    );
  }
  for (const extra of [
    { alive: false },
    { x: null },
    { status: "interpolated" },
  ]) {
    assert.equal(
      interpolate(a, { ...b, ball: { ...b.ball, ...extra } }, 0.5).ball.x,
      3,
    );
  }
  assert.equal(
    interpolate({ ...a, ball: { ...a.ball, alive: false } }, b, 0.5).ball.x,
    3,
  );
});
test("labels clear each other and the ball even in a huddle", () => {
  const people = Array.from({ length: 13 }, (_, i) =>
    player(String(i), 20 + i * 0.02),
  );
  const list = badges(people, { x: 20, y: 10 }, 1.5);
  assert.equal(list.length, 13);
  for (const [i, p] of list.entries()) {
    assert.ok(Math.hypot(p.x - 20, p.y - 10) >= 2.9);
    for (const q of list.slice(i + 1))
      assert.ok(Math.hypot(p.x - q.x, p.y - q.y) >= 3);
  }
  assert.equal(people[0].x, 20);
});
test("even a full squad collision at the corner keeps 22 badges inside the view", () => {
  const people = Array.from({ length: 22 }, (_, i) => player(String(i), 0, 0));
  const list = badges(people, { x: 0, y: 0 }, 1.52);
  for (const [i, p] of list.entries()) {
    assert.ok(p.x >= -4 + 1.52 && p.y >= -3 + 1.52);
    for (const q of list.slice(i + 1))
      assert.ok(Math.hypot(p.x - q.x, p.y - q.y) >= 3.04);
  }
});
