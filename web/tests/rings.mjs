import assert from "node:assert/strict";
import test from "node:test";
import { footRing, pills } from "../app/footage/kits.ts";

const box = (id, extra = {}) =>
  Object.freeze({ id, x: 100 * id, y: 200, w: 30, h: 80, team: "A", ...extra });
const kits = { A: { label: "Kit A" }, B: { label: "Kit B" } };
const options = { width: 1280, unit: 1.5, compact: false };

test("a ring is centred on the measured foot anchor at every size and edge", () => {
  for (const p of [box(1), box(2, { h: 12, w: 5 }), box(3, { h: 400 }), box(0, { x: 0, y: 642 })]) {
    const ring = footRing(p, 1.5);
    assert.deepEqual([ring.cx, ring.cy], [p.x + p.w / 2, p.y + p.h]);
    assert.ok(ring.ry < ring.rx / 2, "flattened");
  }
});

test("ring size follows apparent height within readable screen limits", () => {
  const size = (h, unit = 1) => footRing(box(1, { h }), unit).rx;
  assert.ok(size(60) < size(90));
  assert.equal(size(4), 7);
  assert.equal(size(900), 30);
  assert.equal(size(4, 3), 21); // same screen size on a narrow phone
});

test("quiet labels keep only what a ring colour cannot say", () => {
  const players = [
    box(1),
    box(2, { team: "B" }),
    box(3, { team: null }),
    box(4, { consensus: { role: "goalkeeper", team: null, color: null } }),
    box(5, { consensus: { role: "official", team: null, color: null } }),
    box(6),
    box(7),
  ];
  const text = (extra) =>
    pills(players, kits, { ...options, ...extra })
      .map((l) => l.id + ":" + l.text)
      .sort();
  assert.deepEqual(
    text({ quiet: true, selected: 6, shirt: (id) => (id === 7 ? 9 : undefined) }),
    ["3:?", "4:GK", "5:REF", "6:T6", "7:#9"],
  );
  assert.equal(text({}).length, players.length); // raw view keeps every label
  assert.deepEqual(pills([], kits, { ...options, quiet: true }), []);
});
