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

function setup(path: string, pointsHandler: MockHandler, extra: Record<string, MockHandler> = {}) {
  const requested = mockApi({
    ...systemRoutes,
    "/api/v1/events/categories": () => envelope(categories),
    "/api/v1/events/points": pointsHandler,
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
    expect(await screen.findByText("No events in the last 24 hours")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Developer Platform" })).toBeInTheDocument();
  });

  it("shows an error with a retry when the API fails", async () => {
    setup("/?view=list", () => problem(503, "Database unavailable"));
    expect(await screen.findByText("Events could not be loaded")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
  });

  it("says when the globe shows only the newest of more matching events", async () => {
    setup("/?view=list", points([feature(EVENT_A, "Fixture quake", "weather", 1, 1)], 7000));
    expect(await screen.findByText("Showing the newest 1 of 7,000 events")).toBeInTheDocument();
  });
});
