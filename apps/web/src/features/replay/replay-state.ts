/** URL state and playback arithmetic for the replay page. Pure, so it is easy to test. */

export const SPEEDS = [1, 2, 4, 8] as const;
export type Speed = (typeof SPEEDS)[number];
export type TrailMode = "step" | "cumulative";

export interface ReplayParams {
  /** ISO 8601, UTC. */
  start: string;
  end: string;
  categories: string[];
  country: string | null;
  speed: Speed;
  trail: TrailMode;
}

export const DEFAULT_DAYS = 7;
const HOUR = 3_600_000;
/** Longest period the page asks for: the API picks weekly buckets beyond about four years. */
export const MAX_DAYS = 3650;

function floorHour(ms: number): number {
  return Math.floor(ms / HOUR) * HOUR;
}

function validIso(value: string | null): number | null {
  if (!value) return null;
  const ms = Date.parse(value);
  return Number.isFinite(ms) ? ms : null;
}

/** Read the page's state from the URL, filling defaults (the last seven days, to the hour). */
export function parseParams(params: URLSearchParams, now: number): ReplayParams {
  const endMs = validIso(params.get("end")) ?? floorHour(now) + HOUR;
  let startMs = validIso(params.get("start")) ?? endMs - DEFAULT_DAYS * 24 * HOUR;
  if (startMs >= endMs || endMs - startMs > MAX_DAYS * 24 * HOUR) {
    startMs = endMs - DEFAULT_DAYS * 24 * HOUR;
  }
  const speed = Number(params.get("speed"));
  const country = params.get("country");
  return {
    start: new Date(startMs).toISOString(),
    end: new Date(endMs).toISOString(),
    categories: (params.get("cat") ?? "").split(",").filter(Boolean),
    country: country && /^[A-Za-z]{2}$/.test(country) ? country.toUpperCase() : null,
    speed: (SPEEDS as readonly number[]).includes(speed) ? (speed as Speed) : 1,
    trail: params.get("trail") === "cumulative" ? "cumulative" : "step",
  };
}

/** Write changed fields back to the URL; defaults are left out. */
export function writeParams(
  current: URLSearchParams,
  next: Partial<ReplayParams>,
): URLSearchParams {
  const out = new URLSearchParams(current);
  const set = (key: string, value: string | null) => {
    if (value) out.set(key, value);
    else out.delete(key);
  };
  if (next.start !== undefined) set("start", next.start);
  if (next.end !== undefined) set("end", next.end);
  if (next.categories !== undefined) set("cat", next.categories.join(","));
  if (next.country !== undefined) set("country", next.country);
  if (next.speed !== undefined) set("speed", next.speed === 1 ? null : String(next.speed));
  if (next.trail !== undefined) set("trail", next.trail === "step" ? null : next.trail);
  return out;
}

/** The next playhead position, or null at the end. */
export function nextIndex(index: number, count: number): number | null {
  return index + 1 < count ? index + 1 : null;
}

export function clampIndex(index: number, count: number): number {
  return Math.min(Math.max(index, 0), Math.max(count - 1, 0));
}

/** Milliseconds between steps while playing. */
export function stepDelay(speed: Speed): number {
  return 1000 / speed;
}

/** "YYYY-MM-DDTHH:mm" in UTC, for datetime-local inputs that the page labels as UTC. */
export function toInputValue(iso: string): string {
  return iso.slice(0, 16);
}

export function fromInputValue(value: string): string | null {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(value)) return null;
  const ms = Date.parse(`${value}:00Z`);
  return Number.isFinite(ms) ? new Date(ms).toISOString() : null;
}

/** The period of the same length just before [start, end). */
export function previousPeriod(start: string, end: string): { start: string; end: string } {
  const s = Date.parse(start);
  const e = Date.parse(end);
  return { start: new Date(s - (e - s)).toISOString(), end: new Date(s).toISOString() };
}
