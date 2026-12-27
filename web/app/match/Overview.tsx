import { useState } from "react";
import {
  useData,
  type EventPage,
  type Match,
  type MatchEvent,
  type Stats,
} from "../data";
import {
  clockText,
  moments,
  periodTag,
  shotTimeline,
  show,
  timeAxis,
} from "../analytics";
import { hasEvents, Status, Truncated, useEvents } from "./shared";
import { Comparison, Gaps, TeamKey, type Row } from "./Stats";

const key: Row[] = [
  ["Goals", (t) => t.official_goals],
  ["Shots", (t) => t.shots],
  ["On target", (t) => t.shots_on_target],
  ["Known xG", (t) => t.xg, 2],
  ["Pass attempts", (t) => t.passes.attempts],
  ["Pass accuracy", (t) => t.passes.accuracy],
];

const minute = (e: MatchEvent) => clockText(e) + " " + periodTag(e.period);
const who = (p: { name: string | null } | null | undefined) =>
  p?.name ?? "Unnamed player";

function XgChart({
  match,
  shots,
  own,
}: {
  match: Match;
  shots: MatchEvent[];
  own: MatchEvent[];
}) {
  const [active, set] = useState<string>();
  const teams = [match.home_team, match.away_team];
  const { rows, axis } = shotTimeline(
    shots,
    teams.map((t) => t.id),
  );
  if (!rows.length)
    return <p className="note">No shots recorded, so there is no xG to plot.</p>;
  const time = timeAxis([...rows, ...own]);
  const byClock = axis === "minute";
  const end = byClock ? time.end : rows.length;
  const points = rows.map((row, i) => ({
    ...row,
    at: byClock ? time.at(row.period, row.minute!) : i + 1,
  }));
  const top = Math.max(
    1,
    Math.ceil(Math.max(...Object.values(points.at(-1)!.cumulative)) * 2) / 2,
  );
  const x = (v: number) => 42 + (v / end) * 582;
  const y = (v: number) => 224 - (v / top) * 208;
  const ticks = byClock
    ? [0, 15, 30, 60, 75, 90]
        .map((m) => ({ x: time.at(m > 45 ? 2 : 1, m), label: m + "′" }))
        .concat(time.breaks)
    : [];
  const unknown = rows.filter((r) => r.shot.xg === null).length;
  const describe = (p: (typeof points)[number]) =>
    minute(p) +
    " · " +
    who(p.player) +
    " (" +
    (p.team?.name ?? "Unknown team") +
    ") · " +
    p.shot.outcome +
    " · xG " +
    show(p.shot.xg, 2);
  return (
    <figure className="chart">
      <svg
        className="xg"
        viewBox="0 0 640 250"
        role="group"
        aria-label="Cumulative known xG by team"
      >
        {Array.from({ length: top * 2 + 1 }, (_, i) => i / 2).map((v) => (
          <g key={v} className="grid">
            <path d={"M42 " + y(v) + "H624"} />
            <text x="36" y={y(v) + 4} textAnchor="end">
              {v}
            </text>
          </g>
        ))}
        {ticks.map((t) => (
          <text key={t.label} x={x(t.x)} y="242" textAnchor="middle">
            {t.label}
          </text>
        ))}
        {!byClock && (
          <text x="333" y="242" textAnchor="middle">
            Shot order
          </text>
        )}
        {byClock &&
          time.breaks.map((b) => (
            <path
              key={b.label}
              className="break"
              d={"M" + x(b.x) + " 16V224"}
            />
          ))}
        {teams.map((team, i) => (
          <path
            key={team.id}
            className={"line " + (i ? "away" : "home")}
            d={
              "M42 224" +
              points
                .map((p) => "H" + x(p.at) + "V" + y(p.cumulative[team.id]))
                .join("") +
              "H624"
            }
          />
        ))}
        {points.map((p) => {
          const side = p.team?.id === match.away_team.id ? "away" : "home";
          const goal = p.shot.outcome === "Goal";
          return (
            <circle
              key={p.id}
              className={"dot " + side + (goal ? " scored" : "")}
              cx={x(p.at)}
              cy={y(p.cumulative[p.team?.id ?? 0] ?? 0)}
              r={goal ? 7 : 3.5}
              tabIndex={0}
              role="img"
              aria-label={describe(p)}
              onPointerEnter={() => set(describe(p))}
              onFocus={() => set(describe(p))}
              onClick={() => set(describe(p))}
            >
              <title>{describe(p)}</title>
            </circle>
          );
        })}
        {byClock &&
          own.map((e) => {
            const at = time.at(e.period, e.minute ?? 0);
            const before = points.filter((p) => p.at <= at).at(-1);
            const text = minute(e) + " · Own goal for " + (e.team?.name ?? "—");
            const cx = x(at),
              cy = y(before?.cumulative[e.team?.id ?? 0] ?? 0);
            return (
              <path
                key={e.id}
                className={
                  "own " + (e.team?.id === match.away_team.id ? "away" : "home")
                }
                d={`M${cx} ${cy - 8}l8 8-8 8-8-8z`}
              >
                <title>{text}</title>
              </path>
            );
          })}
      </svg>
      <figcaption>
        <p className="readout" aria-live="polite">
          {active ?? "Hover, tap or focus a point for the shot."}
        </p>
        <p className="note">
          Solid line: {teams[0].name}. Dashed line: {teams[1].name}. Large rings
          are goals, diamonds own goals.
          {unknown > 0 &&
            ` ${unknown} shot(s) have no xG and leave the totals unchanged.`}
        </p>
      </figcaption>
    </figure>
  );
}

