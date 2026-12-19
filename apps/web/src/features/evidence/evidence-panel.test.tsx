import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { envelope, mockApi, problem } from "../../../tests/api-mock";
import { renderRoutes } from "../../../tests/render";
import { EvidencePanel } from "./evidence-panel";

// Test input only: an invented evidence response shaped like the API's EventEvidence.
const EVENT = "0193d0f0-0000-7000-8000-0000000000e1";
const PATH = `/api/v1/analysis/events/${EVENT}/evidence`;

function item(overrides: Record<string, unknown>) {
  return {
    source_record_id: "0193d0f0-0000-7000-8000-0000000000a1",
    source_name: "Fixture News A",
    source_url: "https://news-a.example/fixture/1",
    source_type: "news",
    stance: "supports",
    label: "secondary_reporting",
    excerpt: "FIXTURE: 12 people were killed.",
    modality: "reported",
    published_at: "2026-01-20T11:00:00Z",
    retrieved_at: "2026-01-20T12:00:00Z",
    origin_key: "news-a.example#0193d0f0",
    origin_note: "single report from news-a.example",
    quality: "medium",
    quality_flags: [],
    ...overrides,
  };
}

const evidence = {
  event_id: EVENT,
  reports: 3,
  assessed_at: "2026-01-20T12:05:00Z",
  origins: [
    { key: "a", note: null, source_record_ids: [], source_names: [] },
    { key: "b", note: null, source_record_ids: [], source_names: [] },
  ],
  claims: [
    {
      id: "0193d0f0-0000-7000-8000-0000000000c1",
      statement: "Reported deaths: 12.",
      basis: "source_reported",
      status: "disputed",
      confidence: 0.33,
      confidence_rationale: "2 supporting report(s) from 2 independent origin(s).",
      supporting_reports: 2,
      contradicting_reports: 1,
      independent_supporting: 2,
      independent_contradicting: 1,
      producer: "rule",
      model_name: "worldnexus-verification",
      prompt_version: "y1",
      assessed_at: "2026-01-20T12:05:00Z",
      evidence: [
        item({}),
        item({
          source_record_id: "0193d0f0-0000-7000-8000-0000000000a3",
          source_name: "Fixture Radio",
          source_url: "javascript:alert(1)",
          stance: "refutes",
          label: "unverified_report",
          excerpt: "<b>FIXTURE</b>: 30 people were killed.",
          published_at: null,
          quality: "low",
          quality_flags: ["no_publication_date", "source_type_unreviewed"],
        }),
      ],
      history: [
        {
          at: "2026-01-20T12:05:00Z",
          status: "disputed",
          is_current: true,
          confidence: 0.33,
          supporting_reports: 2,
          contradicting_reports: 1,
          independent_supporting: 2,
          independent_contradicting: 1,
          reason: "Assessment changed: a contradicting report arrived.",
          verification_version: "y1",
        },
      ],
    },
    {
      id: "0193d0f0-0000-7000-8000-0000000000c2",
      statement: "A quake struck near Fixtureville.",
      basis: "ai_inference",
      status: "unverified",
      confidence: 0.25,
      confidence_rationale: null,
      supporting_reports: 1,
      contradicting_reports: 0,
      independent_supporting: 1,
      independent_contradicting: 0,
      producer: "ai",
      model_name: "fixture:fixture-model",
      prompt_version: "summary-p1",
      assessed_at: "2026-01-20T12:05:00Z",
      evidence: [item({ label: "official_statement" })],
      history: [],
    },
  ],
};

function renderPanel() {
  return renderRoutes([{ path: "/", element: <EvidencePanel eventId={EVENT} /> }]);
}

describe("EvidencePanel", () => {
  it("shows claims with status, basis, labelled supporting and contradicting evidence", async () => {
    mockApi({ [PATH]: () => envelope(evidence) });
    renderPanel();
    expect(await screen.findByText("Reported deaths: 12.")).toBeInTheDocument();
    expect(screen.getByText(/3 reports from/)).toHaveTextContent("2 independent origins");
    expect(screen.getByText("Disputed")).toBeInTheDocument();
    expect(screen.getByText("AI inference")).toBeInTheDocument();
    expect(screen.getByText(/Written by fixture:fixture-model/)).toBeInTheDocument();

    const contradicting = within(screen.getByRole("region", { name: "Contradicting evidence" }));
    expect(contradicting.getByText("Unverified report")).toBeInTheDocument();
    expect(contradicting.getByText(/Published date unknown/)).toBeInTheDocument();
    expect(contradicting.getByText("Source type not reviewed")).toBeInTheDocument();
    expect(contradicting.getByText(/<b>FIXTURE<\/b>/)).toBeInTheDocument(); // text, not markup
    expect(contradicting.queryByRole("link")).toBeNull(); // javascript: links are dropped

    const [supporting] = screen.getAllByRole("region", { name: "Supporting evidence" });
    if (!supporting) throw new Error("missing supporting evidence");
    expect(within(supporting).getByRole("link", { name: /Open/ })).toHaveAttribute(
      "rel",
      "noopener noreferrer",
    );
    expect(screen.getByText("Official statement")).toBeInTheDocument();

    await userEvent.click(screen.getByText("History (1)"));
    expect(screen.getByText(/a contradicting report arrived/)).toBeVisible();
  });

  it("says when nothing has been assessed and when the event does not exist", async () => {
    mockApi({ [PATH]: () => envelope({ ...evidence, claims: [], origins: [], reports: 0 }) });
    const { unmount } = renderPanel();
    expect(await screen.findByText("No claims assessed yet")).toBeInTheDocument();
    unmount();

    mockApi({ [PATH]: () => problem(404, "No event.") });
    renderPanel();
    expect(await screen.findByText("Event not found")).toBeInTheDocument();
  });
});
