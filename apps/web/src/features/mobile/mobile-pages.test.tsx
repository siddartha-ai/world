import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { RouteObject } from "react-router";
import {
  envelope,
  mockApi,
  problem,
  systemRoutes,
  type MockHandler,
} from "../../../tests/api-mock";
import { renderRoutes } from "../../../tests/render";
import { MobileAlertsPage } from "./alerts-page";
import { MobileCountriesPage } from "./countries-page";
import { MobileCountryPage } from "./country-page";
import { MobileEventPage } from "./event-page";
import { MobileFeedPage } from "./feed-page";
import { MobileMapPage } from "./map-page";
import { MobileShell } from "./mobile-shell";
import { MobileSavedPage } from "./saved-page";
import { MobileSearchPage } from "./search-page";

/* Responses are test input shaped like the API, not real events. */

const ID = "0190a000-0000-7000-8000-000000000001";

const source = {
  slug: "fixture-source",
  name: "Fixture source",
  license: "Test licence",
  attribution: "Fixture attribution",
  homepage_url: null,
  terms_url: null,
};

const categories = [
  { slug: "weather", name: "Weather", description: "", subcategories: [] },
  { slug: "natural-disaster", name: "Natural disasters", description: "", subcategories: [] },
];

function summary(n: number) {
  return {
    id: `0190a000-0000-7000-8000-${String(n).padStart(12, "0")}`,
    title: `Fixture event ${String(n)}`,
    description: null,
    category: { slug: "weather", name: "Weather" },
    subcategory: null,
    status: "active",
    occurred_at: "2026-12-18T10:00:00Z",
    occurred_until: null,
    published_at: null,
    last_updated_at: "2026-12-18T10:05:00Z",
    severity: { level: "minor", native: null, unit: null },
    country: { code: "JP", name: "Japan", method: "source" },
    location: { lat: 35, lon: 139, precision: "exact", place_name: "Fixture place" },
    source,
    source_url: null,
  };
}

const pagedEvents: MockHandler = (url) =>
  url.searchParams.get("cursor") === "page-2"
    ? envelope({ items: [summary(3)], page: { next_cursor: null, limit: 20 } })
    : envelope({ items: [summary(1), summary(2)], page: { next_cursor: "page-2", limit: 20 } });

const detail = {
  ...summary(1),
  title: "Fixture event detail",
  description: "fixture full description",
  first_seen_at: "2026-12-18T10:01:00Z",
  last_seen_at: "2026-12-18T10:05:00Z",
  confidence: null,
  original_language: null,
  article_videos: [],
  locations: [],
  evidence: [],
  source_records: [],
};

function feature(n: number, lat: number, lon: number, place: string) {
  return {
    type: "Feature",
    id: `p${String(n)}`,
    geometry: { type: "Point", coordinates: [lon, lat] },
    properties: {
      id: `0190a000-0000-7000-8000-${String(n).padStart(12, "0")}`,
      title: `Fixture located ${String(n)}`,
      category: "weather",
      subcategory: null,
      severity: n === 1 ? "severe" : "minor",
      occurred_at: "2026-12-18T10:00:00Z",
      place_name: place,
      precision: "exact",
    },
  };
}

const points = {
  type: "FeatureCollection",
  features: [
    feature(1, 35.2, 139.2, "Fixture Bay"),
    feature(2, 35.5, 139.5, "Fixture Bay"),
    feature(3, -33.9, 18.4, "Fixture Cape"),
  ],
  total: 3,
  truncated: false,
  sources: [source],
};

const profile = {
  country: { code: "JP", alpha3: "JPN", name: "Japan" },
  window_start: "2026-11-22T00:00:00Z",
  window_end: "2026-12-22T00:00:00Z",
  generated_at: "2026-12-22T00:00:00Z",
  overview: {
    total_events: 4,
    first_event_at: "2026-12-01T00:00:00Z",
    last_updated_at: "2026-12-18T10:05:00Z",
    by_category: [{ category: "weather", events: 4 }],
    unavailable: [],
  },
  sections: [
    {
      key: "hazards",
      title: "Natural hazards",
      categories: ["weather"],
      status: "available",
      note: null,
      event_count: 1,
      last_updated_at: "2026-12-18T10:05:00Z",
      events: [
        {
          event_id: ID,
          title: "Fixture hazard event",
          category: "weather",
          subcategory: null,
          severity_level: "minor",
          status: "active",
          occurred_at: "2026-12-18T10:00:00Z",
          last_seen_at: "2026-12-18T10:05:00Z",
          place_name: null,
          sources: [],
        },
      ],
    },
    {
      key: "cyber",
      title: "Cyber",
      categories: [],
      status: "unavailable",
      note: null,
      event_count: 0,
      last_updated_at: null,
      events: [],
    },
  ],
  timeline: [],
  related_countries: [],
  related_organizations: [],
};

