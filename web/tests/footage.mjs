import assert from "node:assert/strict";
import test from "node:test";
import { GET, POST, DELETE } from "../app/api/footage/[...parts]/route.ts";

test("a paused video stays readable beyond the initial response deadline", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  let signal;
  t.mock.method(AbortSignal, "timeout", (ms) => {
    const timeout = new AbortController();
    setTimeout(() => timeout.abort(), ms);
    return timeout.signal;
  });
  t.mock.method(globalThis, "fetch", async (_, options) => {
    signal = options.signal;
    return new Response("video", { headers: { "content-type": "video/mp4" } });
  });
  const result = await call("GET", "jobs/" + id + "/preview");
  t.mock.timers.tick(130000);
  assert.equal(signal.aborted, false);
  assert.equal(await result.text(), "video");
});

const site = "http://localhost:3000";
const id = "b".repeat(32);
function call(method, path, extra = {}, body) {
  const url = site + "/api/footage/" + path;
  const request = new Request(url, {
    method,
    body,
    headers: {
      host: "localhost:3000",
      origin: site,
      "X-MatchLens": "1",
      ...extra,
    },
  });
  return { GET, POST, DELETE }[method](request, {
    params: Promise.resolve({ parts: path.split("?")[0].split("/") }),
  });
}

test("footage writes are local, explicit and narrowly routed", async (t) => {
  const fetch = t.mock.method(globalThis, "fetch", () => assert.fail());
  for (const headers of [
    { origin: "https://example.org" },
    { host: "other" },
    { "X-MatchLens": "" },
    { "sec-fetch-site": "cross-site" },
  ]) {
    assert.ok((await call("POST", "jobs?demo=1", headers)).status >= 400);
    assert.ok((await call("DELETE", "jobs/" + id, headers)).status >= 400);
  }
  for (const path of [
    "jobs/../preview",
    "jobs/" + id + "/source",
    "jobs/" + id + "/preview?file=x",
  ]) {
    assert.ok((await call("GET", path)).status >= 400);
  }
  assert.equal((await call("POST", "jobs?demo=1&demo=1")).status, 422);
  assert.equal(
    (
      await call("POST", "jobs", {
        "content-length": String(1024 ** 3 + 1),
      })
    ).status,
    413,
  );
  assert.equal(fetch.mock.callCount(), 0);
});

test("raw clip body is streamed without cookies, filename or credentials", async (t) => {
  t.mock.method(globalThis, "fetch", async (url, options) => {
    assert.equal(url.origin, "http://127.0.0.1:8000");
    assert.equal(url.pathname, "/api/footage/jobs");
    assert.equal(options.duplex, "half");
    assert.equal(options.redirect, "error");
    assert.equal(options.headers.get("x-matchlens"), "1");
    for (const name of ["cookie", "authorization", "content-disposition"])
      assert.equal(options.headers.get(name), null);
    assert.equal(await new Response(options.body).text(), "test");
    return Response.json({ id, state: "queued" }, { status: 202 });
  });
  const r = await call(
    "POST",
    "jobs?rights=1&start=0&fixture=local-1",
    {
      "content-length": "4",
      cookie: "private",
      authorization: "private",
      "content-disposition": "private",
    },
    "test",
  );
  assert.equal(r.status, 202);
  assert.deepEqual(await r.json(), { id, state: "queued" });
});

test("media seeking preserves partial responses and privacy headers", async (t) => {
  t.mock.method(globalThis, "fetch", async (_, options) => {
    assert.equal(options.headers.get("range"), "bytes=2-5");
    return new Response("part", {
      status: 206,
      headers: {
        "content-type": "video/mp4",
        "content-range": "bytes 2-5/900",
        "set-cookie": "private",
      },
    });
  });
  const path = "jobs/" + id + "/preview";
  const r = await call("GET", path, { range: "bytes=2-5" });
  assert.equal(r.status, 206);
  assert.equal(r.headers.get("content-range"), "bytes 2-5/900");
  assert.match(r.headers.get("cache-control"), /no-store/);
  assert.equal(r.headers.get("set-cookie"), null);
  assert.equal(await r.text(), "part");
  assert.equal(
    (await call("GET", path, { range: "bytes=0-1,4-5" })).status,
    416,
  );
});

test("vision uses only an existing job and a local bodyless request", async (t) => {
  const path = "jobs/" + id + "/vision";
  const fetch = t.mock.method(globalThis, "fetch", async (url, options) => {
    assert.equal(url.pathname, "/api/footage/" + path);
    assert.equal(options.body, undefined);
    return Response.json({ state: "processing", progress: 0 });
  });
  for (const method of ["GET", "POST", "DELETE"]) {
    assert.equal(
      (await call(method, path, { origin: "https://other.test" })).status,
      403,
    );
    assert.match(
      (await call(method, path)).headers.get("cache-control"),
      /no-store/,
    );
  }
  assert.equal((await call("POST", path + "?demo=1")).status, 422);
  assert.equal(
    (await call("POST", path, { "content-length": "1" }, "x")).status,
    400,
  );
  assert.equal(fetch.mock.callCount(), 3);
});

test("one-step analysis streams large recordings under a hard 1 GiB limit", async (t) => {
  const path = "jobs?rights=1&start=0&fixture=official-1&analyze=1";
  const fetch = t.mock.method(globalThis, "fetch", async (url, options) => {
    assert.equal(url.searchParams.get("analyze"), "1");
    assert.equal(options.headers.get("content-length"), String(1024 ** 3));
    assert.ok(options.body instanceof ReadableStream);
    assert.equal(options.duplex, "half");
    return Response.json({ id, state: "queued" }, { status: 202 });
  });
  const headers = { "content-length": String(1024 ** 3) };
  assert.equal((await call("POST", path, headers, "test")).status, 202);
  for (const extra of ["&analyze=1", "&mode=demo", "&file=media"]) {
    assert.equal(
      (await call("POST", path + extra, headers, "test")).status,
      422,
    );
  }
  assert.equal(fetch.mock.callCount(), 1);
});

test("preflight verifies eligibility without a file or a second upload", async (t) => {
  const path = "preflight?rights=1&fixture=local-1&start=0&analyze=1";
  const fetch = t.mock.method(globalThis, "fetch", async (url, options) => {
    assert.equal(options.body, undefined);
    assert.equal(url.pathname, "/api/footage/preflight");
    return Response.json({ error: "Busy" }, { status: 409 });
  });
  assert.equal((await call("POST", path)).status, 409);
  assert.ok(
    (await call("POST", path, { "content-length": "1" }, "x")).status >= 400,
  );
  assert.equal(fetch.mock.callCount(), 1);
});

test("large active uploads can progress past 125s but still time out", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  t.mock.method(globalThis, "fetch", async (_, { signal }) => {
    t.mock.timers.tick(130000);
    assert.equal(signal.aborted, false);
    t.mock.timers.tick(120000);
    assert.equal(signal.aborted, true);
    throw new Error("timed out");
  });
  const r = await call(
    "POST",
    "jobs?rights=1",
    { "content-length": String(1024 ** 3) },
    "x",
  );
  assert.equal(r.status, 408);
});
