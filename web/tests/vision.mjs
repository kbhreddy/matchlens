import test from "node:test";
import assert from "node:assert/strict";
import {
  watchPresentation,
  sampleAt,
  trackSpan,
  reviewShirt,
  confirmedShirt,
} from "../app/footage/vision.ts";

const player = {
  id: 4,
  x: 21,
  y: 17,
  w: 10,
  h: 19,
  team: null,
  score: 0.71,
  shirt: null,
  pitch: [58, 12],
};
function frame(ms, patch = {}) {
  return {
    ms,
    pts: 200 + ms,
    gap: false,
    cut: false,
    calibrated: true,
    players: [player],
    ball: { x: 1, y: 2, score: 0.68 },
    ...patch,
  };
}

test("presentation times drive selection after arbitrary forward and backward seeks", () => {
  const frames = [
    frame(0),
    frame(32),
    frame(74, { players: [], ball: null }),
    frame(125),
  ];
  assert.equal(sampleAt(frames, 74).frame, frames[2]);
  assert.equal(sampleAt(frames, 124).frame, frames[2]);
  assert.equal(sampleAt(frames, 33).frame, frames[1]);
  assert.equal(sampleAt(frames, 0).frame, frames[0]);
  assert.equal(sampleAt(frames, 125).frame, frames[3]);
});

test("no stale observations during seeks, outside coverage or across discontinuities", () => {
  const frames = [
    frame(10),
    frame(50, { cut: true }),
    frame(100, { gap: true }),
    frame(300),
  ];
  for (const time of [null, NaN, 0, 49, 51, 150, 301]) {
    assert.equal(sampleAt(frames, time).frame, null);
  }
  assert.equal(sampleAt([], 0).frame, null);
  assert.equal(sampleAt(frames, 50).frame, frames[1]);
  assert.equal(sampleAt(frames, 100).frame, frames[2]);
});

test("a reused track ID after an occlusion, long interval, cut or gap gets a distinct range", () => {
  const frames = [
    frame(0),
    frame(40),
    frame(80, { players: [{ ...player, id: 7 }] }),
    frame(120),
    frame(160, { cut: true }),
    frame(200),
    frame(240, { gap: true }),
    frame(400),
  ];
  assert.deepEqual(trackSpan(frames, 0, 4), { id: 4, start: 0, end: 40 });
  assert.equal(trackSpan(frames, 2, 4), null);
  assert.deepEqual(trackSpan(frames, 3, 4), { id: 4, start: 120, end: 120 });
  assert.deepEqual(trackSpan(frames, 5, 4), { id: 4, start: 160, end: 200 });
  assert.deepEqual(trackSpan(frames, 6, 4), { id: 4, start: 240, end: 240 });
});

test("review needs an explicit number and a valid inclusive subrange within one track", () => {
  const span = { id: 4, start: 80, end: 320 };
  for (const fields of [
    ["", "80", "320"],
    ["1e1", "80", "320"],
    ["-1", "80", "320"],
    ["100", "80", "320"],
    ["7", "", "320"],
    ["7", "79", "320"],
    ["7", "200", "150"],
    ["7", "80", "321"],
  ])
    assert.equal(reviewShirt(span, ...fields), null);
  const review = reviewShirt(span, "12", "120", "240");
  assert.equal(confirmedShirt(review, 4, 120), 12);
  assert.equal(confirmedShirt(review, 4, 240), 12);
  assert.equal(confirmedShirt(review, 4, 119), null);
  assert.equal(confirmedShirt(review, 4, 241), null);
  assert.equal(confirmedShirt(review, 7, 120), null);
  assert.equal(confirmedShirt(undefined, 4, 120), null);
});

test("presentation clock ignores stale callbacks on a seek, clears at end and detaches", () => {
  const media = Object.assign(new EventTarget(), {
    readyState: 2,
    currentTime: 0,
    paused: true,
    seeking: false,
    ended: false,
    requestVideoFrameCallback(callback) {
      this.present = callback;
      return 1;
    },
    cancelVideoFrameCallback() {
      this.present = null;
    },
  });
  let ms;
  const stop = watchPresentation(
    media,
    (current) => {
      ms = current;
    },
    [frame(0), frame(2000), frame(5000)],
  );
  assert.equal(ms, 0);
  media.currentTime = 2.049;
  media.present(0, { mediaTime: 2 });
  assert.equal(ms, 2000);
  const stale = media.present;
  media.seeking = true;
  media.dispatchEvent(new Event("seeking"));
  assert.equal(ms, null);
  stale(0, { mediaTime: 2.05 });
  assert.equal(ms, null);
  media.seeking = false;
  media.currentTime = 5;
  media.dispatchEvent(new Event("seeked"));
  assert.equal(ms, 5000);
  media.ended = true;
  media.dispatchEvent(new Event("ended"));
  assert.equal(ms, null);
  stop();
  assert.equal(media.present, null);
  media.ended = false;
  media.dispatchEvent(new Event("seeked"));
  assert.equal(ms, null);
});

test("a presentation held across a source gap loses its overlay even without another decode", (t) => {
  let tick;
  globalThis.requestAnimationFrame = (fn) => {
    tick = fn;
    return 1;
  };
  globalThis.cancelAnimationFrame = () => {
    tick = undefined;
  };
  t.after(() => {
    delete globalThis.requestAnimationFrame;
    delete globalThis.cancelAnimationFrame;
  });
  const media = Object.assign(new EventTarget(), {
    readyState: 2,
    currentTime: 0,
    paused: false,
    seeking: false,
    ended: false,
    requestVideoFrameCallback(callback) {
      this.present = callback;
      return 1;
    },
    cancelVideoFrameCallback() {
      this.present = null;
    },
  });
  const frames = [frame(0), frame(40), frame(500, { gap: true }), frame(540)];
  let ms;
  const stop = watchPresentation(
    media,
    (current) => {
      ms = current;
    },
    frames,
  );
  media.currentTime = 0.04;
  media.present(0, { mediaTime: 0.04 });
  assert.equal(ms, 40);
  media.currentTime = 0.19;
  tick?.();
  assert.equal(ms, null);
  media.currentTime = 0.5;
  media.present(0, { mediaTime: 0.5 });
  assert.equal(ms, 500);
  stop();
});

test("a fractional NTSC presentation just before a cut stays on its own frame", () => {
  const frames = [frame(484), frame(501), frame(517, { cut: true })];
  const media = Object.assign(new EventTarget(), {
    readyState: 2, currentTime: 0, paused: true,
    requestVideoFrameCallback(cb) { this.present = cb; return 1; },
    cancelVideoFrameCallback() {},
  });
  let selected;
  const stop = watchPresentation(media, (ms) => {
    selected = sampleAt(frames, ms).frame;
  }, frames);
  media.present(0, {mediaTime: 0.5004999999999999});
  assert.equal(selected, frames[1]);
  stop();
});
