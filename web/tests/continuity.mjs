import test from "node:test";
import assert from "node:assert/strict";
import * as subject from "../app/footage/guides.ts";
const player = (i, patch = {}) => ({
  id: 2,
  x: 20 + 2 * i,
  y: 60,
  w: 20,
  h: 55,
  team: "A",
  score: 0.8,
  ...patch,
});
const seq = (n, missing = []) =>
  Array.from({ length: n }, (_, i) => ({
    ms: i * 30,
    players: missing.includes(i) ? [] : [player(i)],
    ball: null,
  }));
function timeline(raw, badge = () => 1) {
  assert.equal(typeof subject.continuity, "function");
  return subject.continuity(raw, raw, badge);
}
test("a one-frame detection and a two-frame burst never flash over the broadcast", () => {
  const raw = seq(20);
  raw[3].players.push(player(3, { id: 8 }));
  for (const i of [7, 8]) raw[i].players.push(player(i, { id: 9 }));
  const copy = structuredClone(raw);
  const { frames } = timeline(raw);
  assert.ok(
    frames.every((f) => f.players.length === 1 && f.players[0].opacity === 1),
  );
  assert.deepEqual(raw, copy);
});
test("irregular brief misses use timestamped, non-selectable estimates only between reliable samples", () => {
  const raw = seq(20, [6, 7, 8, 9]);
  raw[7].ms = 213;
  const { frames, estimates } = timeline(raw);
  assert.equal(frames[7].players.length, 0);
  assert.equal(estimates.flat().length, 4);
  assert.equal(estimates[7][0].x, 34.2);
  assert.equal(estimates[7][0].pitch, undefined);
  for (const patch of [
    { gap: true },
    { cut: true },
    { ms: 180 },
    { players: [player(7, { id: 5 })] },
  ]) {
    const broken = structuredClone(raw);
    Object.assign(broken[7], patch);
    assert.equal(timeline(broken).estimates.flat().length, 0);
  }
});
test("do not extend beyond an exit, merge a conflicting shirt, or bridge a teleport", () => {
  for (const patch of [
    { x: 400 },
    { team: "B" },
    { h: 130 },
    { score: 0.15 },
  ]) {
    const raw = seq(22, [7, 8]);
    Object.assign(raw[9].players[0], patch);
    assert.equal(timeline(raw).estimates.flat().length, 0);
  }
  const raw = seq(30, [10, 11, 12, 13, 14, 15, 16, 17, 18]);
  const { frames, estimates } = timeline(raw);
  assert.equal(estimates.flat().length, 0);
  assert.ok(frames[7].players[0].opacity > frames[9].players[0].opacity);
  assert.ok(frames[19].players[0].opacity < frames[22].players[0].opacity);
});
test("no badge flashes when a nearby player briefly approaches", () => {
  const raw = seq(18);
  const { frames } = timeline(raw, (p) => (p.x === 34 ? 0 : 1));
  const badge = frames.map((f) => f.players[0].badge);
  assert.equal(badge[7], 0);
  assert.ok(badge[6] < 0.5);
  assert.ok(badge[8] < 0.5);
  assert.equal(badge[14], 1);
});
test("separate shots cannot combine short appearances into a confirmed one", () => {
  const raw = seq(4);
  raw[2].cut = true;
  assert.equal(timeline(raw).frames.flatMap((f) => f.players).length, 0);
});
test("recover distant shirts from sustained low-score support, never from a weak pair alone", () => {
  const raw = seq(20, [8, 9]);
  for (const f of raw) for (const p of f.players) p.score = 0.31;
  assert.equal(timeline(raw).estimates.flat().length, 2);
  raw[6].players = [];
  assert.equal(timeline(raw).estimates.flat().length, 0);
  raw[6].players = [player(6, { team: "B" })];
  assert.equal(timeline(raw).estimates.flat().length, 0);
});
test("a one-sample shirt dropout should not create a bright white diamond", () => {
  const raw = seq(20);
  raw[8].players[0].team = null;
  const { frames } = timeline(raw);
  assert.equal(frames[8].players[0].team, "A");
  assert.equal(raw[8].players[0].team, null);
});

