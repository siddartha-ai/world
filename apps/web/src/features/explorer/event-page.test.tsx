import { fireEvent, screen, waitFor } from "@testing-library/react";
import { envelope, mockApi, problem, systemRoutes } from "../../../tests/api-mock";
import { renderRoutes } from "../../../tests/render";
import { EventPage } from "./event-page";

/* Responses are test input shaped like the API, not real events. */

const ID = "0190a000-0000-7000-8000-00000000000a";
const OTHER = "0190a000-0000-7000-8000-00000000000b";

const source = {
  slug: "fixture-source",
  name: "Fixture source",
  license: "Test licence",
  attribution: "Fixture attribution",
  homepage_url: "https://example.org/",
  terms_url: null,
};

const detail = {
  id: ID,
  title: "Fixture quake detail",
  description: "fixture full description",
  category: { slug: "natural-disaster", name: "Natural disasters" },
  subcategory: { slug: "earthquake", name: "Earthquake" },
  status: "active",
  occurred_at: "2026-12-18T10:00:00Z",
  occurred_until: null,
  last_updated_at: "2026-12-18T10:05:00Z",
  severity: { level: "moderate", native: "5.1", unit: "Mw" },
  country: { code: "JP", name: "Japan", method: "source" },
  location: { lat: 35, lon: 139, precision: "exact", place_name: "Fixture place" },
  source,
  source_url: "https://example.org/event/1",
  first_seen_at: "2026-12-18T10:01:00Z",
  last_seen_at: "2026-12-18T10:05:00Z",
  confidence: null,
  original_language: null,
  article_videos: [],
  locations: [],
  evidence: [],
  source_records: [
    {
      role: "origin",
      external_id: "fixture-1",
      source_url: "https://example.org/event/1",
      published_at: null,
      source_updated_at: null,
      fetched_at: "2026-12-18T10:01:00Z",
      source,
    },
  ],
};

const related = {
  cluster_id: "0190a000-0000-7000-8000-0000000000cc",
  report_count: 2,
  items: [
    {
      ...detail,
      id: OTHER,
      title: "Fixture second report",
      description: null,
    },
  ],
};

