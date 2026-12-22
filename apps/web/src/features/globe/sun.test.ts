import { subsolarPoint } from "./sun";

describe("subsolarPoint", () => {
  // Solstice and equinox instants as published by the US Naval Observatory.
  it.each([
    ["June solstice", "2024-06-20T20:51:00Z", 23.44],
    ["December solstice", "2024-12-21T09:21:00Z", -23.44],
    ["March equinox", "2024-03-20T03:06:00Z", 0],
  ])("puts the sun at the right latitude at the %s", (_name, time, lat) => {
    expect(subsolarPoint(Date.parse(time)).lat).toBeCloseTo(lat, 1);
  });

  it("follows the clock: overhead near Greenwich at noon UTC, moving 15 degrees west an hour", () => {
    // The equation of time is close to zero in mid-April.
    const noon = subsolarPoint(Date.parse("2024-04-15T12:00:00Z"));
    const later = subsolarPoint(Date.parse("2024-04-15T15:00:00Z"));
    expect(Math.abs(noon.lon)).toBeLessThan(0.5);
    expect(noon.lon - later.lon).toBeCloseTo(45, 1);
  });

  it("keeps longitudes between -180 and 180", () => {
    for (let hour = 0; hour < 24; hour += 1) {
      const { lon } = subsolarPoint(Date.UTC(2026, 11, 22, hour));
      expect(lon).toBeGreaterThanOrEqual(-180);
      expect(lon).toBeLessThan(180);
    }
  });
});
