// How long the strict flow waits for an analysis to appear.
async function waitForAnalysis({ analyze, coverage, upload }) {
  // Uploads analyze by themselves, so one deadline covers the whole run. The
  // button only returns when that run fails, and pressing it would hide this.
  if (upload) return coverage.waitFor({ timeout: 420000 });
  // The demo waits to be asked.
  await analyze.or(coverage).first().waitFor({ timeout: 120000 });
  if (await analyze.isVisible()) await analyze.click();
  await coverage.waitFor({ timeout: 420000 });
}

module.exports = { waitForAnalysis };
