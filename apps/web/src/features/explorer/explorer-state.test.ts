import {
  hasFilters,
  parseExplorerState,
  toEventFilters,
  writeExplorerState,
} from "./explorer-state";

const RANGE_FROM = "2026-12-18T08:00:00.000Z";
const NOW = "2026-12-19T08:00:00.000Z";

describe("explorer URL state", () => {
  it("defaults to newest first with no filters", () => {
    const state = parseExplorerState(new URLSearchParams());
    expect(state).toEqual({
      q: "",
      categories: [],
      severities: [],
      sources: [],
      from: null,
      to: null,
      sort: "newest",
      upcoming: false,
    });
    expect(hasFilters(state)).toBe(false);
  });

  it("round-trips and keeps the shell's params", () => {
    const state = {
      q: "flood",
      categories: ["weather", "earthquake"],
      severities: ["severe" as const],
      sources: ["usgs-earthquakes"],
      from: "2026-12-01",
      to: "2026-12-05",
      sort: "oldest" as const,
      upcoming: true,
    };
    const params = writeExplorerState(new URLSearchParams("country=JP&range=7d"), state);
    expect(params.get("country")).toBe("JP");
    expect(parseExplorerState(params)).toEqual(state);
  });

  it("drops malformed values and orders swapped dates", () => {
    const state = parseExplorerState(
      new URLSearchParams("cat=Bad Slug&sev=huge&src=ok&from=2026-12-09&to=2026-12-02&sort=x"),
    );
    expect(state.categories).toEqual([]);
    expect(state.severities).toEqual([]);
    expect(state.sources).toEqual(["ok"]);
    expect([state.from, state.to]).toEqual(["2026-12-02", "2026-12-09"]);
    expect(state.sort).toBe("newest");
    expect(parseExplorerState(new URLSearchParams("from=2026-13-45")).from).toBeNull();
  });

  it("uses the shell range without dates, and inclusive UTC days with them", () => {
    const base = parseExplorerState(new URLSearchParams("q=a"));
    expect(toEventFilters(base, "IN", RANGE_FROM, NOW)).toMatchObject({
      q: undefined, // one letter is too short to search
      countries: ["IN"],
      start: RANGE_FROM,
      end: NOW,
    });
    const dated = parseExplorerState(new URLSearchParams("from=2026-12-01&to=2026-12-31&q=quake"));
    expect(toEventFilters(dated, null, RANGE_FROM, NOW)).toMatchObject({
      q: "quake",
      countries: [],
      start: "2026-12-01T00:00:00.000Z",
      end: "2027-01-01T00:00:00.000Z",
    });
  });

  it("stops at now unless upcoming events are asked for, searched or dated", () => {
    const end = (query: string) =>
      toEventFilters(parseExplorerState(new URLSearchParams(query)), null, RANGE_FROM, NOW).end;
    expect(end("cat=weather")).toBe(NOW);
    expect(end("upcoming=1")).toBeUndefined();
    expect(end("q=forecast")).toBeUndefined();
    expect(end("from=2026-12-01")).toBeUndefined();
  });
});
