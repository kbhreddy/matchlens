import { useData, type Match, type Stats, type TeamStats } from "../data";
import { percent, show } from "../analytics";
import { hasEvents, Status } from "./shared";

export type Row = [string, (t: TeamStats) => number | null | undefined, number?];
const count = (label: string, key: string): Row => [label, (t) => t.counts[key]];

const groups: [string, Row[]][] = [
  [
    "Attacking",
    [
      ["Shots", (t) => t.shots],
      ["On target", (t) => t.shots_on_target],
      ["Goals from shots", (t) => t.shot_goals],
      ["Known xG", (t) => t.xg, 2],
      ["Assists", (t) => t.assists],
      ["Shot assists", (t) => t.shot_assists],
      count("Penalties taken", "penalties_taken"),
      count("Corners taken", "corners_taken"),
    ],
  ],
  [
    "Passing",
    [
      ["Pass attempts", (t) => t.passes.attempts],
      ["Completed passes", (t) => t.passes.completed],
      ["Incomplete passes", (t) => t.passes.incomplete],
      ["Unknown outcome", (t) => t.passes.unknown],
      ["Pass accuracy", (t) => t.passes.accuracy],
    ],
  ],
  [
    "Defending",
    [
      count("Pressures", "pressures"),
      count("Tackle attempts", "tackle_attempts"),
      count("Tackles won", "tackles_successful"),
      count("Tackles lost", "tackles_lost"),
      count("Tackles, result unknown", "tackles_unknown"),
      count("Interception attempts", "interception_attempts"),
      count("Interception passes", "interception_passes"),
      count("Defensive blocks", "defensive_blocks"),
      count("Clearances", "clearances"),
      count("Recovery attempts", "ball_recovery_attempts"),
      count("Failed recoveries", "failed_recoveries"),
    ],
  ],
  [
    "Discipline and restarts",
    [
      count("Fouls committed", "fouls_committed"),
      count("Fouls won", "fouls_won"),
      count("Offsides", "offsides"),
      count("Yellow cards", "yellow_cards"),
      count("Second yellows", "second_yellows"),
      count("Straight reds", "straight_reds"),
      count("Dismissals", "dismissals"),
      count("Unrecognised cards", "unknown_cards"),
      count("Substitutions", "substitutions"),
      count("Free kicks taken", "free_kicks_taken"),
      count("Throw-ins", "throw_ins"),
      count("Goal kicks", "goal_kicks"),
      count("Kick-offs", "kick_offs"),
    ],
  ],
];

export function TeamKey({ teams }: { teams: { name: string }[] }) {
  return (
    <div className="teamKey">
      {teams.map((t, i) => (
        <span key={i} className={i ? "away" : "home"}>
          <i />
          {t.name}
        </span>
      ))}
    </div>
  );
}

export function Comparison({
  rows,
  teams,
}: {
  rows: Row[];
  teams: TeamStats[];
}) {
  return rows.map(([label, get, digits]) => {
    const values = teams.map(get);
    const ratio = label === "Pass accuracy";
    const format = (v: number | null | undefined) =>
      ratio ? percent(v) : show(v, digits);
    const [a, b] = values;
    const total = a != null && b != null ? a + b : 0;
    return (
      <div key={label} className="stat">
        <strong>{format(a)}</strong>
        <span>{label}</span>
        <strong>{format(b)}</strong>
        <div className="split" aria-hidden>
          {total > 0 && (
            <>
              <i style={{ width: (a! / total) * 50 + "%" }} />
              <i style={{ width: (b! / total) * 50 + "%" }} />
            </>
          )}
        </div>
      </div>
    );
  });
}

export function Gaps({ teams, partial }: { teams: TeamStats[]; partial: boolean }) {
  const gaps = [
    teams.some((t) => t.missing_xg) ? "xG" : null,
    teams.some((t) => t.unknown_shot_outcomes) ? "shot outcomes" : null,
    teams.some((t) => t.passes.unknown) ? "pass outcomes" : null,
  ].filter(Boolean);
  return (
    <>
      <p className="note">
        {partial ? "Partial coverage · " : ""}Home / Away · Dashes indicate
        missing data
      </p>
      {!!gaps.length && (
        <p className="note">
          Incomplete data for {gaps.join(", ")}. Counts include known values
          only.
        </p>
      )}
    </>
  );
}

function Loaded({ match: m }: { match: Match }) {
  const result = useData<Stats>("matches/" + m.id + "/stats");
  if (!result.data) return <Status {...result} />;
  const teams = result.data.teams;
  return (
    <>
      <Gaps teams={teams} partial={m.event_coverage === "partial"} />
      <TeamKey teams={teams} />
      {groups.map(([title, rows]) => (
        <section key={title} className="group">
          <h3>{title}</h3>
          <Comparison rows={rows} teams={teams} />
        </section>
      ))}
      <p className="note">Shot assists exclude goal assists.</p>
    </>
  );
}

export default function StatsView({ match }: { match: Match }) {
  return hasEvents(match) ? (
    <Loaded match={match} />
  ) : (
    <p className="empty">
      Full-match event stats are unavailable for this fixture.
    </p>
  );
}
