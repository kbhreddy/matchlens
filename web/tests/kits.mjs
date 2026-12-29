import assert from "node:assert/strict";
import test from "node:test";
import { legend, marker } from "../app/footage/kits.ts";
const fixture = { home: "Manchester United", away: "Nottingham Forest" };
const palette = { A: "#83bbef", B: "#c23238" };
const tiles = { MUN: "#bb1424", NFO: "#8cb8d8" };
test("team labels require a unique shirt match and verified fixture", () => {
  const kits = legend(fixture, palette, tiles);
  assert.equal(kits.A.label, "NFO");
  assert.equal(kits.B.label, "MUN");
  assert.equal(marker({ team: "B", color: "#ef8812" }, kits), "#ef8812");
  assert.equal(marker({ team: "A" }, kits), palette.A);
  assert.equal(
    legend(fixture, palette, { XYZ: tiles.MUN, NFO: tiles.NFO }).A.label,
    "Kit A",
  );
  assert.equal(
    legend(fixture, palette, { MUN: "#cc2222", NFO: "#bb3333" }).B.label,
    "Kit B",
  );
  assert.equal(legend(fixture, {}, tiles).A.color, undefined);
  assert.equal(marker({ team: null }, kits), undefined);
});
test("away kits, conflicts and ambiguous team initials fall back safely", () => {
  const club = { ...fixture, shirts: { home: palette.B, away: palette.A } };
  assert.equal(legend(club, palette).A.label, "Away");
  assert.equal(
    legend(club, palette, { MUN: palette.A, NFO: palette.B }).A.label,
    "Kit A",
  );
  assert.equal(
    legend({ home: "Rose City", away: "Rose Town" }, palette, {
      ROS: "#cc1122",
      RSC: "#2277ee",
    }).B.label,
    "Kit B",
  );
  assert.equal(
    legend(fixture, { A: palette.B, B: palette.A }, tiles).A.label,
    "MUN",
  );
  assert.equal(
    legend(fixture, palette, { HUN: tiles.MUN, NFO: tiles.NFO }).A.label,
    "Kit A",
  );
});

test("weak reads stay stable between agreeing swatches but cuts, opposing evidence and gaps reset", async () => {
  const { steadyKits } = await import("../app/footage/kits.ts");
  const make = (team, i) => ({
    ms: i * 30,
    players: [{ id: 1, team, x: 10, y: 12, h: 40, w: 20 }],
  });
  const raw = ["B", "B", null, "B", "B"].map(make);
  assert.equal(steadyKits(raw)[2].players[0].team, "B");
  assert.equal(raw[2].players[0].team, null);
  for (const edge of [
    { cut: true },
    { gap: true },
    { players: [] },
    make("A", 3),
  ]) {
    const mixed = raw.map((f, i) => (i === 3 ? { ...f, ...edge } : f));
    assert.equal(steadyKits(mixed)[2].players[0].team, null);
  }
});
test("badges remain readable for both ends of the luminance scale", async () => {
  const { ink } = await import("../app/footage/kits.ts");
  assert.equal(ink("#150812"), "#fff");
  assert.equal(ink("#fffbfe"), "#000");
});
test("dominant alternative stays distinct on a continuous shirt track", async () => {
  const { steadyKits } = await import("../app/footage/kits.ts");
  const frames = Array.from({ length: 14 }, (_, i) => ({
    ms: i * 30,
    players: [
      {
        id: 3,
        team: "B",
        x: 10,
        y: 12,
        h: 40,
        w: 20,
        color: i > 3 ? "#df7430" : undefined,
      },
    ],
  }));
  const stable = steadyKits(frames);
  assert.ok(stable.every((f) => f.players[0].color === "#df7430"));
  assert.equal(frames[0].players[0].color, undefined);
  frames[4].cut = true;
  assert.equal(steadyKits(frames)[0].players[0].color, undefined);
});
test("a clear score tile can restore a washed-out shirt without changing the colour family", () => {
  const kits = legend(
    fixture,
    { A: "#7d94be", B: "#9d584b" },
    { MUN: "#a5323f", NFO: "#687b9d" },
  );
  assert.equal(kits.B.color, "#a5323f");
  assert.equal(kits.A.color, "#7d94be");
});
test("inferred swatches do not vote or cross contradictory evidence", async () => {
  const { steadyKits } = await import("../app/footage/kits.ts");
  const row = (s, i) => ({
    ms: i * 30,
    players: [
      {
        id: 3,
        x: 20,
        y: 22,
        h: 40,
        w: 20,
        team: s === "o" ? "B" : s,
        color: s === "o" ? "#ec9702" : undefined,
      },
    ],
  });
  assert.equal(
    steadyKits(["B", "B", "o", "B", "o", "B", "o"].map(row))[0].players[0]
      .color,
    undefined,
  );
  assert.equal(
    steadyKits(["o", "o", "o", "o", "o", null, "A"].map(row))[6].players[0]
      .color,
    undefined,
  );
});
test("let a shirt stay visible when another player's badge would cover it", async () => {
  const { badgeOpacity } = await import("../app/footage/kits.ts");
  const p = { x: 22, y: 65, w: 16, h: 30, id: 1 };
  const q = { x: 22, y: 36, w: 16, h: 30, id: 2 };
  assert.equal(badgeOpacity(p, [p, q], 1), 0);
  assert.equal(badgeOpacity(p, [p, { ...q, x: 150 }], 1), 1);
  const fade = badgeOpacity(p, [p, { ...q, x: 50 }], 1);
  assert.ok(fade > 0 && fade < 1);
});

