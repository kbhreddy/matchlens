import { useState } from "react";
import {
  useData,
  type Match,
  type Passing,
  type PassPlayer,
  type PassTeam,
} from "../data";
import {
  arrow,
  combinations,
  marker,
  nudge,
  partners,
  passingQuery,
  percent,
  show,
  splitEdges,
} from "../analytics";
import { Field, hasEvents, Segments, Status } from "./shared";

type Filter = { period?: number; minute_from?: number; minute_to?: number };
type View = {
  side: "home" | "away";
  min: number | null;
  picked: number | null;
};

const periodNames = ["1st half", "2nd half", "ET 1st half", "ET 2nd half"];
const full = (p?: PassPlayer) =>
  (p?.shirt_number != null ? "#" + p.shirt_number + " " : "") +
  (p?.name ?? "Unnamed player");

function PlayerPanel({
  team,
  player,
}: {
  team: PassTeam;
  player?: PassPlayer;
}) {
  if (!player)
    return (
      <section className="panel" aria-label="Selected player">
        <h3>Player connections</h3>
        <p className="note">Select a player to see who they pass with.</p>
      </section>
    );
  const names = new Map(team.players.map((p) => [p.player_id, full(p)]));
  const p = partners(team.edges, player.player_id);
  const list = (title: string, rows: [number, number][]) => (
    <>
      <h4>{title}</h4>
      {rows.length ? (
        <ul>
          {rows.map(([id, weight]) => (
            <li key={id}>
              <span>{names.get(id) ?? "Unnamed player"}</span>
              <b>{weight}</b>
            </li>
          ))}
        </ul>
      ) : (
        <p className="note">None recorded.</p>
      )}
    </>
  );
  return (
    <section className="panel" aria-label="Selected player">
      <h3>{full(player)}</h3>
      {player.position && <p className="note">{player.position}</p>}
      <dl>
        {[
          ["Attempted", show(player.attempts)],
          ["Completed", show(player.completed)],
          ["Accuracy", percent(player.accuracy)],
          ["Received", show(player.received)],
        ].map(([term, value]) => (
          <div key={term}>
            <dt>{term}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <p>
        Most frequent partner:{" "}
        <strong>
          {p.top
            ? p.top.ids.map((id) => names.get(id)).join(", ") +
              " (" +
              p.top.total +
              ", both directions)"
            : "—"}
        </strong>
      </p>
      {list(
        "Passes to",
        p.outgoing.map((e) => [e.recipient, e.weight]),
      )}
      {list(
        "Receives from",
        p.incoming.map((e) => [e.sender, e.weight]),
      )}
    </section>
  );
}

function Network({
  data,
  filter,
  view,
  change,
}: {
  data: Passing;
  filter: Filter;
  view: View;
  change: (next: Partial<View>) => void;
}) {
  const [hover, point] = useState<number | null>(null);
  const team = data.teams.find((t) => t.side === view.side);
  if (!team)
    return (
      <p className="empty">Passing data is unavailable for this selection.</p>
    );
  if (!team.attempts && !team.edges.length)
    return (
      <p className="empty">
        No passes recorded for {team.name} in this selection.
      </p>
    );
  const filtered = Object.values(filter).some((v) => v !== undefined);
  const heaviest = Math.max(1, ...team.edges.map((e) => e.weight));
  const min = Math.min(heaviest, view.min ?? (filtered ? 2 : 5));
  const { shown, hidden, hiddenPasses } = splitEdges(team.edges, min);
  const involved = team.players.filter((p) => p.attempts || p.received);
  const placed = involved.filter((p) => p.x !== null && p.y !== null);
  const unplaced = involved.filter((p) => p.x === null || p.y === null);
  const nodes = nudge(
    placed.map((p) => ({ id: p.player_id, x: p.x!, y: p.y!, player: p })),
    11,
  );
  const at = new Map(nodes.map((n) => [n.id, n]));
  const drawn = shown.filter((e) => at.has(e.sender) && at.has(e.recipient));
  const focus = hover ?? view.picked;
  const linked = new Set(
    shown.flatMap((e) =>
      e.sender === focus
        ? [e.recipient]
        : e.recipient === focus
          ? [e.sender]
          : [],
    ),
  );
  const names = new Map(team.players.map((p) => [p.player_id, full(p)]));
  const toggle = (id: number) => {
    change({ picked: view.picked === id ? null : id });
    point(null);
  };
  const chip = (p: PassPlayer) => (
    <button
      key={p.player_id}
      aria-pressed={view.picked === p.player_id}
      onClick={() => toggle(p.player_id)}
    >
      {full(p)}
    </button>
  );
  return (
    <div
      className={view.side}
      onKeyDown={(e) => {
        if (e.key === "Escape") change({ picked: null });
      }}
    >
      <label className="threshold">
        Minimum passes per connection: <b>{min}</b>
        <input
          type="range"
          min="1"
          max={heaviest}
          value={min}
          disabled={heaviest === 1}
          onChange={(e) => change({ min: Number(e.target.value) })}
        />
      </label>
      <p className="note" aria-live="polite">
        {drawn.length} connections drawn · {hidden} below the minimum (
        {hiddenPasses} passes)
        {shown.length > drawn.length &&
          " · " + (shown.length - drawn.length) + " listed below"}
      </p>
      <div className="network">
        <div className="pitch">
          <svg
            viewBox="-4 -4 128 90"
            role="group"
            aria-label={team.name + " passing network, attacking left to right"}
          >
            <Field />
            {drawn.map((e) => {
              const width = 0.25 + (1.2 * e.weight) / heaviest;
              const line = arrow(
                at.get(e.sender)!,
                at.get(e.recipient)!,
                1.2,
                4.8,
                width,
              );
              const lit = e.sender === focus || e.recipient === focus;
              return (
                <g
                  key={e.sender + "-" + e.recipient}
                  className="edge"
                  opacity={focus === null ? 0.6 : lit ? 1 : 0.08}
                >
                  <path
                    d={`M${line.x1} ${line.y1}L${line.x2} ${line.y2}`}
                    strokeWidth={width}
                  />
                  <polygon points={line.head} />
                  <title>
                    {names.get(e.sender)} → {names.get(e.recipient)}: {e.weight}
                  </title>
                </g>
              );
            })}
            {nodes.map(({ id, x, y, player }) => (
              <g
                key={id}
                className="node"
                transform={`translate(${x} ${y})`}
                opacity={
                  focus === null || id === focus || linked.has(id) ? 1 : 0.3
                }
                role="button"
                tabIndex={0}
                aria-pressed={view.picked === id}
                aria-label={
                  full(player) + ", " + show(player.attempts) + " passes"
                }
                onClick={() => toggle(id)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    toggle(id);
                  }
                }}
                onPointerEnter={(e) => e.pointerType === "mouse" && point(id)}
                onPointerLeave={() => point(null)}
                onFocus={(e) =>
                  e.currentTarget.matches(":focus-visible") && point(id)
                }
                onBlur={() => point(null)}
              >
                <circle />
                <text className="num" dy=".36em">
                  {marker(player.shirt_number, player.name)}
                </text>
                <title>{full(player)}</title>
              </g>
            ))}
            {/* Drawn last so neighbouring nodes cannot cover it. */}
            {at.has(focus!) && (
              <text
                className="name"
                x={at.get(focus!)!.x}
                y={at.get(focus!)!.y + 6.4}
                style={{
                  textAnchor:
                    at.get(focus!)!.x < 25
                      ? "start"
                      : at.get(focus!)!.x > 95
                        ? "end"
                        : "middle",
                }}
              >
                {at.get(focus!)!.player.name}
              </text>
            )}
          </svg>
        </div>
        <p className="legend">
          <span>Attack →</span>
          <span>Arrow: passer to recipient, one per direction</span>
          <span>Wider line: more completed passes</span>
          <span>Number: shirt, or initials without one</span>
        </p>
      </div>
      <div className="chips" role="group" aria-label="Players">
        {placed.map(chip)}
      </div>
      {!!unplaced.length && (
        <section className="group">
          <h3>Players not placed on the pitch</h3>
          <p className="note">
            Fewer than {data.min_located} located open-play passes, so no node or arrows.
            Their connections are listed here.
          </p>
          <ul className="unplaced">
            {unplaced.map((p) => {
              const c = partners(team.edges, p.player_id);
              return (
                <li key={p.player_id}>
                  {chip(p)}
                  <span>
                    {[
                      ...c.outgoing.map(
                        (e) => "to " + names.get(e.recipient) + " " + e.weight,
                      ),
                      ...c.incoming.map(
                        (e) => "from " + names.get(e.sender) + " " + e.weight,
                      ),
                    ].join(" · ") || "No completed connections."}
                  </span>
                </li>
              );
            })}
          </ul>
        </section>
      )}
      <div className="twoColumns">
        <PlayerPanel
          team={team}
          player={team.players.find((p) => p.player_id === focus)}
        />
        <section className="panel">
          <h3>Strongest combinations</h3>
          {team.edges.length ? (
            <ol>
              {combinations(team.edges)
                .slice(0, 8)
                .map((c) => (
                  <li key={c.a + "-" + c.b}>
                    <span>
                      {names.get(c.a)} ⇄ {names.get(c.b)}
                      <small>
                        {c.forward} → · ← {c.back}
                      </small>
                    </span>
                    <b>{c.total}</b>
                  </li>
                ))}
            </ol>
          ) : (
            <p className="note">No completed connections.</p>
          )}
        </section>
      </div>
      <section className="group">
        <h3>Coverage</h3>
        {data.event_coverage === "partial" && (
          <p className="warn">Partial coverage: recorded passes only.</p>
        )}
        <dl className="coverage">
          {[
            ["Attempted", show(team.attempts)],
            ["Completed", show(team.completed)],
            ["Accuracy", percent(team.accuracy)],
            ["In network", show(team.network_passes)],
            ["Unlinked", show(team.unlinked)],
            ["Unmapped", show(team.unmapped)],
            ["Unknown outcome", show(team.unknown)],
            ["Unknown passer", show(team.unattributed)],
            ["Below minimum", hiddenPasses + " passes"],
            ...(filter.minute_from !== undefined ||
            filter.minute_to !== undefined
              ? [["Without a minute", show(data.untimed)]]
              : []),
          ].map(([term, value]) => (
            <div key={term}>
              <dt>{term}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
        <p className="note">
          In network: completed passes with a known passer and recipient.
          Unlinked: completed without them. Unmapped: start or end location
          missing. Accuracy uses passes with a known outcome.
        </p>
        <p className="note">
          Each node is the player’s mean open-play pass start (at least{" "}
          {data.min_located} located passes; throw-ins, corners, free kicks, goal
          kicks and kick-offs are counted but do not move it). It is not a
          tracking position or a formation.
          {nodes.some((n) => n.moved) &&
            " Overlapping nodes are nudged apart for display; the data is unchanged."}
        </p>
      </section>
    </div>
  );
}

function Filtered({
  path,
  ...props
}: { path: string } & Omit<Parameters<typeof Network>[0], "data">) {
  const result = useData<Passing>(path);
  return result.data ? (
    <Network data={result.data} {...props} />
  ) : (
    <Status {...result} />
  );
}

function Loaded({ match }: { match: Match }) {
  const path = "matches/" + match.id + "/passing";
  const base = useData<Passing>(path);
  const start: View = { side: "home", min: null, picked: null };
  const [view, set] = useState(start);
  const [filter, apply] = useState<Filter>({});
  const [from, typeFrom] = useState("");
  const [to, typeTo] = useState("");
  const [invalid, reject] = useState("");
  if (!base.data) return <Status {...base} />;
  if (!base.data.teams.length)
    return (
      <p className="empty">Passing data is unavailable for this fixture.</p>
    );
  const query = passingQuery(filter);
  const change = (next: Partial<View>) => set((v) => ({ ...v, ...next }));
  const props = { filter, view, change };
  return (
    <>
      <div className="filters">
        <Segments
          label="Team"
          options={base.data.teams.map((t) => [t.side, t.name])}
          value={view.side}
          onChange={(side) => change({ side, picked: null, min: null })}
        />
        <Segments
          label="Period"
          options={[
            [0, "Full match"],
            ...base.data.periods.map(
              (p) => [p, periodNames[p - 1]] as [number, string],
            ),
          ]}
          value={filter.period ?? 0}
          onChange={(p) => {
            apply((f) => ({ ...f, period: p || undefined }));
            change({ min: null });
          }}
        />
        <form
          className="minutes"
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            const read = (text: string) =>
              text === "" ? undefined : Number(text);
            const [a, b] = [read(from), read(to)];
            const bad = [a, b].some(
              (v) =>
                v !== undefined && !(Number.isInteger(v) && v >= 0 && v <= 200),
            );
            if (bad || (a ?? 0) > (b ?? 200))
              return reject(
                "Use whole minutes from 0 to 200, with From not after To.",
              );
            reject("");
            apply((f) => ({ ...f, minute_from: a, minute_to: b }));
            change({ min: null });
          }}
        >
          <label>
            From
            <input
              aria-label="From minute"
              type="number"
              inputMode="numeric"
              min="0"
              max="200"
              placeholder="0"
              value={from}
              onChange={(e) => typeFrom(e.target.value)}
            />
          </label>
          <label>
            To
            <input
              aria-label="To minute"
              type="number"
              inputMode="numeric"
              min="0"
              max="200"
              placeholder={String(base.data.max_minute ?? "")}
              value={to}
              onChange={(e) => typeTo(e.target.value)}
            />
          </label>
          <button>Apply minutes</button>
          <small>Match clock: the second half starts at 45.</small>
        </form>
        <button
          onClick={() => {
            set(start);
            apply({});
            typeFrom("");
            typeTo("");
            reject("");
          }}
        >
          Reset
        </button>
      </div>
      {invalid && (
        <p className="warn" role="alert">
          {invalid}
        </p>
      )}
      {query ? (
        <Filtered path={path + query} {...props} />
      ) : (
        <Network data={base.data} {...props} />
      )}
    </>
  );
}

export default function PassingView({ match }: { match: Match }) {
  return hasEvents(match) ? (
    <Loaded match={match} />
  ) : (
    <p className="empty">
      Passing data is unavailable for this fixture: full-match events are not
      imported.
    </p>
  );
}
