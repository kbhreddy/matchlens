import assert from "node:assert/strict";
import test from "node:test";
import policy from "./media-policy.js";

const { classify } = policy;
const preview = "http://127.0.0.1:3000/api/footage/jobs/" + "a".repeat(32) + "/preview";
const blob = "blob:http://127.0.0.1:3000/1b412b39";

// Synthetic records shaped like Chrome's network events. No footage is involved.
function request(url, extra) {
  return { id: "1", url, type: "Media", range: "bytes=0-", status: 206, sentMs: 0,
    endMs: 6, idleMs: 0, received: 1000, size: 9000, errorText: "", canceled: false, ...extra };
}
const cancelled = (url, extra) =>
  request(url, { errorText: "net::ERR_ABORTED", canceled: true, ...extra });
const next = (url, extra) =>
  request(url, { id: "2", range: "bytes=8000-", sentMs: 6, endMs: 9, ...extra });
const healthy = { metadata: true, error: null, played: true, seeked: true };
const indexJump = () => [cancelled(blob), next(blob)];
const paused = () => [cancelled(preview, { endMs: 15015, idleMs: 15000 })];
const seek = () => [cancelled(preview, { endMs: 3000, idleMs: 2900 }), next(preview, { sentMs: 3000 })];

test("accepts only the demonstrated cancellations and counts them", () => {
  for (const [records, name] of [
    [indexJump(), "index-jump"],
    [paused(), "paused-download"],
    [seek(), "paused-download"],
  ]) {
    const result = classify(records, { [records[0].url]: healthy });
    assert.deepEqual(result.unexpected, []);
    assert.deepEqual(result.expected.map((r) => r.pattern), [name]);
    assert.equal(result.failed, 1);
  }
});

test("genuine failures still fail", () => {
  const change = (records, extra) => [{ ...records[0], ...extra }, ...records.slice(1)];
  const cases = {
    "network error": change(paused(), { errorText: "net::ERR_CONNECTION_RESET", canceled: false }),
    "aborted but not cancelled by the browser": change(paused(), { canceled: false }),
    "truncated body": change(paused(), { errorText: "net::ERR_CONTENT_LENGTH_MISMATCH" }),
    "HTTP error then cancel": change(paused(), { status: 500 }),
    "no response at all": change(paused(), { status: 0 }),
    "not a media request": change(paused(), { type: "Fetch" }),
    "another API resource": change(paused(), { url: preview.replace("preview", "vision") }),
    "whole file already received": change(paused(), { received: 9000 }),
    "data still flowing": change(paused(), { idleMs: 10 }),
    "early cancel with no replacement": change(paused(), { endMs: 3000, idleMs: 2900 }),
    "replacement failed": [seek()[0], { ...seek()[1], status: 503 }],
    "index jump with no follow-up": [indexJump()[0]],
    "index jump not to a later byte": [indexJump()[0], next(blob, { range: "bytes=0-" })],
    "cancel not from the start": change(indexJump(), { range: "bytes=500-" }),
  };
  for (const [name, records] of Object.entries(cases)) {
    const state = { [records[0].url]: healthy };
    assert.equal(classify(records, state).unexpected.length >= 1, true, name);
  }
});

test("a cancellation needs a timely media replacement and a partial body", () => {
  const [jump, jumpNext] = indexJump();
  const [sought, soughtNext] = seek();
  const late = (r) => ({ ...r, sentMs: r.sentMs + 60000 });
  const cases = {
    "late replacement after an index jump": [jump, late(jumpNext)],
    "late replacement after a seek": [sought, late(soughtNext)],
    "replacement sent long before": [sought, { ...soughtNext, sentMs: 10 }],
    "non-media replacement of an index jump": [jump, { ...jumpNext, type: "Fetch" }],
    "non-media replacement of a seek": [sought, { ...soughtNext, type: "Fetch" }],
    "zero bytes": [{ ...paused()[0], received: 0 }],
    "unknown size": [{ ...paused()[0], size: Number.NaN }],
    "no size": [{ ...paused()[0], size: 0 }],
    "range already complete": [{ ...paused()[0], range: "bytes=8000-", received: 1000 }],
  };
  for (const [name, records] of Object.entries(cases)) {
    const state = { [records[0].url]: healthy };
    assert.equal(classify(records, state).expected.length, 0, name);
  }
});

test("broken playback turns a known pattern into a failure", () => {
  for (const state of [
    undefined,
    { ...healthy, metadata: false },
    { ...healthy, error: 4 },
    { ...healthy, played: false },
    { ...healthy, seeked: false },
  ])
    assert.equal(classify(paused(), { [preview]: state }).unexpected.length, 1);
  // The upload preview is never played, so it needs metadata and no error only.
  const still = { metadata: true, error: null, played: false, seeked: false };
  assert.equal(classify(indexJump(), { [blob]: still }).unexpected.length, 0);
});

test("a repeated cancellation beyond one per resource fails", () => {
  const twice = [...paused(), { ...paused()[0], id: "3" }];
  assert.equal(classify(twice, { [preview]: healthy }).unexpected.length, 1);
});
