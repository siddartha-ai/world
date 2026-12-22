import type { Watchlist } from "@/features/overview";

/*
 * Watchlist alerts: how many events matching each saved watchlist arrived
 * since the user last looked at it on this device. There are no accounts or
 * push servers, so this is computed in the browser while the app is open,
 * and "last looked" is kept in localStorage next to the watchlists.
 */

export const SEEN_STORAGE_KEY = "worldnexus.watchlist-seen.v1";
export const NOTIFY_STORAGE_KEY = "worldnexus.mobile-notify.v1";
/** Alerts never look back further than this, however long ago a list was last opened. */
export const MAX_LOOKBACK_MS = 30 * 24 * 60 * 60 * 1000;
/**
 * Events that occurred longer than this before the last look never alert, even when
 * they are reported now. Two days, because GDELT dates events by day only.
 */
export const LATE_REPORT_MS = 2 * 24 * 60 * 60 * 1000;
/** Newest matching events fetched per watchlist; more shows as "20+". */
export const ALERT_LIMIT = 20;

export type SeenMap = Record<string, string>;

export function parseSeen(raw: string | null): SeenMap {
  if (!raw) return {};
  try {
    const value: unknown = JSON.parse(raw);
    if (typeof value !== "object" || value === null || Array.isArray(value)) return {};
    const seen: SeenMap = {};
    for (const [id, at] of Object.entries(value as Record<string, unknown>)) {
      if (typeof at === "string" && Number.isFinite(Date.parse(at))) seen[id] = at;
    }
    return seen;
  } catch {
    return {};
  }
}

/** Where a watchlist's alert window starts: last seen, else when it was saved; at most 30 days back. */
export function alertStart(list: Watchlist, seen: SeenMap, now: Date): string {
  const from = Date.parse(seen[list.id] ?? list.createdAt);
  const floor = now.getTime() - MAX_LOOKBACK_MS;
  const start = Number.isFinite(from) ? Math.max(from, floor) : floor;
  return new Date(Math.min(start, now.getTime())).toISOString();
}

/** The earliest occurrence time that still alerts for a window starting at `since`. */
export function alertOccurredFrom(since: string): string {
  return new Date(Date.parse(since) - LATE_REPORT_MS).toISOString();
}

/** Marks lists as seen at `now`, dropping entries for lists that no longer exist. */
export function markSeen(
  seen: SeenMap,
  ids: readonly string[],
  existing: readonly string[],
  now: Date,
): SeenMap {
  const keep = new Set(existing);
  const next: SeenMap = {};
  for (const [id, at] of Object.entries(seen)) if (keep.has(id)) next[id] = at;
  for (const id of ids) if (keep.has(id)) next[id] = now.toISOString();
  return next;
}

export function countLabel(count: number, more: boolean): string {
  return more ? `${String(count)}+` : String(count);
}
