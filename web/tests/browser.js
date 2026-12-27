// Live smoke test with the local demo database. Optional screenshots stay in reports.
const { chromium, webkit } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");

const base = process.env.BASE_URL ?? "http://127.0.0.1:3000";
const shots = "../reports/5d/";

// Synthetic analytics payloads: the demo matches are too thin to draw a network.
function passTeam(side, team_id, name, empty) {
  const players = Array.from({ length: 11 }, (_, i) => ({
    player_id: team_id * 100 + i + 1,
    nickname: i === 1 ? "Max" : null,
    name:
      i === 1
        ? "Maximiliano Alexander Featherstonehaugh"
        : side + " Player " + (i + 1),
    shirt_number: i + 1,
    position: "Midfield",
    starter: true,
    attempts: empty ? 0 : 20,
    completed: empty ? 0 : 15,
    incomplete: empty ? 0 : 5,
    unknown: 0,
    accuracy: empty ? null : 0.75,
    received: empty ? 0 : 12,
    // Players 6 and 7 share a spot; player 11 has too few located passes.
    x: empty || i === 10 ? null : [8, 30, 28, 30, 35, 60, 60, 62, 88, 92][i],
    y: empty || i === 10 ? null : [40, 8, 28, 55, 72, 40, 40, 18, 25, 58][i],
    located: i === 10 ? 2 : 20,
  }));
  const edge = (a, b, weight) => ({
    sender: team_id * 100 + a,
    recipient: team_id * 100 + b,
    weight,
  });
  const edges = empty
    ? []
    : [
        edge(2, 3, 9),
        edge(3, 2, 4),
        edge(6, 9, 6),
        edge(1, 2, 3),
        edge(11, 6, 5),
        edge(4, 7, 2),
        edge(8, 10, 1),
      ];
  const count = empty ? 0 : 220;
  return {
    team_id,
    name,
    side,
    attempts: count,
    completed: empty ? 0 : 165,
    incomplete: empty ? 0 : 55,
    unknown: 0,
    accuracy: empty ? null : 0.75,
    network_passes: empty ? 0 : 30,
    unlinked: empty ? 0 : 135,
    unmapped: 0,
    unattributed: 0,
    players,
    edges,
  };
}

