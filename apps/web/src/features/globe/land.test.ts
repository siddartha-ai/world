import { blurMask, isLand, landDots, type LandMask } from "./land";

/** A made-up world, 1 degree per cell: everything between 0 and 90 degrees east is land. */
function stripe(): LandMask {
  const [width, height] = [360, 180];
  const data = new Uint8Array(width * height);
  for (let y = 0; y < height; y += 1) data.fill(255, y * width + 180, y * width + 270);
  return { width, height, data };
}

describe("land", () => {
  it("looks places up by latitude and longitude", () => {
    expect(isLand(stripe(), 10, 45)).toBe(true);
    expect(isLand(stripe(), 10, -45)).toBe(false);
    expect(isLand(stripe(), -90, 180)).toBe(false);
  });

  it("puts dots on land only, thinning rows out toward the poles", () => {
    const dots = landDots(stripe(), 5);
    expect(dots.every((d) => d.lon >= 0 && d.lon <= 90)).toBe(true);
    const row = (lat: number) => dots.filter((d) => d.lat === lat).length;
    expect(row(2.5)).toBe(18);
    expect(row(62.5)).toBeLessThan(10);
  });

  it("softens the coast and leaves the interior alone", () => {
    const soft = blurMask(stripe(), 3);
    const at = (x: number) => soft.data[90 * soft.width + x] ?? -1;
    expect(at(225)).toBe(255);
    expect(at(179)).toBeGreaterThan(0);
    expect(at(179)).toBeLessThan(255);
    expect(at(100)).toBe(0);
  });
});
