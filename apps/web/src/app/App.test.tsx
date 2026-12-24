import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { envelope, mockApi, systemRoutes } from "../../tests/api-mock";
import { renderRoutes } from "../../tests/render";
import { SECTIONS } from "./navigation";
import { routes } from "./routes";

/** What a domain page such as Finance asks for: an API with nothing stored. */
const emptyDomain = {
  ...systemRoutes,
  "/api/v1/headlines": () =>
    envelope({ items: [], page: { next_cursor: null, limit: 20 }, sources: [] }),
  "/api/v1/headlines/stats": () =>
    envelope({
      start: "2026-12-17T07:30:00Z",
      end: "2026-12-18T07:30:00Z",
      stories: 0,
      articles: 0,
      outlets: 0,
      countries: [],
      bucket_seconds: 3600,
      buckets: [],
      latest_seen_at: null,
    }),
  "/api/v1/events": () => envelope({ items: [], page: { next_cursor: null, limit: 8 } }),
  "/api/v1/events/stats": () =>
    envelope({
      events_detected: 0,
      earthquakes: 0,
      active_weather_alerts: 0,
      countries_represented: 0,
      by_category: [],
      by_source: [],
      timeline: { bucket_seconds: 3600, buckets: [] },
    }),
};

beforeEach(() => {
  mockApi(emptyDomain);
});

function sidebar() {
  return within(screen.getByRole("complementary", { name: "Sidebar" }));
}

describe("application shell", () => {
  it("lists every section in the navigation", () => {
    renderRoutes(routes, "/finance");
    const nav = sidebar();
    for (const section of SECTIONS) {
      // Each section appears in the tablet rail and the desktop list.
      expect(nav.getAllByRole("link", { name: new RegExp(section.label) }).length).toBeGreaterThan(
        0,
      );
    }
  });

  it("styles the icon rail's links, whose tooltips merge class names", () => {
    renderRoutes(routes, "/finance");
    for (const link of sidebar().getAllByRole("link")) {
      expect(link.className).not.toContain("=>");
    }
  });

  it("names the tab after the section again when leaving a page with its own title", async () => {
    const { router } = renderRoutes(routes, "/finance");
    document.title = "Fixture event · WorldNexus";
    await router.navigate("/cyber");
    await waitFor(() => {
      expect(document.title).toBe("Cyber Intelligence · WorldNexus");
    });
  });

  it("offers a skip link as the first tab stop", async () => {
    renderRoutes(routes, "/finance");
    await userEvent.tab();
    expect(screen.getByRole("link", { name: "Skip to main content" })).toHaveFocus();
  });

  it("has a page for every section in the navigation", () => {
    expect(SECTIONS.filter((s) => s.status === "coming-soon")).toEqual([]);
  });

  it("marks the current section and moves between sections keeping global filters", async () => {
    const { router } = renderRoutes(routes, "/finance?range=7d&country=JP&q=ignored");
    const current = sidebar()
      .getAllByRole("link", { name: /Finance/ })
      .find((link) => link.getAttribute("aria-current") === "page");
    expect(current).toBeDefined();

    const [geopolitics] = sidebar().getAllByRole("link", { name: /Geopolitics/ });
    if (!geopolitics) throw new Error("missing link");
    await userEvent.click(geopolitics);

    expect(router.state.location.pathname).toBe("/geopolitics");
    expect(router.state.location.search).toBe("?range=7d&country=JP");
  });

  it("lazy-loads the Developer Platform page and shows real API status", async () => {
    renderRoutes(routes, "/developers");
    expect(
      await screen.findByRole("heading", { level: 1, name: "Developer Platform" }),
    ).toBeInTheDocument();
    expect(await screen.findByText("Ready")).toBeInTheDocument();
    expect(screen.getByText("0.1.0")).toBeInTheDocument();
    expect(screen.getByText("No providers are registered")).toBeInTheDocument();
  });

  it("renders a not-found page inside the shell", () => {
    renderRoutes(routes, "/no-such-page");
    expect(screen.getByText("This page does not exist")).toBeInTheDocument();
    expect(screen.getByRole("complementary", { name: "Sidebar" })).toBeInTheDocument();
  });
});

describe("global filters", () => {
  it("changes the time range in the URL", async () => {
    const { router } = renderRoutes(routes, "/finance");
    const [select] = screen.getAllByLabelText("Time range");
    if (!select) throw new Error("missing select");
    await userEvent.selectOptions(select, "7d");
    expect(router.state.location.search).toBe("?range=7d");
  });

  it("chooses a country from the searchable list", async () => {
    const { router } = renderRoutes(routes, "/finance");
    const [trigger] = screen.getAllByRole("button", { name: "Country: All countries" });
    if (!trigger) throw new Error("missing trigger");
    await userEvent.click(trigger);
    const input = await screen.findByRole("combobox", { name: "Search countries" });
    await userEvent.type(input, "jap");
    await userEvent.keyboard("{Enter}");
    expect(router.state.location.search).toBe("?country=JP");
    await waitFor(() => {
      expect(screen.getAllByRole("button", { name: "Country: Japan" }).length).toBeGreaterThan(0);
    });
  });
});

