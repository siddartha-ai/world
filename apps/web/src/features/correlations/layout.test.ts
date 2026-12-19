import { VIEW, edgeSegment, radialLayout, truncate } from "./layout";

describe("radialLayout", () => {
  it("puts the event in the middle and neighbours on rings inside the view", () => {
    const positions = radialLayout([
      { event_id: "a", depth: 0 },
      { event_id: "b", depth: 1 },
      { event_id: "c", depth: 1 },
      { event_id: "d", depth: 2 },
    ]);
    expect(positions.get("a")).toEqual({ x: VIEW.width / 2, y: VIEW.height / 2 });
    expect(positions.get("b")).toEqual({ x: VIEW.width / 2, y: VIEW.height / 2 - 120 });
    for (const point of positions.values()) {
      expect(point.x).toBeGreaterThanOrEqual(0);
      expect(point.x).toBeLessThanOrEqual(VIEW.width);
      expect(point.y).toBeGreaterThanOrEqual(0);
      expect(point.y).toBeLessThanOrEqual(VIEW.height);
    }
    expect(new Set([...positions.values()].map((p) => `${String(p.x)},${String(p.y)}`)).size).toBe(
      4,
    );
  });

  it("shortens edges to the circles and truncates long titles", () => {
    const [start, end] = edgeSegment({ x: 0, y: 0 }, { x: 100, y: 0 }, 10);
    expect(start).toEqual({ x: 10, y: 0 });
    expect(end).toEqual({ x: 86, y: 0 });
    expect(truncate("short", 10)).toBe("short");
    expect(truncate("a much longer title", 8)).toBe("a much…");
  });
});
