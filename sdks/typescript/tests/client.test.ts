import { describe, expect, it } from "vitest";

import {
  ApiConnectionError,
  AuthenticationError,
  ConfigurationError,
  NotFoundError,
  RateLimitError,
  ServerError,
  ValidationError,
  WorldNexus,
  type ClientOptions,
} from "../src/index.js";
import * as fixtures from "./fixtures.js";

type Answer = Response | ((url: string) => Response | Promise<Response>);

function recorder(...answers: Answer[]) {
  const urls: URL[] = [];
  const inits: RequestInit[] = [];
  const sleeps: number[] = [];
  const client = (options: ClientOptions = {}) =>
    new WorldNexus({
      apiUrl: "http://wn.test",
      sleep: async (ms) => {
        sleeps.push(ms);
      },
      fetch: async (url, init) => {
        urls.push(new URL(url));
        inits.push(init);
        const answer = answers.shift();
        if (!answer) throw new Error("no more answers");
        return typeof answer === "function" ? answer(url) : answer;
      },
      ...options,
    });
  return { client, urls, inits, sleeps };
}

describe("events", () => {
  it("search sends filters and returns a typed page", async () => {
    const r = recorder(fixtures.ok(fixtures.page([fixtures.event()], "c2")));
    const page = await r.client().events.search({
      query: "quake",
      countries: ["jp", "np"],
      severities: ["severe", "extreme"],
      since: new Date("2026-12-01T00:00:00Z"),
      bbox: [130, 30, 145, 45],
      limit: 10,
    });
    const url = r.urls[0]!;
    expect(url.pathname).toBe("/api/v1/events");
    expect(url.searchParams.getAll("country")).toEqual(["JP", "NP"]);
    expect(url.searchParams.getAll("severity")).toEqual(["severe", "extreme"]);
    expect(url.searchParams.get("start")).toBe("2026-12-01T00:00:00.000Z");
    expect(url.searchParams.get("bbox")).toBe("130,30,145,45");
    expect(url.searchParams.has("cursor")).toBe(false);
    expect(r.inits[0]!.method).toBe("GET");
    expect(r.inits[0]!.redirect).toBe("manual");
    expect(page.nextCursor).toBe("c2");
    expect(page.requestId).toBe("req-1");
    expect(page.items[0]!.title).toBe("SYNTHETIC event 1");
    expect(page.sources[0]!.attribution).toBe("SYNTHETIC attribution");
  });

  it("iterate follows cursors and stops at maxItems", async () => {
    const r = recorder(
      fixtures.ok(fixtures.page([fixtures.event(1), fixtures.event(2)], "c2")),
      fixtures.ok(fixtures.page([fixtures.event(3), fixtures.event(4)], "c3")),
    );
    const titles: string[] = [];
    for await (const e of r.client().events.iterate({ query: "x", maxItems: 3, pageSize: 2 })) {
      titles.push(e.title);
    }
    expect(titles).toEqual(["SYNTHETIC event 1", "SYNTHETIC event 2", "SYNTHETIC event 3"]);
    expect(r.urls[1]!.searchParams.get("cursor")).toBe("c2");
    expect(r.urls).toHaveLength(2);
  });

  it("get validates the id and returns the detail", async () => {
    const r = recorder(fixtures.ok(fixtures.detail()));
    const client = r.client();
    await expect(client.events.get("../admin")).rejects.toThrow(TypeError);
    const detail = await client.events.get(fixtures.EVENT_ID.toUpperCase());
    expect(r.urls[0]!.pathname).toBe(`/api/v1/events/${fixtures.EVENT_ID}`);
    expect(detail.first_seen_at).toBe("2026-12-01T00:01:00Z");
  });

  it("rejects bad arguments before any request", async () => {
    const r = recorder();
    const client = r.client();
    await expect(client.events.search({ since: "2026-12-01T00:00:00" })).rejects.toThrow(/offset/);
    await expect(client.events.search({ limit: 500 })).rejects.toThrow(RangeError);
    await expect(client.countries.get("J/P")).rejects.toThrow(TypeError);
    expect(r.urls).toHaveLength(0);
  });
});

describe("other resources", () => {
  it("earthquakes, weather, countries, sources and status", async () => {
    const r = recorder(
      fixtures.ok(fixtures.page([fixtures.quake()])),
      fixtures.ok(fixtures.page([])),
      fixtures.ok([{ code: "JP", alpha3: "JPN", name: "Japan" }]),
      fixtures.ok({ code: "JP", alpha3: "JPN", name: "Japan" }),
      fixtures.ok({ status: "ok", version: "0.1.0", environment: "test" }),
      fixtures.ok({ status: "ready", checks: {} }),
      fixtures.ok([fixtures.provider()]),
    );
    const client = r.client();
    const quakes = await client.earthquakes.list({ minMagnitude: 5.5 });
    expect(quakes.items[0]!.earthquake.magnitude).toBe(5.1);
    expect(r.urls[0]!.searchParams.get("min_magnitude")).toBe("5.5");
    await client.weather.list({ place: "Osaka" });
    expect(r.urls[1]!.searchParams.get("q")).toBe("Osaka");
    expect((await client.countries.list())[0]!.alpha3).toBe("JPN");
    expect((await client.countries.get("jpn")).name).toBe("Japan");
    expect(r.urls[3]!.pathname).toBe("/api/v1/countries/JPN");
    const status = await client.status();
    expect(status.readiness.status).toBe("ready");
    expect(status.providers[0]!.slug).toBe("synthetic-source");
  });
});

