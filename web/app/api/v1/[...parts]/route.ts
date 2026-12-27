const paging = ["limit", "offset"];
const catalogue = new Map([
  ["competitions", paging],
  ["seasons", [...paging, "competition_id"]],
  [
    "matches",
    [
      ...paging,
      "competition_id",
      "season_id",
      "team_id",
      "date_from",
      "date_to",
      "synthetic",
      "has_tracking",
    ],
  ],
]);
const sections = new Map([
  ["stats", []],
  ["lineups", []],
  ["passing", ["period", "minute_from", "minute_to"]],
  ["tracking", ["period", "start", "seconds"]],
  ["events", [...paging, "type", "team_id", "player_id", "period"]],
]);

function allowedQuery(parts: string[]) {
  const [resource, id, section] = parts;
  if (parts.length === 1) return catalogue.get(resource);
  if (resource !== "matches" || !/^[1-9]\d{0,18}$/.test(id)) return;
  if (parts.length === 2) return [];
  if (parts.length === 3) return sections.get(section);
}

const headers = {
  "Cache-Control": "private, no-store",
  "Content-Type": "application/json",
  "X-Content-Type-Options": "nosniff",
  "Cross-Origin-Resource-Policy": "same-origin",
};

function failure(status: number, code: string, message: string) {
  return Response.json({ error: { code, message } }, { status, headers });
}

export async function GET(
  request: Request,
  context: { params: Promise<{ parts: string[] }> },
) {
  const host = request.headers.get("host") ?? "";
  if (!/^(localhost|127\.0\.0\.1)(:\d{1,5})?$/i.test(host)) {
    return failure(400, "invalid_host", "Use localhost or 127.0.0.1.");
  }
  const { parts } = await context.params;
  const allowed = allowedQuery(parts);
  if (!allowed) return failure(404, "not_found", "Resource not found.");

  const target = new URL("http://127.0.0.1:8000/api/v1/" + parts.join("/"));
  for (const [key, value] of new URL(request.url).searchParams) {
    if (!allowed.includes(key) || target.searchParams.has(key)) {
      return failure(422, "invalid_request", "Invalid query parameters.");
    }
    target.searchParams.set(key, value);
  }

  const timeout = AbortSignal.timeout(15000);
  try {
    const response = await fetch(target, {
      cache: "no-store",
      credentials: "omit",
      redirect: "error",
      signal: AbortSignal.any([timeout, request.signal]),
    });
    if (response.status === 404)
      return failure(404, "not_found", "Record not found.");
    if (response.status === 422) {
      const body = await response.json().catch(() => null);
      if (parts[2] === "tracking" && body?.error?.code === "empty_window")
        return failure(422, "empty_window", "Tracking gap.");
      return failure(422, "invalid_request", "Invalid query parameters.");
    }
    if (response.status === 503)
      return failure(503, "unavailable", "Local data unavailable.");
    if (
      response.status === 200 &&
      response.headers.get("content-type")?.split(";")[0] === "application/json"
    ) {
      // Validate the body but preserve the original numbers, including 64-bit IDs.
      const body = await response.text();
      JSON.parse(body);
      return new Response(body, { headers });
    }
    return failure(502, "invalid_response", "Unexpected local API response.");
  } catch (error) {
    if (timeout.aborted) return failure(504, "timeout", "Local API timed out.");
    if (error instanceof SyntaxError)
      return failure(502, "invalid_response", "Unexpected local API response.");
    return failure(503, "unavailable", "Local API unavailable.");
  }
}
