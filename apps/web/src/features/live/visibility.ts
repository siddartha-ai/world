import { createLocalStore } from "@/lib/local-store";

export type LiveLayerId = "aurora" | "station" | "weather";
export type LiveVisibility = Record<LiveLayerId, boolean>;

export const LIVE_STORAGE_KEY = "worldnexus.live-layers.v1";
const ALL_ON: LiveVisibility = { aurora: true, station: true, weather: true };

/** Which layers are switched on, ignoring anything malformed. */
export function parseVisibility(raw: string | null): LiveVisibility {
  try {
    const stored: unknown = JSON.parse(raw ?? "{}");
    if (typeof stored !== "object" || stored === null) return ALL_ON;
    const record = stored as Record<string, unknown>;
    const on = (id: LiveLayerId) => record[id] !== false;
    return { aurora: on("aurora"), station: on("station"), weather: on("weather") };
  } catch {
    return ALL_ON;
  }
}

/** Kept in this browser. */
export const visibilityStore = createLocalStore(LIVE_STORAGE_KEY, parseVisibility);
