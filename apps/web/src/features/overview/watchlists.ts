/*
 * Saved watchlists: named views of the overview (categories, severities,
 * region, country and time range) kept in this browser's localStorage.
 * There are no accounts yet, so nothing is stored on the server and the UI
 * says "saved on this device".
 */

export interface Watchlist {
  id: string;
  name: string;
  /** The overview's query string for this view, without the leading "?". */
  search: string;
  createdAt: string;
}

export const WATCHLIST_STORAGE_KEY = "worldnexus.watchlists.v1";
export const MAX_WATCHLISTS = 20;
export const MAX_NAME_LENGTH = 60;

/** Query parameters a watchlist keeps; selection, view and timeline slices are not saved. */
const SAVED_PARAMS = ["cat", "sev", "region", "range", "country"] as const;

export function watchlistSearch(params: URLSearchParams): string {
  const kept = new URLSearchParams();
  for (const key of SAVED_PARAMS) for (const value of params.getAll(key)) kept.append(key, value);
  return kept.toString();
}

function isWatchlist(value: unknown): value is Watchlist {
  if (typeof value !== "object" || value === null) return false;
  const v = value as Record<string, unknown>;
  return (
    typeof v.id === "string" &&
    typeof v.name === "string" &&
    typeof v.search === "string" &&
    typeof v.createdAt === "string"
  );
}

/** Reads saved watchlists, dropping anything malformed. */
export function parseWatchlists(raw: string | null): Watchlist[] {
  if (!raw) return [];
  try {
    const value: unknown = JSON.parse(raw);
    return Array.isArray(value) ? value.filter(isWatchlist).slice(0, MAX_WATCHLISTS) : [];
  } catch {
    return [];
  }
}

export function addWatchlist(
  lists: readonly Watchlist[],
  name: string,
  search: string,
  now: Date,
  id: string,
): Watchlist[] {
  const trimmed = name.trim().slice(0, MAX_NAME_LENGTH);
  if (!trimmed) return [...lists];
  const entry: Watchlist = { id, name: trimmed, search, createdAt: now.toISOString() };
  return [entry, ...lists.filter((l) => l.name !== trimmed)].slice(0, MAX_WATCHLISTS);
}

export function removeWatchlist(lists: readonly Watchlist[], id: string): Watchlist[] {
  return lists.filter((l) => l.id !== id);
}