function setup(path: string, eventHandler = () => envelope(detail)) {
  mockApi({
    ...systemRoutes,
    [`/api/v1/events/${ID}`]: eventHandler,
    [`/api/v1/events/${ID}/related`]: () => envelope(related),
    [`/api/v1/analysis/events/${ID}/evidence`]: () => problem(503, "unavailable"),
    [`/api/v1/analysis/events/${ID}/correlations`]: () => problem(503, "unavailable"),
  });
  return renderRoutes([{ path: "/events/:eventId", element: <EventPage /> }], path);
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("EventPage", () => {
  it("shows the event, its source link and a way back to the globe", async () => {
    setup(`/events/${ID}`);
    expect(
      await screen.findByRole("heading", { name: "Fixture quake detail" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Show on globe/ })).toHaveAttribute(
      "href",
      `/?event=${ID}`,
    );
    expect(screen.getAllByRole("link", { name: /View at the source/ })[0]).toHaveAttribute(
      "href",
      "https://example.org/event/1",
    );
  });

  it("leads with the news headline, its publisher and the article", async () => {
    setup(`/events/${ID}`, () =>
      envelope({
        ...detail,
        article: { headline: "Fixture news headline", publisher: "news.example" },
      }),
    );
    expect(await screen.findByRole("heading", { name: "Fixture news headline" })).toBeVisible();
    expect(screen.getByText("news.example")).toBeVisible();
    expect(screen.getByRole("link", { name: /^Read the full article/ })).toHaveAttribute(
      "href",
      "https://example.org/event/1",
    );
    expect(screen.getByText(/Filed automatically as “Fixture quake detail”/)).toBeVisible();
    expect(screen.getByRole("link", { name: /^YouTube/ })).toHaveAttribute(
      "href",
      "https://www.youtube.com/results?search_query=Fixture+news+headline",
    );
  });

  it("does not present a measurement as a news article", async () => {
    setup(`/events/${ID}`);
    await screen.findByRole("heading", { name: "Fixture quake detail" });
    expect(screen.queryByRole("link", { name: /Read the full article/ })).toBeNull();
  });

  // Shaped like USGS event us7000u82u: open ocean, no felt reports, no estimates.
  const quake = {
    ...detail,
    source: { ...source, slug: "usgs-earthquakes" },
    severity: { level: "unknown", native: "5.0", unit: "mb" },
    country: null,
    location: { lat: 86.0119, lon: 29.3635, precision: "exact", place_name: "Fixture place" },
    earthquake: {
      magnitude: 5,
      magnitude_type: "mb",
      depth_km: 10,
      review_status: "reviewed",
      tsunami_flag: false,
      felt_reports: null,
      significance: 385,
      pager_alert: null,
      mmi: null,
      cdi: null,
    },
  };

  it("explains an earthquake's values and why some are missing", async () => {
    setup(`/events/${ID}`, () => envelope(quake));
    expect(await screen.findByRole("heading", { name: "About this earthquake" })).toBeVisible();
    expect(screen.getByText(/Type mb: from the first waves to arrive/)).toBeVisible();
    expect(screen.getByText(/10 km \(shallow\)/)).toBeVisible();
    expect(screen.getByText(/this may not be exact/)).toBeVisible();
    expect(screen.getByText("No reports sent to USGS")).toBeVisible();
    expect(screen.getAllByText("No USGS estimate")).toHaveLength(2);
    expect(screen.getByText(/for magnitude 5.5 and up/)).toBeVisible();
    expect(screen.getByText("Not flagged by USGS")).toBeVisible();
    expect(screen.getByText("Not rated by the source")).toBeVisible();
    expect(screen.queryByText("Measured")).toBeNull();
    expect(await screen.findByText("None: this point is at sea")).toBeVisible();
    expect(await screen.findByText(/km N of Longyearbyen/)).toBeVisible();
  });

  it("shows felt reports, shaking and expected harm when USGS gives them", async () => {
    setup(`/events/${ID}`, () =>
      envelope({
        ...quake,
        earthquake: {
          ...quake.earthquake,
          felt_reports: 1384,
          cdi: 4.2,
          mmi: 7.962,
          pager_alert: "yellow",
          tsunami_flag: true,
        },
      }),
    );
    expect(await screen.findByText(/^1,384 reports sent to USGS/)).toBeVisible();
    expect(screen.getByText("Strongest shaking reported: Light (intensity IV)")).toBeVisible();
    expect(screen.getByText(/^Severe \(intensity VIII\)/)).toBeVisible();
    expect(screen.getByText(/^Yellow alert: some casualties or damage possible/)).toBeVisible();
    expect(screen.getByText(/The flag doesn’t say whether there is a tsunami/)).toBeVisible();
  });

  it("does not add USGS explanations to other sources' events", async () => {
    setup(`/events/${ID}`, () => envelope({ ...detail, earthquake: quake.earthquake }));
    await screen.findByRole("heading", { name: "Fixture quake detail" });
    expect(screen.queryByRole("heading", { name: "About this earthquake" })).toBeNull();
    expect(screen.getByText("Measured")).toBeVisible();
  });

  it("says which language the source's report was in and who translated it", async () => {
    setup(`/events/${ID}`, () =>
      envelope({
        ...detail,
        original_language: {
          language: "es",
          language_name: "Spanish",
          translated_by: "GDELT GT-SPA 1.0",
        },
      }),
    );
    expect(await screen.findByText("Reported in")).toBeInTheDocument();
    expect(screen.getByText(/machine-translated by GDELT GT-SPA 1.0 before coding/)).toBeVisible();
  });

  it("links the article's videos and labels searches as unchecked", async () => {
    setup(`/events/${ID}`, () =>
      envelope({
        ...detail,
        article_videos: [
          { platform: "YouTube", url: "https://www.youtube.com/watch?v=fixture0001" },
          { platform: "Vimeo", url: "javascript:alert(1)" },
        ],
      }),
    );
    expect(await screen.findByRole("link", { name: /^Video on YouTube/ })).toHaveAttribute(
      "href",
      "https://www.youtube.com/watch?v=fixture0001",
    );
    expect(screen.queryByRole("link", { name: /Vimeo/ })).not.toBeInTheDocument();
    expect(screen.getByText(/A video may be about something else/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^Google Videos/ })).toBeInTheDocument();
  });

  it("offers only the searches when the article has no video", async () => {
    setup(`/events/${ID}`);
    expect(await screen.findByRole("link", { name: /^Google Videos/ })).toBeInTheDocument();
    expect(screen.getByText(/may not show this event/)).toBeInTheDocument();
    expect(screen.queryByText(/Embedded in the news article/)).not.toBeInTheDocument();
  });

  it("lists other reports of the same event", async () => {
    setup(`/events/${ID}`);
    const link = await screen.findByRole("link", { name: "Fixture second report" });
    expect(link).toHaveAttribute("href", `/events/${OTHER}`);
    expect(screen.getByText("2 reports in this group")).toBeInTheDocument();
  });

  it("copies the event link", async () => {
    const writeText = vi.fn(() => Promise.resolve());
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    setup(`/events/${ID}`);
    fireEvent.click(await screen.findByRole("button", { name: "Copy link" }));
    expect(writeText).toHaveBeenCalledWith(`${window.location.origin}/events/${ID}`);
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Link copied" })).toBeInTheDocument();
    });
  });

  it("says when the link cannot be copied, as on a plain HTTP page", async () => {
    Object.defineProperty(navigator, "clipboard", { value: undefined, configurable: true });
    setup(`/events/${ID}`);
    fireEvent.click(await screen.findByRole("button", { name: "Copy link" }));
    expect(await screen.findByText("Copy failed; use the address bar.")).toBeInTheDocument();
  });

  it("says when the event does not exist", async () => {
    setup(`/events/${ID}`, () => problem(404, "No event has this id."));
    expect(await screen.findByText("Event not found")).toBeInTheDocument();
  });

  it("rejects a link that is not an event id without calling the API", () => {
    setup("/events/not-an-id");
    expect(screen.getByText("This is not an event link")).toBeInTheDocument();
  });
});
