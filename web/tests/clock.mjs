import assert from "node:assert/strict";
import test from "node:test";
import { setImmediate } from "node:timers/promises";
import { createClock } from "../app/clock.ts";

function windowData(start, times, period = 1, gap = -1) {
  const origin_us = 2_000_000;
  return Response.json({
    origin_us,
    sequences: [{ period, duration_seconds: 60.08, sample_rate_hz: 25 }],
    window: { start, period, next_start: start < 60 ? start + 30 : null },
    replay: {
      frames: times.map((time, i) => ({
        timestampUs: origin_us + Math.round(time * 1e6),
        gapBefore: i === gap,
      })),
    },
  });
}

async function setup(t, load) {
  const calls = [];
  let now = 0;
  const frames = new Map();
  let token = 0;
  t.mock.method(performance, "now", () => now);
  globalThis.requestAnimationFrame = (callback) => {
    frames.set(++token, callback);
    return token;
  };
  globalThis.cancelAnimationFrame = (id) => frames.delete(id);
  t.mock.method(globalThis, "fetch", async (url) => {
    const params = new URL(url, "http://localhost").searchParams;
    const start = Number(params.get("start"));
    calls.push(start);
    return load(
      start,
      params.has("period") ? Number(params.get("period")) : undefined,
    );
  });
  const clock = createClock(19);
  const stop = clock.start();
  t.after(() => {
    stop();
    delete globalThis.requestAnimationFrame;
    delete globalThis.cancelAnimationFrame;
  });
  await setImmediate();
  return {
    ...clock.controls,
    state: clock.snapshot,
    calls,
    tick(ms) {
      now += ms;
      const callbacks = [...frames.values()];
      frames.clear();
      callbacks.forEach((cb) => cb(now));
    },
  };
}

test("display progress uses measured timestamps while controls keep exact samples", async (t) => {
  const c = await setup(t, () => windowData(0, [0, 0.032, 0.072, 0.12]));
  const frames = c.state().clip.replay.frames;
  c.toggle();
  c.tick(8);
  assert.equal(c.state().following, frames[1]);
  assert.equal(c.state().fraction, 0.25);
  c.tick(8);
  assert.equal(c.state().fraction, 0.5);
  assert.equal(c.state().time, 0);
  assert.equal(c.state().index, 0);
  c.tick(26);
  assert.equal(c.state().time, 0.032);
  assert.equal(c.state().index, 1);
  assert.equal(c.state().fraction, 0.25);
  assert.equal(c.state().following, frames[2]);
  c.pause();
  assert.equal(c.state().following, null);
  assert.equal(c.state().fraction, 0);
  c.step(1);
  assert.equal(c.state().time, 0.072);
  c.toggle();
  c.tick(20);
  assert.equal(c.state().following, null); // Over 40 ms even without a gap flag.
  assert.equal(c.state().fraction, 0);
  c.seek(0.016);
  assert.equal(c.state().time, 0);
  assert.equal(c.state().fraction, 0);
});

test("display progress never crosses a flagged gap even within 40 ms", async (t) => {
  const c = await setup(t, () => windowData(0, [0, 0.04], 1, 1));
  c.toggle();
  c.tick(20);
  assert.equal(c.state().following, null);
  assert.equal(c.state().fraction, 0);
});

test("speed changes preserve fractional time and playback stops at a gap", async (t) => {
  const c = await setup(t, () => windowData(0, [0, 0.04, 0.08, 9], 1, 3));
  assert.equal(c.state().time, 0);
  c.toggle();
  c.tick(30);
  c.setSpeed(2);
  c.tick(5);
  assert.equal(c.state().time, 0.04);
  c.tick(20);
  assert.equal(c.state().time, 0.08);
  c.tick(19);
  assert.equal(c.state().time, 0.08);
  assert.equal(c.state().playing, true);
  c.tick(1);
  assert.equal(c.state().time, 9);
  assert.equal(c.state().playing, false);
  c.seek(4);
  assert.equal(c.state().time, 9);
  c.step(-1);
  assert.equal(c.state().time, 0.08);
});

