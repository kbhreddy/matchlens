import { test } from "node:test";
import assert from "node:assert/strict";
import { clock, movement } from "../app/motion.ts";
const row = (x, t, gapBefore = false) => ({
  players: [{ trackId: "A", x, y: 0 }],
  timestampUs: t * 1e6,
  gapBefore,
});
test("measured motion only over known contiguous samples", () => {
  const frames = [row(0, 0), row(3, 0.5), row(6, 1)];
  const m = movement(frames, 2, "A");
  assert.equal(m.distance, 6);
  assert.equal(m.speeds.at(-1), 21.6);
  assert.equal(m.elapsed, 1);
  assert.equal(movement([...frames, row(10, 5, true)], 3, "A").distance, null);
  assert.equal(
    movement([...frames, row(null, 1.5), row(10, 2)], 4, "A").speeds.length,
    0,
  );
  assert.equal(movement(frames, 2, "B").distance, null);
});
test("half clock rounds without 60-second overflow", () => {
  assert.equal(clock(59.999), "01:00.00");
  assert.equal(clock(2104.6), "35:04.60");
});
