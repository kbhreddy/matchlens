// Strict browser flow: node tests/strict.js, with both local services running.
// Uses the synthetic demo. CLIP=<permitted local file> uploads that instead and
// SHOTS=<folder> saves desktop and phone screenshots. Exit 1 on any failure.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const { chromium } = require("playwright");
const { classify } = require("./media-policy.js");
const base = process.env.BASE_URL ?? "http://127.0.0.1:3000";

function watchMedia() {
  const state = (window.__media = {});
  for (const type of ["loadedmetadata", "timeupdate", "seeked", "error"])
    document.addEventListener(type, ({ target: v }) => {
      if (!(v instanceof HTMLMediaElement) || !v.currentSrc) return;
      const s = (state[v.currentSrc] ??= { metadata: false, error: null, played: false, seeked: false });
      if (type === "loadedmetadata") s.metadata = Number.isFinite(v.duration);
      if (type === "timeupdate" && !v.paused && v.currentTime > 0) s.played = true;
      if (type === "seeked") s.seeked = true;
      if (type === "error") s.error = v.error?.code ?? 0;
    }, true);
}

(async () => {
  const browser = await chromium.launch({ channel: "chrome" });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  await page.addInitScript(watchMedia);
  const problems = [], requests = new Map(), records = [];
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Network.enable");
  let zero;
  const ms = (t) => Math.round((t - (zero ??= t)) * 1000);
  cdp.on("Network.requestWillBeSent", (e) => {
    const h = e.request.headers;
    const r = { url: e.request.url, type: e.type, range: h.Range ?? h.range, status: 0,
      sentMs: ms(e.timestamp), endMs: 0, lastMs: ms(e.timestamp), received: 0, size: 0,
      errorText: "", canceled: false };
    requests.set(e.requestId, r);
    records.push(r);
  });
  cdp.on("Network.responseReceived", (e) => {
    const r = requests.get(e.requestId);
    if (!r) return;
    r.type = e.type;
    r.status = e.response.status;
    const h = e.response.headers;
    r.size = Number((h["content-range"] ?? h["Content-Range"] ?? "").split("/")[1] ?? 0);
  });
  cdp.on("Network.dataReceived", (e) => {
    const r = requests.get(e.requestId);
    if (r) Object.assign(r, { received: r.received + e.dataLength, lastMs: ms(e.timestamp) });
  });
  cdp.on("Network.loadingFailed", (e) => {
    const r = requests.get(e.requestId);
    if (!r) return problems.push("unmatched request failure " + e.errorText);
    Object.assign(r, { errorText: e.errorText, canceled: e.canceled === true,
      endMs: ms(e.timestamp), idleMs: ms(e.timestamp) - r.lastMs });
  });
  page.on("pageerror", (e) => problems.push("pageerror " + e.message));
  page.on("console", (m) => m.type() === "error" && problems.push("console " + m.text()));
  page.on("response", (r) => r.status() >= 400 && problems.push("http " + r.status() + " " + r.url()));
  let media = {};
  const step = (s) => console.log(s);
  try {
    await page.goto(base + "/footage");
    const demo = page.getByRole("button", { name: "Run synthetic demo" });
    await demo.waitFor();
    if (process.env.CLIP) {
      await page.getByLabel("Choose footage").setInputFiles(process.env.CLIP);
      await page.locator("#fixture").selectOption("unverified");
      await page.locator("#rights").check();
      // preload="metadata" promises dimensions and duration only. A timeout fails the run.
      await page.waitForFunction(() => {
        const v = document.querySelector(".clip-original");
        return v?.readyState >= 1 && Number.isFinite(v.duration) && !v.error;
      }, null, { timeout: 30000 });
      await page.getByRole("button", { name: "Upload and analyze" }).click();
    } else await demo.click();
    // Uploads analyze by themselves. The demo waits to be asked.
    const analyze = page.getByRole("button", { name: "Analyze footage" });
    const coverage = page.locator(".vision-coverage");
    await analyze.or(coverage).first().waitFor({ timeout: 120000 });
    if (await analyze.isVisible()) await analyze.click();
    await coverage.waitFor({ timeout: 420000 });
    step("analyzed");
    const video = page.locator(".vision-stage video");
    const time = () => video.evaluate((v) => v.currentTime);
    const button = (name) => page.getByRole("button", { name, exact: true }).first();
    await button("Play").click();
    await page.waitForFunction(() => document.querySelector(".vision-stage video").currentTime > 2);
    await button("Pause").click();
    const before = await time();
    for (const [name, ok] of [["Forward 5 seconds", (t) => t > before + 4],
      ["Back 5 seconds", (t) => t < before + 1]]) {
      await button(name).click();
      await page.waitForFunction(() => !document.querySelector(".vision-stage video").seeking);
      assert.ok(ok(await time()), name);
    }
    await page.getByLabel("Playback speed").selectOption("1");
    await button("Overlay").click();
    assert.equal(await page.locator(".vision-overlay [data-track]").count(), 0);
    await button("Overlay").click();
    const raw = page.getByLabel("Show raw detections");
    await raw.check();
    await raw.uncheck();
    for (const [name, width, height] of [["desktop", 1440, 900], ["phone", 390, 844]]) {
      await page.setViewportSize({ width, height });
      await video.evaluate((v) => (v.currentTime = Math.min(11.605, v.duration / 2)));
      await page.waitForFunction(() => !document.querySelector(".vision-stage video").seeking);
      await page.locator(".vision-overlay [data-track]").first().waitFor();
      await page.locator(".vision-stage").scrollIntoViewIfNeeded();
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), name);
      if (process.env.SHOTS) {
        fs.mkdirSync(process.env.SHOTS, { recursive: true });
        await page.screenshot({ path: process.env.SHOTS + "/" + name + ".png" });
      }
    }
    await page.setViewportSize({ width: 1440, height: 900 });
    await button("Enter fullscreen").click();
    await page.waitForFunction(() => document.fullscreenElement);
    await button("Exit fullscreen").click();
    step("controls ok");
    media = await page.evaluate(() => window.__media);
  } catch (e) {
    problems.push("flow " + e.message.slice(0, 300));
    media = await page.evaluate(() => window.__media).catch(() => ({}));
  }
  const result = classify(records, media);
  const show = (r) => [r.pattern ?? "UNEXPECTED", r.type, r.range ?? "no-range", r.status,
    r.errorText, "age " + (r.endMs - r.sentMs), "idle " + r.idleMs,
    r.received + "/" + r.size, r.url.slice(0, 70)].join(" | ");
  console.log("requests " + records.length + ", raw failed " + result.failed +
    ", expected " + result.expected.length + ", unexpected " + result.unexpected.length);
  for (const r of [...result.expected, ...result.unexpected]) console.log(show(r));
  console.log(problems.join("\n") || "no other problems");
  if (problems.length || result.unexpected.length) process.exitCode = 1;
  await browser.close();
})();
