import {
  DEFAULT_TIME_RANGE,
  globalSearchString,
  parseGlobalFilters,
  rangeStart,
  withGlobalFilter,
} from "./global-filters";

describe("parseGlobalFilters", () => {
  it("defaults to the last 24 hours and the whole world", () => {
    expect(parseGlobalFilters(new URLSearchParams())).toEqual({
      range: DEFAULT_TIME_RANGE,
      country: null,
    });
  });

  it("reads a valid range and upper-cases the country", () => {
    expect(parseGlobalFilters(new URLSearchParams("range=7d&country=in"))).toEqual({
      range: "7d",
      country: "IN",
    });
  });

  it("ignores malformed values", () => {
    expect(parseGlobalFilters(new URLSearchParams("range=99y&country=India"))).toEqual({
      range: DEFAULT_TIME_RANGE,
      country: null,
    });
  });
});

describe("withGlobalFilter", () => {
  it("keeps other params and drops defaults from the URL", () => {
    const params = new URLSearchParams("q=quake&range=7d");
    expect(withGlobalFilter(params, "range", "24h").toString()).toBe("q=quake");
    expect(withGlobalFilter(params, "country", "JP").toString()).toBe(
      "q=quake&range=7d&country=JP",
    );
    expect(withGlobalFilter(new URLSearchParams("country=JP"), "country", null).toString()).toBe(
      "",
    );
  });
});

describe("globalSearchString", () => {
  it("carries only the global filters", () => {
    expect(globalSearchString(new URLSearchParams("q=x&country=FR&range=6h"))).toBe(
      "?range=6h&country=FR",
    );
    expect(globalSearchString(new URLSearchParams("q=x"))).toBe("");
  });
});

describe("rangeStart", () => {
  it("subtracts the range from now, rounded down to the minute", () => {
    const now = new Date("2026-12-18T10:30:45.500Z");
    expect(rangeStart("1h", now).toISOString()).toBe("2026-12-18T09:30:00.000Z");
    expect(rangeStart("7d", now).toISOString()).toBe("2026-12-11T10:30:00.000Z");
  });
});
