import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import {
  envelope,
  mockApi,
  problem,
  systemRoutes,
  type MockHandler,
} from "../../../tests/api-mock";
import { renderRoutes } from "../../../tests/render";
import { OverviewPage } from "./overview-page";

/*
 * The overview in list view (jsdom has no WebGL, and the list is the
 * accessible view of the same data). Every response here is test input
 * shaped like the API, not real events.
 */

const EVENT_A = "0190a000-0000-7000-8000-00000000000a";
const EVENT_B = "0190a000-0000-7000-8000-00000000000b";

const categories = [
  { slug: "natural-disaster", name: "Natural disasters", description: "", subcategories: [] },
  { slug: "weather", name: "Weather", description: "", subcategories: [] },
];

function feature(id: string, title: string, category: string, lon: number, lat: number) {
  return {
    type: "Feature",
    id,
    geometry: { type: "Point", coordinates: [lon, lat] },
    properties: {
      id,
      title,
      category,
      subcategory: null,
      severity: "moderate",
      occurred_at: "2026-12-18T10:00:00Z",
      place_name: null,
      precision: "exact",
    },
  };
}

const source = {
  slug: "fixture-source",
  name: "Fixture source",
  license: "Test licence",
  attribution: "Fixture attribution",
  homepage_url: null,
  terms_url: null,
};

function points(features: unknown[], total = features.length): MockHandler {
  return () => envelope({ features, total, truncated: total > features.length, sources: [source] });
}

function stats(overrides: Record<string, unknown> = {}): MockHandler {
  return () =>
    envelope({
      as_of: "2026-12-18T12:00:00Z",
      window: { start: "2026-12-18T10:00:00Z", end: "2026-12-18T12:00:00Z" },
      events_detected: 0,
      earthquakes: 0,
      active_weather_alerts: 0,
      countries_represented: 0,
      by_category: [],
      by_source: [],
      timeline: {
        bucket_seconds: 3600,
        buckets: [
          { start: "2026-12-18T10:00:00Z", count: 0 },
          { start: "2026-12-18T11:00:00Z", count: 0 },
        ],
      },
      ...overrides,
    });
}

function summary(id: string, title: string, category: string) {
  return {
    id,
    title,
    description: null,
    category: { slug: category, name: category },
    subcategory: null,
    status: "active",
    occurred_at: "2026-12-18T10:00:00Z",
    occurred_until: null,
    last_updated_at: "2026-12-18T10:05:00Z",
    severity: { level: "moderate", native: null, unit: null },
    country: null,
    location: null,
    source,
    source_url: null,
  };
}

function briefing(events: unknown[], findings: unknown[] = []) {
  return {
    generated_at: "2026-12-18T12:00:00Z",
    window_start: "2026-12-17T12:00:00Z",
    window_end: "2026-12-18T12:00:00Z",
    total_events: events.length,
    overview: [`${String(events.length)} events, in 1 country.`],
    events,
    findings,
    method: "Fixture method.",
    limitations: ["Fixture limitation."],
  };
}

function briefingEvent(id: string) {
  return {
    event_id: id,
    title: "Fixture storm",
    category: "weather",
    subcategory: null,
    severity_level: "severe",
    occurred_at: "2026-12-18T10:00:00Z",
    place_name: null,
    report_count: 1,
    reason: "Severity severe, 1 report",
    summary: null,
    sources: [
      {
        source_name: "Fixture source",
        source_url: id === EVENT_A ? "https://example.test/a" : null,
        attribution: "Fixture attribution",
        license: "Test licence",
        published_at: null,
        fetched_at: "2026-12-18T10:05:00Z",
      },
    ],
  };
}

const emptyPage: MockHandler = () => envelope({ items: [], page: { next_cursor: null, limit: 8 } });

