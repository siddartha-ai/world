import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { envelope, mockApi, systemRoutes } from "../../../tests/api-mock";
import { renderRoutes } from "../../../tests/render";
import { ReplayPage } from "./replay-page";

// Test input only: made-up timeline and events shaped like the API.
const START = "2026-03-01T00:00:00Z";
const END = "2026-03-01T03:00:00Z";

function bucket(hour: number, total: number, coverage: string) {
  const start = `2026-03-01T0${String(hour)}:00:00Z`;
  const end = `2026-03-01T0${String(hour + 1)}:00:00Z`;
  return {
    start,
    end,
    total,
    by_category: total ? { "natural-disaster": total } : {},
    coverage,
  };
}

function timeline(start: string, end: string, total: number) {
  return {
    start,
    end,
    bucket_seconds: 3600,
    total,
    by_category: [{ category: "natural-disaster", events: total }],
    buckets: [bucket(0, 2, "covered"), bucket(1, 0, "not_covered"), bucket(2, 1, "covered")],
    earliest_event_at: "2026-03-01T00:10:00Z",
    latest_event_at: "2026-03-01T02:30:00Z",
    sources: [{ slug: "fixture", name: "FIXTURE feed", windows: [], windowless: false }],
  };
}

function summary(id: string, title: string, occurred: string, published: string | null) {
  return {
    id,
    title,
    description: null,
    category: { slug: "natural-disaster", name: "Natural disasters" },
    subcategory: null,
    status: "active",
    occurred_at: occurred,
    occurred_until: null,
    last_updated_at: occurred,
    severity: { level: "moderate", native: null, unit: null },
    country: null,
    location: null,
    source: null,
    source_url: null,
    published_at: published,
  };
}

function routes() {
  const timelineCalls: URL[] = [];
  const eventCalls: URL[] = [];
  const requested = mockApi({
    "/api/v1/countries": systemRoutes["/api/v1/countries"] ?? (() => envelope([])),
    "/api/v1/events/categories": () =>
      envelope([
        { slug: "natural-disaster", name: "Natural disasters", description: "", subcategories: [] },
        { slug: "weather", name: "Weather", description: "", subcategories: [] },
      ]),
    "/api/v1/events/timeline": (url) => {
      timelineCalls.push(url);
      const s = url.searchParams.get("start") ?? START;
      const e = url.searchParams.get("end") ?? END;
      return envelope(timeline(s, e, Date.parse(s) === Date.parse(START) ? 3 : 1));
    },
    "/api/v1/events/points": () =>
      envelope({
        type: "FeatureCollection",
        features: [],
        total: 0,
        truncated: false,
        sources: [],
      }),
    "/api/v1/events": (url) => {
      eventCalls.push(url);
      const start = url.searchParams.get("start");
      const items =
        start === "2026-03-01T00:00:00Z"
          ? [summary("e1", "FIXTURE quake A", "2026-03-01T00:10:00Z", "2026-03-01T00:40:00Z")]
          : start === "2026-03-01T02:00:00Z"
            ? [summary("e2", "FIXTURE quake B", "2026-03-01T02:30:00Z", null)]
            : [];
      return envelope({ items, page: { next_cursor: null, limit: 50 } });
    },
  });
  return { requested, timelineCalls, eventCalls };
}

const page = [{ path: "/replay", element: <ReplayPage /> }];
const URL_ = `/replay?start=${START}&end=${END}`;

describe("ReplayPage", () => {
  it("shows the timeline, the first step and its events with both times", async () => {
    routes();
    renderRoutes(page, URL_);
    expect(
      await screen.findByRole("img", { name: /Event density: 3 time steps.*1 steps without/ }),
    ).toBeInTheDocument();
    const list = await screen.findByRole("list", { name: "Events in this step" });
    expect(within(list).getByText("FIXTURE quake A")).toBeInTheDocument();
    expect(within(list).getByText(/^Occurred/)).toBeInTheDocument();
    expect(within(list).getByText(/^Published/)).toBeInTheDocument();
    expect(within(list).getByRole("link", { name: /Relationships/ })).toHaveAttribute(
      "href",
      "/impact-graph?node=event:e1",
    );
    expect(screen.getByText(/1 of 3 steps had no source polled/)).toBeInTheDocument();
  });

  it("explains an empty step without coverage as missing data", async () => {
    routes();
    renderRoutes(page, URL_);
    await screen.findByRole("list", { name: "Events in this step" });
    fireEvent.change(screen.getByRole("slider", { name: "Position" }), { target: { value: "1" } });
    expect(await screen.findByText("No recorded events in this step")).toBeInTheDocument();
    expect(screen.getByText(/events may be missing rather than absent/)).toBeInTheDocument();
    expect(screen.getAllByText("no source polled").length).toBeGreaterThan(0);
  });

  it("plays through the steps and stops at the end", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      routes();
      renderRoutes(page, `${URL_}&speed=8`);
      await screen.findByRole("list", { name: "Events in this step" });
      fireEvent.click(screen.getByRole("button", { name: "Play" }));
      await act(async () => {
        await vi.advanceTimersByTimeAsync(300);
      });
      expect(await screen.findByText("FIXTURE quake B")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Play" })).toBeInTheDocument();
      expect(screen.getByRole("slider", { name: "Position" })).toHaveValue("2");
    } finally {
      vi.useRealTimers();
    }
  });

  it("filters by category and exports the same filters", async () => {
    const user = userEvent.setup();
    const { timelineCalls } = routes();
    renderRoutes(page, URL_);
    await screen.findByRole("list", { name: "Events in this step" });
    await user.click(screen.getByRole("button", { name: "Weather" }));
    await waitFor(() => {
      expect(timelineCalls.at(-1)?.searchParams.getAll("category")).toEqual(["weather"]);
    });
    const link = screen.getByRole("link", { name: /Export CSV/ });
    expect(link.getAttribute("href")).toBe(
      `/api/v1/events/export?category=weather&start=${encodeURIComponent(
        "2026-03-01T00:00:00.000Z",
      )}&end=${encodeURIComponent("2026-03-01T03:00:00.000Z")}`,
    );
  });

  it("compares the period with the previous one", async () => {
    const { timelineCalls } = routes();
    renderRoutes(page, URL_);
    const table = await screen.findByRole("table", { name: "Events by category in two periods" });
    await waitFor(() => {
      expect(within(table).getByRole("row", { name: /^All/ })).toHaveTextContent("All31+2");
    });
    expect(
      timelineCalls.some((u) => u.searchParams.get("end") === "2026-03-01T00:00:00.000Z"),
    ).toBe(true);
  });
});
