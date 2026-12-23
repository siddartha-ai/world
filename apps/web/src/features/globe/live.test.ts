import { Vector3 } from "three";
import { GLOBE_RADIUS } from "./geometry";
import { hiddenByGlobe, stationAt, trackPosition } from "./live";

const TRACK = [
  { at: "2026-12-23T18:00:00Z", lat: 0, lon: 179, altitude_km: 400 },
  { at: "2026-12-23T18:01:00Z", lat: 0, lon: -177, altitude_km: 420 },
];

describe("stationAt", () => {
  it("moves along the track between its points, also across the date line", () => {
    const station = stationAt(TRACK, Date.parse("2026-12-23T18:00:30Z"));
    expect(station?.altitudeKm).toBeCloseTo(410);
    const expected = trackPosition({ at: "", lat: 0, lon: -179, altitude_km: 410 });
    expect(station?.position.distanceTo(expected)).toBeLessThan(0.01);
  });

  it("is unknown before the first and after the last point", () => {
    expect(stationAt(TRACK, Date.parse("2026-12-23T17:59:59Z"))).toBeNull();
    expect(stationAt(TRACK, Date.parse("2026-12-23T18:01:01Z"))).toBeNull();
    expect(stationAt([], 0)).toBeNull();
  });
});

describe("hiddenByGlobe", () => {
  const camera = new Vector3(0, 0, GLOBE_RADIUS * 3);

  it("hides only what the globe is in front of", () => {
    expect(hiddenByGlobe(new Vector3(0, 0, GLOBE_RADIUS * 1.07), camera)).toBe(false);
    expect(hiddenByGlobe(new Vector3(0, 0, -GLOBE_RADIUS * 1.07), camera)).toBe(true);
    // Just past the edge, a satellite still shows above the horizon.
    expect(hiddenByGlobe(new Vector3(0, GLOBE_RADIUS * 1.07, 0), camera)).toBe(false);
  });
});
