// Export the default, unselected player view alongside the untouched worker rows.
// node web/tests/tracking-ledger.mjs vision.json > reports/ledger.json
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
import { continuity } from "../app/footage/guides.ts";
import { badgeOpacity, steadyKits } from "../app/footage/kits.ts";
import { stabilize } from "../app/footage/stabilize.ts";

export function ledger({ frames, width, height }) {
  const size = Math.min(width, height) / 540;
  const view = continuity(frames, steadyKits(stabilize(frames)), (p, others) =>
    badgeOpacity(p, others, size),
  );
  const ids = (boxes) => boxes.map((p) => p.id);
  return {
    frames: frames.map(({ ms, pts, gap, cut, players }, i) => {
      const estimates = ids(view.estimates[i]);
      return {
        ms, pts, gap, cut, players, estimates,
        visible: [...ids(view.frames[i].players), ...estimates],
      };
    }),
  };
}

if (import.meta.url === pathToFileURL(process.argv[1]).href && process.argv[2]) {
  const data = JSON.parse(readFileSync(process.argv[2], "utf8"));
  process.stdout.write(JSON.stringify(ledger(data)));
}
