import {
  clampIndex,
  fromInputValue,
  nextIndex,
  parseParams,
  previousPeriod,
  stepDelay,
  toInputValue,
  writeParams,
} from "./replay-state";

const NOW = Date.parse("2026-03-10T12:34:56Z");

describe("replay state", () => {
  it("defaults to the last seven days, to the hour", () => {
    const state = parseParams(new URLSearchParams(), NOW);
    expect(state).toEqual({
      start: "2026-03-03T13:00:00.000Z",
      end: "2026-03-10T13:00:00.000Z",
      categories: [],
      country: null,
      speed: 1,
      trail: "step",
    });
  });

  it("reads and rejects URL values", () => {
    const ok = parseParams(
      new URLSearchParams(
        "start=2026-01-01T00:00:00Z&end=2026-01-02T00:00:00Z&cat=weather,energy&country=in&speed=4&trail=cumulative",
      ),
      NOW,
    );
    expect(ok).toMatchObject({
      start: "2026-01-01T00:00:00.000Z",
      categories: ["weather", "energy"],
      country: "IN",
      speed: 4,
      trail: "cumulative",
    });
    const bad = parseParams(
      new URLSearchParams(
        "start=2026-02-01T00:00:00Z&end=2026-01-01T00:00:00Z&speed=3&country=IND",
      ),
      NOW,
    );
    expect(bad.start).toBe("2025-12-25T00:00:00.000Z"); // seven days before end
    expect(bad.speed).toBe(1);
    expect(bad.country).toBeNull();
  });

  it("writes only non-default values", () => {
    const out = writeParams(new URLSearchParams("speed=4"), {
      speed: 1,
      categories: ["weather"],
      trail: "step",
      country: "JP",
    });
    expect(out.toString()).toBe("cat=weather&country=JP");
  });

  it("steps, clamps and times playback", () => {
    expect(nextIndex(0, 3)).toBe(1);
    expect(nextIndex(2, 3)).toBeNull();
    expect(clampIndex(5, 3)).toBe(2);
    expect(clampIndex(-1, 3)).toBe(0);
    expect(clampIndex(4, 0)).toBe(0);
    expect(stepDelay(1)).toBe(1000);
    expect(stepDelay(8)).toBe(125);
  });

  it("converts UTC input values and finds the previous period", () => {
    expect(toInputValue("2026-03-01T05:06:00.000Z")).toBe("2026-03-01T05:06");
    expect(fromInputValue("2026-03-01T05:06")).toBe("2026-03-01T05:06:00.000Z");
    expect(fromInputValue("nonsense")).toBeNull();
    expect(previousPeriod("2026-03-08T00:00:00Z", "2026-03-15T00:00:00Z")).toEqual({
      start: "2026-03-01T00:00:00.000Z",
      end: "2026-03-08T00:00:00.000Z",
    });
  });
});