test("prefetch is reused across playback, steps, last sample and replay", async (t) => {
  const c = await setup(t, (start) =>
    windowData(
      start,
      {
        0: [0, 29.96],
        30: [30, 59.96],
        60: [60, 60.04],
      }[start],
    ),
  );
  c.seek(29.96);
  assert.deepEqual(c.calls, [0, 30]);
  c.toggle();
  c.tick(40);
  await setImmediate();
  assert.equal(c.state().time, 30);
  assert.equal(c.state().playing, true);
  assert.deepEqual(c.calls, [0, 30]);
  c.step(-1);
  await setImmediate();
  assert.equal(c.state().time, 29.96);
  assert.equal(c.state().playing, false);
  c.step(1);
  await setImmediate();
  assert.equal(c.state().time, 30);
  c.seek(999);
  await setImmediate();
  assert.equal(c.state().time, 60.04);
  c.toggle();
  await setImmediate();
  assert.equal(c.state().time, 0);
  assert.equal(c.state().playing, true);
});

test("empty windows are skipped in both directions with a gap pause", async (t) => {
  const c = await setup(t, (start) => {
    if (start === 30)
      return Response.json(
        { error: { code: "empty_window" } },
        { status: 422 },
      );
    return start === 0
      ? windowData(0, [0, 29.96])
      : windowData(60, [60, 60.04], 1, 0);
  });
  c.seek(29.96);
  c.toggle();
  c.tick(40);
  await setImmediate();
  assert.equal(c.state().time, 60);
  assert.equal(c.state().playing, false);
  c.step(-1);
  await setImmediate();
  assert.equal(c.state().time, 29.96);
});

test("a late seek cannot overwrite a period switch or retry", async (t) => {
  let finish;
  let failed = false;
  const c = await setup(t, (start, period) => {
    if (start === 30)
      return new Promise((resolve) => {
        finish = resolve;
      });
    if (period === 2 && !failed) {
      failed = true;
      return Response.json({}, { status: 503 });
    }
    return windowData(0, [0, 0.04], period);
  });
  c.seek(31);
  c.setPeriod(2);
  await setImmediate();
  assert.equal(c.state().failed, true);
  c.retry();
  await setImmediate();
  finish(windowData(30, [30, 31]));
  await setImmediate();
  assert.equal(c.state().clip.window.period, 2);
  assert.equal(c.state().failed, false);
  assert.equal(c.state().time, 0);
});

test("seeking into a gap spanning the window boundary lands after it", async (t) => {
  const c = await setup(t, (start) =>
    start === 0 ? windowData(0, [0, 20]) : windowData(30, [35, 39], 1, 0),
  );
  c.seek(24);
  await setImmediate();
  assert.equal(c.state().time, 35);
  assert.equal(c.state().playing, false);
});

test("a prefetched boundary preserves elapsed time and the fractional anchor", async (t) => {
  const c = await setup(t, (start) =>
    start
      ? windowData(30, [30, 30.04, 30.08, 30.12])
      : windowData(0, [0, 29.96]),
  );
  c.seek(29.96);
  await setImmediate();
  c.toggle();
  c.tick(20);
  assert.equal(c.state().time, 29.96);
  assert.equal(c.state().following.timestampUs, 32_000_000);
  assert.equal(c.state().fraction, 0.5);
  c.tick(70);
  await setImmediate();
  assert.equal(c.state().time, 30.04);
  assert.equal(c.state().fraction, 0.25);
  c.tick(30);
  assert.equal(c.state().time, 30.08);
});

test("buffering freezes the clock without losing elapsed playback before the stall", async (t) => {
  let complete;
  const c = await setup(t, (start) =>
    start
      ? new Promise((resolve) => {
          complete = resolve;
        })
      : windowData(0, [0, 29.96]),
  );
  c.seek(29.96);
  c.toggle();
  c.tick(80);
  c.tick(1000);
  complete(windowData(30, [30, 30.04, 30.08, 30.12]));
  await setImmediate();
  assert.equal(c.state().time, 30.04);
  c.tick(20);
  assert.equal(c.state().time, 30.04);
  c.tick(20);
  assert.equal(c.state().time, 30.08);
});

test("a delayed animation frame cannot skip a gap in the next window", async (t) => {
  const c = await setup(t, (start) =>
    start
      ? windowData(30, [30, 30.04, 31, 31.04], 1, 2)
      : windowData(0, [0, 29.96]),
  );
  c.seek(29.96);
  await setImmediate();
  c.toggle();
  c.tick(1100);
  await setImmediate();
  assert.equal(c.state().time, 31);
  assert.equal(c.state().playing, false);
});

test("initial request uses the first available period and pins later windows to it", async (t) => {
  const periods = [];
  const c = await setup(t, (start, period) => {
    periods.push(period);
    return windowData(start, [start, start + 0.04], 2);
  });
  assert.equal(c.state().period, 2);
  c.seek(30);
  await setImmediate();
  assert.deepEqual(periods, [undefined, 2]);
  assert.equal(c.state().time, 30);
});
