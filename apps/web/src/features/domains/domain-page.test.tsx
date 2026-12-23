import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { sectionById } from "@/app/navigation";
import {
  envelope,
  mockApi,
  problem,
  systemRoutes,
  type MockHandler,
} from "../../../tests/api-mock";
import { renderRoutes } from "../../../tests/render";
import { DOMAINS, enableSetting } from "./config";
import { DomainPage } from "./domain-page";

/* Every headline, outlet and event below is test input. */

function story(n: number, extra: Record<string, unknown> = {}) {
  return {
    id: `00000000-0000-7000-8000-00000000000${String(n)}`,
    title: `Fixture headline ${String(n)}`,
    url: `https://news.example/${String(n)}`,
    outlet: "news.example",
    seen_at: "2026-12-18T07:30:00Z",
    published_at: "2026-12-18T07:00:00Z",
    topics: [
      { topic: "technology", theme: "TECH", word: "chips" },
      { topic: "cyber", theme: "CYBER_ATTACK", word: "hack" },
    ],
    countries: [{ code: "JP", name: "Japan" }],
    article_count: 1,
    ...extra,
  };
}

const source = {
  slug: "gdelt-articles",
  name: "GDELT news headlines",
  license: "test",
  attribution: "News headlines via the GDELT Project",
  homepage_url: "https://example.org/",
  terms_url: "https://example.org/terms",
};

function page(items: unknown[], next_cursor: string | null = null) {
  return envelope({ items, page: { next_cursor, limit: 20 }, sources: [source] });
}

function newsStats(extra: Record<string, unknown> = {}) {
  return envelope({
    start: "2026-12-17T07:30:00Z",
    end: "2026-12-18T07:30:00Z",
    stories: 12,
    articles: 34,
    outlets: 21,
    countries: [{ code: "JP", name: "Japan", stories: 9 }],
    bucket_seconds: 43200,
    buckets: [
      { start: "2026-12-17T07:30:00Z", stories: 0 },
      { start: "2026-12-17T19:30:00Z", stories: 12 },
    ],
    latest_seen_at: "2026-12-18T07:30:00Z",
    ...extra,
  });
}

function eventStats(events_detected: number) {
  return envelope({
    events_detected,
    earthquakes: 0,
    active_weather_alerts: 0,
    countries_represented: 0,
    by_category: [],
    by_source: [],
    timeline: { bucket_seconds: 3600, buckets: [] },
  });
}

function provider(slug: string, enabled: boolean) {
  return {
    slug,
    name: `Provider ${slug}`,
    homepage_url: "https://example.org/",
    enabled,
    health: { status: enabled ? "healthy" : "disabled", last_success_at: null },
  };
}

const event = {
  id: "00000000-0000-7000-8000-0000000000aa",
  title: "CVE-0000-0001: Fixture vulnerability",
  category: { slug: "cybersecurity", name: "Cybersecurity" },
  occurred_at: "2026-12-10T00:00:00Z",
  severity: { level: "unknown", native: null, scale: null },
  source: { slug: "cisa-kev", name: "Fixture catalog" },
};

const base: Record<string, MockHandler> = {
  ...systemRoutes,
  "/api/v1/headlines": () => page([story(1), story(2, { article_count: 3 })]),
  "/api/v1/headlines/stats": () => newsStats(),
  "/api/v1/events": () => envelope({ items: [], page: { next_cursor: null, limit: 8 } }),
  "/api/v1/events/stats": () => eventStats(0),
};

function renderDomain(id: string, search = "") {
  const section = sectionById(id);
  return renderRoutes(
    [{ path: section.path, element: <DomainPage section={section} /> }],
    section.path + search,
  );
}

