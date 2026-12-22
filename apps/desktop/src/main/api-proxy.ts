/*
 * Forwards the web app's /api requests to the configured WorldNexus server and
 * adds the API key there, so the key never reaches the renderer. The renderer
 * talks only to its own origin (connect-src 'self'), so the server needs no
 * CORS configuration for the desktop app.
 */

export const REQUEST_TIMEOUT_MS = 60_000;
const ALLOWED_METHODS = new Set(["GET", "HEAD", "POST"]);
const FORWARDED_REQUEST_HEADERS = ["accept", "accept-language", "content-type", "last-event-id"];
const FORWARDED_RESPONSE_HEADERS = [
  "cache-control",
  "content-disposition",
  "content-type",
  "ratelimit-limit",
  "ratelimit-policy",
  "ratelimit-remaining",
  "ratelimit-reset",
  "retry-after",
  "x-request-id",
];

export type Fetch = (input: string, init: RequestInit) => Promise<Response>;

export interface ProxyContext {
  serverUrl: string | null;
  apiKey: string | null;
  fetch: Fetch;
  timeoutMs?: number;
}

/** A Problem Details response like the API's own errors (ADR-0016). */
export function problem(status: number, title: string, code: string, detail: string): Response {
  return new Response(JSON.stringify({ type: "about:blank", title, status, detail, code }), {
    status,
    headers: { "Content-Type": "application/problem+json" },
  });
}

/** The upstream URL for an app URL such as worldnexus://app/api/v1/events?limit=5. */
export function upstreamUrl(serverUrl: string, appUrl: URL): string {
  return `${serverUrl}${appUrl.pathname}${appUrl.search}`;
}

export function isApiPath(pathname: string): boolean {
  return pathname === "/api" || pathname.startsWith("/api/");
}

export async function forwardApiRequest(
  request: Request,
  context: ProxyContext,
): Promise<Response> {
  if (!context.serverUrl) {
    return problem(
      503,
      "No server configured",
      "desktop_not_configured",
      "Set the WorldNexus server address in Desktop settings.",
    );
  }
  if (!ALLOWED_METHODS.has(request.method)) {
    return problem(
      405,
      "Method not allowed",
      "method_not_allowed",
      "The desktop app does not send this method.",
    );
  }
  const headers = new Headers();
  for (const name of FORWARDED_REQUEST_HEADERS) {
    const value = request.headers.get(name);
    if (value !== null) headers.set(name, value);
  }
  if (context.apiKey) headers.set("X-API-Key", context.apiKey);
  const init: RequestInit & { duplex?: "half" } = {
    method: request.method,
    headers,
    // Never follow a redirect: it could carry the API key to another host.
    redirect: "error",
    signal: AbortSignal.timeout(context.timeoutMs ?? REQUEST_TIMEOUT_MS),
  };
  if (request.method === "POST") {
    init.body = await request.arrayBuffer();
  }
  let upstream: Response;
  try {
    upstream = await context.fetch(upstreamUrl(context.serverUrl, new URL(request.url)), init);
  } catch {
    return problem(
      502,
      "Server unreachable",
      "desktop_server_unreachable",
      "The WorldNexus server did not answer. Check the address in Desktop settings and your connection.",
    );
  }
  const responseHeaders = new Headers();
  for (const name of FORWARDED_RESPONSE_HEADERS) {
    const value = upstream.headers.get(name);
    if (value !== null) responseHeaders.set(name, value);
  }
  return new Response(request.method === "HEAD" ? null : upstream.body, {
    status: upstream.status,
    statusText: upstream.statusText,
    headers: responseHeaders,
  });
}
