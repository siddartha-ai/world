import { aggregate, cellSizeForAltitude, sphericalMean } from "./clustering";

const p = (id: string, lat: number, lon: number) => ({ id, lat, lon });

describe("cellSizeForAltitude", () => {
  it("clusters coarsely far out and not at all close in", () => {
    expect(cellSizeForAltitude(2.5)).toBe(8);
    expect(cellSizeForAltitude(1.5)).toBe(4);
    expect(cellSizeForAltitude(1)).toBe(2);
    expect(cellSizeForAltitude(0.5)).toBe(1);
    expect(cellSizeForAltitude(0.2)).toBe(0);
  });
});

describe("aggregate", () => {
  it("keeps every point when clustering is off", () => {
    const result = aggregate([p("a", 1, 1), p("b", 1.01, 1.01)], 0);
    expect(result.map((r) => r.kind)).toEqual(["single", "single"]);
  });

  // Cells are 4° tall; at 12°N a cell is ~4.09° wide, so lon 16.5–17 shares one.
  it("merges points in the same cell and keeps distant ones apart", () => {
    const result = aggregate([p("a", 10.1, 16.5), p("b", 10.4, 17), p("c", -30, 100)], 4);
    const cluster = result.find((r) => r.kind === "cluster");
    expect(cluster?.kind === "cluster" && cluster.items.map((i) => i.id)).toEqual(["a", "b"]);
    const single = result.find((r) => r.kind === "single");
    expect(single?.id).toBe("c");
  });

  it("gives clusters stable ids for the same cell", () => {
    const first = aggregate([p("a", 10.1, 16.5), p("b", 10.4, 17)], 4);
    const second = aggregate([p("x", 10.2, 16.6), p("y", 10.3, 16.8)], 4);
    expect(first[0]?.id).toBe(second[0]?.id);
  });

  it("widens cells near the poles", () => {
    // 6 degrees of longitude apart at 80°N is about 116 km: same cell at size 4.
    const result = aggregate([p("a", 81, 10), p("b", 81, 16)], 4);
    expect(result).toHaveLength(1);
  });
});

describe("sphericalMean", () => {
  it("averages across the antimeridian", () => {
    const mean = sphericalMean([p("a", 0, 179), p("b", 0, -179)]);
    expect(Math.abs(mean.lon)).toBeCloseTo(180, 5);
    expect(mean.lat).toBeCloseTo(0, 5);
  });
});
