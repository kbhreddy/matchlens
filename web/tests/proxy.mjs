import assert from "node:assert/strict";
import test from "node:test";
import { GET } from "../app/api/v1/[...parts]/route.ts";

function read(parts, query = "", host = "localhost:3000") {
  const request = new Request(
    "http://localhost:3000/api/v1/" + parts.join("/") + query,
    {
      headers: { host, authorization: "private", cookie: "private" },
    },
  );
  return GET(request, { params: Promise.resolve({ parts }) });
}

test("only browser resources and their own filters reach the loopback API", async (t) => {
  const body = '{"id":9223372036854775807,"score":null}';
  const fetch = t.mock.method(
    globalThis,
    "fetch",
    async () =>
      new Response(body, {
        headers: {
          "content-type": "application/json",
          "set-cookie": "private",
        },
      }),
  );
  for (const path of [
    "matches?has_tracking=true&offset=1",
    "seasons?competition_id=2",
    "competitions",
    "matches/1",
    "matches/1/stats",
    "matches/1/lineups",
    "matches/1/passing?period=2&minute_from=0&minute_to=60",
    "matches/1/events?type=Ball+Receipt",
    "matches/1/tracking?start=4&seconds=1",
  ]) {
    const [route, query] = path.split("?");
    const result = await read(route.split("/"), query ? "?" + query : "");
    assert.equal(await result.text(), body);
    assert.match(result.headers.get("cache-control"), /no-store/);
    assert.equal(result.headers.get("set-cookie"), null);
    const [target, options] = fetch.mock.calls.at(-1).arguments;
    assert.equal(String(target), "http://127.0.0.1:8000/api/v1/" + path);
    assert.equal(options.headers, undefined);
    assert.equal(options.credentials, "omit");
    assert.equal(options.redirect, "error");
    assert.equal(options.cache, "no-store");
    assert.ok(options.signal instanceof AbortSignal);
  }
});

test("rejects unrelated hosts, routes, encoded separators and ambiguous filters", async (t) => {
  const fetch = t.mock.method(globalThis, "fetch", () => assert.fail());
  assert.equal((await read(["matches"], "", "localhost.example")).status, 400);
  for (const parts of [
    ["health"],
    ["matches", "0"],
    ["matches", ".."],
    ["matches", "1/stats"],
    ["matches", "2", "players"],
    ["matches", "1", "events", "3"],
  ]) {
    assert.equal((await read(parts)).status, 404);
  }
  for (const query of ["?limit=1&limit=2", "?token=private", "?period=1"]) {
    assert.equal((await read(["matches"], query)).status, 422);
  }
  for (const query of ["?team_id=1", "?period=1&period=2", "?limit=1"]) {
    assert.equal((await read(["matches", "1", "passing"], query)).status, 422);
  }
  assert.equal(fetch.mock.callCount(), 0);
});

test("failures never disclose upstream content or exception details", async (t) => {
  const fetch = t.mock.method(globalThis, "fetch", () => {
    throw Error("private");
  });
  assert.equal((await read(["matches"])).status, 503);
  for (const status of [200, 302, 404, 422, 500, 503]) {
    fetch.mock.mockImplementation(
      () =>
        new Response("private", {
          status,
          headers: { "content-type": "application/json" },
        }),
    );
    const result = await read(["matches"]);
    assert.equal(
      result.status,
      [404, 422, 503].includes(status) ? status : 502,
    );
    assert.doesNotMatch(await result.text(), /private/);
    assert.match(result.headers.get("cache-control"), /no-store/);
  }
});

test("timeouts have a distinct sanitized error", async (t) => {
  t.mock.method(AbortSignal, "timeout", () => AbortSignal.abort());
  t.mock.method(globalThis, "fetch", (_, { signal }) =>
    signal.throwIfAborted(),
  );
  const result = await read(["matches"]);
  assert.equal(result.status, 504);
  assert.equal((await result.json()).error.code, "timeout");
});
test("a tracking gap reaches playback without the upstream detail", async (t) => {
  t.mock.method(globalThis, "fetch", async () =>
    Response.json(
      { error: { code: "empty_window", message: "private" } },
      { status: 422 },
    ),
  );
  const response = await read(["matches", "1", "tracking"]);
  assert.deepEqual(await response.json(), {
    error: { code: "empty_window", message: "Tracking gap." },
  });
});
