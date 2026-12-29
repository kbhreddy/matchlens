import assert from "node:assert/strict";
import test from "node:test";
import { legend } from "../app/footage/kits.ts";
import { UNVERIFIED, rightsText, uploadQuery } from "../app/footage/upload.ts";

test("an unverified clip is a neutral, explicitly marked choice", () => {
  assert.deepEqual(UNVERIFIED, {
    key: "unverified",
    unverified: true,
    league: "",
    season: "",
    date: "",
    home: "HOME",
    away: "AWAY",
    source: "Unverified",
  });
  assert.equal(
    String(uploadQuery(UNVERIFIED.key, "0", true, false)),
    "fixture=unverified&start=0&rights=1",
  );
  assert.equal(uploadQuery(UNVERIFIED.key, "0", false, false), null);
});

test("permission wording only claims a fixture match when there is one", () => {
  assert.equal(
    rightsText(UNVERIFIED),
    "I have permission to process this footage",
  );
  for (const fixture of [undefined, { key: "official-1" }])
    assert.match(rightsText(fixture), /matches the selected fixture/);
});

test("scoreboard codes never name the sides of an unverified clip", () => {
  const palette = { A: "#83bbef", B: "#c23238" };
  const tiles = { HOM: "#bb1424", AWA: "#8cb8d8" };
  const kits = legend(UNVERIFIED, palette, tiles);
  assert.deepEqual([kits.A.label, kits.B.label], ["Kit A", "Kit B"]);
  assert.equal(kits.source, undefined);
  assert.equal(kits.codes, undefined);
});