function setup(path: string, pointsHandler: MockHandler, extra: Record<string, MockHandler> = {}) {
  const requested = mockApi({
    ...systemRoutes,
    "/api/v1/events/categories": () => envelope(categories),
    "/api/v1/events/points": pointsHandler,
    "/api/v1/events/stats": stats(),
    "/api/v1/events": emptyPage,
    "/api/v1/plugins/layers": () => envelope([]),
    "/api/v1/analysis/briefing": () => envelope(briefing([])),
    ...extra,
  });
  const view = renderRoutes([{ path: "/", element: <OverviewPage /> }], path);
  const pointRequests = () => requested.filter((u) => u.pathname === "/api/v1/events/points");
  return { ...view, requested, pointRequests };
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("OverviewPage", () => {
  it("lists the events the API returns, with their source attribution", async () => {
    setup(
      "/?view=list",
      points([
        feature(EVENT_A, "Fixture quake", "natural-disaster", 140, 35),
        feature(EVENT_B, "Fixture storm", "weather", -80, 25),
      ]),
    );
    expect(await screen.findByText("Fixture quake")).toBeInTheDocument();
    expect(screen.getByText("Fixture storm")).toBeInTheDocument();
    expect(screen.getByText("2 events")).toBeInTheDocument();
    expect(screen.getByTitle("Fixture attribution")).toHaveTextContent("Fixture source");
  });

  it("sends URL filters to the backend: categories, severity, region and time range", async () => {
    const { pointRequests } = setup(
      "/?view=list&cat=weather&sev=severe&region=europe&range=6h",
      points([]),
    );
    await waitFor(() => {
      expect(pointRequests()).toHaveLength(1);
    });
    const params = pointRequests()[0]?.searchParams;
    expect(params?.getAll("category")).toEqual(["weather"]);
    expect(params?.getAll("severity")).toEqual(["severe"]);
    expect(params?.get("bbox")).toBe("-25,34,45,72");
    const start = Date.parse(params?.get("start") ?? "");
    expect(Date.now() - start).toBeGreaterThan(5.9 * 3600_000);
    expect(Date.now() - start).toBeLessThan(6.1 * 3600_000);
  });

  it("refetches when a category is toggled and keeps it in the URL", async () => {
    const { pointRequests, router } = setup("/?view=list", points([]));
    const group = await screen.findByRole("group", { name: "Categories" });
    fireEvent.click(within(group).getByRole("button", { name: /Weather/ }));
    await waitFor(() => {
      expect(pointRequests().at(-1)?.searchParams.getAll("category")).toEqual(["weather"]);
    });
    expect(router.state.location.search).toContain("cat=weather");
    expect(within(group).getByRole("button", { name: /Weather/ })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  it("applies a plugin layer's filters and clears them on a second press", async () => {
    const layer = {
      plugin: "fixture-plugin",
      id: "fixture-plugin/severe",
      title: "FIXTURE severe hazards",
      description: "FIXTURE layer",
      categories: ["natural-disaster"],
      severities: ["severe", "extreme"],
    };
    const { pointRequests, router } = setup("/?view=list", points([]), {
      "/api/v1/plugins/layers": () => envelope([layer]),
    });
    const button = await screen.findByRole("button", { name: /FIXTURE severe hazards/ });
    expect(button).toHaveAttribute("aria-pressed", "false");
    fireEvent.click(button);
    await waitFor(() => {
      expect(pointRequests().at(-1)?.searchParams.getAll("severity")).toEqual([
        "severe",
        "extreme",
      ]);
    });
    expect(pointRequests().at(-1)?.searchParams.getAll("category")).toEqual(["natural-disaster"]);
    expect(router.state.location.search).toContain("cat=natural-disaster");
    expect(button).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(button);
    await waitFor(() => {
      expect(router.state.location.search).not.toContain("cat=");
    });
  });

  it("shows no plugin layers section when no plugin contributes one", async () => {
    setup("/?view=list", points([]));
    await screen.findByText("0 events");
    expect(screen.queryByRole("heading", { name: "Plugin layers" })).not.toBeInTheDocument();
  });

  it("opens an event's details when it is selected", async () => {
    const { router, requested } = setup(
      "/?view=list",
      points([feature(EVENT_A, "Fixture quake", "natural-disaster", 140, 35)]),
      { [`/api/v1/events/${EVENT_A}`]: () => problem(404, "Not found") },
    );
    fireEvent.click(await screen.findByText("Fixture quake"));
    await waitFor(() => {
      expect(router.state.location.search).toContain(`event=${EVENT_A}`);
    });
    await waitFor(() => {
      expect(requested.some((u) => u.pathname === `/api/v1/events/${EVENT_A}`)).toBe(true);
    });
  });

  it("says when nothing matches the filters and offers to clear them", async () => {
    const { router } = setup("/?view=list&cat=weather", points([]));
    expect(await screen.findByText("No events match these filters")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Clear filters" }));
    await waitFor(() => {
      expect(router.state.location.search).not.toContain("cat=");
    });
  });

  it("says when nothing has been ingested, without inventing events", async () => {
    setup("/?view=list", points([]));
    expect((await screen.findAllByText("No events in the last 24 hours")).length).toBeGreaterThan(
      0,
    );
    expect(screen.getAllByRole("link", { name: "Developer Platform" }).length).toBeGreaterThan(0);
  });

  it("shows an error with a retry when the API fails", async () => {
    setup("/?view=list", () => problem(503, "Database unavailable"));
    const alert = (await screen.findByText("Events could not be loaded")).closest("[role=alert]");
    expect(alert).not.toBeNull();
    expect(within(alert as HTMLElement).getByRole("button", { name: "Retry" })).toBeInTheDocument();
  });

  it("says when the globe shows only the newest of more matching events", async () => {
    setup("/?view=list", points([feature(EVENT_A, "Fixture quake", "weather", 1, 1)], 7000));
    expect(await screen.findByText("Showing the newest 1 of 7,000 events")).toBeInTheDocument();
  });

  it("shows headline counts from the stats API", async () => {
    setup("/?view=list", points([]), {
      "/api/v1/events/stats": stats({
        events_detected: 1234,
        earthquakes: 12,
        active_weather_alerts: 3,
        countries_represented: 41,
      }),
    });
    const tiles = await screen.findByText("Events detected");
    const list = tiles.closest("dl") as HTMLElement;
    await waitFor(() => {
      expect(within(list).getByText("1,234")).toBeInTheDocument();
    });
    expect(within(list).getByText("12")).toBeInTheDocument();
    expect(within(list).getByText("3")).toBeInTheDocument();
    expect(within(list).getByText("41")).toBeInTheDocument();
  });

  it("keeps the other panels working when one feed fails", async () => {
    setup("/?view=list", points([]), {
      "/api/v1/events": (url) =>
        url.searchParams.get("category") === "earthquake"
          ? problem(503, "Upstream down")
          : envelope({
              items:
                url.searchParams.get("category") === "weather"
                  ? [summary(EVENT_B, "Fixture heavy rain", "weather")]
                  : [summary(EVENT_A, "Fixture latest event", "geopolitics")],
              page: { next_cursor: null, limit: 8 },
            }),
    });
    expect(await screen.findByText("Earthquake updates could not be loaded")).toBeInTheDocument();
    expect(screen.getByText("Fixture latest event")).toBeInTheDocument();
    expect(screen.getByText("Fixture heavy rain")).toBeInTheDocument();
  });

  it("asks feeds for earthquakes and weather within the same filters", async () => {
    const { requested } = setup("/?view=list&range=7d&country=JP", points([]));
    await waitFor(() => {
      expect(requested.filter((u) => u.pathname === "/api/v1/events")).toHaveLength(3);
    });
    const feeds = requested.filter((u) => u.pathname === "/api/v1/events");
    expect(feeds.map((u) => u.searchParams.getAll("category"))).toEqual(
      expect.arrayContaining([[], ["earthquake"], ["weather"]]),
    );
    for (const url of feeds) expect(url.searchParams.getAll("country")).toEqual(["JP"]);
  });

  it("keeps forecasts out of the latest events but not out of the weather feed", async () => {
    const { requested } = setup("/?view=list", points([]));
    await waitFor(() => {
      expect(requested.filter((u) => u.pathname === "/api/v1/events")).toHaveLength(3);
    });
    const ends = new Map(
      requested
        .filter((u) => u.pathname === "/api/v1/events")
        .map((u) => [u.searchParams.get("category"), u.searchParams.get("end")]),
    );
    expect(ends.get(null)).not.toBeNull();
    expect(ends.get("weather")).toBeNull();
  });

  it("shows one row for several events coded from the same article", async () => {
    const coded = (id: string, title: string) => ({
      ...summary(id, title, "geopolitics"),
      source_url: "https://example.com/story",
      article: { headline: "Fixture headline", publisher: "example.com" },
    });
    setup("/?view=list", points([]), {
      "/api/v1/events": (url) =>
        envelope({
          items: url.searchParams.has("category")
            ? []
            : [coded(EVENT_A, "Fixture talks"), coded(EVENT_B, "Fixture protest")],
          page: { next_cursor: null, limit: 40 },
        }),
    });
    expect(await screen.findAllByText("Fixture headline")).toHaveLength(1);
    expect(screen.getByText("+1 more event from this article")).toBeInTheDocument();
  });

  it("opens an event from a feed", async () => {
    const { router } = setup("/?view=list", points([]), {
      "/api/v1/events": () =>
        envelope({
          items: [summary(EVENT_A, "Fixture feed event", "geopolitics")],
          page: { next_cursor: null, limit: 8 },
        }),
      [`/api/v1/events/${EVENT_A}`]: () => problem(404, "Not found"),
    });
    const [first] = await screen.findAllByText("Fixture feed event");
    fireEvent.click(first as HTMLElement);
    await waitFor(() => {
      expect(router.state.location.search).toContain(`event=${EVENT_A}`);
    });
  });

  it("narrows to a timeline slice and back", async () => {
    const { router, pointRequests } = setup("/?view=list", points([]));
    const bar = await screen.findByRole("button", { name: /events from .*11:00/ });
    fireEvent.click(bar);
    await waitFor(() => {
      expect(router.state.location.search).toContain("from=2026-12-18T11%3A00%3A00.000Z");
    });
    await waitFor(() => {
      const last = pointRequests().at(-1)?.searchParams;
      expect(last?.get("start")).toBe("2026-12-18T11:00:00.000Z");
      expect(last?.get("end")).toBe("2026-12-18T12:00:00.000Z");
    });
    fireEvent.click(screen.getByRole("button", { name: "Show whole range" }));
    await waitFor(() => {
      expect(router.state.location.search).not.toContain("from=");
    });
  });

  it("briefs the notable events with their stored summaries and sources", async () => {
    const { router, requested } = setup("/?view=list&cat=weather", points([]), {
      "/api/v1/analysis/briefing": () =>
        envelope(
          briefing([
            {
              ...briefingEvent(EVENT_A),
              report_count: 3,
              reason: "Severity severe, 3 reports",
              summary: {
                text: "Fixture source reported: “Fixture storm”.",
                producer: "ai",
                model_name: "fixture-model",
                generated_at: "2026-12-18T11:00:00Z",
              },
            },
            { ...briefingEvent(EVENT_B), title: "Fixture event without a summary" },
          ]),
        ),
    });
    const list = await screen.findByRole("list", { name: "Notable events" });
    expect(screen.getByText("2 events, in 1 country.")).toBeInTheDocument();
    expect(within(list).getByText("AI summary")).toBeInTheDocument();
    expect(within(list).getByText("Severity severe, 3 reports")).toBeInTheDocument();
    expect(within(list).getByText("Fixture event without a summary")).toBeInTheDocument();
    // Only http(s) sources become links.
    expect(within(list).getAllByRole("link", { name: "Fixture source" })).toHaveLength(1);
    expect(screen.getByText("Fixture method.")).toBeInTheDocument();

    const request = requested.find((u) => u.pathname === "/api/v1/analysis/briefing");
    expect(request?.searchParams.get("category")).toBe("weather");
    expect(request?.searchParams.get("start")).not.toBeNull();

    fireEvent.click(within(list).getByRole("button", { name: /Fixture storm/ }));
    await waitFor(() => {
      expect(router.state.location.search).toContain(`event=${EVENT_A}`);
    });
  });

  it("labels plugin findings with the plugin that made them", async () => {
    setup("/?view=list", points([]), {
      "/api/v1/analysis/briefing": () =>
        envelope(
          briefing(
            [briefingEvent(EVENT_A)],
            [
              {
                plugin: "fixture-plugin",
                tool: "fixture-tool",
                title: "Fixture tool",
                text: "Fixture finding about one event.",
                event_ids: [EVENT_A],
              },
            ],
          ),
        ),
    });
    const findings = await screen.findByRole("region", { name: "From plugins" });
    expect(within(findings).getByText("Fixture finding about one event.")).toBeInTheDocument();
    expect(within(findings).getByText("Fixture tool · fixture-plugin")).toBeInTheDocument();
  });

  it("says when there is nothing to brief", async () => {
    setup("/?view=list", points([]));
    expect(await screen.findByText("Nothing to brief")).toBeInTheDocument();
  });

  it("keeps the dashboard working when the briefing fails", async () => {
    setup("/?view=list", points([feature(EVENT_A, "Fixture quake", "weather", 1, 2)]), {
      "/api/v1/analysis/briefing": () => problem(404, "Not found"),
    });
    expect(await screen.findByText("The briefing could not be loaded")).toBeInTheDocument();
    expect(screen.getByText("Fixture quake")).toBeInTheDocument();
  });

  it("saves the current filters as a watchlist on this device", async () => {
    setup("/?view=list&cat=weather&range=7d", points([]));
    fireEvent.change(await screen.findByLabelText("Watchlist name"), {
      target: { value: "Storms this week" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    const link = await screen.findByRole("link", { name: "Storms this week" });
    expect(link).toHaveAttribute("href", "/?cat=weather&range=7d");
    expect(window.localStorage.getItem("worldnexus.watchlists.v1")).toContain("Storms this week");
  });
});
