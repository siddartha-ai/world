import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { envelope, mockApi, problem, systemRoutes } from "../../../tests/api-mock";
import { renderRoutes } from "../../../tests/render";
import { ImpactGraphPage } from "./impact-graph-page";

// React Flow measures its container; jsdom has no layout, so give it the minimum it needs.
class FakeResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
vi.stubGlobal("ResizeObserver", FakeResizeObserver);
if (!("DOMMatrixReadOnly" in window)) {
  vi.stubGlobal(
    "DOMMatrixReadOnly",
    class {
      m22 = 1;
    },
  );
}

// Test input only: invented graph data shaped like the API's ImpactExpansion.
const QUAKE = "event:0193d0f0-0000-7000-8000-0000000000e1";
const OUTAGE = "event:0193d0f0-0000-7000-8000-0000000000e2";

function eventNode(id: string, label: string, category: string) {
  return {
    id,
    kind: "event",
    label,
    entity_type: null,
    country_code: null,
    event: {
      event_id: id.slice(6),
      category,
      subcategory: null,
      severity_level: "moderate",
      status: "active",
      occurred_at: "2026-01-20T09:30:00Z",
      last_seen_at: "2026-01-20T10:00:00Z",
      place_name: "Fixtureville",
      country_codes: ["UA"],
    },
  };
}

const country = {
  id: "country:UA",
  kind: "country",
  label: "Fixtureland",
  entity_type: null,
  country_code: "UA",
  event: null,
};

function edge(
  id: string,
  source: string,
  target: string,
  relation: string,
  cls: string,
  extra = {},
) {
  return {
    id,
    source,
    target,
    relation,
    evidence_class: cls,
    label: null,
    confidence: 0.8,
    explanation: `FIXTURE: explanation of ${id}.`,
    quote: null,
    sources: [],
    evaluated_at: null,
    ...extra,
  };
}

const quakeExpansion = {
  center: eventNode(QUAKE, "FIXTURE: Earthquake near Fixtureville", "natural-disaster"),
  nodes: [eventNode(OUTAGE, "FIXTURE: Power cut in Fixtureville", "energy"), country],
  edges: [
    edge("correlation:1", QUAKE, OUTAGE, "infrastructure_disruption", "direct", {
      label: "directly_documented",
      quote: "FIXTURE: Power was cut <b>due to the earthquake</b>.",
      sources: [
        {
          source_name: "Fixture Grid Feed",
          source_url: "https://example.org/fixture/1",
          attribution: "FIXTURE attribution",
          license: null,
          published_at: null,
          fetched_at: "2026-01-20T10:05:00Z",
        },
      ],
    }),
    edge("link:1", QUAKE, OUTAGE, "co_located", "inferred"),
    edge(`located_in:${QUAKE}:UA`, QUAKE, "country:UA", "located_in", "direct"),
  ],
  total_neighbors: 2,
  next_cursor: null,
  generated_at: "2026-01-20T12:00:00Z",
};

function countryPage(cursor: string | null) {
  const n = cursor ? 3 : 2;
  const id = `event:0193d0f0-0000-7000-8000-00000000000${String(n)}`;
  return {
    center: country,
    nodes: [eventNode(id, `FIXTURE: Country event ${String(n)}`, "weather")],
    edges: [edge(`located_in:${id}:UA`, id, "country:UA", "located_in", "direct")],
    total_neighbors: 2,
    next_cursor: cursor ? null : "1",
    generated_at: "2026-01-20T12:00:00Z",
  };
}

function routes() {
  return mockApi({
    "/api/v1/countries": systemRoutes["/api/v1/countries"] ?? (() => envelope([])),
    "/api/v1/analysis/impact-graph/seeds": () =>
      envelope([{ node: quakeExpansion.center, correlations: 1 }]),
    "/api/v1/analysis/impact-graph/node": (url) => {
      const id = url.searchParams.get("id");
      if (id === QUAKE) return envelope(quakeExpansion);
      if (id === "country:UA") return envelope(countryPage(url.searchParams.get("cursor")));
      return problem(404, "No such node");
    },
  });
}

const page = [{ path: "/impact-graph", element: <ImpactGraphPage /> }];

