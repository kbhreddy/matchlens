// The source and the movie are generated locally. No private footage or API keys.
const assert = require("node:assert/strict");
const { chromium, webkit } = require("playwright");

async function checkFullscreen(page) {
  const player = page.locator(".vision-player");
  const button = (name) => player.getByRole("button", { name, exact: true });
  const overlay = player.locator(".vision-overlay");
  const video = player.locator(".vision-stage > video");
  assert.equal(await video.evaluate((v) => v.controls), false);

  async function checkFrame(seconds) {
    await page.waitForFunction((s) => {
      const v = document.querySelector(".vision-stage > video");
      const sample = document.querySelector(".vision-sample strong");
      return (
        v.paused &&
        !v.seeking &&
        v.currentTime === s &&
        sample?.textContent.startsWith(s * 1000 + " ms")
      );
    }, seconds);
    const tracks = overlay.locator("[data-track]");
    await tracks.first().waitFor();
    assert.equal(await tracks.locator("path").count(), 0, "No corner brackets");
    assert.equal(await tracks.locator("rect").count(), 0, "No player boxes");
    assert.equal(
      await tracks.locator("ellipse.vision-ring").count(),
      await tracks.count(),
      "One foot ring per visible player",
    );
    for (const part of [".vision-glint", ".vision-hit ellipse"])
      assert.equal(await overlay.locator(part).count(), await tracks.count(), part);
    // Compare the projected SVG corners with the picture inside any letterboxing.
    const error = await overlay.evaluate((svg) => {
      const v = svg.parentElement.querySelector("video");
      const box = v.getBoundingClientRect();
      const scale = Math.min(
        box.width / v.videoWidth,
        box.height / v.videoHeight,
      );
      const width = v.videoWidth * scale;
      const height = v.videoHeight * scale;
      const left = box.left + (box.width - width) / 2;
      const top = box.top + (box.height - height) / 2;
      const matrix = svg.getScreenCTM();
      return Math.max(
        Math.abs(matrix.e - left),
        Math.abs(matrix.f - top),
        Math.abs(matrix.a * svg.viewBox.baseVal.width - width),
        Math.abs(matrix.d * svg.viewBox.baseVal.height - height),
      );
    });
    assert.ok(error < 1, `Overlay misaligned by ${error}px at ${seconds}s`);
  }

  await button("Enter fullscreen").click();
  await button("Exit fullscreen").waitFor();
  const native = await player.evaluate((p) => document.fullscreenElement === p);
  if (!native) {
    assert.ok(
      process.env.BROWSER === "webkit" ||
        !(await page.evaluate(() => document.fullscreenEnabled)),
      "Chrome should fullscreen the whole player",
    );
    await page.locator(".vision-player.is-expanded").waitFor();
  }
  await checkFrame(5);
  assert.ok(await player.locator(".vision-ball").isVisible());
  const speed = player.getByLabel("Playback speed");
  await speed.selectOption("0.5");
  assert.equal(await video.evaluate((v) => v.playbackRate), 0.5);
  await speed.selectOption("1");
  await button("Forward 5 seconds").click();
  await checkFrame(10);
  await button("Overlay").click();
  assert.equal(await overlay.count(), 0);
  await button("Overlay").click();
  await checkFrame(10);
  await button("Back 5 seconds").click();
  await checkFrame(5);
  await button("Play").click();
  await page.waitForFunction(
    () => document.querySelector("video").currentTime > 5.1,
  );
  await button("Pause").click();
  await button("Play").waitFor();
  await player.getByRole("slider", { name: "Seek video" }).fill("5");
  await checkFrame(5);
  await button("Exit fullscreen").click();
  await button("Enter fullscreen").waitFor();
  assert.ok(await page.evaluate(() => !document.fullscreenElement));
  await checkFrame(5);

  // Exercise the phone layout even on desktop engines with fullscreen support.
  const viewport = page.viewportSize();
  await page.setViewportSize({ width: 390, height: 844 });
  await player.evaluate((p) => {
    p.requestFullscreen = async () => {
      throw new TypeError("Denied");
    };
  });
  await button("Enter fullscreen").click();
  await page.locator(".vision-player.is-expanded").waitFor();
  assert.ok(await page.evaluate(() => !document.fullscreenElement));
  await checkFrame(5);
  assert.deepEqual(await player.boundingBox(), {
    x: 0,
    y: 0,
    width: 390,
    height: 844,
  });
  await page.keyboard.press("Escape");
  await button("Enter fullscreen").waitFor();
  assert.equal(await page.locator(".vision-player.is-expanded").count(), 0);
  await player.evaluate((p) => delete p.requestFullscreen);
  await checkFrame(5);
  await page.setViewportSize(viewport);
}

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
    await page.locator("#fixture").selectOption("unverified");
    await page.getByText("Unverified", { exact: true }).waitFor();
    await page.getByLabel("I have permission to process this footage").check();
    assert.ok(await button("Upload and analyze").isEnabled());
    await page.locator("#fixture").selectOption("test-1");
    assert.ok(!(await page.locator("#rights").isChecked()));
    assert.equal(
      await page.getByText("Unverified", { exact: true }).count(),
      0,
    );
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
    await page.getByText("Clip starts at 00:00").waitFor();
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
    const ring = page.locator(".vision-overlay circle.vision-ball");
    assert.equal(await ring.getAttribute("fill"), "none");
    assert.equal(await ring.getAttribute("vector-effect"), "non-scaling-stroke");
    assert.equal(await ring.evaluate((el) => getComputedStyle(el).stroke), "rgb(255, 218, 85)");
    const raw = page.getByRole("checkbox", { name: "Show raw detections" });
    await raw.check();
    assert.equal(await page.locator(".vision-estimate").count(), 0);
    assert.equal(await page.locator(".vision-ring").count(), 0);
    assert.equal(
      await page
        .locator('rect.vision-outline[vector-effect="non-scaling-stroke"]')
        .count(),
      await page.locator(".vision-overlay [data-track]").count(),
      "Raw view keeps one measured box per player",
    );
    const measured = page.locator(".vision-overlay [data-track]").first();
    const id = await measured.getAttribute("data-track");
    await page.locator(".vision-hit rect").first().click();
    assert.equal(await page.getByLabel("Player track").inputValue(), id);
    await page.getByLabel("Player track").selectOption({ index: 0 });
    await raw.uncheck();
    assert.equal(await page.locator(".vision-select").count(), 0);
    await page.locator(".vision-hit rect").first().click();
    assert.equal(await page.locator(".vision-select").count(), 1, "Selected ring");
    await page.getByLabel("Player track").selectOption({ index: 0 });
    assert.equal(await page.locator(".vision-select").count(), 0);
    // A visible ring edge outside the player's body box must select that player.
    await page.locator(".vision-stage").scrollIntoViewIfNeeded();
    const edge = await page.evaluate(() => {
      for (const e of document.querySelectorAll(".vision-hit ellipse")) {
        const b = e.getBoundingClientRect();
        for (const [x, y] of [[b.left - 3, b.top + b.height / 2], [b.right + 3, b.top + b.height / 2], [b.left + b.width / 2, b.bottom + 3]])
          if (document.elementFromPoint(x, y) === e) return { x, y, id: e.dataset.hit };
      }
    });
    assert.ok(edge, "A ring edge is reachable");
    await page.mouse.click(edge.x, edge.y);
    assert.equal(await page.getByLabel("Player track").inputValue(), edge.id);
    await page.getByLabel("Player track").selectOption({ index: 0 });
    // Optional non-colour team letters, off by default.
    const chips = page.locator(".vision-overlay [data-pill]");
    const plain = await chips.count();
    await page.getByLabel("Team letters").check();
    await page.waitForFunction((n) => document.querySelectorAll(".vision-overlay [data-pill]").length > n, plain);
    await page.getByLabel("Team letters").uncheck();
    await page.waitForFunction((n) => document.querySelectorAll(".vision-overlay [data-pill]").length === n, plain);
    await button("Overlay").click();
    assert.equal(await page.locator(".vision-overlay").count(), 0);
    await button("Overlay").click();
    await page.getByLabel("Player track").selectOption({ index: 1 });
    await page.getByLabel("Shirt number").fill("24");
    await button("Confirm shirt").click();
    await page.getByText(/Confirmed #24/).waitFor();
    await button("Clear review").click();
    await checkFullscreen(page);
    await checkLayout();
    await button("Delete preview").click();
    await button("Confirm delete").click();
    await button("Run synthetic demo").waitFor();
    assert.deepEqual(errors, []);
    console.log(
      "Synthetic import, analysis, shirt review, fullscreen playback, layout and deletion passed.",
    );
  } finally {
    await browser.close();
  }
})();
