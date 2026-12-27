"use client";
import { useState } from "react";
import {
  Aperture,
  ChartNoAxesColumn,
  Search,
  ScanLine,
  ChevronDown,
  Users,
  Radio,
  Shirt,
  CalendarDays,
  CircleHelp,
  X,
} from "lucide-react";
import {
  useData,
  type Match,
  type Stats,
  type Lineups,
  type Clip,
} from "./data";
import Pitch from "./Pitch";

const date = (m: Match) =>
  new Date(m.match_date + "T00:00:00").toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
const kits: Record<string, string> = {
  "Leicester City": "#4885fa",
  "Manchester City": "#81cafa",
  Chelsea: "#5067ff",
  Arsenal: "#ff565e",
  "Swansea City": "#f5fbff",
  "FC Bayern München": "#ff555d",
  "Northbank FC": "#57dacf",
  "Harbour United": "#fe9556",
};
function Kit({ name }: { name: string | null }) {
  return (
    <Shirt
      aria-hidden
      color="#ffffff88"
      strokeWidth={1}
      fill={kits[name ?? ""] ?? "#f3f7fb"}
    />
  );
}
function Status({ failed, retry }: { failed?: boolean; retry: () => void }) {
  return (
    <div className="empty" role="status">
      {failed ? (
        <>
          Local data unavailable. Check that FastAPI is running.
          <button onClick={retry}>Try again</button>
        </>
      ) : (
        "Loading match data…"
      )}
    </div>
  );
}
function Preview({ id }: { id: number }) {
  const result = useData<Clip>(
    "matches/" + id + "/tracking?period=1&seconds=15",
  );
  if (
    result.data &&
    (result.data.replay.pitch.length !== 105 ||
      result.data.replay.pitch.width !== 68 ||
      !result.data.replay.frames.length)
  )
    return (
      <div className="empty">No compatible pitch preview for this clip.</div>
    );
  return result.data ? <Pitch {...result.data} /> : <Status {...result} />;
}
function Figures({ match: m }: { match: Match }) {
  const result = useData<Stats>("matches/" + m.id + "/stats");
  if (!result.data) return <Status {...result} />;
  const teams = result.data.teams;
  const gaps = [
    teams.some((t) => t.missing_xg) ? "xG" : null,
    teams.some((t) => t.unknown_shot_outcomes) ? "shot outcomes" : null,
    teams.some((t) => t.passes.unknown) ? "pass outcomes" : null,
  ].filter(Boolean);
  const rows = [
    ["Shots", ...teams.map((t) => t.shots)],
    ["On target", ...teams.map((t) => t.shots_on_target)],
    ["Known xG", ...teams.map((t) => t.xg?.toFixed(2))],
    ["Pass attempts", ...teams.map((t) => t.passes.attempts)],
    ["Completed passes", ...teams.map((t) => t.passes.completed)],
  ];
  return (
    <>
      <p className="note">
        {m.event_coverage === "partial" ? "Partial coverage · " : ""}Home / Away
        · Dashes indicate missing data
      </p>
      {!!gaps.length && (
        <p className="note">
          Incomplete data for {gaps.join(", ")}. Counts include known values
          only.
        </p>
      )}
      {rows.map(([label, a, b]) => (
        <div key={label} className="stat">
          <strong>{a ?? "—"}</strong>
          {label}
          <strong>{b ?? "—"}</strong>
        </div>
      ))}
    </>
  );
}
function Squad({ id }: { id: number }) {
  const result = useData<Lineups>("matches/" + id + "/lineups");
  if (!result.data) return <Status {...result} />;
  return (
    <div className="squad">
      {result.data.teams.map((team) => (
        <section key={team.name}>
          <h3>{team.name}</h3>
          {team.players.map((p) => (
            <div key={p.player_id}>
              <b>{p.shirt_number ?? "–"}</b>
              {p.name ?? "Unnamed player"}
              {p.starter && <small>XI</small>}
            </div>
          ))}
        </section>
      ))}
    </div>
  );
}
function Details({ match: m }: { match: Match }) {
  const [tab, select] = useState(m.has_tracking ? "Pitch" : "Stats");
  const hasStats = ["partial", "bounded"].includes(m.event_coverage);
  return (
    <article className="glass">
      <div className="meta">
        {m.synthetic ? "Synthetic demo" : m.competition.name} · {m.season.name}{" "}
        <span>
          <CalendarDays />
          {date(m)}
        </span>
      </div>
      <div className="score">
        <div>
          <Kit name={m.home_team.name} />
          {m.home_team.name}
        </div>
        <strong>
          {m.home_score ?? "–"} <em>:</em> {m.away_score ?? "–"}
          <small>Full time</small>
        </strong>
        <div>
          <Kit name={m.away_team.name} />
          {m.away_team.name}
        </div>
      </div>
      <nav aria-label="Match view">
        {m.has_tracking && (
          <button
            aria-pressed={tab === "Pitch"}
            onClick={() => select("Pitch")}
          >
            <ScanLine />
            Tactical view
          </button>
        )}
        <button aria-pressed={tab === "Stats"} onClick={() => select("Stats")}>
          <ChartNoAxesColumn />
          Stats
        </button>
        <button aria-pressed={tab === "Squad"} onClick={() => select("Squad")}>
          <Users />
          Squads
        </button>
      </nav>
      {tab === "Pitch" ? (
        <Preview id={m.id} />
      ) : tab === "Stats" ? (
        hasStats ? (
          <Figures match={m} />
        ) : (
          <p className="empty">
            Full-match event stats are unavailable for this fixture.
          </p>
        )
      ) : m.lineup_coverage === "unavailable" ? (
        <p className="empty">No squad data for this fixture.</p>
      ) : (
        <>
          <p className="note">
            {m.lineup_coverage.replaceAll("_", " ")} · XI indicates a starter
          </p>
          <Squad id={m.id} />
        </>
      )}
    </article>
  );
}
function Browser({ matches }: { matches: Match[] }) {
  const [search, set] = useState(""),
    [league, filter] = useState(""),
    [season, pick] = useState(""),
    [id, select] = useState<number>();
  const inLeague = matches.filter(
    (m) => !league || m.competition.name === league,
  );
  const visible = inLeague.filter(
    (m) =>
      (!season || m.season.name === season) &&
      [m.home_team.name, m.away_team.name].some((n) =>
        n?.toLowerCase().includes(search.trim().toLowerCase()),
      ),
  );
  const active = visible.find((m) => m.id === id) ?? visible[0];
  function options(items: (string | null)[]) {
    return [...new Set(items)].map((v) => v && <option key={v}>{v}</option>);
  }
  return (
    <>
      <div className="tools">
        <h1>Match centre</h1>
        <label>
          <Search />
          <input
            aria-label="Search teams"
            type="search"
            placeholder="Search teams"
            value={search}
            onChange={(e) => set(e.target.value)}
          />
        </label>
        <label>
          <select
            aria-label="Competition"
            value={league}
            onChange={(e) => {
              filter(e.target.value);
              pick("");
            }}
          >
            <option value="">All competitions</option>
            {options(matches.map((m) => m.competition.name))}
          </select>
          <ChevronDown />
        </label>
        <label>
          <select
            aria-label="Season"
            value={season}
            onChange={(e) => pick(e.target.value)}
          >
            <option value="">All seasons</option>
            {options(inLeague.map((m) => m.season.name))}
          </select>
          <ChevronDown />
        </label>
      </div>
      {!active ? (
        <section className="glass empty">
          {matches.length ? (
            <>
              No matching fixtures
              <button
                onClick={() => {
                  set("");
                  filter("");
                  pick("");
                }}
              >
                Clear filters
              </button>
            </>
          ) : (
            "No matches imported yet."
          )}
        </section>
      ) : (
        <div className="workspace">
          <aside className="glass">
            <h2>
              Matches <span>{visible.length}</span>
            </h2>
            <div className="list">
              {visible.map((m) => (
                <button
                  key={m.id}
                  aria-pressed={m.id === active.id}
                  onClick={() => select(m.id)}
                >
                  <small>
                    {date(m)} · {m.competition.name}
                    {m.has_tracking && (
                      <ScanLine aria-label="Tracking available" />
                    )}
                  </small>
                  <div>
                    <Kit name={m.home_team.name} />
                    {m.home_team.name}
                    <b>{m.home_score ?? "–"}</b>
                  </div>
                  <div>
                    <Kit name={m.away_team.name} />
                    {m.away_team.name}
                    <b>{m.away_score ?? "–"}</b>
                  </div>
                </button>
              ))}
            </div>
          </aside>
          <Details key={active.id} match={active} />
        </div>
      )}
    </>
  );
}
export default function Page() {
  const result = useData<Match[]>("matches");
  const [info, toggle] = useState(false);
  return (
    <main>
      <header>
        <Aperture />
        <strong>
          Match<span>Lens</span>
        </strong>
        <small>
          <Radio />
          {result.data ? "Connected" : result.failed ? "Offline" : "Connecting"}
        </small>
        <button
          aria-label="About match data"
          aria-expanded={info}
          onClick={() => toggle(!info)}
        >
          {info ? <X /> : <CircleHelp />}
        </button>
      </header>
      {info && (
        <section className="glass help">
          Local catalogue · StatsBomb Open Data and DFL / Bassek et al. tracking
          where available. Synthetic fixtures are marked. Tactical previews show
          the first 15 seconds, with markers matching the shirt colours. The
          score is the final result.
        </section>
      )}
      {result.data ? <Browser matches={result.data} /> : <Status {...result} />}
    </main>
  );
}
