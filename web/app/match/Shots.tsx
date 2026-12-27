import { useState } from "react";
import type { Match } from "../data";
import { clockText, periodTag, shotTimeline, show } from "../analytics";
import {
  Field,
  hasEvents,
  Segments,
  Status,
  Truncated,
  useEvents,
} from "./shared";

function Loaded({ match }: { match: Match }) {
  const result = useEvents(match.id, "Shot");
  const [team, filter] = useState(0);
  const [picked, pick] = useState<number>();
  if (!result.data) return <Status {...result} />;
  const teams = [match.home_team, match.away_team];
  const side = (id: number | undefined) =>
    id === match.away_team.id ? "away" : "home";
  const shots = shotTimeline(
    result.data.items,
    teams.map((t) => t.id),
  ).rows.filter((s) => !team || s.team?.id === team);
  const located = shots.filter((s) => s.x !== null && s.y !== null);
  const unlocated = shots.filter((s) => s.x === null || s.y === null);
  const shot = shots.find((s) => s.id === picked);
  // Attacking half, widened only when a shot was taken from further back.
  const left = Math.min(60, ...located.map((s) => Math.floor(s.x!) - 4));
  const label = (s: (typeof shots)[number]) =>
    clockText(s) +
    " " +
    periodTag(s.period) +
    " " +
    (s.player?.name ?? "Unnamed player") +
    ", " +
    s.shot.outcome +
    ", xG " +
    show(s.shot.xg, 2);
  const row = (s: (typeof shots)[number]) => (
    <li key={s.id}>
      <button
        className={side(s.team?.id)}
        aria-pressed={s.id === picked}
        onClick={() => pick(s.id)}
      >
        <time>
          {clockText(s)}
          <small>{periodTag(s.period)}</small>
        </time>
        <span>
          {s.player?.name ?? "Unnamed player"}
          <small>{s.team?.name}</small>
        </span>
        <b className={s.shot.outcome === "Goal" ? "goal" : ""}>
          {s.shot.outcome}
        </b>
        <span>xG {show(s.shot.xg, 2)}</span>
      </button>
    </li>
  );
  return (
    <>
      <div className="filters">
        <Segments
          label="Shot team"
          options={[
            [0, "Both teams"],
            ...teams.map((t) => [t.id, t.name ?? "—"] as [number, string]),
          ]}
          value={team}
          onChange={(id) => {
            filter(id);
            pick(undefined);
          }}
        />
      </div>
      <Truncated pages={[result.data]} />
      {match.event_coverage === "partial" && (
        <p className="warn">Partial coverage: recorded shots only.</p>
      )}
      {!shots.length ? (
        <p className="empty">No shots recorded for this selection.</p>
      ) : (
        <>
          <p className="note">
            {shots.length} shots · {located.length} on the map · Both teams
            attack left to right · Shootout excluded
          </p>
          <div className="shotGrid">
            <div className="pitch shotMap">
              <svg
                viewBox={`${left} -3 ${124 - left} 86`}
                role="group"
                aria-label="Shot map"
              >
                <Field />
                {[...located]
                  .sort((a, b) => (b.shot.xg ?? 0) - (a.shot.xg ?? 0))
                  .map((s) => {
                    const goal = s.shot.outcome === "Goal";
                    const unknown = s.shot.xg === null;
                    const r = unknown ? 1.9 : 0.9 + Math.sqrt(s.shot.xg!) * 3.6;
                    const mark = {
                      className:
                        "mark" +
                        (goal ? " scored" : "") +
                        (unknown ? " unknown" : ""),
                    };
                    return (
                      <g
                        key={s.id}
                        className={"shot " + side(s.team?.id)}
                        transform={`translate(${s.x} ${s.y})`}
                        role="button"
                        tabIndex={0}
                        aria-pressed={s.id === picked}
                        aria-label={label(s)}
                        onClick={() => pick(s.id)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter" || e.key === " ") {
                            e.preventDefault();
                            pick(s.id);
                          }
                        }}
                      >
                        {s.id === picked && (
                          <circle className="halo" r={r * 1.3 + 1.6} />
                        )}
                        {side(s.team?.id) === "home" ? (
                          <circle {...mark} r={r} />
                        ) : (
                          <path
                            {...mark}
                            d={`M0 ${-r * 1.25}L${r * 1.25} 0 0 ${r * 1.25} ${-r * 1.25} 0Z`}
                          />
                        )}
                        {unknown && <text dy=".36em">?</text>}
                        <title>{label(s)}</title>
                      </g>
                    );
                  })}
              </svg>
            </div>
            <section className="panel" aria-label="Selected shot">
              {shot ? (
                <>
                  <h3>{shot.player?.name ?? "Unnamed player"}</h3>
                  <p className="note">{shot.team?.name}</p>
                  <dl>
                    {[
                      ["Time", clockText(shot) + " " + periodTag(shot.period)],
                      ["Outcome", shot.shot.outcome],
                      ["xG", show(shot.shot.xg, 2)],
                      [
                        "On target",
                        shot.shot.on_target === null
                          ? "—"
                          : shot.shot.on_target
                            ? "Yes"
                            : "No",
                      ],
                      ["Shot type", shot.subtype ?? "—"],
                      [
                        "Location",
                        shot.x === null || shot.y === null
                          ? "Not recorded"
                          : shot.x.toFixed(1) + ", " + shot.y.toFixed(1),
                      ],
                    ].map(([term, value]) => (
                      <div key={term}>
                        <dt>{term}</dt>
                        <dd>{value}</dd>
                      </div>
                    ))}
                  </dl>
                </>
              ) : (
                <>
                  <h3>Shot details</h3>
                  <p className="note">Select a shot on the map or in the list.</p>
                </>
              )}
            </section>
          </div>
          <p className="legend">
            <span>● {teams[0].name}</span>
            <span>◆ {teams[1].name}</span>
            <span>Bright with white ring: goal</span>
            <span>Larger: higher xG</span>
            <span>Dashed “?”: xG unknown</span>
          </p>
          {!!unlocated.length && (
            <section className="group">
              <h3>Shots without a recorded location</h3>
              <ul className="shotList">{unlocated.map(row)}</ul>
            </section>
          )}
          <section className="group">
            <h3>All shots</h3>
            <ul className="shotList">{shots.map(row)}</ul>
          </section>
        </>
      )}
    </>
  );
}

export default function Shots({ match }: { match: Match }) {
  return hasEvents(match) ? (
    <Loaded match={match} />
  ) : (
    <p className="empty">
      Shot data is unavailable for this fixture: full-match events are not
      imported.
    </p>
  );
}
