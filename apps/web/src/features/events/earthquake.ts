import type { Schemas } from "@/lib/api";

/*
 * Plain-language readings of USGS's earthquake values. Definitions follow
 * USGS's own pages (docs/data-sources/usgs-earthquakes.md).
 */

const MAGNITUDE_TYPES: readonly (readonly [RegExp, string])[] = [
  [/^mb_?lg$/i, "from surface waves recorded in the same region"],
  [/^mb$/i, "from the first waves to arrive (body waves)"],
  [/^mw/i, "moment magnitude, from how far and how wide the fault slipped"],
  [/^ms/i, "from waves along the surface"],
  [/^mlr?$/i, "local magnitude, the original Richter method"],
  [/^md$/i, "from how long the shaking lasted"],
];

/** What a magnitude type ("mb") measures, or null for one we have no words for. */
export function magnitudeTypeMeaning(type: string | null): string | null {
  return (type && MAGNITUDE_TYPES.find(([pattern]) => pattern.test(type))?.[1]) ?? null;
}

/** USGS's depth zones: shallow to 70 km, intermediate to 300 km, deep below. */
export function depthZone(km: number): string {
  if (km < 70) return "shallow";
  return km < 300 ? "intermediate" : "deep";
}

/** Depths USGS enters as a standard value when the data cannot fix the depth. */
export function isDefaultDepth(km: number): boolean {
  return km === 5 || km === 10 || km === 33;
}

// Modified Mercalli Intensity: [numeral, perceived shaking on USGS ShakeMaps].
const INTENSITY: readonly (readonly [string, string])[] = [
  ["I", "not felt"],
  ["II", "weak"],
  ["III", "weak"],
  ["IV", "light"],
  ["V", "moderate"],
  ["VI", "strong"],
  ["VII", "very strong"],
  ["VIII", "severe"],
  ["IX", "violent"],
  ["X", "extreme"],
];

/** "Light (intensity IV)" */
export function formatIntensity(value: number): string {
  const step = Math.min(Math.max(Math.round(value), 1), INTENSITY.length);
  const [numeral, shaking] = INTENSITY[step - 1] ?? ["I", "not felt"];
  return `${shaking.charAt(0).toUpperCase()}${shaking.slice(1)} (intensity ${numeral})`;
}

const PAGER: Readonly<Record<string, string>> = {
  green: "Green alert: casualties and damage are unlikely",
  yellow: "Yellow alert: some casualties or damage possible",
  orange: "Orange alert: significant casualties or damage likely",
  red: "Red alert: high casualties or extensive damage probable",
};

/** USGS's own estimate of the harm done (PAGER). */
export function pagerMeaning(alert: string | null): string | null {
  return alert ? (PAGER[alert] ?? null) : null;
}

export type EarthquakeDetails = Schemas["EarthquakeDetails"];
