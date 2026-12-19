import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { envelope, mockApi, problem, systemRoutes } from "../../../tests/api-mock";
import { renderRoutes } from "../../../tests/render";
import { routes } from "@/app/routes";

// Every answer below is test input written for these tests; none describes a real event.
const searchAnswer = {
  question: "Summarize recent earthquake developments.",
  mode: "search",
  sentences: [
    {
      text: "Fixture Wire (2026-12-19): “FIXTURE: A magnitude 5.1 earthquake struck near Fixtureville.”",
      kind: "source_quote",
      citations: ["P1"],
    },
  ],
  citations: [
    {
      id: "P1",
      passage_id: "0193d0f0-0000-7000-8000-000000000011",
      source_record_id: "0193d0f0-0000-7000-8000-000000000012",
      event_id: null,
      source_name: "Fixture Wire",
      source_url: "javascript:alert(1)",
      published_at: null,
      retrieved_at: "2026-12-19T10:00:00Z",
      excerpt: "<b>FIXTURE</b>: A magnitude 5.1 earthquake struck near Fixtureville.",
      instruction_like: true,
    },
  ],
  limitations: [
    "No language model wrote this answer: these are the best-matching stored passages.",
  ],
  insufficient_evidence: false,
  interpreted: { intent: "overview" },
  model: null,
  prompt_version: null,
  fallback_reason: null,
  generated_at: "2026-12-19T12:00:00Z",
};

const modelAnswer = {
  ...searchAnswer,
  mode: "model",
  model: "fixture-model",
  sentences: [
    { text: "A quake struck near Fixtureville.", kind: "fact", citations: ["P1"] },
    { text: "Travel may be disrupted.", kind: "inference", citations: ["P1"] },
  ],
  citations: [
    {
      ...searchAnswer.citations[0],
      source_url: "https://example.org/fixture",
      published_at: "2026-12-19T09:00:00Z",
      instruction_like: false,
    },
  ],
  insufficient_evidence: true,
  limitations: [],
};

async function ask(question: string) {
  const box = await screen.findByLabelText("Question");
  await userEvent.type(box, question);
  await userEvent.click(screen.getByRole("button", { name: "Ask" }));
}

describe("AI Intelligence analyst page", () => {
  it("answers in search mode with quoted sources, dates and limitations, rendered as text", async () => {
    const requested = mockApi({
      ...systemRoutes,
      "/api/v1/analysis/ask": () => envelope(searchAnswer),
    });
    renderRoutes(routes, "/ai-intelligence");
    expect(
      await screen.findByRole("heading", { level: 1, name: "AI Intelligence" }),
    ).toBeInTheDocument();
    await ask("Summarize recent earthquake developments.");

    const answerCard = within(await screen.findByLabelText("Answer"));
    expect(answerCard.getByText("Matching passages, no model")).toBeInTheDocument();
    expect(answerCard.getByText("Quote")).toBeInTheDocument();
    expect(answerCard.getByRole("link", { name: "Source P1" })).toHaveAttribute(
      "href",
      expect.stringMatching(/#answer-1-P1$/),
    );
    expect(answerCard.getByText(/Published date unknown/)).toBeInTheDocument();
    expect(answerCard.getByText("Instruction-like text")).toBeInTheDocument();
    // Markup in source text stays text, and unsafe links are not rendered.
    expect(answerCard.getByText(/<b>FIXTURE<\/b>/)).toBeInTheDocument();
    expect(answerCard.queryByRole("link", { name: /Open source/ })).toBeNull();
    expect(answerCard.getByText(/No language model wrote this answer/)).toBeInTheDocument();

    const post = requested.find((u) => u.pathname === "/api/v1/analysis/ask");
    expect(post).toBeDefined();
  });

  it("labels facts and inferences, flags insufficient evidence and links sources safely", async () => {
    mockApi({ ...systemRoutes, "/api/v1/analysis/ask": () => envelope(modelAnswer) });
    renderRoutes(routes, "/ai-intelligence");
    await ask("What happened?");
    expect(await screen.findByText("Written by fixture-model")).toBeInTheDocument();
    expect(screen.getByText("Fact")).toBeInTheDocument();
    expect(screen.getByText("Inference")).toBeInTheDocument();
    expect(screen.getByText(/not enough to answer this fully/)).toBeInTheDocument();
    const link = screen.getByRole("link", { name: /Open source/ });
    expect(link).toHaveAttribute("href", "https://example.org/fixture");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("explains rate limiting", async () => {
    mockApi({
      ...systemRoutes,
      "/api/v1/analysis/ask": () => problem(429, "Too many analyst questions."),
    });
    renderRoutes(routes, "/ai-intelligence");
    await ask("Anything new in Japan?");
    expect(await screen.findByText("Too many questions at once")).toBeInTheDocument();
  });

  it("sends selected events from the URL and ignores invalid ids", async () => {
    let body: unknown;
    mockApi({
      ...systemRoutes,
      "/api/v1/analysis/ask": async (_url, request) => {
        body = await request.json();
        return envelope({ ...searchAnswer, mode: "no_evidence", sentences: [], citations: [] });
      },
    });
    const a = "0193d0f0-0000-7000-8000-000000000001";
    const b = "0193d0f0-0000-7000-8000-000000000002";
    renderRoutes(routes, `/ai-intelligence?events=${a},bogus,${b}`);
    expect(await screen.findByText("2 events selected")).toBeInTheDocument();
    await ask("How are these related?");
    expect(await screen.findByText("No matching records")).toBeInTheDocument();
    expect(body).toEqual({ question: "How are these related?", event_ids: [a, b] });
  });
});
