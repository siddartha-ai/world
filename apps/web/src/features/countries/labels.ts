/* Display helpers for country profiles. Pure. */

export const WINDOWS = [7, 30, 90, 365] as const;
export type WindowDays = (typeof WINDOWS)[number];
export const DEFAULT_WINDOW: WindowDays = 30;
export const MAX_COMPARE = 4;

export function parseWindow(value: string | null): WindowDays {
  const days = Number(value);
  return WINDOWS.find((w) => w === days) ?? DEFAULT_WINDOW;
}

export function windowLabel(days: number): string {
  return days === 365 ? "Last year" : `Last ${String(days)} days`;
}

export function categoryName(slug: string): string {
  const words = slug.replaceAll("-", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export const SECTION_STATUS: Record<
  string,
  { label: string; tone: "success" | "neutral" | "outline" }
> = {
  available: { label: "Events found", tone: "success" },
  no_events: { label: "No events in this period", tone: "neutral" },
  unavailable: { label: "Unavailable: no connected source", tone: "outline" },
};

/** ISO alpha-2 codes from a comma-separated list: upper-cased, valid, unique, at most 4. */
export function parseCodes(value: string | null): string[] {
  const codes = (value ?? "")
    .split(",")
    .map((c) => c.trim().toUpperCase())
    .filter((c) => /^[A-Z]{2}$/.test(c));
  return [...new Set(codes)].slice(0, MAX_COMPARE);
}

/** Equirectangular projection of lat/lon onto a width x height box. */
export function project(lat: number, lon: number, width: number, height: number) {
  return { x: ((lon + 180) / 360) * width, y: ((90 - lat) / 180) * height };
}