async function analytics(page, button, width) {
  const match = await page.evaluate(async () => {
    const list = await (await fetch("/api/v1/matches?limit=200")).json();
    return list.items.find((m) => m.synthetic && m.has_tracking);
  });
  const { home_team: home, away_team: away } = match;
  const noScroll = async (where) =>
    assert.ok(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
      where + " scrolls sideways at " + width,
    );
  const snap = async (name) => {
    await noScroll(name);
    if (process.env.CAPTURE)
      await page.screenshot({
        path: shots + name + width + ".png",
        fullPage: true,
      });
  };
  await page.route(/\/passing(\?|$)/, (route) => {
    const query = new URL(route.request().url()).searchParams;
    if (query.get("minute_from") === "90")
      return route.fulfill({ status: 503 });
    const empty = query.get("period") === "2";
    return route.fulfill({
      json: {
        event_coverage: "partial",
        periods: [1, 2],
        max_minute: 94,
        min_located: 3,
        untimed: 0,
        teams: [
          passTeam("home", home.id, home.name, empty),
          passTeam("away", away.id, away.name, empty),
        ],
      },
    });
  });
  let id = 0;
  const event = (type, minute, team, extra) => ({
    id: ++id,
    source_index: id,
    period: minute > 45 ? 2 : 1,
    minute,
    second: 5,
    type,
    subtype: "Open Play",
    team,
    player: { id, name: "Demo Shooter " + id },
    x: 104,
    y: 36,
    shot: null,
    substitution: null,
    card: null,
    ...extra,
  });
  const shot = (minute, team, outcome, xg, extra) =>
    event("Shot", minute, team, {
      shot: { outcome, xg, on_target: null },
      ...extra,
    });
  const events = {
    Shot: [
      shot(12, home, "Goal", 0.42),
      shot(30, away, "Saved", null, { x: 96, y: 50 }),
      shot(58, away, "Off T", 0.08, { x: null, y: null }),
      shot(77, home, "Blocked", 0.11, { x: 92, y: 28 }),
    ],
    Substitution: [
      event("Substitution", 63, home, {
        substitution: { player_on: { id: 99, name: "Demo Substitute" } },
      }),
    ],
    "Foul Committed": [
      event("Foul Committed", 40, away, {
        card: { card: "Yellow Card", staff_name: null, duplicate_of: null },
      }),
    ],
  };
  await page.route(/\/events\?/, (route) => {
    const type = new URL(route.request().url()).searchParams.get("type");
    const items = events[type] ?? [];
    return route.fulfill({
      json: { items, total: items.length + (type === "Shot" ? 3 : 0) },
    });
  });

  await button("Overview").click();
  await page.getByText("Goals, cards and substitutions").waitFor();
  await page.getByText(/On: Demo Substitute/).waitFor();
  await page.getByText(/Incomplete list: 4 of 7/).waitFor();
  await page.getByRole("img", { name: /Demo Shooter 1 / }).focus();
  await page.locator(".readout", { hasText: "Demo Shooter 1 " }).waitFor();
  await snap("overview");

  await button("Stats").click();
  await page.getByRole("heading", { name: "Defending" }).waitFor();
  await snap("stats");

  await button("Players").click();
  await button("Shots").first().waitFor();
  await page.getByRole("columnheader", { name: /Passes/ }).waitFor();
  await page.locator("thead button", { hasText: "Player" }).click();
  await page.locator('th[aria-sort="ascending"]').waitFor();
  await snap("players");

  await button("Passing").click();
  // Keyboard focus scrolls the pitch on narrow screens. Park the pointer
  // outside it so hover cannot independently isolate a different player.
  await page.mouse.move(0, 0);
  const node = page.getByRole("button", {
    name: "#2 Max, 20 passes",
    exact: true,
  });
  await node.waitFor();
  assert.equal(await page.locator(".node").count(), 10);
  assert.equal(await page.locator(".edge").count(), 2); // 11 to 6 is unplaced.
  await page
    .getByText(/4 below the minimum \(10 passes\) · 1 listed below/)
    .waitFor();
  await page.getByText("Players not placed on the pitch").waitFor();
  await page.getByText(/nudged apart for display/).waitFor();
  await snap("passing");
  await node.focus();
  await page.keyboard.press("Enter");
  await page.getByRole("heading", { name: /^#2 Maximiliano/ }).waitFor();
  await page.getByText(/Most frequent partner/).waitFor();
  assert.equal(await page.locator(".edge").count(), 1);
  await page.locator(".directions").getByText("9 sent").waitFor();
  await snap("passing-selected");
  await page.keyboard.press("Escape");
  await page.getByText("Select a player to see who they pass with.").waitFor();
  await page.getByRole("slider").press("Home");
  await page.getByText("6 connections drawn").waitFor();
  assert.equal(await page.locator(".edge").count(), 6);
  await button("#2 Max").click();
  assert.equal(await page.locator(".edge.incoming").count(), 2);
  await page.locator(".directions").getByText("7 received").waitFor();
  await button("Clear selection").click();
  assert.equal(await page.locator(".edge").count(), 6);
  await button(away.name).click();
  await page.getByRole("button", { name: "#1 away Player 1", exact: true });
  await button("2nd half").click();
  await page.getByText(/No passes recorded for/).waitFor();
  await snap("passing-empty");
  await button("Reset").click();
  await node.waitFor();
  await page.getByLabel("From minute").fill("80");
  await page.getByLabel("To minute").fill("20");
  await button("Apply minutes").click();
  await page.getByText(/From not after To/).waitFor();
  await page.getByLabel("From minute").fill("90");
  await page.getByLabel("To minute").fill("95");
  await button("Apply minutes").click();
  await button("Try again").waitFor();
  assert.equal(await page.locator(".node").count(), 0);
  await button("Reset").click();
  await node.waitFor();

  // "Shots" is also a sortable column, so leave through the match tab bar.
  await page
    .getByRole("navigation", { name: "Match view" })
    .getByRole("button", { name: "Shots" })
    .click();
  await page.getByText("Shots without a recorded location").waitFor();
  await page.getByText(/Incomplete list: 4 of 7/).waitFor();
  assert.equal(await page.locator(".shot").count(), 3);
  assert.equal(await page.locator(".shot .unknown").count(), 1);
  await page.locator(".shot").first().focus();
  await page.keyboard.press("Enter");
  await page
    .getByRole("region", { name: "Selected shot" })
    .getByText("On target")
    .waitFor();
  await snap("shots");
  await button(away.name).click();
  assert.equal(await page.locator(".shot").count(), 1);

  // A fixture without imported events: tactical stays the default tab.
  await page.route("**/api/v1/matches?*", async (route) => {
    const json = await (await route.fetch()).json();
    json.items.forEach((m) => (m.event_coverage = "not_imported"));
    await route.fulfill({ json });
  });
  await page.reload();
  await page
    .getByLabel("Competition")
    .selectOption({ label: "Synthetic demo" });
  await page
    .locator(".list button")
    .filter({ has: page.getByLabel("Tracking available") })
    .first()
    .click();
  await page.getByLabel("Clip frame").waitFor();
  assert.equal(
    await button("Tactical view").getAttribute("aria-pressed"),
    "true",
  );
  await button("Passing").click();
  await page.getByText(/Passing data is unavailable/).waitFor();
  await button("Shots").click();
  await page.getByText(/Shot data is unavailable/).waitFor();
  await snap("unavailable");
  await page.unrouteAll({ behavior: "wait" });
}

(async () => {
  const browser =
    process.env.BROWSER === "webkit"
      ? await webkit.launch()
      : await chromium.launch({ channel: "chrome" });
  try {
    for (const width of [1440, 1024, 768, 390, 320]) {
      const page = await browser.newPage({ viewport: { width, height: 940 } });
      page.setDefaultTimeout(6000);
      const errors = [];
      page.on("pageerror", (e) => errors.push(e.message));
      const button = (name) => page.getByRole("button", { name, exact: true });
      await page.goto(base + "/");
      const icon = await page.request.get(base + "/favicon.ico");
      assert.equal(icon.status(), 200);
      assert.match(icon.headers()["content-type"], /image\/svg/);
      await page.locator(".list button").first().waitFor();
      if (process.env.CAPTURE) {
        fs.mkdirSync(shots, { recursive: true });
        await page.screenshot({
          path: shots + "view" + width + ".png",
          fullPage: true,
        });
      }
      await page
        .getByLabel("Competition")
        .selectOption({ label: "Synthetic demo" });
      await page
        .locator(".list button")
        .filter({ has: page.getByLabel("Tracking available") })
        .first()
        .click();
      await button("Play").click();
      await page.waitForFunction(
        () => document.querySelector("input[type=range]").valueAsNumber > 1,
      );
      await button("Pause").click();
      await page.getByLabel("Clip frame").press("End");
      await button("Replay").waitFor();
      await button("Expand pitch").click();
      await page.keyboard.press("Escape");
      await button("Expand pitch").waitFor();
      await button("Stats").click();
      await page.getByText("Pass attempts").waitFor();
      await page.getByText(/Partial coverage/).waitFor();
      await page.route("**/stats", async (route) => {
        const json = await (await route.fetch()).json();
        json.teams[0].missing_xg = 1;
        json.teams[0].passes.unknown = 1;
        await route.fulfill({ json });
      });
      await page.route("**/tracking?*", async (route) => {
        const response = await route.fetch();
        const json = await response.json();
        const frames = json.replay.frames;
        json.origin_us += 1000000;
        frames[1].gapBefore = true;
        frames.forEach(
          (frame, i) => (frame.timestampUs += i ? 9000000 : 1000000),
        );
        await route.fulfill({ json });
      });
      await button("Tactical view").click();
      await page.getByText("00:00.00", { exact: true }).waitFor();
      await button("Play").click();
      await page.getByText(/Gap before sample/).waitFor({ timeout: 1800 });
      assert.equal(await page.getByLabel("Clip frame").inputValue(), "8.04");
      await button("Play").waitFor();
      await button("Stats").click();
      await page.getByText(/Incomplete data for xG, pass outcomes/).waitFor();
      await button("Squads").click();
      await page.getByText("No squad data for this fixture.").waitFor();
      await page.unrouteAll({ behavior: "wait" });
      await analytics(page, button, width);
      await page.getByLabel("Search teams").fill("no such team");
      await button("Clear filters").click();
      assert.ok(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
      await page.route("**/api/v1/matches?*", (r) =>
        r.fulfill({ status: 503 }),
      );
      await page.reload();
      await button("Try again").waitFor();
      await page.unrouteAll();
      await button("Try again").click();
      await page.locator(".list button").first().waitFor();
      assert.deepEqual(errors, []);
      console.log(width, "passed");
      await page.close();
    }
  } finally {
    await browser.close();
  }
})();