const pages: RouteObject[] = [
  { index: true, element: <MobileFeedPage /> },
  { path: "events/:eventId", element: <MobileEventPage /> },
  { path: "map", element: <MobileMapPage /> },
  { path: "countries", element: <MobileCountriesPage /> },
  { path: "countries/:code", element: <MobileCountryPage /> },
  { path: "saved", element: <MobileSavedPage /> },
  { path: "alerts", element: <MobileAlertsPage /> },
  { path: "search", element: <MobileSearchPage /> },
];

function setup(path: string, overrides: Record<string, MockHandler> = {}) {
  const requested = mockApi({
    ...systemRoutes,
    "/api/v1/events": pagedEvents,
    "/api/v1/events/categories": () => envelope(categories),
    "/api/v1/events/points": () => envelope(points),
    [`/api/v1/events/${ID}`]: () => envelope(detail),
    "/api/v1/countries/activity": () =>
      envelope([
        {
          code: "JP",
          name: "Japan",
          events: 4,
          last_seen_at: "2026-12-18T10:05:00Z",
          lat: 35,
          lon: 139,
        },
        {
          code: "IN",
          name: "India",
          events: 9,
          last_seen_at: "2026-12-18T09:00:00Z",
          lat: 20,
          lon: 78,
        },
      ]),
    "/api/v1/countries/JP/profile": () => envelope(profile),
    ...overrides,
  });
  const view = renderRoutes([{ path: "/m", element: <MobileShell />, children: pages }], path);
  return { ...view, requested };
}

