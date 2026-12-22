import { describe, expect, it, vi } from "vitest";
import { forwardApiRequest, isApiPath, type Fetch } from "../../src/main/api-proxy.js";

function appRequest(path: string, init?: RequestInit): Request {
  // Node's Request needs an http(s) URL; only the path and query matter here.
  return new Request(`http://app.invalid${path}`, init);
}

function upstream(body = '{"data":[]}', init: ResponseInit = {}): Response {
  return new Response(body, {
    status: 200,
    headers: {
      "content-type": "application/json",
      "x-request-id": "r1",
      "set-cookie": "a=b",
      "ratelimit-remaining": "9",
    },
    ...init,
  });
}

describe("forwardApiRequest", () => {
  it("forwards to the server with the API key and filtered headers", async () => {
    const fetch = vi.fn<Fetch>().mockResolvedValue(upstream());
    const response = await forwardApiRequest(
      appRequest("/api/v1/events?limit=5", {
        headers: { accept: "application/json", cookie: "x=y" },
      }),
      { serverUrl: "https://wn.example/base", apiKey: "wnk_k", fetch },
    );
    const [url, init] = fetch.mock.calls[0] ?? [];
    expect(url).toBe("https://wn.example/base/api/v1/events?limit=5");
    const headers = new Headers(init?.headers);
    expect(headers.get("x-api-key")).toBe("wnk_k");
    expect(headers.get("accept")).toBe("application/json");
    expect(headers.get("cookie")).toBeNull();
    expect(init?.redirect).toBe("error");
    expect(response.status).toBe(200);
    expect(response.headers.get("x-request-id")).toBe("r1");
    expect(response.headers.get("ratelimit-remaining")).toBe("9");
    expect(response.headers.get("set-cookie")).toBeNull();
    expect(await response.text()).toBe('{"data":[]}');
  });

  it("sends no key header when none is stored, and passes POST bodies", async () => {
    const fetch = vi.fn<Fetch>().mockResolvedValue(upstream());
    await forwardApiRequest(
      appRequest("/api/v1/analysis/ask", {
        method: "POST",
        body: '{"question":"x"}',
        headers: { "content-type": "application/json" },
      }),
      { serverUrl: "http://localhost:8000", apiKey: null, fetch },
    );
    const init = fetch.mock.calls[0]?.[1];
    expect(new Headers(init?.headers).has("x-api-key")).toBe(false);
    expect(new TextDecoder().decode(init?.body as ArrayBuffer)).toBe('{"question":"x"}');
  });

  it("answers with Problem Details when it cannot forward", async () => {
    const failing = vi.fn<Fetch>().mockRejectedValue(new TypeError("network"));
    const unconfigured = await forwardApiRequest(appRequest("/api/v1/events"), {
      serverUrl: null,
      apiKey: null,
      fetch: failing,
    });
    expect(unconfigured.status).toBe(503);
    expect(await unconfigured.json()).toMatchObject({ code: "desktop_not_configured" });
    const unreachable = await forwardApiRequest(appRequest("/api/v1/events"), {
      serverUrl: "https://wn.example",
      apiKey: null,
      fetch: failing,
    });
    expect(unreachable.status).toBe(502);
    expect(await unreachable.json()).toMatchObject({ code: "desktop_server_unreachable" });
    const put = await forwardApiRequest(appRequest("/api/v1/events", { method: "PUT" }), {
      serverUrl: "https://wn.example",
      apiKey: null,
      fetch: failing,
    });
    expect(put.status).toBe(405);
  });
});

describe("isApiPath", () => {
  it("matches only /api paths", () => {
    expect(isApiPath("/api/v1/events")).toBe(true);
    expect(isApiPath("/api")).toBe(true);
    expect(isApiPath("/apiary")).toBe(false);
    expect(isApiPath("/countries")).toBe(false);
  });
});