function Events({ match }: { match: Match }) {
  const results = [
    useEvents(match.id, "Shot"),
    useEvents(match.id, "Own Goal For"),
    useEvents(match.id, "Substitution"),
    useEvents(match.id, "Foul Committed"),
    useEvents(match.id, "Bad Behaviour"),
  ];
  const failed = results.find((r) => r.failed);
  if (results.some((r) => !r.data))
    return (
      <Status
        failed={!!failed}
        retry={() => results.forEach((r) => r.failed && r.retry())}
      />
    );
  const pages = results.map((r) => r.data as EventPage);
  const list = moments(pages.flatMap((p) => p.items));
  return (
    <>
      <Truncated pages={pages} />
      <section className="group">
        <h3>Cumulative known xG</h3>
        <XgChart match={match} shots={pages[0].items} own={pages[1].items} />
      </section>
      <section className="group">
        <h3>Goals, cards and substitutions</h3>
        {!list.length && <p className="note">None recorded.</p>}
        <ol className="moments">
          {list.map(({ kind, event: e }) => (
            <li
              key={e.id}
              className={e.team?.id === match.away_team.id ? "away" : "home"}
            >
              <time>
                {clockText(e)}
                <small>{periodTag(e.period)}</small>
              </time>
              <b className={kind === "card" ? "card" : ""}>
                {kind === "goal"
                  ? "Goal"
                  : kind === "own goal"
                    ? "Own goal"
                    : kind === "card"
                      ? e.card!.card
                      : "Substitution"}
              </b>
              <span>
                {kind === "substitution"
                  ? "On: " +
                    who(e.substitution?.player_on) +
                    " · Off: " +
                    who(e.player)
                  : kind === "own goal"
                    ? "Credited to " + (e.team?.name ?? "—")
                    : (e.card?.staff_name ?? who(e.player))}
                <small>{e.team?.name}</small>
              </span>
            </li>
          ))}
        </ol>
      </section>
    </>
  );
}

function Figures({ match: m }: { match: Match }) {
  const result = useData<Stats>("matches/" + m.id + "/stats");
  if (!result.data) return <Status {...result} />;
  const { teams, warnings } = result.data;
  return (
    <>
      <Gaps teams={teams} partial={m.event_coverage === "partial"} />
      {warnings.map((w) => (
        <p key={w} className="warn">
          {w}
        </p>
      ))}
      <TeamKey teams={teams} />
      <Comparison rows={key} teams={teams} />
    </>
  );
}

export default function Overview({ match: m }: { match: Match }) {
  return (
    <>
      <dl className="coverage">
        {[
          ["Events", m.event_coverage],
          ["Lineups", m.lineup_coverage],
          ["Tracking", m.has_tracking ? "available" : "none"],
        ].map(([term, value]) => (
          <div key={term}>
            <dt>{term}</dt>
            <dd>{value.replaceAll("_", " ")}</dd>
          </div>
        ))}
      </dl>
      {hasEvents(m) ? (
        <>
          <Figures match={m} />
          <Events match={m} />
        </>
      ) : (
        <p className="empty">
          Full-match events are not available for this fixture, so there are no
          comparisons, timeline or xG.
        </p>
      )}
    </>
  );
}
