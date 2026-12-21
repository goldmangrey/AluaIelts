import type { NextRequest } from "next/server";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

const BACKEND_BASE =
  process.env.SPEAKING_LAB_BACKEND_URL?.replace(/\/$/, "") ||
  "http://127.0.0.1:8000/api/v1/speaking";

async function handleProxy(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  if (process.env.NODE_ENV === "production") {
    return Response.json({ error: "Not found" }, { status: 404 });
  }

  const { path } = await context.params;
  if (!path.length || path.some((s) => s === "." || s === "..")) {
    return Response.json({ error: "Invalid path" }, { status: 400 });
  }

  const target = `${BACKEND_BASE}/${path.map(encodeURIComponent).join("/")}`;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 45_000);
  const onAbort = () => controller.abort();
  request.signal.addEventListener("abort", onAbort, { once: true });

  try {
    const headers = new Headers();
    const contentType = request.headers.get("content-type");
    if (contentType) headers.set("content-type", contentType);
    const accept = request.headers.get("accept");
    if (accept) headers.set("accept", accept);

    const body =
      request.method === "GET" || request.method === "HEAD"
        ? undefined
        : await request.arrayBuffer();

    const upstream = await fetch(target, {
      method: request.method,
      headers,
      body,
      signal: controller.signal,
    });

    const respHeaders = new Headers();
    const upstreamType = upstream.headers.get("content-type");
    if (upstreamType) respHeaders.set("content-type", upstreamType);
    respHeaders.set("cache-control", "no-store");

    return new Response(await upstream.arrayBuffer(), {
      status: upstream.status,
      headers: respHeaders,
    });
  } catch (err) {
    const isAbort = err instanceof Error && err.name === "AbortError";
    return Response.json(
      { detail: isAbort ? "Request aborted or timed out" : "Backend unavailable" },
      { status: isAbort ? 504 : 502 },
    );
  } finally {
    clearTimeout(timer);
    request.signal.removeEventListener("abort", onAbort);
  }
}

export { handleProxy as GET, handleProxy as POST };
