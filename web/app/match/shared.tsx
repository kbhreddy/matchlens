import type { EventPage, Match } from "../data";
import { useData } from "../data";

export const hasEvents = (m: Match) =>
  ["partial", "bounded"].includes(m.event_coverage);

export function Status({
  failed,
  retry,
}: {
  failed?: boolean;
  retry: () => void;
}) {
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

export const useEvents = (id: number, type: string) =>
  useData<EventPage>(
    "matches/" + id + "/events?limit=500&type=" + encodeURIComponent(type),
  );

export function Truncated({
  pages,
}: {
  pages: (EventPage | undefined)[];
}) {
  const cut = pages.filter((p) => p && p.total > p.items.length) as EventPage[];
  return cut.length ? (
    <p className="warn" role="alert">
      Incomplete list:{" "}
      {cut
        .map((p) => p.items.length + " of " + p.total + " events loaded")
        .join(", ")}
      . Totals and charts built from it are partial.
    </p>
  ) : null;
}

export function Segments<T extends string | number>({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: [T, string][];
  value: T;
  onChange: (value: T) => void;
}) {
  return (
    <div className="segments" role="group" aria-label={label}>
      {options.map(([key, text]) => (
        <button
          key={key}
          aria-pressed={key === value}
          onClick={() => onChange(key)}
        >
          {text}
        </button>
      ))}
    </div>
  );
}

// StatsBomb 120 x 80, attacking left to right.
export function Field() {
  return (
    <g className="markings" aria-hidden>
      <rect width="120" height="80" />
      <path d="M60 0v80" />
      <circle cx="60" cy="40" r="10" />
      <path d="M0 18h18v44H0M0 30h6v20H0M0 36h-1.6v8H0M18 32a10 10 0 0 1 0 16" />
      <path d="M120 18h-18v44h18M120 30h-6v20h6M120 36h1.6v8H120M102 32a10 10 0 0 0 0 16" />
      <circle cx="12" cy="40" r=".4" />
      <circle cx="108" cy="40" r=".4" />
    </g>
  );
}
