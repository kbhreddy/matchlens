import type { Detection, Frame } from "./vision";

// A dashed, non-interactive guide is never a track, a pitch point, or an
// input to shirt review. Require two stable observations on each side.
type Guide = Pick<
  Detection,
  "id" | "x" | "y" | "w" | "h" | "team" | "color" | "opacity" | "badge" | "consensus" | "recovered" | "association_id"
>;
export function guides(frames: Frame[]): Guide[][] {
  const result = frames.map(() => [] as Guide[]);
  const last = new Map<number, number>();
  for (let i = 0; i < frames.length; i++) {
    const f = frames[i];
    if (
      f.cut ||
      f.gap ||
      (i && (f.ms <= frames[i - 1].ms || f.ms - frames[i - 1].ms > 150))
    )
      last.clear();
    for (const p of f.players) {
      const j = last.get(p.id);
      last.set(p.id, i);
      if (j === undefined || j === 0 || j === i - 1 || i + 1 >= frames.length)
        continue;
      const a = frames[j],
        b = frames[i + 1],
        dt = f.ms - a.ms;
      if (
        dt > 180 ||
        dt <= 0 ||
        a.cut ||
        a.gap ||
        b.cut ||
        b.gap ||
        a.ms - frames[j - 1].ms > 100 ||
        b.ms - f.ms > 100
      )
        continue;
      const l = a.players.find((t) => t.id === p.id)!;
      const before = frames[j - 1].players.find((t) => t.id === p.id);
      const after = b.players.find((t) => t.id === p.id);
      if (!before || !after) continue;
      const neutral = !p.team && !p.color;
      if (neutral && dt > 100) continue;
      if (
        [before, after, l, p].some(
          (t) => t.team !== p.team || t.color !== p.color || t.score < 0.28,
        )
      )
        continue;
      function stable(a: Detection, b: Detection) {
        const h = Math.min(a.h, b.h);
        return (
          Math.max(a.h, b.h) <= 1.25 * h &&
          Math.hypot(a.x - b.x, a.y - b.y) <= h * 0.68
        );
      }
      if (
        !stable(before, l) ||
        !stable(p, after) ||
        frames[j - 1].ms >= a.ms ||
        b.ms <= f.ms
      )
        continue;
      // Small, distant figures often score just above the detector floor.
      // Accept weaker scores only with longer, uninterrupted shirt support.
      if (neutral || [before, after, l, p].some((t) => t.score < 0.4)) {
        function supported(edge: number, step: number) {
          let last = frames[edge].players.find((t) => t.id === p.id)!;
          for (let offset = 1; offset <= 2; offset++) {
            const index = edge + step * offset;
            const boundary = frames[Math.max(index, index - step)];
            const sample = frames[index]?.players.find((t) => t.id === p.id);
            if (
              !sample ||
              boundary.cut ||
              boundary.gap ||
              sample.team !== p.team ||
              sample.color !== p.color ||
              sample.score < 0.28 ||
              !stable(last, sample) ||
              boundary.ms <= frames[Math.max(index, index - step) - 1].ms ||
              Math.abs(frames[index].ms - frames[edge].ms) > 160
            )
              return false;
            last = sample;
          }
          return true;
        }
        if (!supported(j, -1) || !supported(i, 1)) continue;
      }
      const scale = Math.min(l.h, p.h);
      if (
        Math.max(l.h, p.h) > 1.25 * scale ||
        Math.hypot(l.x - p.x, l.y - p.y) > scale * 0.68
      )
        continue;
      // Longer bridges also need a consistent travel direction. An abrupt
      // reversal could be another person entering the same area.
      if (dt > 100 || neutral) {
        const dx = (p.x - l.x) / dt,
          dy = (p.y - l.y) / dt;
        const error = (q: Detection, edge: Detection, elapsed: number) =>
          Math.hypot(q.x - edge.x - dx * elapsed, q.y - edge.y - dy * elapsed);
        if (
          error(before, l, frames[j - 1].ms - a.ms) > scale * 0.25 ||
          error(after, p, b.ms - f.ms) > scale * 0.25
        )
          continue;
      }
      const bridge: Guide[] = [];
      for (let k = j + 1; k < i; k++) {
        const t = (frames[k].ms - a.ms) / dt;
        const mix = (key: "x" | "y" | "w" | "h") =>
          l[key] + (p[key] - l[key]) * t;
        const x = mix("x"),
          y = mix("y"),
          w = mix("w"),
          h = mix("h");
        // Avoid duplicate marks after a possible re-identification.
        const blocked = frames[k].players.some((q) => {
          const dx = Math.abs(x + w / 2 - q.x - q.w / 2) / Math.max(q.w, w);
          const dy = Math.abs(y + h / 2 - q.y - q.h / 2) / Math.max(h, q.h);
          if (dx >= 0.65 || dy >= 0.48) return false;
          // Partial overlap is safe only when both identities coexist on
          // each side. Never draw two boxes over the same centre.
          if ((dx < 0.45 && dy < 0.3) || !p.team || !q.team || q.team === p.team)
            return true;
          return [a, f].some((edge) => {
            const other = edge.players.find((r) => r.id === q.id);
            return !other || other.team !== q.team || !stable(other, q);
          });
        });
        if (blocked) break;
        bridge.push({ id: p.id, x, y, w, h, team: p.team, color: p.color });
      }
      if (bridge.length === i - j - 1)
        bridge.forEach((g, k) => result[j + k + 1].push(g));
    }
  }
  return result.map((row) =>
    row.filter(
      (p) =>
        !row.some(
          (q) =>
            q !== p &&
            Math.abs(p.x + p.w / 2 - q.x - q.w / 2) <
              Math.max(p.w, q.w) * 0.8 &&
            Math.abs(p.y - q.y) < Math.max(p.h, q.h) * 0.6,
        ),
    ),
  );
}

