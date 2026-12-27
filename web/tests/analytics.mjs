import assert from "node:assert/strict";
import test from "node:test";
import {
  arrow,
  moments,
  networkView,
  nudge,
  passLabel,
  partners,
  passingQuery,
  percent,
  periodTag,
  combinations,
  show,
  shotTimeline,
  sortRows,
  splitEdges,
  timeAxis,
  marker,
} from "../app/analytics.ts";

let id = 0;
function event(period, minute, extra = {}) {
  id += 1;
  return {
    id,
    period,
    minute,
    second: 0,
    source_index: id,
    type: "Shot",
    team: { id: 1, name: "Home" },
    shot: { outcome: "Saved", xg: 0.1, on_target: true },
    card: null,
    substitution: null,
    ...extra,
  };
}

test("null is a dash and only a real zero is 0", () => {
  assert.equal(show(null), "—");
  assert.equal(show(undefined), "—");
  assert.equal(show(0), "0");
  assert.equal(show(0, 2), "0.00");
  assert.equal(percent(null), "—");
  assert.equal(percent(0), "0%");
  assert.equal(percent(0.876), "88%");
});

test("stoppage time carries its period so clocks can overlap honestly", () => {
  assert.equal(periodTag(1), "1H");
  assert.equal(periodTag(4), "ET2");
});

test("shots follow period then clock, unknown xG adds nothing, shootout is dropped", () => {
  const late = event(1, 47);
  const early = event(2, 46, {
    team: { id: 2, name: "Away" },
    shot: { outcome: "Goal", xg: null, on_target: true },
  });
  const shootout = event(5, 120);
  const { rows, axis } = shotTimeline([early, shootout, late], [1, 2]);
  assert.equal(axis, "minute");
  assert.deepEqual(
    rows.map((row) => [row.id, row.cumulative]),
    [
      [late.id, { 1: 0.1, 2: 0 }],
      [early.id, { 1: 0.1, 2: 0 }],
    ],
  );
});

test("without every minute, shots keep source order within a period", () => {
  const first = event(1, 30);
  const second = event(1, null);
  const { rows, axis } = shotTimeline([second, first], [1]);
  assert.equal(axis, "shot_order");
  assert.deepEqual(
    rows.map((row) => row.id),
    [first.id, second.id],
  );
});

test("added time pushes the next period along so the x axis never runs back", () => {
  const axis = timeAxis([event(1, 47), event(2, 46)]);
  assert.equal(axis.at(1, 47), 47);
  assert.equal(axis.at(2, 46), 48);
  assert.deepEqual(axis.breaks, [{ x: 47, label: "HT" }]);
  assert.equal(axis.end, 92);
  assert.equal(timeAxis([]).end, 90);
  assert.equal(timeAxis([event(3, 100)]).end, 120);
});

test("timeline keeps goals, own goals, cards and substitutions only", () => {
  const goal = event(1, 10, {
    shot: { outcome: "Goal", xg: 0.4, on_target: true },
  });
  const miss = event(1, 11);
  const own = event(1, 12, { type: "Own Goal For", shot: null });
  const card = event(1, 13, {
    type: "Foul Committed",
    shot: null,
    card: { card: "Yellow Card", duplicate_of: null },
  });
  const copy = event(1, 13, {
    type: "Bad Behaviour",
    shot: null,
    card: { card: "Yellow Card", duplicate_of: "x" },
  });
  const foul = event(1, 14, { type: "Foul Committed", shot: null });
  const sub = event(2, 60, {
    type: "Substitution",
    shot: null,
    substitution: { player_on: null },
  });
  const shootout = event(5, 121, {
    shot: { outcome: "Goal", xg: 0.7, on_target: true },
  });
  assert.deepEqual(
    moments([sub, copy, card, own, goal, miss, foul, shootout]).map((m) => [
      m.kind,
      m.event.id,
    ]),
    [
      ["goal", goal.id],
      ["own goal", own.id],
      ["card", card.id],
      ["substitution", sub.id],
    ],
  );
});

const edges = [
  { sender: 1, recipient: 2, weight: 5 },
  { sender: 2, recipient: 1, weight: 2 },
  { sender: 3, recipient: 1, weight: 4 },
  { sender: 1, recipient: 3, weight: 1 },
];

test("the threshold counts what it hides", () => {
  const { shown, hidden, hiddenPasses } = splitEdges(edges, 3);
  assert.equal(shown.length, 2);
  assert.equal(hidden, 2);
  assert.equal(hiddenPasses, 3);
});

test("dense networks start with the strongest links, preserving ties and manual choices", () => {
  const placed = new Set([1, 2, 3, 4, 5, 6]);
  const dense = [...placed].flatMap((sender) =>
    [...placed].filter((id) => id !== sender).map((recipient) => ({
      sender, recipient, weight: sender + 4,
    })),
  );
  const auto = networkView(dense, placed, false, null, null);
  assert.equal(auto.min, 7);
  assert.equal(auto.drawn.length, 20);
  assert.equal(auto.hiddenPasses, 55);
  assert.equal(networkView(dense, placed, false, 1, null).drawn.length, 30);
  const tied = dense.map((e) => ({ ...e, weight: 8 }));
  assert.equal(networkView(tied, placed, false, null, null).drawn.length, 30);
  assert.equal(networkView([], placed, false, null, null).min, 1);
});

