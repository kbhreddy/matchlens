// Forward only the local footage protocol. Never forward cookies, filenames or credentials.
type Context = { params: Promise<{ parts: string[] }> };
const privacy = {
  "Cache-Control": "private, no-store",
  "Cross-Origin-Resource-Policy": "same-origin",
  "X-Content-Type-Options": "nosniff",
};
const fail = (error: string, status = 400) =>
  Response.json({ error }, { status, headers: privacy });

async function forward(request: Request, context: Context) {
  const host = request.headers.get("host") ?? "";
  if (!/^(localhost|127\.0\.0\.1)(:\d{1,5})?$/i.test(host))
    return fail("Use localhost or 127.0.0.1.");
  const method = request.method;
  const origin = request.headers.get("origin");
  const site = request.headers.get("sec-fetch-site");
  if (
    (origin && origin !== "http://" + host) ||
    (site && site !== "same-origin" && site !== "none") ||
    (method !== "GET" && request.headers.get("x-matchlens") !== "1")
  )
    return fail("Use the local footage workspace.", 403);
  const { parts } = await context.params;
  const path = parts.join("/");
  const job = /^jobs\/[a-f0-9]{32}$/.test(path);
  const upload = path === "jobs" || path === "preflight";
  const video = /^jobs\/[a-f0-9]{32}\/preview$/.test(path);
  const vision = /^jobs\/[a-f0-9]{32}\/vision$/.test(path);
  if (
    !(method === "GET" && (path === "catalogue" || job || video || vision)) &&
    !(method === "POST" && (upload || path === "lookup" || vision)) &&
    !(method === "DELETE" && (job || vision))
  )
    return fail("Unknown footage resource.", 404);
  const target = new URL("http://127.0.0.1:8000/api/footage/" + path);
  for (const [key, value] of new URL(request.url).searchParams) {
    if (
      !upload ||
      !["fixture", "start", "rights", "demo", "analyze"].includes(key) ||
      target.searchParams.has(key) ||
      !/^[a-z0-9-]{1,40}$/.test(value)
    )
      return fail("Invalid clip settings.", 422);
    target.searchParams.set(key, value);
  }
  const headers = new Headers({
    "accept-encoding": "identity",
    "x-matchlens": "1",
  });
  const range = request.headers.get("range");
  if (video && range) {
    if (!/^bytes=\d{0,12}-\d{0,12}$/.test(range))
      return fail("Use one byte range.", 416);
    headers.set("range", range);
  }
  const deadline = new AbortController();
  const options: RequestInit & { duplex?: "half" } = {
    method,
    headers,
    credentials: "omit",
    redirect: "error",
    cache: "no-store",
    signal: AbortSignal.any([request.signal, deadline.signal]),
  };
  if (method === "POST") {
    if (
      (vision || path === "preflight") &&
      Number(request.headers.get("content-length"))
    )
      return fail("No additional data expected.");
    const length =
      request.headers.get("content-length") ?? (request.body ? "" : "0");
    if (
      !/^\d{1,12}$/.test(length) ||
      +length > (path === "lookup" ? 128 : 1024 ** 3)
    )
      return fail("Invalid upload size. Maximum clip size is 1 GiB.", 413);
    if (+length) {
      headers.set(
        "content-type",
        path === "lookup" ? "application/json" : "application/octet-stream",
      );
      headers.set("content-length", length);
      options.body = request.body;
      options.duplex = "half";
    }
  }
  const timer = setTimeout(
    () => deadline.abort(),
    path === "jobs" ? 245000 : 125000,
  );
  try {
    const result = await fetch(target, options);
    // Once media starts streaming, only the client should end a paused or slow read.
    if (video) clearTimeout(timer);
    const type = result.headers.get("content-type")?.split(";")[0];
    if (video && result.ok && type === "video/mp4") {
      const responseHeaders = new Headers({ ...privacy, "Content-Type": type });
      for (const key of ["accept-ranges", "content-length", "content-range"]) {
        const value = result.headers.get(key);
        if (value) responseHeaders.set(key, value);
      }
      return new Response(result.body, {
        status: result.status,
        headers: responseHeaders,
      });
    }
    if (
      type === "application/json" &&
      (result.status < 500 || result.status === 503)
    ) {
      const data = await result.json();
      if (result.ok || typeof data?.error === "string")
        return Response.json(data, { status: result.status, headers: privacy });
    }
    if (result.status === 416) return fail("Invalid video range.", 416);
  } catch {
    if (path === "jobs" && deadline.signal.aborted)
      return fail("Upload timed out. Try a shorter clip.", 408);
    // Do not expose error details, paths or upstream response bodies.
  } finally {
    clearTimeout(timer);
  }
  return fail("Local footage service unavailable. Check FastAPI.", 503);
}
export { forward as GET, forward as POST, forward as DELETE };