describe("ImpactGraphPage", () => {
  it("offers correlated events and countries as starting points", async () => {
    routes();
    const { router } = renderRoutes(page, "/impact-graph");
    const starts = within(await screen.findByRole("list", { name: "Starting events" }));
    await userEvent.click(starts.getByRole("button", { name: /Earthquake near Fixtureville/ }));
    expect(router.state.location.search).toBe(`?node=${encodeURIComponent(QUAKE)}`);
  });

  it("draws the graph and explains a selected relationship with its evidence", async () => {
    routes();
    renderRoutes(page, `/impact-graph?node=${QUAKE}`);
    expect(await screen.findByLabelText("Impact graph")).toBeInTheDocument();
    // The start node is selected first.
    const selected = within(screen.getByRole("region", { name: "Selected node" }));
    expect(selected.getByText("FIXTURE: Earthquake near Fixtureville")).toBeInTheDocument();
    expect(selected.getByRole("button", { name: "Collapse" })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "List" }));
    const table = within(screen.getByRole("table"));
    expect(table.getAllByRole("row")).toHaveLength(4); // header + 3 relationships
    await userEvent.click(table.getByRole("button", { name: "Infrastructure disruption" }));
    const evidence = within(screen.getByRole("region", { name: "Selected relationship" }));
    expect(evidence.getByText("Direct evidence")).toBeInTheDocument();
    expect(evidence.getByText("Directly documented")).toBeInTheDocument();
    expect(evidence.getByText("Confidence 80%")).toBeInTheDocument();
    // Source text is shown as text, never as markup.
    expect(evidence.getByText(/<b>due to the earthquake<\/b>/)).toBeInTheDocument();
    expect(evidence.getByRole("link", { name: /Open/ })).toHaveAttribute(
      "href",
      "https://example.org/fixture/1",
    );
  });

  it("filters by evidence class and relationship type", async () => {
    routes();
    renderRoutes(page, `/impact-graph?node=${QUAKE}`);
    await userEvent.click(await screen.findByRole("button", { name: "List" }));
    await userEvent.click(screen.getByRole("checkbox", { name: /Inferred/ }));
    expect(
      screen.queryByRole("button", { name: "Close in place and time" }),
    ).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("checkbox", { name: "Countries" }));
    expect(within(screen.getByRole("table")).getAllByRole("row")).toHaveLength(2);
  });

  it("expands a country a page at a time, searches and collapses the branch", async () => {
    const requested = routes();
    renderRoutes(page, `/impact-graph?node=${QUAKE}`);
    await userEvent.click(await screen.findByRole("button", { name: "List" }));
    await userEvent.click(screen.getByRole("button", { name: "Fixtureland" }));
    await userEvent.click(screen.getByRole("button", { name: "Expand" }));
    const node = within(screen.getByRole("region", { name: "Selected node" }));
    expect(await node.findByRole("button", { name: "Load more (2 in all)" })).toBeInTheDocument();
    await userEvent.click(node.getByRole("button", { name: /Load more/ }));
    expect(
      await screen.findByRole("button", { name: "FIXTURE: Country event 3" }),
    ).toBeInTheDocument();
    expect(requested.some((u) => u.searchParams.get("cursor") === "1")).toBe(true);
    expect(node.queryByRole("button", { name: /Load more/ })).not.toBeInTheDocument();

    await userEvent.type(screen.getByLabelText("Search the graph"), "country event");
    const matches = within(screen.getByRole("list", { name: "Matching nodes" }));
    expect(matches.getAllByRole("button")).toHaveLength(2);
    await userEvent.clear(screen.getByLabelText("Search the graph"));

    await userEvent.click(node.getByRole("button", { name: "Collapse" }));
    expect(
      screen.queryByRole("button", { name: "FIXTURE: Country event 3" }),
    ).not.toBeInTheDocument();
  });

  it("says when the start node does not exist", async () => {
    routes();
    renderRoutes(page, "/impact-graph?node=event:0193d0f0-0000-7000-8000-0000000000ff");
    expect(await screen.findByText("That node does not exist.")).toBeInTheDocument();
  });
});
