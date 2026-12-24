import { borderLine } from "./edge-ends";

const box = (x: number, y: number) => ({ x, y, width: 200, height: 40 });

describe("borderLine", () => {
  it("runs between the facing sides of two boxes", () => {
    expect(borderLine(box(0, 0), box(500, 0))).toEqual({
      start: { x: 102, y: 0 },
      end: { x: 398, y: 0 },
    });
    expect(borderLine(box(0, 0), box(0, 300))).toEqual({
      start: { x: 0, y: 22 },
      end: { x: 0, y: 278 },
    });
  });

  it("draws nothing between boxes that overlap", () => {
    expect(borderLine(box(0, 0), box(50, 10))).toBeNull();
    expect(borderLine(box(0, 0), box(0, 0))).toBeNull();
  });
});
