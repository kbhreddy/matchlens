import { useState } from "react";
import { useData, type Match, type PlayerStats, type Stats } from "../data";
import { percent, show, sortRows } from "../analytics";
import { hasEvents, Segments, Status } from "./shared";

type Column = [string, (p: PlayerStats) => number | null | undefined, number?];
const count = (label: string, key: string): Column => [
  label,
  (p) => p.counts[key],
];
const columns: Column[] = [
  ["Shots", (p) => p.shots],
  ["Known xG", (p) => p.xg, 2],
  ["Assists", (p) => p.assists],
  ["Shot assists", (p) => p.shot_assists],
  ["Passes", (p) => p.passes.attempts],
  ["Completed", (p) => p.passes.completed],
  ["Accuracy", (p) => p.passes.accuracy],
  count("Pressures", "pressures"),
  count("Tackle attempts", "tackle_attempts"),
  count("Tackles won", "tackles_successful"),
  count("Interception attempts", "interception_attempts"),
  count("Blocks", "defensive_blocks"),
  count("Clearances", "clearances"),
  count("Recovery attempts", "ball_recovery_attempts"),
  count("Fouls committed", "fouls_committed"),
  count("Fouls won", "fouls_won"),
  count("Yellows", "yellow_cards"),
  count("Dismissals", "dismissals"),
];

function Table({ match }: { match: Match }) {
  const result = useData<Stats>("matches/" + match.id + "/stats");
  const [side, pick] = useState<"home" | "away">("home");
  const [sort, order] = useState({ column: "Passes", descending: true });
  if (!result.data) return <Status {...result} />;
  const team = result.data.teams.find((t) => t.side === side)!;
  const column = columns.find((c) => c[0] === sort.column);
  const players = sortRows(
    team.players,
    column ? column[1] : (p) => p.nickname || p.name,
    sort.descending,
  );
  const head = (label: string) => (
    <th
      key={label}
      scope="col"
      aria-sort={
        sort.column === label
          ? sort.descending
            ? "descending"
            : "ascending"
          : undefined
      }
    >
      <button
        onClick={() =>
          order({
            column: label,
            descending:
              sort.column === label ? !sort.descending : label !== "Player",
          })
        }
      >
        {label}
        {sort.column === label ? (sort.descending ? " ↓" : " ↑") : ""}
      </button>
    </th>
  );
  return (
    <>
      <div className="filters">
        <Segments
          label="Team"
          options={result.data.teams.map((t) => [t.side, t.name])}
          value={side}
          onChange={pick}
        />
      </div>
      <p className="note">
        {match.event_coverage === "partial" ? "Partial coverage · " : ""}Sort by
        any column. Dashes indicate missing data. Scroll sideways for more.
      </p>
      {players.length ? (
        <div
          className="tableScroll"
          role="region"
          aria-label={team.name + " player statistics"}
          tabIndex={0}
        >
          <table>
            <thead>
              <tr>
                {head("Player")}
                {columns.map((c) => head(c[0]))}
              </tr>
            </thead>
            <tbody>
              {players.map((p) => (
                <tr key={p.player_id}>
                  <th scope="row" title={p.name ?? undefined}>
                    {p.shirt_number != null && <span>#{p.shirt_number} </span>}
                    {p.nickname || p.name || "Unnamed player"}
                  </th>
                  {columns.map(([label, get, digits]) => (
                    <td key={label}>
                      {label === "Accuracy"
                        ? percent(get(p))
                        : show(get(p), digits)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="empty">No players recorded for {team.name}.</p>
      )}
    </>
  );
}

export default function Players({ match }: { match: Match }) {
  return hasEvents(match) ? (
    <Table match={match} />
  ) : (
    <p className="empty">
      Player statistics are unavailable for this fixture: full-match events are
      not imported.
    </p>
  );
}
