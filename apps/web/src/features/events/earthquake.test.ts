import { depthZone, formatIntensity, isDefaultDepth, magnitudeTypeMeaning } from "./earthquake";

describe("earthquake values in words", () => {
  it("explains the magnitude types USGS uses", () => {
    expect(magnitudeTypeMeaning("mb")).toMatch(/body waves/);
    expect(magnitudeTypeMeaning("mb_lg")).toMatch(/surface waves/);
    expect(magnitudeTypeMeaning("mww")).toMatch(/moment magnitude/);
    expect(magnitudeTypeMeaning("ML")).toMatch(/local magnitude/);
    expect(magnitudeTypeMeaning("mlr")).toMatch(/local magnitude/);
    expect(magnitudeTypeMeaning("mh")).toBeNull();
    expect(magnitudeTypeMeaning(null)).toBeNull();
  });

  it("names USGS's depth zones", () => {
    expect([-1, 10, 69.9, 70, 299, 300, 585].map(depthZone)).toEqual([
      "shallow",
      "shallow",
      "shallow",
      "intermediate",
      "intermediate",
      "deep",
      "deep",
    ]);
    expect(isDefaultDepth(10)).toBe(true);
    expect(isDefaultDepth(10.27)).toBe(false);
  });

  it("writes intensities as shaking and numeral, within the scale", () => {
    expect(formatIntensity(0)).toBe("Not felt (intensity I)");
    expect(formatIntensity(3.8)).toBe("Light (intensity IV)");
    expect(formatIntensity(7.962)).toBe("Severe (intensity VIII)");
    expect(formatIntensity(12)).toBe("Extreme (intensity X)");
  });
});
