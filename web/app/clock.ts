import type { Clip } from "./data";

const WINDOW = 30;
const US = 1_000_000;
const MAX_BLEND_US = 40_000;
type Frame = Clip["replay"]["frames"][number];
const exact = { fraction: 0, following: null };

function timeline(clip: Clip) {
  const sequence = clip.sequences.find((s) => s.period === clip.window.period)!;
  const interval = sequence.sample_rate_hz
    ? Math.round(US / sequence.sample_rate_hz)
    : 1;
  const last =
    clip.window.next_start === null
      ? clip.replay.frames.at(-1)!.timestampUs - clip.origin_us
      : Math.round(sequence.duration_seconds * US) - interval;
  return { interval, duration: last / US };
}

function locate(clip: Clip, seconds: number) {
  const target = clip.origin_us + Math.round(seconds * US);
  const frames = clip.replay.frames;
  let i = 0;
  while (i + 1 < frames.length && frames[i + 1].timestampUs <= target) i++;
  // Never show a stale pre-gap position for a seek into missing time.
  if (
    frames[i + 1]?.gapBefore &&
    target >= frames[i].timestampUs + timeline(clip).interval
  )
    return i + 1;
  return i;
}

type State = {
  clip: Clip | null;
  period: number;
  index: number;
  time: number;
  fraction: number;
  following: Frame | null;
  duration: number;
  speed: number;
  playing: boolean;
  loading: boolean;
  failed: boolean;
};

function initial(period: number): State {
  return {
    clip: null,
    period,
    index: 0,
    time: 0,
    ...exact,
    duration: 0,
    speed: 1,
    playing: false,
    loading: true,
    failed: false,
  };
}

