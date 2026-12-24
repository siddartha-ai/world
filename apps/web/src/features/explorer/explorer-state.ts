import type { EventFilterParams, SortOrder } from "@/features/events";
import { isSeverityLevel, type SeverityLevel } from "@/lib/severity";

/*
 * The explorer's filters, kept in the URL so a search can be bookmarked and
 * shared: ?q= text, cat= category or subcategory slugs, sev= severities,
 * src= source slugs, from=/to= dates (YYYY-MM-DD, inclusive, UTC) and
 * sort=oldest. upcoming=1 adds what has not started yet (forecasts, announced
 * warnings); a text search or dates cover it anyway. Without dates the shell's time range applies. Country comes
 * from the shell (?country=).
 */

export interface ExplorerState {
  q: string;
  categories: string[];
  severities: SeverityLevel[];
  sources: string[];
  from: string | null;
  to: string | null;
  sort: SortOrder;
  upcoming: boolean;
}

const SLUG = /^[a-z0-9][a-z0-9_-]{0,63}$/;
const DATE = /^\d{4}-\d{2}-\d{2}$/;
const MAX_QUERY = 200;

function validDate(value: string | null): string | null {
  if (!value || !DATE.test(value)) return null;
  return Number.isNaN(Date.parse(`${value}T00:00:00Z`)) ? null : value;
}

export function parseExplorerState(params: URLSearchParams): ExplorerState {
  let from = validDate(params.get("from"));
  let to = validDate(params.get("to"));
  if (from && to && to < from) [from, to] = [to, from];
  return {
    q: (params.get("q") ?? "").trim().slice(0, MAX_QUERY),
    categories: [...new Set(params.getAll("cat").filter((c) => SLUG.test(c)))],
    severities: [...new Set(params.getAll("sev").filter(isSeverityLevel))],
    sources: [...new Set(params.getAll("src").filter((s) => SLUG.test(s)))],
    from,
    to,
    sort: params.get("sort") === "oldest" ? "oldest" : "newest",
    upcoming: params.get("upcoming") === "1",
  };
}

export function writeExplorerState(params: URLSearchParams, state: ExplorerState): URLSearchParams {
  const next = new URLSearchParams(params);
  for (const key of ["q", "cat", "sev", "src", "from", "to", "sort", "upcoming"]) next.delete(key);
  if (state.q) next.set("q", state.q);
  for (const c of state.categories) next.append("cat", c);
  for (const s of state.severities) next.append("sev", s);
  for (const s of state.sources) next.append("src", s);
  if (state.from) next.set("from", state.from);
  if (state.to) next.set("to", state.to);
  if (state.sort !== "newest") next.set("sort", state.sort);
  if (state.upcoming) next.set("upcoming", "1");
  return next;
}

/** One day after a YYYY-MM-DD date, as an ISO timestamp (the exclusive end). */
function dayAfter(date: string): string {
  const d = new Date(`${date}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + 1);
  return d.toISOString();
}

/** Whether the list goes past now: asked for, or implied by a search or dates. */
export function includesUpcoming(state: ExplorerState): boolean {
  return state.upcoming || state.q.length >= 2 || state.from !== null || state.to !== null;
}

/** API filters for the explorer state, the shell's country, the range start and now. */
export function toEventFilters(
  state: ExplorerState,
  country: string | null,
  rangeFrom: string,
  now: string,
): EventFilterParams {
  const custom = state.from !== null || state.to !== null;
  return {
    q: state.q.length >= 2 ? state.q : undefined,
    categories: state.categories,
    severities: state.severities,
    sources: state.sources,
    countries: country ? [country] : [],
    start: custom ? (state.from ? `${state.from}T00:00:00.000Z` : undefined) : rangeFrom,
    end: state.to ? dayAfter(state.to) : includesUpcoming(state) ? undefined : now,
  };
}

export function hasFilters(state: ExplorerState): boolean {
  return (
    state.q !== "" ||
    state.categories.length > 0 ||
    state.severities.length > 0 ||
    state.sources.length > 0 ||
    state.from !== null ||
    state.to !== null
  );
}
