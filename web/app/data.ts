import { useEffect, useState } from "react";

type Named = { id: number; name: string | null };
export type Match = {
  id: number;
  home_team: Named;
  away_team: Named;
  home_score: number | null;
  away_score: number | null;
  match_date: string;
  competition: Named;
  season: Named;
  synthetic: boolean;
  has_tracking: boolean;
  event_coverage: string;
  lineup_coverage: string;
};
export type Lineups = {
  teams: {
    name: string;
    players: {
      player_id: number;
      nickname?: string | null;
      shirt_number: number | null;
      name: string | null;
      starter: boolean;
    }[];
  }[];
};
export type StatLine = {
  shots: number | null;
  shot_goals: number | null;
  xg: number | null;
  missing_xg: number | null;
  shots_on_target: number | null;
  unknown_shot_outcomes: number | null;
  assists: number | null;
  shot_assists: number | null;
  passes: {
    attempts: number | null;
    completed: number | null;
    incomplete: number | null;
    unknown: number | null;
    accuracy: number | null;
  };
  counts: Record<string, number | null>;
};
export type PlayerStats = StatLine & {
  player_id: number;
  name: string | null;
  nickname?: string | null;
  shirt_number: number | null;
};
export type TeamStats = StatLine & {
  team_id: number;
  name: string;
  side: "home" | "away";
  official_goals: number | null;
  players: PlayerStats[];
};
export type Stats = { warnings: string[]; teams: TeamStats[] };
export type MatchEvent = {
  id: number;
  source_index: number | null;
  period: number;
  minute: number | null;
  second: number | null;
  type: string;
  subtype: string | null;
  team: Named | null;
  player: Named | null;
  x: number | null;
  y: number | null;
  shot: {
    outcome: string;
    xg: number | null;
    on_target: boolean | null;
  } | null;
  substitution: { player_on: Named | null } | null;
  card: {
    card: string;
    staff_name: string | null;
    duplicate_of: string | null;
  } | null;
};
export type EventPage = { items: MatchEvent[]; total: number };
export type Edge = { sender: number; recipient: number; weight: number };
export type PassPlayer = {
  player_id: number;
  name: string | null;
  nickname?: string | null;
  shirt_number: number | null;
  position: string | null;
  starter: boolean | null;
  attempts: number | null;
  completed: number | null;
  incomplete: number | null;
  unknown: number | null;
  accuracy: number | null;
  received: number | null;
  x: number | null;
  y: number | null;
  located: number;
};
export type PassTeam = {
  team_id: number;
  name: string;
  side: "home" | "away";
  attempts: number | null;
  completed: number | null;
  incomplete: number | null;
  unknown: number | null;
  accuracy: number | null;
  network_passes: number | null;
  unlinked: number | null;
  unmapped: number | null;
  unattributed: number | null;
  players: PassPlayer[];
  edges: Edge[];
};
export type Passing = {
  event_coverage: string;
  periods: number[];
  max_minute: number | null;
  min_located: number;
  untimed: number;
  teams: PassTeam[];
};
type Point = { x: number | null; y: number | null };
export type Clip = {
  origin_us: number;
  sequences: {
    period: number;
    duration_seconds: number;
    sample_rate_hz: number | null;
  }[];
  window: {
    start: number;
    seconds: number;
    period: number;
    next_start: number | null;
  };
  events:
    | {
        event_id: string;
        label: string;
        frame_index: number | null;
        timestamp_us: number;
        player_id: string | null;
        team_id: string | null;
      }[]
    | null;
  profiles: { track_id: string; name: string; shirt: string }[];
  restarts: {
    start: number;
    index: number;
    spot: [number, number];
    label: string;
    taker: string | null;
  }[];
  replay: {
    teams: string[];
    pitch: { length: number; width: number };
    frames: {
      period: number;
      timestampUs: number;
      gapBefore: boolean;
      players: (Point & {
        teamId: string | null;
        status: string;
        trackId: string;
      })[];
      ball: Point & {
        height: number | null;
        status: string;
        alive: boolean | null;
      };
    }[];
  };
};

async function get<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch("/api/v1/" + path, {
    signal,
    cache: "no-store",
  });
  if (!response.ok) throw new Error("Unavailable");
  return response.json();
}
async function catalogue(signal: AbortSignal) {
  const matches: Match[] = [];
  while (true) {
    const page = await get<{ items: Match[]; total: number }>(
      "matches?limit=200&offset=" + matches.length,
      signal,
    );
    matches.push(...page.items);
    if (matches.length >= page.total || !page.items.length) break;
  }
  return matches.sort(
    (a, b) =>
      Number(a.synthetic) - Number(b.synthetic) ||
      b.match_date.localeCompare(a.match_date) ||
      a.id - b.id,
  );
}

export function useData<T>(path: string) {
  const [attempt, retry] = useState(0);
  const [state, set] = useState<{ key: string; data?: T; failed?: boolean }>();
  const key = attempt + " " + path;
  useEffect(() => {
    const controller = new AbortController();
    const signal = controller.signal;
    const task = path === "matches" ? catalogue(signal) : get<T>(path, signal);
    task
      .then((data) => {
        if (!signal.aborted) set({ key, data: data as T });
      })
      .catch(() => {
        if (!signal.aborted) set({ key, failed: true });
      });
    return () => controller.abort();
  }, [key, path]);
  return {
    ...(state?.key === key ? state : {}),
    retry: () => retry((a) => a + 1),
  };
}
