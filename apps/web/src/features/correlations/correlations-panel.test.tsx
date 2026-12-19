import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { envelope, mockApi, problem } from "../../../tests/api-mock";
import { renderRoutes } from "../../../tests/render";
import { CorrelationsPanel } from "./correlations-panel";

// Test input only: an invented graph shaped like the API's EventCorrelationGraph.
const QUAKE = "0193d0f0-0000-7000-8000-0000000000e1";
const OUTAGE = "0193d0f0-0000-7000-8000-0000000000e2";
const PORT = "0193d0f0-0000-7000-8000-0000000000e3";
const PATH_FOR = (id: string) => `/api/v1/analysis/events/${id}/correlations`;

function node(id: string, title: string, category: string, depth: number) {
  return {
    event_id: id,
    title,
    category,
    subcategory: null,
    severity_level: "moderate",
    status: "active",
    occurred_at: "2026-01-20T09:30:00Z",
    place_name: null,
    country_codes: ["XA"],
    depth,
  };
}

function evidence(overrides: Record<string, unknown> = {}) {
  return {
    lag_hours: 3,
    distance_km: 20,
    proximity: "point",
    shared_countries: ["XA"],
    shared_entities: [],
    shared_locations: [],
    shared_industries: [],
    shared_terms: [],
    hazard_mentioned: [],
    attribution_excerpt: null,
    attribution_record_id: null,
    ...overrides,
  };
}

function edge(id: string, to: string, label: string, overrides: Record<string, unknown> = {}) {
  return {
    id,
    from_event_id: QUAKE,
    to_event_id: to,
    relation_type: "infrastructure_disruption",
    label,
    confidence: 0.9,
    explanation: "FIXTURE: Possible infrastructure disruption near a natural hazard.",
    evidence: evidence(),
    supporting_record_ids: ["0193d0f0-0000-7000-8000-0000000000a1"],
    rule_version: "r1",
    evaluated_at: "2026-01-20T12:00:00Z",
    expires_at: "2026-02-19T12:00:00Z",
    is_active: true,
    expired: false,
    inactive_reason: null,
    ...overrides,
  };
}

const graph = {
  event_id: QUAKE,
  truncated: false,
  evaluated_at: "2026-01-20T12:00:00Z",
  nodes: [
    node(QUAKE, "FIXTURE: M 6.0 earthquake", "natural-disaster", 0),
    node(OUTAGE, "FIXTURE: Power cut in Fixtureville", "energy", 1),
    node(PORT, "FIXTURE: Harbour closed", "maritime", 1),
  ],
  edges: [
    edge("0193d0f0-0000-7000-8000-0000000000c1", OUTAGE, "directly_documented", {
      evidence: evidence({
        attribution_excerpt: "FIXTURE: Power was cut <b>due to the earthquake</b>.",
      }),
    }),
    edge("0193d0f0-0000-7000-8000-0000000000c2", PORT, "potential_association", {
      confidence: 0.5,
      explanation: "FIXTURE: Only timing, place and category fit; not a cause.",
    }),
  ],
};

function renderPanel() {
  return renderRoutes([{ path: "/", element: <CorrelationsPanel eventId={QUAKE} /> }]);
}

describe("CorrelationsPanel", () => {
  it("draws the graph with keyboard-selectable events and explains a selected link", async () => {
    mockApi({ [PATH_FOR(QUAKE)]: () => envelope(graph) });
    renderPanel();
    const svg = await screen.findByRole("group", {
      name: "Knowledge graph: 3 events, 2 correlations",
    });
    const outage = within(svg).getByRole("button", { name: /Power cut in Fixtureville, Energy/ });
    expect(within(svg).getByRole("button", { name: /the event you opened/ })).toBeInTheDocument();
    // The legend names every label, so the line patterns never rely on colour alone.
    const legend = within(screen.getByRole("list", { name: "Line patterns" }));
    expect(legend.getByText("Directly documented")).toBeInTheDocument();
    expect(legend.getByText("Hypothesis")).toBeInTheDocument();

    outage.focus();
    await userEvent.keyboard("{Enter}");
    expect(outage).toHaveAttribute("aria-pressed", "true");
    const selected = within(screen.getByRole("region", { name: "Selected event" }));
    expect(selected.getByText("Directly documented")).toBeInTheDocument();
    // Source text is shown as text, never as markup.
    expect(selected.getByText(/<b>due to the earthquake<\/b>/)).toBeInTheDocument();
    expect(selected.getByText("20 km apart")).toBeInTheDocument();
  });

  it("lists every correlation in the list view and re-centres on another event", async () => {
    const requested = mockApi({
      [PATH_FOR(QUAKE)]: () => envelope(graph),
      [PATH_FOR(PORT)]: () =>
        envelope({
          ...graph,
          event_id: PORT,
          edges: [],
          nodes: [node(PORT, "FIXTURE: Harbour closed", "maritime", 0)],
        }),
    });
    renderPanel();
    await userEvent.click(await screen.findByRole("button", { name: "List" }));
    const list = within(screen.getByRole("list", { name: "Correlations" }));
    expect(
      list
        .getAllByRole("listitem")
        .filter((li) => li.parentElement?.getAttribute("aria-label") === "Correlations"),
    ).toHaveLength(2);
    expect(list.getByText("Potential association")).toBeInTheDocument();
    expect(list.getByText(/not a cause/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Graph" }));
    await userEvent.click(screen.getByRole("button", { name: /Harbour closed, Maritime/ }));
    await userEvent.click(screen.getByRole("button", { name: "Center the graph on this event" }));
    expect(await screen.findByText("No correlations found")).toBeInTheDocument();
    expect(requested.some((url) => url.pathname === PATH_FOR(PORT))).toBe(true);

    await userEvent.click(screen.getByRole("button", { name: "Back to the event you opened" }));
    expect(await screen.findByRole("group", { name: /Knowledge graph/ })).toBeInTheDocument();
  });

  it("asks for second-degree and expired links, and reports a missing event", async () => {
    const requested = mockApi({ [PATH_FOR(QUAKE)]: () => envelope(graph) });
    const { unmount } = renderPanel();
    await userEvent.click(await screen.findByRole("button", { name: "Show second-degree links" }));
    await userEvent.click(screen.getByRole("button", { name: "Include expired" }));
    const last = requested.at(-1);
    expect(last?.searchParams.get("depth")).toBe("2");
    expect(last?.searchParams.get("include_stale")).toBe("true");
    unmount();

    mockApi({ [PATH_FOR(QUAKE)]: () => problem(404, "No event.") });
    renderPanel();
    expect(await screen.findByText("Event not found")).toBeInTheDocument();
  });
});