test("a sudden team reading after another shirt needs corroboration", async () => {
  const { steadyKits } = await import("../app/footage/kits.ts");
  const alt = { color: "#ebe053", team: null },
    red = { team: "B" };
  const frames = [
    alt,
    alt,
    { ...alt, color: "#d5cb48" },
    red,
    { team: null },
    red,
    red,
  ].map((p, i) => ({
    ms: i * 30,
    players: [{ ...p, id: 5, x: 6, y: 10, w: 12, h: 30 }],
  }));
  const stable = steadyKits(frames);
  assert.equal(stable[2].players[0].color, alt.color);
  assert.equal(stable[3].players[0].team, null);
  assert.equal(stable[4].players[0].team, null);
  assert.equal(stable[5].players[0].team, null);
  assert.equal(stable[6].players[0].team, "B");
  assert.equal(frames[3].players[0].team, "B");
  frames[3].cut = true;
  assert.equal(steadyKits(frames)[3].players[0].team, "B");
});

test("an official crossing cannot recolour a player's earlier run", async () => {
  const { steadyKits } = await import("../app/footage/kits.ts");
  const frames = Array.from({ length: 45 }, (_, i) => ({
    ms: i * 30,
    players: [
      {
        id: 4,
        x: i,
        y: 10,
        h: 50,
        w: 18,
        team: i < 9 ? "A" : null,
        color: i >= 13 ? "#efee13" : undefined,
      },
    ],
  }));
  const stable = steadyKits(frames);
  assert.equal(stable[5].players[0].color, undefined);
  assert.equal(stable[5].players[0].team, "A");
  assert.equal(stable[18].players[0].color, "#efee13");
});

const sourced = {
  A: { color: "#cc2233", label: "MUN" },
  B: { color: "#88bbee", label: "NFO" },
  source: "Scoreboard",
};
const person = (id, patch = {}) => ({
  id,
  x: 100 * id,
  y: 100,
  w: 20,
  h: 50,
  team: "A",
  ...patch,
});
const vote = (role, color = null) => ({ team: null, color, role });
const view = { width: 1280, unit: 1, compact: false };

test("officials are neutral on every track while other distinct shirts keep their colour", async () => {
  const { officialShirts } = await import("../app/footage/kits.ts");
  const yellow = "#d6e55a",
    orange = "#cd7b59";
  const officials = officialShirts([
    { players: [{ color: yellow, consensus: vote("official", yellow) }] },
  ]);
  const kits = { ...sourced, officials };
  assert.equal(marker({ team: null, color: yellow }, kits), undefined);
  assert.equal(marker({ team: null, color: orange }, kits), orange);
  assert.equal(
    marker(
      { team: null, color: yellow, consensus: vote("goalkeeper", yellow) },
      kits,
    ),
    yellow,
  );
});

test("every player is labelled, and unsupported identities read as unknown", async () => {
  const { pills } = await import("../app/footage/kits.ts");
  const players = [
    person(1),
    person(2, { team: null }),
    person(3, {
      team: null,
      color: "#cd7b59",
      consensus: vote("goalkeeper", "#cd7b59"),
    }),
    person(4, { team: null, consensus: vote("official") }),
    person(5, { team: null, color: "#212524", consensus: vote("unknown") }),
  ];
  const text = (options, kits = sourced) =>
    pills(players, kits, options)
      .map((p) => [p.id, p.text])
      .sort((a, b) => a[0] - b[0]);
  const all = [
    [1, "MUN"],
    [2, "?"],
    [3, "GK"],
    [4, "REF"],
    [5, "?"],
  ];
  assert.deepEqual(text(view), all);
  assert.deepEqual(text({ ...view, compact: true }), all);
  assert.deepEqual(
    text({
      ...view,
      selected: 2,
      shirt: (id) => (id === 1 ? 9 : undefined),
    }).slice(0, 2),
    [
      [1, "#9"],
      [2, "T2"],
    ],
  );
  // Without a verified fixture the kit group shows, never a club code.
  assert.deepEqual(text(view, { ...sourced, source: undefined })[0], [1, "A"]);
});