export function createClock(id: number) {
  const listeners = new Set<() => void>();
  // Zero means the API should choose the first available period.
  let state = initial(0);
  let generation = 0;
  let animation = 0;
  let anchor = 0;
  let retry = () => {};
  let attemptedPrefetch: Clip | undefined;
  // At most one additional window, including speculative reads.
  let pending:
    | {
        start: number;
        period: number;
        controller: AbortController;
        result: Promise<Clip | null>;
        ready?: Clip | null;
      }
    | undefined;

  function update(patch: Partial<State>) {
    state = { ...state, ...patch };
    listeners.forEach((notify) => notify());
  }

  function read(start: number) {
    const { period } = state;
    if (pending?.start === start && pending.period === period)
      return pending.result;
    pending?.controller.abort();
    const controller = new AbortController();
    const selection = period ? `period=${period}&` : "";
    const url = `/api/v1/matches/${id}/tracking?${selection}start=${start}&seconds=${WINDOW}`;
    const result = fetch(url, {
      signal: controller.signal,
      cache: "no-store",
    }).then(async (response) => {
      const body = await response.json();
      if (response.status === 422 && body.error?.code === "empty_window")
        return null;
      if (
        !response.ok ||
        (period !== 0 && body.window.period !== period) ||
        body.window.start !== start ||
        !body.replay.frames.length
      )
        throw new Error("Unavailable tracking window");
      return body as Clip;
    });
    pending = { start, period, controller, result };
    return result;
  }

  // Keep the measured sample and its timestamp authoritative for all controls.
  function progress(clip: Clip, index: number, target: number) {
    const frames = clip.replay.frames;
    const buffered = pending?.ready;
    let following = frames[index + 1];
    if (
      !following &&
      buffered &&
      buffered.window.start === clip.window.next_start &&
      buffered.window.period === clip.window.period &&
      buffered.origin_us === clip.origin_us
    )
      following = buffered.replay.frames[0];
    if (!following || following.gapBefore) return exact;
    const start = frames[index].timestampUs;
    const span = following.timestampUs - start;
    if (
      span <= 0 ||
      span > MAX_BLEND_US ||
      target <= start ||
      target >= following.timestampUs
    )
      return exact;
    return { following, fraction: (target - start) / span };
  }

  function display(
    clip: Clip,
    index: number,
    playing: boolean,
    target?: number,
  ) {
    const time = (clip.replay.frames[index].timestampUs - clip.origin_us) / US;
    const { duration } = timeline(clip);
    const next = clip.window.next_start;
    if (clip !== state.clip) attemptedPrefetch = undefined;
    playing = playing && time < duration;
    update({
      ...(playing && target !== undefined
        ? progress(clip, index, target)
        : exact),
      clip,
      period: clip.window.period,
      index,
      time,
      duration,
      playing,
      loading: false,
      failed: false,
    });
    if (
      next !== null &&
      next <= duration &&
      next - time <= 6 &&
      !pending &&
      attemptedPrefetch !== clip
    ) {
      // A failed speculative request is retried on demand.
      attemptedPrefetch = clip;
      const speculative = read(next);
      speculative.then(
        (buffered) => {
          if (pending?.result === speculative) pending.ready = buffered;
        },
        () => {
          if (pending?.result === speculative) pending = undefined;
        },
      );
    }
    if (playing) {
      if (target === undefined)
        anchor = performance.now() - (time * 1000) / state.speed;
      animation = requestAnimationFrame(tick);
    }
  }

  function tick(now: number) {
    const { clip, speed, index } = state;
    if (!clip || !state.playing) return;
    advance(clip, index, (now - anchor) * speed);
  }

  function advance(clip: Clip, index: number, elapsedMs: number) {
    const frames = clip.replay.frames;
    const target = clip.origin_us + Math.round(elapsedMs * 1000);
    let i = index;
    while (i + 1 < frames.length) {
      if (frames[i + 1].gapBefore) {
        if (target >= frames[i].timestampUs + timeline(clip).interval)
          return display(clip, i + 1, false);
        break;
      }
      if (frames[i + 1].timestampUs > target) break;
      i++;
    }
    const next = clip.window.next_start;
    if (
      i === frames.length - 1 &&
      next !== null &&
      next <= state.duration &&
      target >= frames[i].timestampUs + timeline(clip).interval
    ) {
      void move(next, next, true, elapsedMs);
      return;
    }
    if (i === index && clip === state.clip) {
      const nextProgress = progress(clip, i, target);
      if (
        state.fraction !== nextProgress.fraction ||
        state.following !== nextProgress.following
      )
        update(nextProgress);
      animation = requestAnimationFrame(tick);
    } else display(clip, i, true, target);
  }

  async function move(
    start: number,
    seconds: number,
    play = false,
    elapsedMs?: number,
  ) {
    cancelAnimationFrame(animation);
    const request = ++generation;
    const backwards = seconds === Infinity;
    const requestedStart = start;
    retry = () => void move(requestedStart, seconds);
    try {
      let clip = state.clip;
      if (!clip || start !== clip.window.start) {
        const buffered =
          pending?.start === start &&
          pending.period === state.period &&
          pending.ready !== undefined;
        if (!buffered)
          update({ ...exact, loading: true, playing: play, failed: false });
        do {
          clip = await read(start);
          if (request !== generation) return;
          pending = undefined;
          if (clip) break;
          if (buffered)
            update({ ...exact, loading: true, playing: play, failed: false });
          start += backwards ? -WINDOW : WINDOW;
          if (start < 0 || start > state.duration) throw new Error("No sample");
        } while (!clip);
        if (elapsedMs !== undefined) {
          if (clip.replay.frames[0].gapBefore || start !== requestedStart)
            return display(clip, 0, false);
          // Freeze only while waiting for data. A prefetched window continues
          // on the same wall clock, including fractional sample time.
          if (!buffered) anchor = performance.now() - elapsedMs / state.speed;
          return advance(clip, 0, elapsedMs);
        }
      } else if (state.loading) {
        pending?.controller.abort();
        pending = undefined;
      }
      // A gap can begin in this window and end in a later one.
      const next = clip.window.next_start;
      if (
        !backwards &&
        next !== null &&
        next <= timeline(clip).duration &&
        clip.origin_us + Math.round(seconds * US) >=
          clip.replay.frames.at(-1)!.timestampUs + timeline(clip).interval
      ) {
        void move(next, next, play);
        return;
      }
      const index = locate(clip, seconds);
      display(clip, index, play && !clip.replay.frames[index].gapBefore);
    } catch {
      if (request !== generation) return;
      pending = undefined;
      update({ ...exact, failed: true, playing: false, loading: false });
    }
  }

  function pause() {
    cancelAnimationFrame(animation);
    if (state.playing) {
      generation++;
      update({ ...exact, playing: false, loading: false });
    }
  }

  function setPeriod(period: number) {
    attemptedPrefetch = undefined;
    update({ ...initial(period), speed: state.speed });
    void move(0, 0);
  }

  return {
    snapshot: () => state,
    subscribe(notify: () => void) {
      listeners.add(notify);
      return () => {
        listeners.delete(notify);
      };
    },
    start() {
      setPeriod(0);
      return () => {
        generation++;
        cancelAnimationFrame(animation);
        pending?.controller.abort();
        pending = undefined;
      };
    },
    controls: {
      pause,
      setPeriod,
      retry: () => retry(),
      seek(seconds: number) {
        if (!state.clip || !Number.isFinite(seconds)) return;
        const time = Math.max(0, Math.min(seconds, state.duration));
        void move(Math.floor(time / WINDOW) * WINDOW, time);
      },
      step(direction: number) {
        const { clip, index } = state;
        if (!clip || state.loading || Math.abs(direction) !== 1) return;
        pause();
        const { start, next_start } = clip.window;
        if (clip.replay.frames[index + direction])
          display(clip, index + direction, false);
        else if (direction < 0 && start > 0)
          void move(start - WINDOW, Infinity);
        else if (
          direction > 0 &&
          next_start !== null &&
          next_start <= state.duration
        )
          void move(next_start, next_start);
      },
      toggle() {
        const { clip, time, duration, index } = state;
        if (state.playing) return pause();
        if (!clip || state.loading) return;
        if (time === duration) void move(0, 0, true);
        else display(clip, index, true);
      },
      setSpeed(speed: number) {
        if (!Number.isFinite(speed) || speed <= 0) return;
        const now = performance.now();
        anchor = now - ((now - anchor) * state.speed) / speed;
        update({ speed });
      },
    },
  };
}
