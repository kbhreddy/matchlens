// The source and the movie are generated locally. No private footage or API keys.
const assert = require("node:assert/strict");
const { chromium, webkit } = require("playwright");
(async () => {
  const browser =
    process.env.BROWSER === "webkit"
      ? await webkit.launch()
      : await chromium.launch({ channel: "chrome" });
  try {
    const page = await browser.newPage();
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    const button = (name) => page.getByRole("button", { name, exact: true });
    async function checkLayout() {
      for (const width of [1440, 1024, 768, 390, 320]) {
        await page.setViewportSize({ width, height: 920 });
        assert.ok(
          await page.evaluate(
            () => document.documentElement.scrollWidth <= innerWidth,
          ),
        );
      }
      await page.setViewportSize({ width: 1440, height: 920 });
    }
    // Stub both boundaries for this selection test. No fixture or clip is submitted.
    await page.route("**/api/footage/catalogue", (route) =>
      route.fulfill({
        json: {
          fixtures: [
            {
              key: "test-1",
              home: "Northbank",
              away: "Harbour",
              date: "2026-01-01",
              league: "Synthetic test",
              season: "2025/26",
              source: "Test",
            },
          ],
          provider: false,
          demo: true,
          analysis: true,
        },
      }),
    );
    const uploads = [];
    let busy = true;
    await page.route("**/api/footage/preflight?*", (route) => {
      assert.equal(route.request().postData(), null);
      return route.fulfill(
        busy
          ? { status: 409, json: { error: "Test busy" } }
          : { json: { available: true } },
      );
    });
    await page.route("**/api/footage/jobs?*", (route) => {
      uploads.push(route.request());
      return route.fulfill({ status: 422, json: { error: "Test rejection" } });
    });
    await page.goto("http://127.0.0.1:3000/");
    await page.getByRole("link", { name: "Footage studio" }).click();
    await button("Run synthetic demo").waitFor();
    assert.equal(await page.title(), "MatchLens · Footage studio");
    await page.getByLabel("Choose footage").setInputFiles({
      name: "demo.mp4",
      mimeType: "video/mp4",
      buffer: Buffer.from("placeholder"),
    });
    await page.getByLabel("Selected footage").waitFor({ state: "attached" });
    assert.ok(await button("Upload and analyze").isDisabled());
    await page.locator("#fixture").selectOption("test-1");
    assert.ok(await button("Upload and analyze").isDisabled());
    await page.locator("#rights").check();
    await page.locator("#start").fill("2");
    assert.ok(await button("Upload and analyze").isDisabled());
    await page.locator("#rights").check();
    await checkLayout();
    await button("Upload and analyze").press("Enter");
    await page.getByText("Test busy").waitFor();
    assert.equal(uploads.length, 0);
    assert.ok(
      await button("Upload and analyze").evaluate(
        (x) => document.activeElement === x,
      ),
    );
    busy = false;
    await button("Upload and analyze").click();
    await page.getByText("Test rejection").waitFor();
    await page.locator("#analyze").uncheck();
    await button("Upload preview").click();
    await page.getByText("Test rejection").waitFor();
    assert.equal(uploads.length, 2);
    assert.deepEqual(
      Object.fromEntries(new URL(uploads[0].url()).searchParams),
      {
        fixture: "test-1",
        start: "2",
        rights: "1",
        analyze: "1",
      },
    );
    assert.equal(uploads[0].headers()["x-matchlens"], "1");
    // WebKit omits local file bodies in intercepted requests.
    assert.equal(
      uploads[0].headers()["content-type"],
      "application/octet-stream",
    );
    assert.equal(new URL(uploads[1].url()).searchParams.has("analyze"), false);
    await page.unrouteAll();
    await page.reload();
    await button("Run synthetic demo").click();
    await page.getByRole("progressbar").waitFor();
    assert.equal(await page.locator('[role="status"] progress').count(), 0);
    await page
      .getByRole("heading", { name: "Decode report" })
      .waitFor({ timeout: 90000 });
    await page.waitForFunction(
      () => document.querySelector("video")?.readyState >= 2,
    );
    const v = page.locator("video");
    assert.ok(await v.evaluate((x) => x === document.activeElement));
    assert.equal(await v.evaluate((x) => x.duration), 60);
    await button("Forward 5 seconds").click();
    await page.waitForFunction(
      () => document.querySelector("video").currentTime === 5,
    );
    await button("Analyze footage").click();
    await button("Cancel analysis").click();
    await button("Analyze footage").click();
    await page.waitForFunction(
      () =>
        document
          .querySelector(".vision-sample")
          ?.textContent.includes("5000 ms"),
      null,
      { timeout: 120000 },
    );
    assert.ok((await page.locator(".vision-map [data-track]").count()) >= 20);
    await page.getByRole("heading", { name: "Frame coverage" }).waitFor();
    assert.equal(await page.locator(".vision-overlay .vision-ball").count(), 1);
    await button("Overlay").click();
    assert.equal(await page.locator(".vision-overlay").count(), 0);
    await button("Overlay").click();
    await page.getByLabel("Player track").selectOption({ index: 1 });
    await page.getByLabel("Shirt number").fill("24");
    await button("Confirm shirt").click();
    await page.getByText(/Confirmed #24/).waitFor();
    await button("Clear review").click();
    await checkLayout();
    await button("Delete preview").click();
    await button("Confirm delete").click();
    await button("Run synthetic demo").waitFor();
    assert.deepEqual(errors, []);
    console.log(
      "Synthetic import, analysis, shirt review, layout and deletion passed.",
    );
  } finally {
    await browser.close();
  }
})();
