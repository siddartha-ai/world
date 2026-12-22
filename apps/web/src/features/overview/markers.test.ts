import type { PointFeature } from "@/features/events";
import { buildMarkers, markerIdOf, toEventPoints, type EventPoint } from "./markers";

const NOW = Date.parse("2026-01-01T00:30:00Z");

// Test input shaped like the API's GeoJSON features; not real events.
function feature(id: string, lon: number, lat: number, category = "weather"): PointFeature {
  return {
    type: "Feature",
    id,
    geometry: { type: "Point", coordinates: [lon, lat] },
    properties: {
      id,
      title: `fixture ${id}`,
      category,
      subcategory: null,
      severity: "minor",
      occurred_at: "2026-01-01T00:00:00Z",
      place_name: null,
      precision: "exact",
    },
  };
}

function must<T>(value: T | undefined): T {
  if (value === undefined) throw new Error("expected a value");
  return value;
}

describe("toEventPoints", () => {
  it("reads GeoJSON [lon, lat] into named lat and lon", () => {
    const [point] = toEventPoints([feature("a", 77.2, 28.6)]);
    expect(point).toMatchObject({ id: "a", lat: 28.6, lon: 77.2 });
  });
});

describe("buildMarkers", () => {
  const colorOf = (c: string) => `color-${c}`;

  it("draws single events in their category color, higher for more severe events", () => {
    const points: EventPoint[] = [
      { ...must(toEventPoints([feature("a", 0, 0)])[0]), severity: "extreme" },
      { ...must(toEventPoints([feature("b", 90, 0, "geopolitics")])[0]), severity: "minor" },
    ];
    const { markers, info } = buildMarkers(points, 0, colorOf, NOW);
    expect(markers.map((m) => m.color)).toEqual(["color-weather", "color-geopolitics"]);
    expect(must(markers[0]).altitude).toBeGreaterThan(must(markers[1]).altitude);
    expect(info.get("a")?.kind).toBe("event");
  });

  it("clusters nearby events, colored by the most common category", () => {
    const points = toEventPoints([
      feature("a", 10.1, 10.1, "weather"),
      feature("b", 10.2, 10.2, "geopolitics"),
      feature("c", 10.3, 10.3, "geopolitics"),
    ]);
    const { markers, info } = buildMarkers(points, 4, colorOf, NOW);
    expect(markers).toHaveLength(1);
    const marker = must(markers[0]);
    expect(marker.color).toBe("color-geopolitics");
    const cluster = info.get(marker.id);
    expect(cluster?.kind === "cluster" && cluster.points.map((p) => p.id)).toEqual(["a", "b", "c"]);
    expect(marker.radius).toBeGreaterThan(0.35);
  });

  it("ripples only for the hour before the shown time, or for severe events", () => {
    const base = must(toEventPoints([feature("a", 0, 0)])[0]);
    const pulse = (point: Partial<EventPoint>) =>
      must(buildMarkers([{ ...base, ...point }], 0, colorOf, NOW).markers[0]).pulse;
    expect(pulse({})).toBe(true);
    expect(pulse({ occurredAt: "2025-12-31T23:00:00Z" })).toBe(false);
    // A forecast for later today has not happened yet.
    expect(pulse({ occurredAt: "2026-01-01T06:00:00Z" })).toBe(false);
    expect(pulse({ occurredAt: "2025-12-31T01:00:00Z", severity: "severe" })).toBe(true);
  });

  it("finds the marker of a selected event, also inside a cluster", () => {
    const points = toEventPoints([feature("a", 10.1, 10.1), feature("b", 10.2, 10.2)]);
    const { markers, info } = buildMarkers(points, 4, colorOf, NOW);
    expect(markerIdOf(info, "b")).toBe(must(markers[0]).id);
    expect(markerIdOf(buildMarkers(points, 0, colorOf, NOW).info, "b")).toBe("b");
    expect(markerIdOf(info, "elsewhere")).toBeNull();
    expect(markerIdOf(info, null)).toBeNull();
  });
});