// Work once on the full timeline, never on wall time. Seeking and reverse
// inspection must give the same result as uninterrupted playback.
export function continuity(
  raw: Frame[],
  styled: Frame[],
  clearance: (p: Detection, others: Detection[]) => number,
) {
  const estimates = guides(raw);
  const frames = styled.map((f) => ({
    ...f,
    players: f.players.map((p) => ({ ...p })),
  }));
  type Point = { i: number; box: Guide; observed: boolean; clear: number };
  const active = new Map<number, Point[]>();
  const previous = new Map<number, { points: Point[]; enters: boolean }>();
  function finish(run: Point[]) {
    const first = run[0].i,
      last = run[run.length - 1].i;
    const start = frames[first].ms,
      end = frames[last].ms;
    const evidence = run.filter((p) => p.observed);
    const vote = evidence[0] && evidence[0].box.consensus;
    // A new shirt ID inside a continuous run changes identity, not how
    // long a person was measured. Only count adjacent strong observations.
    function spansSplit() {
      const { id, association_id } = run[0].box;
      const source = association_id ?? id;
      for (const step of [-1, 1]) {
        const edge = step < 0 ? first : last;
        const opposite = step < 0 ? end : start;
        let count = evidence.length;
        for (let k = edge + step; raw[k]; k += step) {
          const boundary = raw[Math.max(k, k - step)];
          const dt = (raw[k].ms - raw[k - step].ms) * step;
          if (boundary.gap || boundary.cut || dt <= 0 || dt > 150) break;
          const q = raw[k].players.find((p) => (p.association_id ?? p.id) === source);
          if (!q || q.recovered || q.id === id) break;
          if (++count >= 3 && Math.abs(raw[k].ms - opposite) >= 90) return true;
        }
      }
      return false;
    }
    // The same person under another shirt ID is neither entering nor leaving.
    function continues(edge: number, step: number) {
      const { id, association_id } = run[0].box;
      const k = edge + step;
      if (!raw[k]) return false;
      const boundary = raw[Math.max(k, edge)];
      const dt = (raw[k].ms - raw[edge].ms) * step;
      if (boundary.gap || boundary.cut || dt <= 0 || dt > 150) return false;
      const source = association_id ?? id;
      return raw[k].players.some(
        (q) => !q.recovered && q.id !== id && (q.association_id ?? q.id) === source,
      );
    }
    function supportedFragment() {
      if (evidence.length < 2 || !vote) return false;
      // An abstaining vote says nothing about whether a person was measured.
      // Then the fragment and its neighbour must agree on the raw reading.
      const reading = (i: number) => {
        const q = raw[i].players.find((p) => p.id === run[0].box.id);
        return q?.color ?? q?.team;
      };
      const voted = vote.team || vote.color;
      const shirt = voted ? undefined : reading(first);
      if (!voted && (!shirt || run.some((p) => p.observed && reading(p.i) !== shirt)))
        return false;
      const heights = evidence.map((p) => p.box.h);
      // A neighbouring run must qualify independently. Two short fragments
      // cannot validate one another, even when their shirt votes agree.
      for (const step of [-1, 1]) {
        const edge = step < 0 ? first : last;
        let anchor: number | undefined;
        let count = 0;
        for (let k = edge + step; raw[k]; k += step) {
          const boundary = raw[Math.max(k, k - step)];
          if (
            boundary.cut ||
            boundary.gap ||
            Math.abs(raw[k].ms - raw[k - step].ms) > 150 ||
            Math.abs(raw[k].ms - raw[anchor ?? edge].ms) > 250
          ) break;
          const q = raw[k].players.find((p) => p.id === run[0].box.id);
          if (!q || q.recovered) {
            if (anchor !== undefined) break;
            continue;
          }
          if (Math.max(q.h, ...heights) > 1.4 * Math.min(q.h, ...heights)) break;
          if (!voted && reading(k) !== shirt) break;
          anchor ??= k;
          count++;
          if (count >= 3 && Math.abs(raw[k].ms - raw[anchor].ms) >= 90)
            return true;
        }
      }
      return false;
    }
    const confirmed =
      (end - start >= 90 && evidence.length >= 3) || supportedFragment() || spansSplit();
    if (!confirmed) {
      for (const { box } of run) box.opacity = 0;
      return;
    }
    // Link opacity envelopes only for two independently confirmed runs.
    // A missing player is still absent when interpolation is unsafe.
    const id = run[0].box.id;
    const earlier = previous.get(id);
    const prior = earlier?.points;
    const tail = prior?.at(-1);
    const resume =
      tail &&
      start - frames[tail.i].ms <= 150 &&
      Math.hypot(run[0].box.x - tail.box.x, run[0].box.y - tail.box.y) <=
        Math.min(tail.box.h, run[0].box.h) * 0.85 &&
      run[0].box.team === tail.box.team &&
      run[0].box.color === tail.box.color;
    if (prior && resume) {
      for (let k = prior.length - 1; k >= 0; k--) {
        const p = prior[k];
        if (start - frames[p.i].ms > 275) break;
        // Preserve any fade-in on short tracks.
        p.box.opacity = earlier?.enters
          ? Math.min(1, (frames[p.i].ms - frames[prior[0].i].ms + 16) / 125)
          : 1;
      }
    }
    // Only two-sided raw evidence can fill an uncertain shirt. A track
    // containing both clubs or a third colour is never given a global kit.
    const observed = run
      .filter((p) => p.observed)
      .map((p) => ({
        ms: frames[p.i].ms,
        p: raw[p.i].players.find((q) => q.id === p.box.id)!,
      }));
    const teams = new Set(observed.map((o) => o.p.team).filter(Boolean));
    const agreed =
      teams.size === 1 &&
      !observed.some((o) => o.p.color) &&
      observed.filter((o) => o.p.team).length >= 0.75 * observed.length;
    const labels = agreed ? observed.filter((o) => o.p.team) : [];
    let cursor = 0;
    // Do not fade the whole formation in at kickoff or across a hard cut.
    const enters =
      !resume &&
      !continues(first, -1) &&
      first > 0 &&
      !frames[first].cut &&
      !frames[first].gap;
    previous.set(id, { points: run, enters });
    const next = frames[last + 1];
    const exits = next && !next.cut && !next.gap && !continues(last, 1);
    for (const [j, point] of run.entries()) {
      const { i, box } = point;
      const ms = frames[i].ms;
      while (cursor < labels.length && labels[cursor].ms < ms) cursor++;
      const left = labels[cursor - 1],
        right = labels[cursor];
      if (
        !vote &&
        !box.team &&
        !box.color &&
        left &&
        right &&
        right.ms - left.ms <= 250
      )
        box.team = left.p.team;
      if (vote && !point.observed) {
        box.team = vote.team;
        box.color = vote.color ?? undefined;
        box.consensus = vote;
      }
      box.opacity = Math.min(
        1,
        enters ? (ms - start + 16) / 125 : 1,
        exits ? (end - ms + 16) / 125 : 1,
      );
      // Look ahead to collisions so a badge fades down before contact and
      // returns gradually. Keep the player itself visible throughout.
      let alpha = point.clear;
      // Ease down around low-confidence recoveries instead of blinking.
      let weak = 0;
      for (const step of [-1, 1]) {
        for (let k = j + step; k >= 0 && k < run.length; k += step) {
          const dt = Math.abs(frames[run[k].i].ms - ms);
          if (dt >= 125) break;
          if (run[k].box.recovered) weak = Math.max(weak, 1 - dt / 125);
          alpha = Math.min(alpha, run[k].clear + dt / 125);
        }
      }
      if (box.recovered) weak = 1;
      box.opacity *= 1 - 0.35 * weak;
      box.badge = alpha;
    }
  }
  for (const [i, f] of frames.entries()) {
    if (
      f.cut ||
      f.gap ||
      (i > 0 && (f.ms <= frames[i - 1].ms || f.ms - frames[i - 1].ms > 150))
    ) {
      active.forEach(finish);
      active.clear();
      previous.clear();
    }
    const add = (box: Guide, observed: boolean, clear: number) => {
      let run = active.get(box.id);
      // Association owns identity. A fast pan can move every measured
      // player by more than a box width without breaking the track.
      if (!run) {
        run = [];
        active.set(box.id, run);
      }
      run.push({ i, box, observed, clear });
    };
    for (const p of f.players) add(p, !p.recovered, clearance(p, f.players));
    for (const p of estimates[i])
      add(
        p,
        false,
        clearance({ ...p, score: 0, shirt: null, pitch: null }, f.players),
      );
    for (const [id, run] of active)
      if (run.at(-1)!.i !== i) {
        finish(run);
        active.delete(id);
      }
  }
  active.forEach(finish);
  for (const [i, f] of frames.entries()) {
    f.players = f.players.filter((p) => p.opacity);
    estimates[i] = estimates[i].filter((p) => p.opacity);
  }
  return { frames, estimates };
}
