import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { envelope, mockApi, problem, systemRoutes } from "../../../tests/api-mock";
import { renderRoutes } from "../../../tests/render";
import { CountriesPage } from "./countries-page";
import { CountryComparePage } from "./country-compare-page";
import { CountryProfilePage } from "./country-profile-page";
import { parseCodes, parseWindow, project } from "./labels";

// Test input only: invented profiles shaped like the API's CountryProfile.
const COUNTRIES = systemRoutes["/api/v1/countries"] ?? (() => envelope([]));

function section(
  key: string,
  title: string,
  status: string,
  overrides: Record<string, unknown> = {},
) {
  return {
    key,
    title,
    categories: [],
    status,
    note: null,
    event_count: 0,
    last_updated_at: null,
    events: [],
    ...overrides,
  };
}

function profile(code: string, name: string, total: number) {
  const event = {
    event_id: `0193d0f0-0000-7000-8000-0000000000${code === "JP" ? "a1" : "b1"}`,
    title: `FIXTURE: Earthquake near ${name}`,
    category: "natural-disaster",
    subcategory: "earthquake",
    severity_level: "moderate",
    status: "active",
    occurred_at: "2026-01-20T09:30:00Z",
    last_seen_at: "2026-01-20T10:00:00Z",
    place_name: "Fixture Prefecture",
    sources: [
      {
        source_name: "Fixture Survey",
        source_url: "javascript:alert(1)",
        attribution: "FIXTURE attribution",
        license: "Public domain",
        published_at: null,
        fetched_at: "2026-01-20T10:05:00Z",
      },
    ],
  };
  return {
    country: { code, alpha3: `${code}X`, name },
    window_start: "2025-12-21T00:00:00Z",
    window_end: "2026-01-20T12:00:00Z",
    generated_at: "2026-01-20T12:00:00Z",
    overview: {
      total_events: total,
      by_category: total > 0 ? [{ category: "natural-disaster", events: total }] : [],
      first_event_at: total > 0 ? "2026-01-20T09:30:00Z" : null,
      last_updated_at: total > 0 ? "2026-01-20T10:00:00Z" : null,
      unavailable: [
        "Political stability, risk or security scores: WorldNexus does not produce them.",
      ],
    },
    sections: [
      section("natural_disasters", "Natural disasters", total > 0 ? "available" : "no_events", {
        categories: ["natural-disaster"],
        event_count: total,
        last_updated_at: total > 0 ? "2026-01-20T10:00:00Z" : null,
        events: total > 0 ? [event] : [],
      }),
      section("finance", "Financial and economic indicators", "unavailable", {
        note: "No connected source yet.",
      }),
    ],
    timeline: [
      { date: "2026-01-19", total: 0, by_category: {} },
      { date: "2026-01-20", total, by_category: { "natural-disaster": total } },
    ],
    related_countries: total > 0 ? [{ code: "IN", name: "India", shared_events: 1 }] : [],
    related_organizations: [],
  };
}

const PROFILES: Record<string, ReturnType<typeof profile>> = {
  JP: profile("JP", "Japan", 3),
  IN: profile("IN", "India", 0),
};

function profileRoute(url: URL) {
  const code = url.pathname.split("/")[4] ?? "";
  const body = PROFILES[code];
  return body ? envelope(body) : problem(404, "Unknown country");
}

const routes = [
  { path: "/countries", element: <CountriesPage /> },
  { path: "/countries/compare", element: <CountryComparePage /> },
  { path: "/countries/:code", element: <CountryProfilePage /> },
];

function apiRoutes() {
  return mockApi({
    "/api/v1/countries": COUNTRIES,
    "/api/v1/countries/activity": () =>
      envelope([
        {
          code: "JP",
          name: "Japan",
          events: 3,
          last_seen_at: "2026-01-20T10:00:00Z",
          lat: 36,
          lon: 138,
        },
      ]),
    "/api/v1/countries/JP/profile": profileRoute,
    "/api/v1/countries/IN/profile": profileRoute,
    "/api/v1/countries/XX/profile": profileRoute,
  });
}