describe("configuration", () => {
  it("sends the API key and normalizes the URL", async () => {
    const r = recorder(fixtures.ok([]));
    const client = r.client({ apiUrl: "https://wn.example/api/v1/", apiKey: " wnx_abc_secret " });
    expect(client.apiUrl).toBe("https://wn.example");
    expect(client.hasApiKey).toBe(true);
    await client.countries.list();
    const headers = r.inits[0]!.headers as Record<string, string>;
    expect(headers["X-API-Key"]).toBe("wnx_abc_secret");
    expect(headers["User-Agent"]).toMatch(/^worldnexus-sdk-typescript\//);
    expect(r.urls[0]!.href).toBe("https://wn.example/api/v1/countries");
  });

  it("rejects unusable URLs", () => {
    expect(() => new WorldNexus({ apiUrl: "ftp://x" })).toThrow(ConfigurationError);
    expect(() => new WorldNexus({ apiUrl: "https://u:p@x" })).toThrow(/credentials/);
    expect(() => new WorldNexus({ apiUrl: "https://x/?k=1" })).toThrow(/query/);
    expect(() => new WorldNexus({ apiUrl: "not a url" })).toThrow(ConfigurationError);
  });
});

describe("retries and errors", () => {
  it("retries 503 with backoff, then succeeds", async () => {
    const r = recorder(fixtures.problem(503, "unavailable"), fixtures.ok([]));
    expect(await r.client().countries.list()).toEqual([]);
    expect(r.urls).toHaveLength(2);
    expect(r.sleeps[0]).toBeGreaterThanOrEqual(250);
    expect(r.sleeps[0]).toBeLessThanOrEqual(500);
  });

  it("honours Retry-After, capped by maxRetryWaitMs", async () => {
    const r = recorder(
      fixtures.problem(429, "rate_limited", {}, { "Retry-After": "7" }),
      fixtures.problem(429, "rate_limited", {}, { "Retry-After": "120" }),
      fixtures.ok([]),
    );
    await r.client().countries.list();
    expect(r.sleeps).toEqual([7000, 30000]);
  });

  it("throws RateLimitError when retries run out", async () => {
    const limited = () =>
      fixtures.problem(429, "rate_limited", { detail: "slow down" }, { "Retry-After": "3" });
    const r = recorder(limited, limited);
    const error = await r
      .client({ maxRetries: 1 })
      .countries.list()
      .catch((e: unknown) => e);
    expect(error).toBeInstanceOf(RateLimitError);
    expect((error as RateLimitError).retryAfter).toBe(3);
    expect((error as RateLimitError).code).toBe("rate_limited");
    expect((error as RateLimitError).requestId).toBe("req-err");
    expect(String(error)).toContain("slow down");
  });

  it("maps statuses to error classes without retrying", async () => {
    const r = recorder(
      fixtures.problem(404, "not_found"),
      fixtures.problem(401, "invalid_api_key"),
      fixtures.problem(422, "validation_error", {
        errors: [{ location: ["query", "limit"], message: "too big", type: "x" }],
      }),
      fixtures.problem(500, "internal_error"),
    );
    const client = r.client();
    await expect(client.events.get(fixtures.EVENT_ID)).rejects.toBeInstanceOf(NotFoundError);
    await expect(client.countries.list()).rejects.toBeInstanceOf(AuthenticationError);
    const invalid = await client.countries.list().catch((e: unknown) => e);
    expect(invalid).toBeInstanceOf(ValidationError);
    expect((invalid as ValidationError).errors[0]!.message).toBe("too big");
    await expect(client.countries.list()).rejects.toBeInstanceOf(ServerError);
    expect(r.sleeps).toEqual([]);
  });

  it("retries network failures, then throws ApiConnectionError", async () => {
    const refuse = () => {
      throw new TypeError("fetch failed");
    };
    const r = recorder(refuse, refuse, refuse);
    await expect(r.client().countries.list()).rejects.toBeInstanceOf(ApiConnectionError);
    expect(r.urls).toHaveLength(3);
  });

  it("treats non-API answers and redirects as connection errors", async () => {
    const r = recorder(
      new Response("<html>not the API</html>", { status: 200 }),
      new Response(null, { status: 302, headers: { Location: "https://elsewhere.example" } }),
    );
    const client = r.client();
    await expect(client.countries.list()).rejects.toThrow(/not a WorldNexus document/);
    await expect(client.countries.list()).rejects.toThrow(/redirect/);
    expect(r.urls).toHaveLength(2);
  });
});
