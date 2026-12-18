/*
 * A fetch stub for component tests. Tests describe the API responses they
 * need; every body here is test input, never real data. Unmatched requests
 * fail loudly so a test can't silently depend on an unmocked endpoint.
 */

export type MockHandler = (url: URL, request: Request) => Response | Promise<Response>;

export function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      "content-type": status >= 400 ? "application/problem+json" : "application/json",
      "x-request-id": "test-request",
    },
  });
}

/** `{data, meta}` envelope, as the API returns it. */
export function envelope(data: unknown, status = 200): Response {
  return json({ data, meta: { request_id: "test-request" } }, status);
}

export function problem(status: number, detail: string): Response {
  return json(
    { title: "Error", status, detail, code: "test_error", request_id: "test-request" },
    status,
  );
}

/** Routes by pathname. Returns the list of requested URLs for assertions. */
export function mockApi(routes: Record<string, MockHandler>): URL[] {
  const requested: URL[] = [];
  vi.stubGlobal("fetch", async (input: Request | string | URL) => {
    const request = input instanceof Request ? input : new Request(String(input));
    const url = new URL(request.url);
    requested.push(url);
    const handler = routes[url.pathname];
    if (!handler) throw new Error(`Unmocked API request: ${url.pathname}`);
    return handler(url, request);
  });
  return requested;
}

/** The default system endpoints: healthy API, no providers, two countries. */
export const systemRoutes: Record<string, MockHandler> = {
  "/api/v1/health": () => envelope({ status: "ok", version: "0.1.0", environment: "test" }),
  "/api/v1/health/ready": () =>
    envelope({
      status: "ok",
      checks: {
        database: { status: "ok", latency_ms: 1.5 },
        redis: { status: "ok", latency_ms: 0.5 },
      },
    }),
  "/api/v1/providers": () => envelope([]),
  "/api/v1/countries": () =>
    envelope([
      { code: "IN", alpha3: "IND", name: "India" },
      { code: "JP", alpha3: "JPN", name: "Japan" },
    ]),
};