function saveWatchlist(name: string, search: string, createdAt = "2026-12-01T00:00:00Z") {
  window.localStorage.setItem(
    "worldnexus.watchlists.v1",
    JSON.stringify([{ id: "w1", name, search, createdAt }]),
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("MobileShell", () => {
  it("has a bottom tab bar marking the current page", async () => {
    setup("/m/countries");
    const nav = screen.getByRole("navigation", { name: "Mobile sections" });
    const tabs = within(nav).getAllByRole("link");
    expect(tabs.map((t) => t.textContent)).toEqual(["Feed", "Map", "Countries", "Saved", "Search"]);
    expect(within(nav).getByRole("link", { name: "Countries" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(within(nav).getByRole("link", { name: "Feed" })).not.toHaveAttribute("aria-current");
    expect(screen.getByRole("link", { name: "Desktop view" })).toHaveAttribute(
      "href",
      "/countries",
    );
    expect(await screen.findByRole("link", { name: /India/ })).toBeInTheDocument();
  });

  it("counts watchlists with new events on the alerts button", async () => {
    saveWatchlist("Storms", "cat=weather");
    setup("/m/search");
    expect(await screen.findByRole("link", { name: "Alerts, 1 need attention" })).toHaveAttribute(
      "href",
      "/m/alerts",
    );
  });
});

describe("MobileFeedPage", () => {
  it("lists the newest events 20 at a time and loads more", async () => {
    const { requested } = setup("/m");
    const first = await screen.findByRole("link", { name: /Fixture event 1/ });
    expect(first).toHaveAttribute("href", `/m/events/${ID}`);
    const search = requested.find((u) => u.pathname === "/api/v1/events");
    expect(search?.searchParams.get("limit")).toBe("20");
    expect(search?.searchParams.get("sort")).toBe("newest");
    fireEvent.click(screen.getByRole("button", { name: "Load more" }));
    expect(await screen.findByRole("link", { name: /Fixture event 3/ })).toBeInTheDocument();
    expect(screen.getByText("End of the list")).toBeInTheDocument();
  });

  it("lists what has happened, and what is coming on request", async () => {
    const { requested } = setup("/m");
    await screen.findByText("Fixture event 1");
    const latest = requested.findLast((u) => u.pathname === "/api/v1/events");
    expect(latest?.searchParams.get("sort")).toBe("newest");
    expect(latest?.searchParams.get("end")).not.toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Upcoming" }));
    expect(await screen.findByRole("heading", { name: "Upcoming events" })).toBeInTheDocument();
    await waitFor(() => {
      const upcoming = requested.findLast((u) => u.pathname === "/api/v1/events");
      expect(upcoming?.searchParams.get("sort")).toBe("oldest");
      expect(upcoming?.searchParams.get("end")).toBeNull();
    });
  });

  it("filters through the URL and saves the filters as a watchlist", async () => {
    const user = userEvent.setup();
    const { router } = setup("/m");
    await screen.findByRole("link", { name: /Fixture event 1/ });
    await user.click(screen.getByRole("button", { name: "7D" }));
    expect(router.state.location.search).toContain("range=7d");
    await user.click(screen.getByRole("button", { name: "Filters" }));
    await user.click(await screen.findByRole("button", { name: "Weather" }));
    expect(router.state.location.search).toContain("cat=weather");
    expect(screen.getByRole("button", { name: "Weather" })).toHaveAttribute("aria-pressed", "true");
    await user.type(screen.getByLabelText(/Save these filters/), "Weekly weather");
    await user.click(screen.getByRole("button", { name: "Save" }));
    const stored = window.localStorage.getItem("worldnexus.watchlists.v1") ?? "";
    expect(stored).toContain("Weekly weather");
    expect(stored).toContain("cat=weather");
    expect(stored).toContain("range=7d");
    expect(screen.getByText('Saved "Weekly weather".')).toBeInTheDocument();
  });

  it("shows an error with a retry, never placeholder events", async () => {
    setup("/m", { "/api/v1/events": () => problem(503, "database unavailable") });
    expect(await screen.findByText("Events could not be loaded")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Events" })).not.toBeInTheDocument();
  });
});

describe("MobileEventPage", () => {
  it("shows the event with a link to the desktop page", async () => {
    setup(`/m/events/${ID}`);
    expect(
      await screen.findByRole("heading", { name: "Fixture event detail" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /desktop view/ })).toHaveAttribute(
      "href",
      `/events/${ID}`,
    );
    expect(screen.getByRole("button", { name: "Back" })).toBeInTheDocument();
  });
});

describe("MobileMapPage", () => {
  it("draws clusters on an SVG globe and lists their events", async () => {
    const user = userEvent.setup();
    setup("/m/map");
    const globe = await screen.findByRole("group", { name: /Globe with 2 event clusters/ });
    expect(globe.tagName.toLowerCase()).toBe("svg");
    expect(screen.getByText("3 located events.")).toBeInTheDocument();
    const areas = screen.getByRole("heading", { name: "Busiest areas" })
      .parentElement as HTMLElement;
    await user.click(within(areas).getByRole("button", { name: /2 events near Fixture Bay/ }));
    expect(
      await screen.findByRole("heading", { name: "2 events near Fixture Bay" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Fixture located 1/ })).toHaveAttribute(
      "href",
      `/m/events/${ID}`,
    );
  });

  it("turns the globe with buttons", async () => {
    const user = userEvent.setup();
    setup("/m/map");
    await screen.findByRole("group", { name: /Globe with/ });
    for (const name of ["Turn west", "Turn east", "Tilt north", "Tilt south"]) {
      await user.click(screen.getByRole("button", { name }));
    }
    expect(screen.getByRole("group", { name: /Globe with/ })).toBeInTheDocument();
  });
});

describe("Country intelligence", () => {
  it("lists active countries busiest first and filters by name", async () => {
    const user = userEvent.setup();
    setup("/m/countries");
    const list = await screen.findByRole("list", { name: "Countries" });
    expect(
      within(list)
        .getAllByRole("link")
        .map((l) => l.getAttribute("href")),
    ).toEqual(["/m/countries/IN", "/m/countries/JP"]);
    await user.type(screen.getByLabelText("Filter countries"), "jap");
    await waitFor(() => {
      expect(within(list).getAllByRole("link")).toHaveLength(1);
    });
  });

  it("shows a condensed profile and watches the country", async () => {
    const user = userEvent.setup();
    setup("/m/countries/jp");
    expect(await screen.findByRole("heading", { name: "Japan", level: 1 })).toBeInTheDocument();
    expect(
      within(screen.getByRole("region", { name: "Overview" })).getByText("4"),
    ).toBeInTheDocument();
    expect(screen.getByText("Natural hazards")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Fixture hazard event/ })).toHaveAttribute(
      "href",
      `/m/events/${ID}`,
    );
    await user.click(screen.getByRole("button", { name: "Watch" }));
    expect(screen.getByRole("button", { name: "Watching" })).toBeDisabled();
    expect(window.localStorage.getItem("worldnexus.watchlists.v1")).toContain("country=JP");
  });
});

describe("Saved watchlists and alerts", () => {
  it("lists watchlists with new-event counts and opens them in the feed", async () => {
    const user = userEvent.setup();
    saveWatchlist("Storms", "cat=weather");
    const { router } = setup("/m/saved");
    expect(await screen.findByText("2+ new")).toBeInTheDocument();
    await user.click(screen.getByRole("link", { name: /Storms/ }));
    expect(router.state.location.pathname).toBe("/m");
    expect(router.state.location.search).toBe("?cat=weather");
    expect(window.localStorage.getItem("worldnexus.watchlist-seen.v1")).toContain("w1");
  });

  it("removes a watchlist", async () => {
    const user = userEvent.setup();
    saveWatchlist("Storms", "cat=weather");
    setup("/m/saved");
    await user.click(await screen.findByRole("button", { name: "Remove Storms" }));
    expect(screen.getByText("No watchlists yet")).toBeInTheDocument();
  });

  it("shows watchlist alerts, system state and the notification switch", async () => {
    saveWatchlist("Storms", "cat=weather");
    const { requested } = setup("/m/alerts");
    expect(await screen.findByText("2+ new in Storms")).toBeInTheDocument();
    expect(screen.getByText("Latest: Fixture event 1")).toBeInTheDocument();
    const alertQuery = requested.find(
      (u) => u.pathname === "/api/v1/events" && u.searchParams.get("category") === "weather",
    );
    // New since the watchlist was saved, whenever it occurred up to two days before.
    expect(alertQuery?.searchParams.get("first_seen_after")).toBe("2026-12-01T00:00:00.000Z");
    expect(alertQuery?.searchParams.get("start")).toBe("2026-11-29T00:00:00.000Z");
    expect(await screen.findByText("All systems reporting normally")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Device notifications" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Mark all as seen" }));
    expect(window.localStorage.getItem("worldnexus.watchlist-seen.v1")).toContain("w1");
  });

  it("says why notifications are off on a plain HTTP page", async () => {
    vi.stubGlobal("Notification", { permission: "denied" });
    vi.stubGlobal("isSecureContext", false);
    setup("/m/alerts");
    expect(await screen.findByText(/only allow notifications over HTTPS/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Turn on notifications" })).toBeNull();
  });

  it("says when there is nothing to watch", async () => {
    setup("/m/alerts");
    expect(await screen.findByText("No watchlists to watch")).toBeInTheDocument();
  });
});

describe("MobileSearchPage", () => {
  it("searches events and countries after typing pauses", async () => {
    const user = userEvent.setup();
    const { router, requested } = setup("/m/search");
    expect(screen.getByText(/at least 2 characters/)).toBeInTheDocument();
    await user.type(
      screen.getByRole("searchbox", { name: "Search events and countries" }),
      "japan",
    );
    await waitFor(() => {
      expect(router.state.location.search).toBe("?q=japan");
    });
    expect(await screen.findByRole("link", { name: "Japan" })).toHaveAttribute(
      "href",
      "/m/countries/JP",
    );
    expect(await screen.findByRole("link", { name: /Fixture event 1/ })).toBeInTheDocument();
    const search = requested.find(
      (u) => u.pathname === "/api/v1/events" && u.searchParams.has("q"),
    );
    expect(search?.searchParams.get("q")).toBe("japan");
  });

  it("restores the query from the URL", async () => {
    setup("/m/search?q=fixture");
    expect(screen.getByRole("searchbox")).toHaveValue("fixture");
    expect(await screen.findByRole("list", { name: "Matching events" })).toBeInTheDocument();
    await act(async () => {
      await Promise.resolve();
    });
  });
});
