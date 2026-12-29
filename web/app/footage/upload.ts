export function fileIssue(file: Pick<File, "name" | "size">) {
  if (!/\.(mp4|mov)$/i.test(file.name)) return "Choose an MP4 or MOV file.";
  if (!file.size) return "This file is empty. Choose another recording.";
  if (file.size > 1024 ** 3) return "Choose a recording up to 1 GiB.";
  return "";
}

export function validStart(start: string) {
  const offset = Number(start);
  return (
    start.trim() !== "" &&
    Number.isInteger(offset) &&
    offset >= 0 &&
    offset <= 600
  );
}

export function previewEnd(start: string, duration?: number) {
  if (!validStart(start)) return null;
  const offset = Number(start);
  const end = offset + 60;
  if (duration === undefined || !Number.isFinite(duration) || duration <= 0)
    return end;
  return offset < duration ? Math.min(end, duration) : null;
}

export function uploadQuery(
  fixture: string | undefined,
  start: string,
  rights: boolean,
  analyze: boolean,
) {
  if (!fixture || !rights || !validStart(start)) return null;
  const query = new URLSearchParams({
    fixture,
    start: String(Number(start)),
    rights: "1",
  });
  if (analyze) query.set("analyze", "1");
  return query;
}

// The server owns the metadata of a submitted job. This copy drives the form.
export const UNVERIFIED = {
  key: "unverified",
  unverified: true,
  league: "",
  season: "",
  date: "",
  home: "HOME",
  away: "AWAY",
  source: "Unverified",
};

export function rightsText(fixture?: { unverified?: boolean }) {
  return fixture?.unverified
    ? "I have permission to process this footage"
    : "I confirm this footage matches the selected fixture and I have permission to process it.";
}