describe("domain pages", () => {
  it.each(Object.keys(DOMAINS))("shows %s with its own topic and events", async (id) => {
    const requested = mockApi(base);
    renderDomain(id);
    expect(
      screen.getByRole("heading", { level: 1, name: sectionById(id).label }),
    ).toBeInTheDocument();
    await screen.findByRole("list", { name: "Headlines" });
    const topics = requested
      .filter((u) => u.pathname.startsWith("/api/v1/headlines"))
      .map((u) => u.searchParams.get("topic"));
    expect(new Set(topics)).toEqual(new Set([id]));
  });

  it("links each headline to its outlet and says why it is listed", async () => {
    mockApi(base);
    renderDomain("technology");
    const list = await screen.findByRole("list", { name: "Headlines" });
    const [first, second] = within(list).getAllByRole("listitem");
    if (!first || !second) throw new Error("missing headlines");
    expect(within(first).getByRole("link", { name: /Fixture headline 1/ })).toHaveAttribute(
      "href",
      "https://news.example/1",
    );
    expect(first).toHaveTextContent("Mentions Japan");
    expect(first).toHaveTextContent("Listed for “chips”"); // this page's topic, not cyber's
    expect(first).not.toHaveTextContent("articles");
    expect(second).toHaveTextContent("3 articles");
    expect(screen.getByText(/WorldNexus has not\s+checked them/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: source.attribution })).toBeInTheDocument();
  });

  it("never links to anything but a web page", async () => {
    mockApi({ ...base, "/api/v1/headlines": () => page([story(1, { url: "javascript:x" })]) });
    renderDomain("finance");
    expect(await screen.findByText("Fixture headline 1")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Fixture headline/ })).not.toBeInTheDocument();
  });

  it("applies the global country and time range, and filters by a mentioned country", async () => {
    const requested = mockApi(base);
    const { router } = renderDomain("finance", "?range=7d&country=IN");
    await userEvent.click(await screen.findByRole("button", { name: /^Japan: 9 headlines/ }));
    expect(router.state.location.search).toBe("?range=7d&country=JP");
    const countries = requested
      .filter((u) => u.pathname === "/api/v1/headlines")
      .map((u) => u.searchParams.get("country"));
    expect(countries[0]).toBe("IN");
    await waitFor(() => {
      expect(requested.some((u) => u.searchParams.get("country") === "JP")).toBe(true);
    });
  });

  it("searches headlines and loads more", async () => {
    const requested = mockApi({
      ...base,
      "/api/v1/headlines": (url) =>
        url.searchParams.get("cursor") === "next"
          ? page([story(3)])
          : page([story(1), story(2)], "next"),
    });
    renderDomain("maritime");
    await userEvent.click(await screen.findByRole("button", { name: "Show more headlines" }));
    expect(await screen.findByText("Fixture headline 3")).toBeInTheDocument();
    expect(screen.getByText("Fixture headline 1")).toBeInTheDocument();

    await userEvent.type(
      screen.getByRole("searchbox", { name: "Words in the headline" }),
      "tariffs{Enter}",
    );
    await waitFor(() => {
      expect(requested.at(-1)?.searchParams.get("q")).toBe("tariffs");
    });
  });

  it("shows exploited vulnerabilities whatever the time range, and opens one", async () => {
    const requested = mockApi({
      ...base,
      "/api/v1/events": () => envelope({ items: [event], page: { next_cursor: null, limit: 12 } }),
      [`/api/v1/events/${event.id}`]: () => problem(404, "gone"),
    });
    const { router } = renderDomain("cyber", "?range=1h&country=JP");
    await userEvent.click(await screen.findByRole("button", { name: /CVE-0000-0001/ }));
    const list = requested.find((u) => u.pathname === "/api/v1/events");
    expect(list?.searchParams.get("source")).toBe("cisa-kev");
    expect(list?.searchParams.has("start")).toBe(false);
    expect(list?.searchParams.has("country")).toBe(false);
    expect(router.state.location.search).toContain(`event=${event.id}`);
    expect(await screen.findByText("This event no longer exists")).toBeInTheDocument();
  });

  it("offers the globe only when there are events to show on it", async () => {
    mockApi({ ...base, "/api/v1/events/stats": () => eventStats(4) });
    renderDomain("climate", "?range=7d");
    expect(await screen.findByRole("link", { name: "Show on the globe" })).toHaveAttribute(
      "href",
      "/?range=7d&cat=natural-disaster&cat=weather",
    );
  });

  it("says so when headlines are off and names the setting that turns them on", async () => {
    mockApi({
      ...base,
      "/api/v1/headlines": () => page([]),
      "/api/v1/headlines/stats": () =>
        newsStats({ stories: 0, articles: 0, outlets: 0, countries: [], latest_seen_at: null }),
      "/api/v1/providers": () => envelope([provider("gdelt-articles", false)]),
    });
    renderDomain("finance");
    expect(await screen.findByText("Headlines are turned off")).toBeInTheDocument();
    expect(screen.getByText("PROVIDER_GDELT_ARTICLES_ENABLED=true")).toBeInTheDocument();
    expect(screen.getByText(/shows no market numbers/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Show on the globe" })).not.toBeInTheDocument();
  });

  it("keeps the rest of the page when headlines fail to load", async () => {
    mockApi({ ...base, "/api/v1/headlines": () => problem(500, "broken") });
    renderDomain("infrastructure");
    expect(await screen.findByText("Headlines could not be loaded")).toBeInTheDocument();
    expect(await screen.findByText("Countries mentioned most")).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: /^Japan/ })).toBeInTheDocument();
  });

  it("lists the numbers behind the chart in a table", async () => {
    mockApi(base);
    renderDomain("finance");
    await userEvent.click(await screen.findByText("Show as table"));
    expect(screen.getAllByRole("row")).toHaveLength(3);
  });
});

it("names a provider's setting as .env does", () => {
  expect(enableSetting("cisa-kev")).toBe("PROVIDER_CISA_KEV_ENABLED=true");
});
