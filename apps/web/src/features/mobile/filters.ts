import type { EventFilterParams } from "@/features/events";
import { bboxParam, parseOverviewState, regionById, watchlistSearch } from "@/features/overview";
import { parseGlobalFilters, rangeStart, type TimeRangeId } from "@/features/shell";
import type { SeverityLevel } from "@/lib/severity";

/*
 * The mobile feed's URL state. It uses the same parameters as the desktop
 * overview and saved watchlists (cat, sev, region, range, country), so a
 * watchlist saved on either opens the same view on the other.
 */

export interface FeedState {
  categories: string[];
  severities: SeverityLevel[];
  region: string;
  range: TimeRangeId;
  country: string | null;
}

export function parseFeedState(params: URLSearchParams): FeedState {
  const overview = parseOverviewState(params);
  const global = parseGlobalFilters(params);
  return {
    categories: overview.categories,
    severities: overview.severities,
    region: overview.region,
    range: global.range,
    country: global.country,
  };
}

/** API filters for a feed state: everything since the time range began, forecasts included. */
export function feedFilters(state: FeedState, now: Date = new Date()): EventFilterParams {
  return {
    categories: state.categories,
    severities: state.severities,
    countries: state.country ? [state.country] : [],
    bbox: bboxParam(regionById(state.region)),
    start: rangeStart(state.range, now).toISOString(),
  };
}

/** The feed lists what has happened, or (upcoming) only what has not started yet. */
export function feedWindow(
  filters: EventFilterParams,
  upcoming: boolean,
  now: Date,
): EventFilterParams {
  return upcoming
    ? { ...filters, start: now.toISOString() }
    : { ...filters, end: now.toISOString() };
}

/** Only the parameters a watchlist keeps, without the leading "?". */
export function feedSearch(params: URLSearchParams): string {
  return watchlistSearch(params);
}

/** True when the state narrows the feed beyond the default time range. */
export function hasNarrowing(state: FeedState): boolean {
  return (
    state.categories.length > 0 ||
    state.severities.length > 0 ||
    state.region !== "world" ||
    state.country !== null
  );
}

/** A short human summary of a saved search string, for watchlist rows. */
export function describeSearch(search: string, categoryName: (slug: string) => string): string {
  const state = parseFeedState(new URLSearchParams(search));
  const parts: string[] = [];
  if (state.categories.length) parts.push(state.categories.map(categoryName).join(", "));
  if (state.severities.length) parts.push(state.severities.join(", "));
  if (state.region !== "world") parts.push(regionById(state.region).label);
  if (state.country) parts.push(state.country);
  return parts.length ? parts.join(" · ") : "All events";
}