test("fast camera motion does not erase a confirmed player", () => {
  const frames = seq(18);
  frames.forEach((f, i) => {
    f.players[0].x = 20 + 47 * i;
  });
  assert.ok(timeline(frames).frames.every((f) => f.players[0]?.opacity === 1));
});
test("a missed observation under a second player does not dim both sides of the gap", () => {
  const raw = seq(20, [8]);
  raw[8].players.push(player(8, { id: 7, team: "B" }));
  const t = timeline(raw);
  assert.equal(t.estimates[8].length, 0);
  for (const i of [7, 9]) assert.equal(t.frames[i].players[0].opacity, 1);
});
test("sparse one-frame detections never gain confirmation by waiting out the clock", () => {
  const raw = seq(20);
  raw.forEach((f, i) => {
    if (i % 3 === 0) f.players.push(player(i, { id: 7, x: 180, team: null }));
  });
  assert.ok(timeline(raw).frames.every((f) => f.players.length === 1));
});

test("long neutral tracks can bridge a short miss without inventing a team", () => {
  const raw = seq(20, [8]);
  for (const f of raw) for (const p of f.players) p.team = null;
  const g = timeline(raw).estimates[8];
  assert.equal(g.length, 1);
  assert.equal(g[0].team, null);
  raw[9].players[0].team = "B";
  assert.equal(timeline(raw).estimates.flat().length, 0);
});
test("an unflagged large clock step cannot produce an estimate", () => {
  const raw = seq(22, [8]);
  for (const f of raw.slice(8)) f.ms += 121;
  raw[9].ms = 389;
  assert.equal(timeline(raw).estimates.flat().length, 0);
});

test("partial overlap with a separately tracked opponent keeps a dashed guide", () => {
  const raw = seq(20, [8]);
  raw.forEach((f, i) =>
    f.players.push(player(i, { id: 7, team: "B", x: 32 + 2 * i })),
  );
  const { frames, estimates } = timeline(raw);
  assert.deepEqual(frames[8].players.map((p) => p.id), [7]);
  assert.deepEqual(estimates[8].map((p) => p.id), [2]);
  for (const i of [7, 9]) {
    const broken = structuredClone(raw);
    broken[i].players.pop();
    assert.equal(timeline(broken).estimates.flat().length, 0);
  }
  raw[8].players[0].x = 36;
  assert.equal(timeline(raw).estimates.flat().length, 0);
});

test("distant neutral players keep their colour unknown across a stable miss", () => {
  const raw = seq(20, [8]);
  for (const f of raw)
    for (const p of f.players) Object.assign(p, { team: null, score: 0.32 });
  const g = timeline(raw).estimates[8];
  assert.equal(g.length, 1);
  assert.equal(g[0].team, null);
  raw[9].players[0].x += 24;
  assert.equal(timeline(raw).estimates.flat().length, 0);
});

test("kit recovery covers a whole short dropout or leaves it entirely unknown", async () => {
  const { steadyKits } = await import("../app/footage/kits.ts");
  for (const length of [6, 9]) {
    const raw = seq(50);
    for (let i = 10; i < 10 + length; i++) raw[i].players[0].team = null;
    const { frames } = subject.continuity(raw, steadyKits(raw), () => 1);
    const missed = frames.slice(10, 10 + length);
    assert.ok(missed.every((f) => f.players[0].team === (length === 6 ? "A" : null)));
    assert.equal(raw[12].players[0].team, null);
  }
});

test("a recovered box cannot confirm two isolated sightings or vote on kit support", () => {
  const brief = seq(3);
  brief.forEach((f, i) => (f.ms = i * 45));
  const weak = { recovered: true, score: 0.12, team: null };
  Object.assign(brief[1].players[0], weak);
  assert.equal(timeline(brief).frames.flatMap((f) => f.players).length, 0);

  const raw = seq(7);
  raw[2].players[0].team = null;
  Object.assign(raw[4].players[0], weak);
  const { frames } = timeline(raw);
  assert.equal(frames[2].players[0].team, "A");
  assert.equal(frames[4].players[0].team, "A");
  assert.equal(raw[4].players[0].team, null);
});

test("gate ledger separates estimates and short runs from measured rectangles", async () => {
  const { ledger } = await import("./tracking-ledger.mjs");
  const raw = seq(12, [5]).map((frame, i) => ({
    ...frame, pts: i, cut: false, gap: false,
    players: [...frame.players, player(i, { id: 1, x: 200 })],
  }));
  raw[1].players.push(player(1, { id: 3, x: 300 }));
  raw[9].players[0] = player(9, { recovered: true, score: 0.25 });
  const original = structuredClone(raw);
  const { frames } = ledger({ frames: raw, width: 960, height: 540 });
  assert.deepEqual(frames.map((f) => f.players), original.map((f) => f.players));
  assert.deepEqual(frames[5].estimates, [2]);
  assert.deepEqual(frames[5].visible, [1, 2]);
  assert.ok(!frames[1].visible.includes(3));
  assert.ok(frames[9].visible.includes(2));
});
