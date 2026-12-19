import { isSeverityLevel, type SeverityLevel } from "@/lib/severity";
import { REGIONS } from "./regions";

/*
 * The overview's own URL state, next to the shell's global `range` and
 * `country`: selected categories, severities, region, view and event.
 */

export type OverviewView = "globe" | "list";

export interface OverviewState {
  categories: string[];
  severities: SeverityLevel[];
  region: string;
  view: OverviewView;
  /** The event whose details are open. */
  event: string | null;
  /** A slice of the time range picked on the timeline (ISO 8601), or null for all of it. */
  window: TimeWindow | null;
}

export interface TimeWindow {
  start: string;
  end: string;
}

function parseWindow(from: string | null, to: string | null): TimeWindow | null {
  if (!from || !to) return null;
  const start = Date.parse(from);
  const end = Date.parse(to);
  if (!Number.isFinite(start) || !Number.isFinite(end) || end <= start) return null;
  return { start: new Date(start).toISOString(), end: new Date(end).toISOString() };
}

const SLUG = /^[a-z0-9][a-z0-9-]{0,63}$/;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function parseOverviewState(params: URLSearchParams): OverviewState {
  const region = params.get("region");
  const event = params.get("event");
  return {
    categories: [...new Set(params.getAll("cat").filter((c) => SLUG.test(c)))],
    severities: [...new Set(params.getAll("sev").filter(isSeverityLevel))],
    region: REGIONS.some((r) => r.id === region) && region ? region : "world",
    view: params.get("view") === "list" ? "list" : "globe",
    event: event && UUID.test(event) ? event.toLowerCase() : null,
    window: parseWindow(params.get("from"), params.get("to")),
  };
}

/** Writes `state` into a copy of `params`, leaving defaults out. */
export function writeOverviewState(params: URLSearchParams, state: OverviewState): URLSearchParams {
  const next = new URLSearchParams(params);
  for (const key of ["cat", "sev", "region", "view", "event", "from", "to"]) next.delete(key);
  for (const c of state.categories) next.append("cat", c);
  for (const s of state.severities) next.append("sev", s);
  if (state.region !== "world") next.set("region", state.region);
  if (state.view !== "globe") next.set("view", state.view);
  if (state.event) next.set("event", state.event);
  if (state.window) {
    next.set("from", state.window.start);
    next.set("to", state.window.end);
  }
  return next;
}

/** Adds `value` if absent, removes it if present. */
export function toggle<T>(values: readonly T[], value: T): T[] {
  return values.includes(value) ? values.filter((v) => v !== value) : [...values, value];
}
