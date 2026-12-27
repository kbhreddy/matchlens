"use client";
import { useState } from "react";
import {
  Aperture,
  ChartNoAxesColumn,
  LayoutDashboard,
  Waypoints,
  Crosshair,
  UserRound,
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
import { useData, type Match, type Lineups } from "./data";
import Pitch from "./Pitch";
import { Status } from "./match/shared";
import Overview from "./match/Overview";
import Stats from "./match/Stats";
import Players from "./match/Players";
import Passing from "./match/Passing";
import Shots from "./match/Shots";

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
const views = [
  ["Overview", LayoutDashboard],
  ["Stats", ChartNoAxesColumn],
  ["Players", UserRound],
  ["Passing", Waypoints],
  ["Shots", Crosshair],
  ["Squads", Users],
  ["Tactical view", ScanLine],
] as const;
function Details({ match: m }: { match: Match }) {
  const [tab, select] = useState<(typeof views)[number][0]>(
    m.has_tracking ? "Tactical view" : "Overview",
  );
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
        {views.map(
          ([name, Icon]) =>
            (name !== "Tactical view" || m.has_tracking) && (
              <button
                key={name}
                aria-pressed={tab === name}
                onClick={() => select(name)}
              >
                <Icon />
                {name}
              </button>
            ),
        )}
      </nav>
      {tab === "Tactical view" ? (
        <Pitch id={m.id} synthetic={m.synthetic} />
      ) : tab === "Overview" ? (
        <Overview match={m} />
      ) : tab === "Stats" ? (
        <Stats match={m} />
      ) : tab === "Players" ? (
        <Players match={m} />
      ) : tab === "Passing" ? (
        <Passing match={m} />
      ) : tab === "Shots" ? (
        <Shots match={m} />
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
          where available. Synthetic fixtures are marked. Open Studio to follow
          available periods. The clock starts at the first tracking sample of
          each half. The score is the final result.
        </section>
      )}
      {result.data ? <Browser matches={result.data} /> : <Status {...result} />}
    </main>
  );
}