test("crowded labels stack instead of hiding", async () => {
  const { pills } = await import("../app/footage/kits.ts");
  const crowd = [0, 4, 8, 12].map((dx, i) => person(i + 1, { x: 100 + dx }));
  for (const compact of [false, true]) {
    const list = pills(crowd, sourced, { ...view, compact });
    assert.equal(list.length, 4);
    for (const a of list)
      for (const b of list)
        if (a.id < b.id)
          assert.ok(
            a.x + a.w <= b.x ||
              b.x + b.w <= a.x ||
              a.y + a.h <= b.y ||
              b.y + b.h <= a.y,
            `labels ${a.id} and ${b.id} overlap`,
          );
  }
});

test("a crowded label stays within one row of its player", async () => {
  const { pills } = await import("../app/footage/kits.ts");
  const crowd = [0, 4, 8, 12].map((dx, i) => person(i + 1, { x: 100 + dx }));
  for (const l of pills(crowd, sourced, view)) {
    const p = crowd.find((q) => q.id === l.id);
    assert.ok(p.y - l.y <= 2 * l.h + 4 * view.unit, `label ${l.id} floats`);
  }
});

test("a label holds its spot instead of hopping", async () => {
  const { holdSpots, pills } = await import("../app/footage/kits.ts");
  // A neighbour crosses in and out of player 2's label space every frame.
  const frame = (i, gap) => ({
    ms: i * 40,
    cut: false,
    gap: false,
    players: [person(1), person(2, { x: 100 + gap })],
  });
  const gaps = [200, 4, 40, 4, 40, 4, 40, ...Array(20).fill(200)];
  const frames = gaps.map((gap, i) => frame(i, gap));
  const held = holdSpots(frames, sourced, view);
  const spots = frames.map(
    (f) =>
      pills(f.players, sourced, { ...view, prefer: held.get(f.ms) }).find(
        (l) => l.id === 2,
      ).spot,
  );
  assert.equal(spots[0], 0);
  // Moves once when blocked, then stays put while the crowd flickers.
  assert.equal(new Set(spots.slice(1, 8)).size, 1);
  assert.notEqual(spots[1], 0);
  // Returns above only after the space has stayed free for a while.
  assert.equal(spots[8], spots[1]);
  assert.equal(spots.at(-1), 0);
});

test("a held label starts again after a cut", async () => {
  const { holdSpots } = await import("../app/footage/kits.ts");
  const crowd = [person(1), person(2, { x: 104 })];
  const frames = [
    { ms: 0, cut: false, gap: false, players: crowd },
    { ms: 40, cut: true, gap: false, players: crowd },
  ];
  assert.equal(holdSpots(frames, sourced, view).get(40).size, 0);
});

test("pills keep a constant screen size and stay inside the picture", async () => {
  const { pills } = await import("../app/footage/kits.ts");
  const [small] = pills([person(1)], sourced, view);
  const [large] = pills([person(1)], sourced, { ...view, unit: 2 });
  assert.equal(large.h, 2 * small.h);
  const [edge] = pills([person(1, { x: 0, y: 2 })], sourced, view);
  assert.equal(edge.x, 0);
  assert.equal(edge.y > 52, true);
});

test("semantic outlines stay distinct even with dark or identical shirt samples", async () => {
  const { overlayColor, OVERLAY } = await import("../app/footage/kits.ts");
  assert.equal(new Set(Object.values(OVERLAY)).size, 4);
  const dark = { A: { label: "A", color: "#101010" }, B: { label: "B", color: "#101010" } };
  assert.equal(marker({ team: "A" }, dark), marker({ team: "B" }, dark));
  assert.equal(overlayColor({ team: "A" }), OVERLAY.A);
  assert.equal(overlayColor({ team: "B" }), OVERLAY.B);
  assert.equal(overlayColor({ team: null, color: "#ff9900" }), OVERLAY.neutral);
  for (const role of ["unknown", "official", "goalkeeper"]) {
    const p = { team: "A", consensus: { team: null, color: null, role } };
    assert.equal(overlayColor(p), role === "goalkeeper" ? OVERLAY.keeper : OVERLAY.neutral);
  }
});
