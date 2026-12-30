// Which failed requests are Chrome managing its own media buffer. Everything
// else is a failure. Both patterns were reproduced with no MatchLens code.
const PREVIEW = /\/api\/footage\/jobs\/[a-f0-9]{32}\/preview$/;
const start = (r) => Number(/^bytes=(\d+)-/.exec(r.range ?? "")?.[1] ?? NaN);

function pattern(r, later, state) {
  if (r.type !== "Media" || r.errorText !== "net::ERR_ABORTED" || r.canceled !== true)
    return null;
  if (r.status !== 206 || !state?.metadata || state.error != null) return null;
  // Chrome sends the replacement as it cancels, so only a neighbour in time counts.
  const replaced = later.some(
    (n) => n.url === r.url && n.type === "Media" && n.status === 206 && !n.errorText &&
      start(n) > 0 && Math.abs(n.sentMs - r.endMs) <= 100,
  );
  // Chrome leaves the first read of a local file to jump to its index.
  if (r.url.startsWith("blob:")) return start(r) === 0 && replaced ? "index-jump" : null;
  // Chrome drops a download it has paused: after 15 s, or when a seek replaces it.
  if (!PREVIEW.test(r.url) || !state.played || !state.seeked) return null;
  const paused = r.idleMs >= 1000 && Number.isInteger(r.size) && r.size > 0 &&
    r.received > 0 && r.received < r.size - start(r);
  return paused && (r.endMs - r.sentMs >= 14500 || replaced) ? "paused-download" : null;
}

// `records` holds one entry per request; `media` holds element state by URL.
function classify(records, media) {
  const expected = [], unexpected = [], used = new Set();
  const failed = records.filter((r) => r.errorText);
  for (const r of failed) {
    const name = pattern(r, records.filter((n) => n !== r), media[r.url]);
    // One per resource: a repeating cancellation is a new behaviour to look at.
    if (name && !used.has(r.url)) {
      used.add(r.url);
      expected.push({ ...r, pattern: name });
    } else unexpected.push(r);
  }
  return { failed: failed.length, expected, unexpected };
}

module.exports = { classify };