test("focus isolates mapped links and their directed pass counts without changing team coverage", () => {
  const placed = new Set([1, 2, 3]);
  const all = [...edges, { sender: 3, recipient: 2, weight: 3 },
    { sender: 4, recipient: 1, weight: 6 }];
  const view = networkView(all, placed, true, null, 1);
  assert.equal(view.min, 2);
  assert.deepEqual(view.drawn, edges.slice(0, 3));
  assert.equal(view.sent, 5);
  assert.equal(view.received, 6);
  assert.equal(view.unplaced, 1);
  assert.equal(view.hiddenPasses, 1);
  assert.equal(networkView(all, placed, true, null, null).drawn.length, 4);
  assert.equal(networkView(all, placed, true, null, 4).drawn.length, 0);
  assert.equal(networkView(all, placed, false, null, 3).drawn.length, 0);
});

test("partners are directed, and the top partner counts both directions", () => {
  const p = partners(edges, 1);
  assert.deepEqual(
    p.outgoing.map((e) => e.recipient),
    [2, 3],
  );
  assert.deepEqual(
    p.incoming.map((e) => e.sender),
    [3, 2],
  );
  assert.deepEqual(p.top, { ids: [2], total: 7 });
  assert.equal(partners(edges, 9).top, null);
  assert.deepEqual(partners([edges[0], { sender: 1, recipient: 4, weight: 5 }], 1).top, {
    ids: [2, 4],
    total: 5,
  });
});

test("combinations merge a pair but keep each direction", () => {
  assert.deepEqual(combinations(edges), [
    { a: 1, b: 2, forward: 5, back: 2, total: 7 },
    { a: 1, b: 3, forward: 1, back: 4, total: 5 },
  ]);
});

test("overlapping nodes are separated on copies, and stay on the pitch", () => {
  const source = [
    { id: 1, x: 60, y: 40 },
    { id: 2, x: 60, y: 40 },
    { id: 3, x: 0, y: 0 },
    { id: 4, x: 1, y: 0 },
  ];
  const before = JSON.stringify(source);
  const placed = nudge(source, 9);
  assert.equal(JSON.stringify(source), before);
  for (const [i, a] of placed.entries()) {
    assert.ok(a.x >= 0 && a.x <= 120 && a.y >= 0 && a.y <= 80);
    for (const b of placed.slice(i + 1))
      assert.ok(Math.hypot(a.x - b.x, a.y - b.y) > 8.5);
  }
  assert.equal(nudge([{ id: 1, x: 5, y: 5 }], 9)[0].moved, false);
  assert.equal(placed[0].moved, true);
});

test("the two directions of a pair are drawn on opposite sides", () => {
  const a = { x: 10, y: 40 };
  const b = { x: 50, y: 40 };
  const out = arrow(a, b, 1, 4);
  const back = arrow(b, a, 1, 4);
  assert.equal(out.y1, 41);
  assert.equal(back.y1, 39);
  assert.equal(out.x1, 14);
  assert.match(out.head, /^46,41 /);
  assert.ok(out.x2 < 46); // The line stops at the head, not under its tip.
});

test("sorting puts unknown values last in both directions", () => {
  const rows = [{ v: null }, { v: 0 }, { v: 3 }];
  const get = (row) => row.v;
  assert.deepEqual(sortRows(rows, get, true).map(get), [3, 0, null]);
  assert.deepEqual(sortRows(rows, get, false).map(get), [0, 3, null]);
  assert.deepEqual(rows.map(get), [null, 0, 3]);
});

test("only chosen passing filters reach the query string", () => {
  assert.equal(passingQuery({}), "");
  assert.equal(
    passingQuery({ period: 2, minute_from: 0, minute_to: 60 }),
    "?period=2&minute_from=0&minute_to=60",
  );
});

test("a player without a shirt number is marked by initials, not a surname", () => {
  assert.equal(marker(10, "Sergio Ag\u00fcero"), "10");
  assert.equal(marker(null, "Sergio Leonel Ag\u00fcero del Castillo"), "SC");
  assert.equal(marker(null, "Oscar"), "O");
  assert.equal(marker(null, null), "\u2013");
  assert.equal(marker(null, "  "), "\u2013");
  assert.equal(marker(null, "  Ada   Dee  "), "AD");
});

test("passing labels prefer supplied nicknames and retain the full provider identity on request", () => {
  const player = { shirt_number: 7, nickname: "Jay", name: "Jordan Alex Doe" };
  assert.equal(passLabel(player), "#7 Jay");
  assert.equal(passLabel(player, true), "#7 Jordan Alex Doe");
  assert.equal(passLabel({ ...player, nickname: " " }), "#7 Jordan Alex Doe");
  assert.equal(passLabel({ ...player, name: null }, true), "#7 Jay");
  assert.equal(passLabel({ shirt_number: null, name: null }), "Unnamed player");
});
