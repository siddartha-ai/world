/*
 * Region presets for geographic filtering: WorldNexus's own approximate
 * boxes (not boundaries from any data source). Events with a location inside
 * the box match. Boxes are [min_lon, min_lat, max_lon, max_lat]; the Pacific
 * box crosses the antimeridian (min_lon > max_lon).
 */

export interface Region {
  id: string;
  label: string;
  bbox: readonly [number, number, number, number] | null;
  view: { lat: number; lon: number; altitude: number };
}

const WORLD: Region = {
  id: "world",
  label: "Whole world",
  bbox: null,
  view: { lat: 20, lon: 10, altitude: 1.85 },
};

export const REGIONS: readonly Region[] = [
  WORLD,
  {
    id: "africa",
    label: "Africa",
    bbox: [-26, -37, 55, 38],
    view: { lat: 2, lon: 18, altitude: 1.6 },
  },
  {
    id: "europe",
    label: "Europe",
    bbox: [-25, 34, 45, 72],
    view: { lat: 52, lon: 12, altitude: 1.2 },
  },
  {
    id: "middle-east",
    label: "Middle East",
    bbox: [25, 12, 63, 42],
    view: { lat: 28, lon: 44, altitude: 1 },
  },
  {
    id: "asia",
    label: "Asia",
    bbox: [45, -11, 150, 56],
    view: { lat: 25, lon: 95, altitude: 1.7 },
  },
  {
    id: "oceania",
    label: "Oceania",
    bbox: [110, -50, 180, 0],
    view: { lat: -25, lon: 140, altitude: 1.5 },
  },
  {
    id: "north-america",
    label: "North America",
    bbox: [-170, 7, -50, 84],
    view: { lat: 45, lon: -100, altitude: 1.7 },
  },
  {
    id: "south-america",
    label: "South America",
    bbox: [-92, -56, -30, 13],
    view: { lat: -18, lon: -60, altitude: 1.6 },
  },
  {
    id: "pacific",
    label: "Pacific Ring",
    bbox: [120, -60, -60, 62],
    view: { lat: 10, lon: -170, altitude: 2.2 },
  },
];

export function regionById(id: string | null): Region {
  return REGIONS.find((r) => r.id === id) ?? WORLD;
}

export function bboxParam(region: Region): string | undefined {
  return region.bbox ? region.bbox.join(",") : undefined;
}
