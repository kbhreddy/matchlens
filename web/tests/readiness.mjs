import assert from "node:assert/strict";
import test from "node:test";
import readiness from "./readiness.js";

const { waitForAnalysis } = readiness;

// A page on a virtual clock. Each element appears at a fixed second.
function page({ coverageAt = Infinity, analyzeAt = Infinity }) {
  let now = 0;
  const clicks = [];
  const locator = (at) => ({
    at,
    or: (other) => locator(() => Math.min(at(), other.at())),
    first() { return this; },
    async waitFor({ timeout }) {
      if (at() * 1000 - now > timeout) {
        now += timeout;
        throw new Error("Timeout " + timeout + "ms exceeded");
      }
      now = Math.max(now, at() * 1000);
    },
    isVisible: async () => at() * 1000 <= now,
    click: async () => void clicks.push(now / 1000),
  });
  return {
    analyze: locator(() => analyzeAt),
    coverage: locator(() => coverageAt),
    clicks,
    seconds: () => now / 1000,
  };
}

test("an upload analyzed at 130 s succeeds", async () => {
  const p = page({ coverageAt: 130 });
  await waitForAnalysis({ ...p, upload: true });
  assert.equal(p.seconds(), 130);
});

test("an upload with no result fails at one 420 s deadline", async () => {
  for (const coverageAt of [421, Infinity]) {
    const p = page({ coverageAt });
    await assert.rejects(waitForAnalysis({ ...p, upload: true }), /420000ms/);
    assert.equal(p.seconds(), 420);
  }
});

test("a failed automatic analysis is not retried", async () => {
  // The page offers the button again when analysis fails.
  const p = page({ analyzeAt: 60 });
  await assert.rejects(waitForAnalysis({ ...p, upload: true }), /Timeout/);
  assert.deepEqual(p.clicks, []);
});

test("the synthetic demo is still asked to analyze", async () => {
  const p = page({ analyzeAt: 5, coverageAt: 200 });
  await waitForAnalysis({ ...p, upload: false });
  assert.deepEqual(p.clicks, [5]);
  assert.equal(p.seconds(), 200);
});

test("the demo still needs its button within 120 s", async () => {
  const p = page({ analyzeAt: 121 });
  await assert.rejects(waitForAnalysis({ ...p, upload: false }), /120000ms/);
});
