// Live smoke test with the local demo database. Optional screenshots stay in reports.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");

(async () => {
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    for (const width of [1440, 390, 320]) {
      const page = await browser.newPage({ viewport: { width, height: 940 } });
      page.setDefaultTimeout(6000);
      const errors = [];
      page.on("pageerror", (e) => errors.push(e.message));
      const button = (name) => page.getByRole("button", { name, exact: true });
      await page.goto("http://127.0.0.1:3000/");
      await page.locator(".list button").first().waitFor();
      if (process.env.CAPTURE) {
        await page.getByLabel("Clip frame").waitFor();
        await page.screenshot({
          path: "../reports/5c/view" + width + ".png",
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
