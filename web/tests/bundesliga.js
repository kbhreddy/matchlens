// Optional local-only acceptance test. No real data needed in hosted CI.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
(async () => {
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    const page = await browser.newPage({
      viewport: { width: 1440, height: 1110 },
    });
    page.setDefaultTimeout(8000);
    const btn = (name) => page.getByRole("button", { name, exact: true });
    const frame = page.getByLabel("Clip frame");
    const at = async (t) =>
      page.waitForFunction(
        (t) =>
          Math.abs(document.querySelector(".scrub input")?.valueAsNumber - t) <
          0.001,
        t,
      );
    const seek = async (t) => {
      await frame.evaluate((el, t) => {
        Object.getOwnPropertyDescriptor(
          HTMLInputElement.prototype,
          "value",
        ).set.call(el, t);
        el.dispatchEvent(new Event("input", { bubbles: true }));
      }, t);
      await at(t);
    };
    const snap = async (file) =>
      page.screenshot({
        path: "../reports/5c/" + file + ".png",
        fullPage: false,
      });
    await page.goto("http://127.0.0.1:3000/#studio");
    await btn("Exit expanded view").waitFor();
    await page.locator(".marker").first().waitFor();
    assert.equal(await page.locator(".marker").count(), 22);
    assert.equal(
      await page.locator(".actions button").first().isDisabled(),
      true,
    );
    await page
      .locator(".actions button")
      .filter({ hasText: "Throw-in" })
      .click();
    await at(21.16);
    await btn("Next frame").click();
    await at(21.2);
    await snap("studio");
    await page.setViewportSize({ width: 390, height: 1240 });
    await snap("phone");
    assert.ok(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    await page.setViewportSize({ width: 1440, height: 1110 });
    await seek(29.96);
    await btn("Next frame").click();
    await at(30);
    await btn("Previous frame").click();
    await at(29.96);
    await page.getByPlaceholder("mm:ss").fill("15:00");
    await btn("Jump to time").click();
    await at(900);
    await page.locator(".actions button").filter({ hasText: "Corner" }).click();
    await at(904);
    await page.locator(".signal button").click();
    await at(905);
    await btn("H2").click();
    await page
      .locator(".segments button[aria-pressed=true]")
      .filter({ hasText: "H2" })
      .waitFor();
    await seek(2046.64);
    const labels = page.locator(".marker text");
    assert.equal(await labels.count(), 22);
    assert.ok(
      (await labels.allTextContents()).every((shirt) => /^\d+$/.test(shirt)),
    );
    await snap("crowd");
    await btn("Numbers").click();
    assert.equal(await labels.count(), 0);
    await btn("Numbers").click();
    assert.equal(await labels.count(), 22);
    await seek(2100);
    await page.getByText(/Play stopped/).waitFor();
    await page.locator(".signal button").click();
    await at(2104);
    const anchors = () =>
      page
        .locator(".marker")
        .evaluateAll((nodes) =>
          nodes.map((node) => node.getAttribute("transform")),
        );
    const start = await anchors();
    await page.getByLabel("Speed", { exact: true }).selectOption("0.25");
    await btn("Play").click();
    const result = await page.evaluate(async () => {
      const samples = new Set(),
        positions = new Set(),
        balls = new Set(),
        counts = new Set();
      for (let i = 0; i < 24; i++) {
        await new Promise((resolve) => requestAnimationFrame(resolve));
        samples.add(document.querySelector(".scrub input").value);
        positions.add(
          Array.from(document.querySelectorAll(".marker"), (n) =>
            n.getAttribute("transform"),
          ).join(),
        );
        balls.add(
          document
            .querySelector(".pitch svg > g:last-child")
            .getAttribute("transform"),
        );
        counts.add(document.querySelectorAll(".marker text").length);
      }
      return [samples.size, positions.size, balls.size, [...counts]];
    });
    await btn("Pause").click();
    console.log(
      "Sample times / marker poses / ball poses / jersey counts",
      result,
    );
    assert.deepEqual(result[3], [22]);
    assert.ok(result[1] > result[0] && result[2] > result[0]);
    await seek(2104);
    assert.deepEqual(await anchors(), start);
    await page
      .locator(".actions button")
      .filter({ hasText: "Penalty goal" })
      .click();
    await at(2104.6);
    await frame.press("End");
    await btn("Replay").waitFor();
    console.log(
      "Passed both halves, end, sample steps, event alignment and restarts",
    );
  } finally {
    await browser.close();
  }
})();