describe("global search", () => {
  it("opens with Ctrl+K and jumps to a section", async () => {
    const { router } = renderRoutes(routes, "/finance");
    await userEvent.keyboard("{Control>}k{/Control}");
    const input = await screen.findByRole("combobox", { name: "Search WorldNexus" });
    await userEvent.type(input, "replay");
    expect(screen.getByRole("option", { name: /Historical Replay/ })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    await userEvent.keyboard("{Enter}");
    expect(router.state.location.pathname).toBe("/replay");
  });

  it("offers to search events for the typed words, keeping the global filters", async () => {
    const { router } = renderRoutes(routes, "/finance?range=7d");
    await userEvent.keyboard("{Control>}k{/Control}");
    const input = await screen.findByRole("combobox", { name: "Search WorldNexus" });
    await userEvent.type(input, "storm");
    await userEvent.click(screen.getByRole("option", { name: /Search events for/ }));
    expect(router.state.location.pathname).toBe("/live");
    expect(router.state.location.search).toBe("?range=7d&q=storm");
  });
});

describe("notifications", () => {
  it("reports an enabled provider that is down", async () => {
    mockApi({
      ...emptyDomain,
      "/api/v1/providers": () =>
        envelope([
          {
            slug: "fixture-feed",
            name: "Fixture feed",
            description: "test input",
            domain: "events",
            publisher: "test",
            homepage_url: "https://example.org/",
            documentation_url: "https://example.org/",
            terms_url: "https://example.org/",
            review_doc: "docs/data-sources/fixture.md",
            attribution: { text: "test", url: null, license: "test", license_url: null },
            access: { model: "open", rate_limits: [], notes: null, pricing_url: null },
            auth: { kind: "none", required: false, credentials_configured: false },
            enabled: true,
            config_errors: [],
            health: {
              status: "down",
              last_attempt_at: null,
              last_success_at: null,
              last_failure_at: null,
              consecutive_failures: 3,
              last_error_code: null,
              last_error_message: null,
              rate_limited_until: null,
            },
          },
        ]),
    });
    renderRoutes(routes, "/finance");
    const bell = await screen.findByRole("button", { name: "Notifications: 1 need attention" });
    await userEvent.click(bell);
    expect(await screen.findByText("Fixture feed is down")).toBeInTheDocument();
  });

  it("says when nothing needs attention", async () => {
    renderRoutes(routes, "/finance");
    await userEvent.click(screen.getByRole("button", { name: "Notifications" }));
    expect(await screen.findByText("Nothing needs attention")).toBeInTheDocument();
  });
});

describe("preferences", () => {
  it("switches to the light theme and remembers it", async () => {
    renderRoutes(routes, "/finance");
    await userEvent.click(screen.getByRole("button", { name: "Preferences" }));
    await userEvent.click(await screen.findByRole("menuitemradio", { name: "Light" }));
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(window.localStorage.getItem("worldnexus.preferences.v1")).toContain('"light"');
  });

  it("can reduce motion regardless of the system setting", async () => {
    renderRoutes(routes, "/finance");
    await userEvent.click(screen.getByRole("button", { name: "Preferences" }));
    await userEvent.click(await screen.findByRole("menuitemradio", { name: "Reduce motion" }));
    expect(document.documentElement.dataset.motion).toBe("reduce");
  });
});

describe("mobile navigation", () => {
  it("opens a drawer with the sections and closes it after navigating", async () => {
    const { router } = renderRoutes(routes, "/finance");
    await userEvent.click(screen.getByRole("button", { name: "Open navigation" }));
    const drawer = await screen.findByRole("dialog");
    await userEvent.click(within(drawer).getByRole("link", { name: /Technology/ }));
    expect(router.state.location.pathname).toBe("/technology");
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
  });

  it("points phones to the mobile companion and remembers a dismissal", async () => {
    const user = userEvent.setup();
    renderRoutes(routes, "/finance");
    const link = screen.getByRole("link", { name: "Open the mobile view, built for phones" });
    expect(link).toHaveAttribute("href", "/m");
    await user.click(screen.getByRole("button", { name: "Dismiss mobile view suggestion" }));
    expect(screen.queryByRole("link", { name: /Open the mobile view/ })).not.toBeInTheDocument();
    expect(window.localStorage.getItem("worldnexus.mobile-hint-dismissed.v1")).toBe("true");
  });

  it("serves the mobile companion under /m with its own layout", async () => {
    mockApi({
      ...systemRoutes,
      "/api/v1/events": () => envelope({ items: [], page: { next_cursor: null, limit: 20 } }),
      "/api/v1/events/categories": () => envelope([]),
    });
    renderRoutes(routes, "/m");
    expect(await screen.findByRole("navigation", { name: "Mobile sections" })).toBeInTheDocument();
    expect(screen.queryByRole("complementary", { name: "Sidebar" })).not.toBeInTheDocument();
    expect(await screen.findByText("No events in this period")).toBeInTheDocument();
  });
});
