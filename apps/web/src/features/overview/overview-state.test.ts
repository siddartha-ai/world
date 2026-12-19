import { parseOverviewState, toggle, writeOverviewState } from "./overview-state";

describe("overview URL state", () => {
  it("has sensible defaults", () => {
    expect(parseOverviewState(new URLSearchParams())).toEqual({
      categories: [],
      severities: [],
      region: "world",
      view: "globe",
      event: null,
      window: null,
    });
  });

  it("round-trips through the URL and keeps other params", () => {
    const state = {
      categories: ["weather", "natural-disaster"],
      severities: ["severe" as const],
      region: "asia",
      view: "list" as const,
      event: "0193f0a2-1b2c-7d3e-8f40-123456789abc",
      window: { start: "2026-12-18T10:00:00.000Z", end: "2026-12-18T11:00:00.000Z" },
    };
    const params = writeOverviewState(new URLSearchParams("range=7d"), state);
    expect(params.get("range")).toBe("7d");
    expect(parseOverviewState(params)).toEqual(state);
  });

  it("drops malformed values", () => {
    const state = parseOverviewState(
      new URLSearchParams(
        "cat=Bad Slug&cat=weather&sev=huge&region=mars&view=3d&event=1&from=2026-12-18T11:00Z&to=2026-12-18T10:00Z",
      ),
    );
    expect(state).toEqual({
      categories: ["weather"],
      severities: [],
      region: "world",
      view: "globe",
      event: null,
      window: null,
    });
  });

  it("toggles values", () => {
    expect(toggle(["a"], "b")).toEqual(["a", "b"]);
    expect(toggle(["a", "b"], "a")).toEqual(["b"]);
  });
});
