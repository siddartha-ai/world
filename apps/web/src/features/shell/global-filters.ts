/*
 * Filters that apply across the application: the time range and the country
 * in focus. They live in the URL (`?range=7d&country=IN`) so every view can be
 * bookmarked and shared, and they follow the user between sections.
 */

export const TIME_RANGES = [
  { id: "1h", label: "Last hour", short: "1H", ms: 60 * 60 * 1000 },
  { id: "6h", label: "Last 6 hours", short: "6H", ms: 6 * 60 * 60 * 1000 },
  { id: "24h", label: "Last 24 hours", short: "24H", ms: 24 * 60 * 60 * 1000 },
  { id: "7d", label: "Last 7 days", short: "7D", ms: 7 * 24 * 60 * 60 * 1000 },
  { id: "30d", label: "Last 30 days", short: "30D", ms: 30 * 24 * 60 * 60 * 1000 },
] as const;

export type TimeRangeId = (typeof TIME_RANGES)[number]["id"];
export type TimeRange = (typeof TIME_RANGES)[number];

export const DEFAULT_TIME_RANGE: TimeRangeId = "24h";
export const GLOBAL_PARAMS = ["range", "country"] as const;

const COUNTRY_CODE = /^[A-Z]{2}$/;

export interface GlobalFilters {
  range: TimeRangeId;
  /** ISO 3166-1 alpha-2, or null for the whole world. */
  country: string | null;
}

export function isTimeRangeId(value: unknown): value is TimeRangeId {
  return TIME_RANGES.some((r) => r.id === value);
}

export function timeRange(id: TimeRangeId): TimeRange {
  const range = TIME_RANGES.find((r) => r.id === id);
  if (!range) throw new Error(`Unknown time range: ${id}`);
  return range;
}

/** Reads the global filters, ignoring malformed values rather than failing. */
export function parseGlobalFilters(params: URLSearchParams): GlobalFilters {
  const range = params.get("range");
  const country = params.get("country")?.toUpperCase() ?? null;
  return {
    range: isTimeRangeId(range) ? range : DEFAULT_TIME_RANGE,
    country: country !== null && COUNTRY_CODE.test(country) ? country : null,
  };
}

/** Returns new params with one global filter changed; defaults are left out of the URL. */
export function withGlobalFilter(
  params: URLSearchParams,
  key: keyof GlobalFilters,
  value: string | null,
): URLSearchParams {
  const next = new URLSearchParams(params);
  const isDefault = value === null || (key === "range" && value === DEFAULT_TIME_RANGE);
  if (isDefault) next.delete(key);
  else next.set(key, value);
  return next;
}

/** The query string to carry the global filters to another page ("" or "?range=..."). */
export function globalSearchString(params: URLSearchParams): string {
  const kept = new URLSearchParams();
  for (const key of GLOBAL_PARAMS) {
    const value = params.get(key);
    if (value !== null) kept.set(key, value);
  }
  const text = kept.toString();
  return text ? `?${text}` : "";
}

/**
 * The start of the range, rounded down to the minute so the value (and any
 * query key built from it) stays stable while the user reads the page.
 */
export function rangeStart(id: TimeRangeId, now: Date = new Date()): Date {
  const minute = Math.floor(now.getTime() / 60_000) * 60_000;
  return new Date(minute - timeRange(id).ms);
}

/**
 * Now, rounded up to the minute for the same reason: the end of a list of what has
 * already happened. Without an end, forecasts and announced warnings are included.
 */
export function rangeEnd(now: Date = new Date()): Date {
  return new Date(Math.ceil(now.getTime() / 60_000) * 60_000);
}
