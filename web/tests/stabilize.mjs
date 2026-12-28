import assert from "node:assert/strict";
import test from "node:test";
import { stabilize } from "../app/footage/stabilize.ts";

function frame(ms, x, player = {}) {
  return {
    ms,
    pts: 900 + ms,
    cut: false,
    gap: false,
    calibrated: true,
    ball: { x: 200, y: 30, score: 0.72 },
    players: [
      {
        x,
        y: 50,
        w: 24,
        h: 60,
        id: 1,
        score: 0.8,
        team: "A",
        shirt: null,
        pitch: [20, 10],
        ...player,
      },
    ],
  };
}

function metadata({ players, ...rest }) {
  return {
    ...rest,
    players: players.map(({ x, y, w, h, ...details }) => details),
  };
}

test("irregular sample times preserve a fast uniform pan and zoom without lag", () => {
  const frames = [0, 20, 60, 80, 110, 160].map((ms) =>
    frame(ms, 100 + ms / 2, { y: 60 + ms / 10, h: 60 + ms / 10 }),
  );
  assert.deepEqual(stabilize(frames), frames);
});

test("pan jitter falls despite fluctuating kit and confidence readings", () => {
  const frames = Array.from({ length: 13 }, (_, i) => {
    const d = i % 2 ? 2 : -2;
    return frame(40 * i, 100 + i * 10 + d, {
      y: 50 + d,
      w: 24 + d,
      h: 60 + d,
      score: i % 2 ? 0.42 : 0.9,
      team: i % 2 ? null : "A",
    });
  });
  const source = structuredClone(frames);
  const result = stabilize(frames);
  assert.deepEqual(frames, source);
  assert.deepEqual(result.map(metadata), source.map(metadata));
  for (let i = 2; i < frames.length - 2; i++) {
    const { x, y, w, h } = result[i].players[0];
    assert.ok(Math.abs(x - (100 + i * 10)) < 1);
    assert.ok(Math.abs(y - 50) < 1);
    assert.ok(Math.abs(w - 24) < 1);
    assert.ok(Math.abs(h - 60) < 1);
  }
});

test("partial occlusion narrows the box less despite changing player order", () => {
  const frames = [
    frame(0, 10),
    frame(40, 15),
    frame(80, 29, { w: 15 }),
    frame(120, 25),
    frame(160, 30),
  ];
  const other = frame(80, 34, { id: 2 }).players[0];
  frames.forEach((f) => f.players.push(other));
  frames[2].players.reverse();
  const [unchanged, box] = stabilize(frames)[2].players;
  assert.deepEqual(unchanged, other);
  assert.ok(box.x < 25 && box.w > 19);
});

test("a sharp turn keeps the box on the player", () => {
  const frames = [50, 70, 90, 70, 50].map((x, i) => frame(i * 40, x));
  assert.ok(stabilize(frames)[2].players[0].x >= 88);
});

test("no blending across missing observations, IDs, teleports or time discontinuities", () => {
  for (const boundary of [
    { cut: true },
    { gap: true },
    { ms: 40 },
    { ms: 200 },
    { players: [] },
    frame(80, 16, { id: 2 }),
    frame(80, 120),
  ]) {
    const frames = [
      frame(0, 10),
      frame(40, 10),
      { ...frame(80, 16), ...boundary },
      frame(120, 16),
      frame(160, 16),
    ];
    assert.deepEqual(stabilize(frames), frames);
  }
  assert.deepEqual(stabilize([]), []);
});

test("an isolated oversized box follows the pan without pulling its neighbours", () => {
  const expected = [0, 40, 60, 100, 140].map((ms) => frame(ms, 50 + ms / 5));
  const frames = structuredClone(expected);
  Object.assign(frames[2].players[0], { x: 60, y: 53, w: 44, h: 114 });
  assert.deepEqual(stabilize(frames), expected);
});

test("a sustained size change or a distant box is never treated as an isolated spike", () => {
  const large = { w: 42, h: 96 };
  for (const frames of [
    [frame(0, 50), frame(40, 54), frame(80, 58, large), frame(120, 62, large)],
    [frame(0, 50), frame(40, 140, large), frame(80, 58)],
  ])
    assert.deepEqual(stabilize(frames), frames);
});

test("brief double-height merges need both ends of the same moving shirt", () => {
  const frames = [0, 30, 60, 90, 120, 150].map((ms) => frame(ms, 20 + ms / 6));
  const merged = structuredClone(frames);
  for (const f of merged.slice(1, -1)) f.players[0].h = 116;
  assert.deepEqual(stabilize(merged), frames);
  for (const changes of [
    { gap: true },
    { cut: true },
    { ms: 60 },
    { players: [] },
    frame(90, 135, { h: 116 }),
    frame(90, 35, { h: 116, team: "B" }),
  ]) {
    const broken = structuredClone(merged);
    Object.assign(broken[3], changes);
    assert.equal(stabilize(broken)[1].players[0].h, 116);
  }
  merged[5].ms = 230;
  assert.equal(stabilize(merged)[1].players[0].h, 116);
});

test("a distinct keeper shirt supports the same merge check as an outfield shirt", () => {
  const frames = [60, 116, 116, 116, 116, 60].map((h, i) =>
    frame(30 * i, 20 + 5 * i, { h, team: null, color: "#ef7512" }),
  );
  assert.ok(stabilize(frames).every((f) => f.players[0].h === 60));
  for (const f of frames) delete f.players[0].color;
  assert.deepEqual(stabilize(frames), frames);
});
