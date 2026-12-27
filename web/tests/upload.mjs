import assert from "node:assert/strict";
import test from "node:test";
import { fileIssue, uploadQuery } from "../app/footage/upload.ts";
import { frameCoverage } from "../app/footage/vision.ts";

test("MP4 and MOV selection accepts screen recordings through the 1 GiB boundary", () => {
  assert.equal(fileIssue({ name: "wide.MOV", size: 1073741824 }), "");
  assert.equal(fileIssue({ name: "match.Mp4", size: 333000000 }), "");
  assert.match(fileIssue({ name: "a.mov", size: 1073741825 }), /1 GiB/);
  assert.match(fileIssue({ name: "a.mp4", size: 0 }), /empty/);
  assert.match(fileIssue({ name: "a.mp4.zip", size: 8 }), /MP4/);
});

test("upload requires a selected fixture, consent and an integer start in range", () => {
  assert.equal(uploadQuery(undefined, "0", true, true), null);
  assert.equal(uploadQuery("local-1", "0", false, true), null);
  for (const start of ["", " ", "-1", "0.5", "601", "NaN"])
    assert.equal(uploadQuery("local-1", start, true, true), null);
});

test("analysis is a flag on the same upload and preview-only omits it", () => {
  assert.deepEqual(
    Object.fromEntries(uploadQuery("local-1", "600", true, true)),
    {
      fixture: "local-1",
      start: "600",
      rights: "1",
      analyze: "1",
    },
  );
  assert.deepEqual(
    Object.fromEntries(uploadQuery("local-1", "0", true, false)),
    {
      fixture: "local-1",
      start: "0",
      rights: "1",
    },
  );
});

test("coverage counts observed frames once, including gaps and unmapped detections", () => {
  const player = {
    id: 1,
    x: 3,
    y: 8,
    w: 7,
    h: 10,
    score: 0.7,
    pitch: [10, 20],
    team: null,
    shirt: null,
  };
  const frame = {
    pts: 0,
    ms: 0,
    cut: false,
    gap: false,
    calibrated: true,
    players: [player, { ...player, id: 2 }],
    ball: null,
  };
  assert.deepEqual(
    frameCoverage([
      frame,
      {
        ...frame,
        pts: 40,
        ms: 40,
        cut: true,
        players: [{ ...player, pitch: null }],
      },
      {
        ...frame,
        pts: 80,
        ms: 80,
        players: [],
        ball: { x: 5, y: 7, score: 0.5 },
      },
      {
        ...frame,
        pts: 600,
        ms: 600,
        gap: true,
        calibrated: false,
        players: [],
      },
    ]),
    { total: 4, players: 2, ball: 1, mapped: 1, cuts: 1 },
  );
});

test("no samples are distinct from samples with missing detections", () => {
  assert.equal(frameCoverage([]), null);
  assert.deepEqual(
    frameCoverage([
      {
        pts: 0,
        ms: 0,
        cut: false,
        gap: false,
        calibrated: false,
        players: [],
        ball: null,
      },
    ]),
    { total: 1, players: 0, ball: 0, mapped: 0, cuts: 0 },
  );
});

test("the proposed range ends at the clip boundary and rejects a start past it", async () => {
  const { previewEnd } = await import("../app/footage/upload.ts");
  assert.equal(previewEnd("0", 49.058), 49.058);
  assert.equal(previewEnd("25", 230), 85);
  assert.equal(previewEnd("30", undefined), 90);
  assert.equal(previewEnd("30", Infinity), 90);
  assert.equal(previewEnd("30", 30), null);
  assert.equal(previewEnd("49", 48.9), null);
  assert.equal(previewEnd("-1", 49), null);
});
