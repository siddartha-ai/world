import { isSeverityLevel, SEVERITY_LEVELS, SEVERITY_RANK } from "./severity";

describe("severity scale", () => {
  it("matches the canonical event levels in ascending order", () => {
    expect(SEVERITY_LEVELS).toEqual(["unknown", "minor", "moderate", "severe", "extreme"]);
    const ranks = SEVERITY_LEVELS.map((level) => SEVERITY_RANK[level]);
    expect(ranks).toEqual([0, 1, 2, 3, 4]);
  });

  it("narrows unknown values", () => {
    expect(isSeverityLevel("severe")).toBe(true);
    expect(isSeverityLevel("critical")).toBe(false);
    expect(isSeverityLevel(3)).toBe(false);
  });
});
