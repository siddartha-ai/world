import { describeMode, parseEventIds, safeExternalUrl } from "./answer";
import type { AnalystAnswer } from "./api";

// Test input only: an invented answer shaped like the API's Answer.
function answer(overrides: Partial<AnalystAnswer>): AnalystAnswer {
  return {
    question: "fixture question",
    mode: "search",
    sentences: [],
    citations: [],
    limitations: [],
    insufficient_evidence: false,
    interpreted: {},
    model: null,
    prompt_version: null,
    fallback_reason: null,
    generated_at: "2026-12-19T12:00:00Z",
    ...overrides,
  };
}

describe("parseEventIds", () => {
  it("keeps at most two valid, distinct ids", () => {
    const a = "0193d0f0-0000-7000-8000-000000000001";
    const b = "0193d0f0-0000-7000-8000-000000000002";
    const c = "0193d0f0-0000-7000-8000-000000000003";
    expect(parseEventIds(`${a},${a.toUpperCase()},not-an-id,${b},${c}`)).toEqual([a, b]);
    expect(parseEventIds(null)).toEqual([]);
  });
});

describe("safeExternalUrl", () => {
  it("allows only http and https links", () => {
    expect(safeExternalUrl("https://example.org/a")).toBe("https://example.org/a");
    expect(safeExternalUrl("javascript:alert(1)")).toBeUndefined();
    expect(safeExternalUrl("data:text/html,hi")).toBeUndefined();
    expect(safeExternalUrl("not a url")).toBeUndefined();
    expect(safeExternalUrl(null)).toBeUndefined();
  });
});

describe("describeMode", () => {
  it("names the model or says that none wrote the answer", () => {
    expect(describeMode(answer({ mode: "model", model: "fixture-model" })).label).toBe(
      "Written by fixture-model",
    );
    expect(describeMode(answer({ mode: "search" })).label).toBe("Matching passages, no model");
    expect(describeMode(answer({ mode: "no_evidence" })).label).toBe("No matching records");
  });
});