describe("country labels", () => {
  it("accepts only the offered windows and valid, unique codes", () => {
    expect(parseWindow("90")).toBe(90);
    expect(parseWindow("12")).toBe(30);
    expect(parseWindow(null)).toBe(30);
    expect(parseCodes("jp, IN,jp,xyz,1A,US,FR,DE")).toEqual(["JP", "IN", "US", "FR"]);
    expect(parseCodes(null)).toEqual([]);
  });

  it("projects lon/lat onto the map box", () => {
    expect(project(0, 0, 720, 360)).toEqual({ x: 360, y: 180 });
    expect(project(90, -180, 720, 360)).toEqual({ x: 0, y: 0 });
  });
});

describe("CountriesPage", () => {
  it("shows the activity map and lists countries by event count, and compares a selection", async () => {
    const requested = apiRoutes();
    const { router } = renderRoutes(routes, "/countries?days=7");
    const map = await screen.findByRole("group", { name: /Map of 1 countries/ });
    expect(within(map).getByRole("link", { name: "Japan: 3 events" })).toBeInTheDocument();
    expect(requested.some((u) => u.pathname.endsWith("/activity") && u.search === "?days=7")).toBe(
      true,
    );

    const list = within(screen.getByRole("list", { name: "Countries" }));
    const links = list.getAllByRole("link");
    expect(links[0]).toHaveTextContent("Japan");
    expect(links[0]).toHaveTextContent("3 events");

    await userEvent.type(screen.getByLabelText("Search countries"), "ind");
    expect(list.queryByText("Japan")).not.toBeInTheDocument();
    await userEvent.clear(screen.getByLabelText("Search countries"));

    const compare = screen.getByRole("button", { name: /Compare/ });
    expect(compare).toBeDisabled();
    await userEvent.click(screen.getByLabelText("Compare Japan"));
    await userEvent.click(screen.getByLabelText("Compare India"));
    await userEvent.click(compare);
    expect(router.state.location.pathname).toBe("/countries/compare");
    expect(router.state.location.search).toBe("?codes=JP,IN&days=7");
  });
});

describe("CountryProfilePage", () => {
  it("shows sourced sections, unavailable data and refuses unsafe links", async () => {
    apiRoutes();
    renderRoutes(routes, "/countries/jp");
    expect(await screen.findByRole("heading", { level: 1, name: "Japan" })).toBeInTheDocument();
    expect(screen.getByText(/does not produce them/)).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /3 events over 2 days/ })).toBeInTheDocument();

    const disasters = within(screen.getByRole("region", { name: "Natural disasters" }));
    expect(disasters.getByText("Events found")).toBeInTheDocument();
    expect(disasters.getByText("FIXTURE: Earthquake near Japan")).toBeInTheDocument();
    expect(disasters.getByText("Fixture Survey")).toBeInTheDocument();
    expect(disasters.getByText(/FIXTURE attribution/)).toBeInTheDocument();
    // A javascript: URL from a feed is never turned into a link.
    expect(disasters.queryByRole("link", { name: /Open/ })).not.toBeInTheDocument();

    const finance = within(
      screen.getByRole("region", { name: "Financial and economic indicators" }),
    );
    expect(finance.getByText("Unavailable: no connected source")).toBeInTheDocument();
    expect(finance.getByText("No connected source yet.")).toBeInTheDocument();

    expect(screen.getByRole("link", { name: "India" })).toHaveAttribute(
      "href",
      "/countries/IN?days=30",
    );
  });

  it("says when a code is not a country", async () => {
    apiRoutes();
    renderRoutes(routes, "/countries/XX");
    expect(await screen.findByText("Unknown country code")).toBeInTheDocument();
  });
});

describe("CountryComparePage", () => {
  it("puts counts and section statuses side by side and removes a country", async () => {
    apiRoutes();
    const { router } = renderRoutes(routes, "/countries/compare?codes=JP,IN");
    const table = within(await screen.findByRole("table"));
    expect(await table.findByRole("columnheader", { name: "India" })).toBeInTheDocument();
    const events = table.getByRole("row", { name: /^Events/ });
    expect(
      within(events)
        .getAllByRole("cell")
        .map((c) => c.textContent),
    ).toEqual(["3", "0"]);
    const finance = table.getByRole("row", { name: /Financial/ });
    expect(within(finance).getAllByText("Unavailable: no connected source")).toHaveLength(2);

    await userEvent.click(screen.getByRole("button", { name: "Remove India" }));
    expect(router.state.location.search).toBe("?codes=JP");
  });
});
