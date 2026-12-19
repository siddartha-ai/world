import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import {
  envelope,
  mockApi,
  problem,
  systemRoutes,
  type MockHandler,
} from "../../../tests/api-mock";
import { renderRoutes } from "../../../tests/render";
import { ExplorerPage } from "./explorer-page";

/* Responses are test input shaped like the API, not real events. */

const categories = [
  {
    slug: "natural-disaster",
    name: "Natural disasters",
    description: "",
    subcategories: [{ slug: "earthquake", name: "Earthquake" }],
  },
  { slug: "weather", name: "Weather", description: "", subcategories: [] },
];

const source = {
  slug: "fixture-source",
  name: "Fixture source",
  license: "Test licence",
  attribution: "Fixture attribution",
  homepage_url: null,
  terms_url: null,
};

function summary(n: number) {
  const id = `0190a000-0000-7000-8000-${String(n).padStart(12, "0")}`;
  return {
    id,
    title: `Fixture event ${String(n)}`,
    description: `fixture description ${String(n)}`,
    category: { slug: "weather", name: "Weather" },
    subcategory: null,
    status: "active",
    occurred_at: "2026-12-18T10:00:00Z",
    occurred_until: null,
    last_updated_at: "2026-12-18T10:05:00Z",
    severity: { level: "minor", native: null, unit: null },
    country: { code: "JP", name: "Japan", method: "source" },
    location: null,
    source,
    source_url: null,
  };
}

/** Two pages: events 1-2 with a cursor, then event 3. */
const pagedEvents: MockHandler = (url) =>
  url.searchParams.get("cursor") === "page-2"
    ? envelope({ items: [summary(3)], page: { next_cursor: null, limit: 50 } })
    : envelope({ items: [summary(1), summary(2)], page: { next_cursor: "page-2", limit: 50 } });

function setup(path: string, events: MockHandler = pagedEvents) {
  const requested = mockApi({
    ...systemRoutes,
    "/api/v1/events/categories": () => envelope(categories),
    "/api/v1/events/sources": () => envelope([source]),
    "/api/v1/events": events,
  });
  const view = renderRoutes([{ path: "/live", element: <ExplorerPage /> }], path);
  const searches = () => requested.filter((u) => u.pathname === "/api/v1/events");
  return { ...view, searches };
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("ExplorerPage", () => {
  it("lists events with links to their pages", async () => {
    setup("/live");
    const link = await screen.findByRole("link", { name: "Fixture event 1" });
    expect(link).toHaveAttribute("href", "/events/0190a000-0000-7000-8000-000000000001");
    expect(screen.getByText(/2 events loaded/)).toBeInTheDocument();
  });

  it("sends search, filters and sort from the URL to the backend", async () => {
    const { searches } = setup(
      "/live?q=flood&cat=earthquake&sev=severe&src=fixture-source&from=2026-12-01&to=2026-12-02&sort=oldest&country=JP",
    );
    await waitFor(() => {
      expect(searches()).toHaveLength(1);
    });
    const params = searches()[0]?.searchParams;
    expect(params?.get("q")).toBe("flood");
    expect(params?.getAll("category")).toEqual(["earthquake"]);
    expect(params?.getAll("severity")).toEqual(["severe"]);
    expect(params?.getAll("source")).toEqual(["fixture-source"]);
    expect(params?.getAll("country")).toEqual(["JP"]);
    expect(params?.get("start")).toBe("2026-12-01T00:00:00.000Z");
    expect(params?.get("end")).toBe("2026-12-03T00:00:00.000Z");
    expect(params?.get("sort")).toBe("oldest");
  });

  it("searches when the form is submitted and keeps the query in the URL", async () => {
    const { router, searches } = setup("/live");
    fireEvent.change(await screen.findByRole("searchbox"), { target: { value: "storm surge" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => {
      expect(searches().at(-1)?.searchParams.get("q")).toBe("storm surge");
    });
    expect(router.state.location.search).toContain("q=storm+surge");
  });

  it("adds and removes filters as chips", async () => {
    const { router } = setup("/live");
    await screen.findByRole("option", { name: "Earthquake" });
    fireEvent.change(screen.getByLabelText("Category"), {
      target: { value: "earthquake" },
    });
    await waitFor(() => {
      expect(router.state.location.search).toContain("cat=earthquake");
    });
    const chips = screen.getByRole("list", { name: "Active filters" });
    fireEvent.click(within(chips).getByRole("button", { name: "Remove Earthquake" }));
    await waitFor(() => {
      expect(router.state.location.search).not.toContain("cat=");
    });
  });

  it("toggles severities", async () => {
    const { searches } = setup("/live");
    const group = await screen.findByRole("group", { name: "Filters" });
    fireEvent.click(within(group).getByRole("button", { name: "Severe" }));
    await waitFor(() => {
      expect(searches().at(-1)?.searchParams.getAll("severity")).toEqual(["severe"]);
    });
  });

  it("changes the sort order", async () => {
    const { searches } = setup("/live");
    fireEvent.change(await screen.findByLabelText("Sort"), { target: { value: "oldest" } });
    await waitFor(() => {
      expect(searches().at(-1)?.searchParams.get("sort")).toBe("oldest");
    });
  });

  it("loads the next page with the cursor", async () => {
    const { searches } = setup("/live");
    fireEvent.click(await screen.findByRole("button", { name: "Load more" }));
    expect(await screen.findByRole("link", { name: "Fixture event 3" })).toBeInTheDocument();
    expect(searches().at(-1)?.searchParams.get("cursor")).toBe("page-2");
    expect(screen.queryByRole("button", { name: "Load more" })).not.toBeInTheDocument();
    expect(screen.getByText(/3 events loaded/)).toBeInTheDocument();
  });

  it("says when nothing matches", async () => {
    setup("/live?q=nothing", () => envelope({ items: [], page: { next_cursor: null, limit: 50 } }));
    expect(await screen.findByText("No events match")).toBeInTheDocument();
  });

  it("shows an error with a retry", async () => {
    setup("/live", () => problem(503, "Database unavailable"));
    expect(await screen.findByText("Events could not be loaded")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
  });
});
