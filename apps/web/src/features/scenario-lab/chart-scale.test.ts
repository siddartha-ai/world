import { ticks } from "./chart-scale";

describe("chart ticks", () => {
  it("uses round steps inside the range", () => {
    expect(ticks(-16.2, 0)).toEqual([-15, -10, -5, 0]);
    expect(ticks(0, 9.6)).toEqual([0, 2.5, 5, 7.5]);
    expect(ticks(-1, 1)).toEqual([-1, -0.5, 0, 0.5, 1]);
  });
});
