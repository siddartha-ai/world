import { placeCallout } from "./callout";

const view = { width: 600, height: 500 };
const card = { width: 200, height: 80 };

describe("placeCallout", () => {
  it("puts the card below the marker, centered, with the line straight down", () => {
    const { left, top, end } = placeCallout({ x: 300, y: 200 }, card, view);
    expect(left).toBe(200);
    expect(top).toBeGreaterThan(200);
    expect(end).toEqual({ x: 300, y: top });
  });

  it("puts it above a marker near the bottom", () => {
    const { top, end } = placeCallout({ x: 300, y: 450 }, card, view);
    expect(top + card.height).toBeLessThan(450);
    expect(end.y).toBe(top + card.height);
  });

  it("keeps it inside the view at the sides", () => {
    expect(placeCallout({ x: 5, y: 200 }, card, view).left).toBeGreaterThan(0);
    const right = placeCallout({ x: 598, y: 200 }, card, view);
    expect(right.left + card.width).toBeLessThan(view.width);
    expect(right.end.x).toBe(right.left + card.width);
  });
});
