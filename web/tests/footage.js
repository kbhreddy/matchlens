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
    await page.goto("http://127.0.0.1:3000/");
    await page.getByRole("link", { name: "Footage studio" }).click();
    await button("Run synthetic demo").waitFor();
    await page
      .getByLabel("Choose footage")
      .setInputFiles({
        name: "demo.mp4",
        mimeType: "video/mp4",
        buffer: Buffer.from("placeholder"),
      });
    assert.ok(await button("Import 60 seconds").isDisabled());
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
    for (const width of [1440, 1024, 768, 390, 320]) {
      await page.setViewportSize({ width, height: 920 });
      assert.ok(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
    }
    await button("Delete preview").click();
    await button("Confirm delete").click();
    await button("Run synthetic demo").waitFor();
    assert.deepEqual(errors, []);
    console.log("Synthetic import, playback, layout and deletion passed.");
  } finally {
    await browser.close();
  }
})();
