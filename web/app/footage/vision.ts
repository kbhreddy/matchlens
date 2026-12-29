export type Detection = {
  recovered?: boolean;
  association_id?: number;
  lab_team?: "A" | "B" | null;
  consensus?: {
    team: "A" | "B" | null;
    color: string | null;
    role: "player" | "goalkeeper" | "official" | "unknown";
  };
  opacity?: number;
  badge?: number;
  id: number;
  x: number;
  y: number;
  w: number;
  h: number;
  color?: string;
  team: "A" | "B" | null;
  score: number;
  shirt: number | null;
  pitch: [number, number] | null;
};

export type Frame = {
  ms: number;
  pts: number;
  cut: boolean;
  gap: boolean;
  calibrated: boolean;
  players: Detection[];
  ball: { x: number; y: number; score: number; radius?: number; source?: "appearance" } | null;
};

export type Analysis =
  | { state: "processing"; progress: number }
  | { state: "cancelled" }
  | { state: "failed"; error?: string }
  | {
      state: "ready";
      method: string;
      palette?: Partial<Record<"A" | "B", string>>;
      scoreboard?: Record<string, string> | null;
      time_base: string;
      width: number;
      height: number;
      frames: Frame[];
    };

export function frameCoverage(frames: Frame[]) {
  if (!frames.length) return null;
  const counts = {
    total: frames.length,
    players: 0,
    ball: 0,
    mapped: 0,
    cuts: 0,
  };
  for (const frame of frames) {
    if (frame.players.length) counts.players++;
    if (frame.ball) counts.ball++;
    if (frame.calibrated && frame.players.some((player) => player.pitch))
      counts.mapped++;
    if (frame.cut) counts.cuts++;
  }
  return counts;
}

function continuous(a: Frame, b: Frame) {
  return !b.cut && !b.gap && b.ms > a.ms && b.ms - a.ms <= 150;
}

// The browser displays a decoded frame until the next presentation time.
// Never extend it through a discontinuity or beyond the last observation.
export function sampleAt(frames: Frame[], ms: number | null) {
  const missing = { index: -1, frame: null };
  if (ms == null || !Number.isFinite(ms)) return missing;
  let low = 0;
  let high = frames.length;
  while (low < high) {
    const mid = Math.floor((low + high) / 2);
    if (frames[mid].ms > ms) high = mid;
    else low = mid + 1;
  }
  const index = low - 1;
  const frame = frames[index];
  if (
    !frame ||
    (frame.ms !== ms && (!frames[low] || !continuous(frame, frames[low])))
  ) {
    return missing;
  }
  return { frame, index };
}

export type Span = { id: number; start: number; end: number };
export type Review = Span & { shirt: number };

// Restrict a correction to one uninterrupted appearance, even if the
// detector reuses the same identifier in another shot.
export function trackSpan(
  frames: Frame[],
  index: number,
  id: number,
): Span | null {
  const seen = (i: number) => frames[i]?.players.some((p) => p.id === id);
  if (!seen(index)) return null;
  let first = index;
  let last = index;
  while (seen(first - 1) && continuous(frames[first - 1], frames[first]))
    first--;
  while (seen(last + 1) && continuous(frames[last], frames[last + 1])) last++;
  return { id, start: frames[first].ms, end: frames[last].ms };
}

export function reviewShirt(
  span: Span,
  number: string,
  from: string,
  to: string,
): Review | null {
  if (!/^\d{1,2}$/.test(number) || !/^\d+$/.test(from) || !/^\d+$/.test(to))
    return null;
  const start = Number(from);
  const end = Number(to);
  if (start < span.start || start > end || end > span.end) return null;
  return { id: span.id, shirt: Number(number), start, end };
}

export function confirmedShirt(
  review: Review | undefined,
  id: number,
  ms: number,
) {
  return review?.id === id && ms >= review.start && ms <= review.end
    ? review.shirt
    : null;
}

// Video frame callbacks use the decoder's media time. A paused seek may not
// produce a callback, so always resync on seeked. Fall back to the media clock
// on browsers without frame callbacks.
export function watchPresentation(
  media: HTMLVideoElement,
  update: (ms: number | null) => void,
  frames: Frame[],
) {
  let handle: number | undefined;
  let version = 0;
  let expiry: number | undefined;
  function clearExpiry() {
    if (expiry !== undefined) cancelAnimationFrame(expiry);
    expiry = undefined;
  }
  const native = typeof media.requestVideoFrameCallback === "function";
  const sync = (seconds = media.currentTime) => {
    clearExpiry();
    if (media.seeking || media.ended || media.error || media.readyState < 2) {
      update(null);
      return;
    }
    // Remove floating point noise at the half-millisecond boundary.
    const ms = Math.round(seconds * 1000 + 1e-6);
    update(ms);
    // No video callback arrives while the decoder holds an image over a
    // source gap. Expire the last observation using the playback clock.
    if (native && !media.paused && !sampleAt(frames, ms + 1).frame) {
      function expire() {
        if (Math.round(media.currentTime * 1000) > ms) update(null);
        else if (!media.paused) expiry = requestAnimationFrame(expire);
      }
      expiry = requestAnimationFrame(expire);
    }
  };
  function cancel() {
    clearExpiry();
    version++;
    if (handle === undefined) return;
    if (native) media.cancelVideoFrameCallback(handle);
    else cancelAnimationFrame(handle);
    handle = undefined;
  }
  function schedule() {
    const token = version;
    if (native) {
      handle = media.requestVideoFrameCallback((_, { mediaTime }) => {
        if (version !== token) return;
        sync(mediaTime);
        schedule();
      });
    } else if (!media.paused && !media.ended) {
      handle = requestAnimationFrame(() => {
        if (version !== token) return;
        sync();
        schedule();
      });
    }
  }
  function refresh() {
    cancel();
    sync();
    schedule();
  }
  function clear() {
    cancel();
    update(null);
  }
  const resync = ["loadeddata", "seeked", "play"];
  if (!native) resync.push("pause", "timeupdate");
  const reset = ["seeking", "emptied", "ended", "error"];
  for (const name of resync) media.addEventListener(name, refresh);
  for (const name of reset) media.addEventListener(name, clear);
  refresh();
  return () => {
    cancel();
    for (const name of resync) media.removeEventListener(name, refresh);
    for (const name of reset) media.removeEventListener(name, clear);
  };
}
