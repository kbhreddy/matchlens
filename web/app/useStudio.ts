"use client";

import { useEffect, useMemo, useSyncExternalStore } from "react";
import { createClock } from "./clock";

export function useStudio(id: number) {
  const clock = useMemo(() => createClock(id), [id]);
  useEffect(clock.start, [clock]);
  const state = useSyncExternalStore(
    clock.subscribe,
    clock.snapshot,
    clock.snapshot,
  );
  return { ...state, ...clock.controls };
}
