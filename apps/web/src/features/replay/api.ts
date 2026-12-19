import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { toQuery, type EventFilterParams } from "@/features/events";
import { api, unwrap, type Schemas } from "@/lib/api";

export type EventTimeline = Schemas["EventTimeline"];
export type TimelineBucket = Schemas["TimelineBucket"];

export const replayKeys = {
  timeline: (filters: EventFilterParams) => ["replay", "timeline", filters] as const,
  points: (filters: EventFilterParams) => ["replay", "points", filters] as const,
  events: (filters: EventFilterParams) => ["replay", "events", filters] as const,
};

export const POINT_LIMIT = 2000;
export const LIST_LIMIT = 50;

/** Event counts per bucket for the period, with ingestion coverage. */
export function useTimeline(filters: EventFilterParams & { start: string; end: string }) {
  return useQuery({
    queryKey: replayKeys.timeline(filters),
    placeholderData: keepPreviousData,
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/events/timeline", {
          params: { query: { ...toQuery(filters), start: filters.start, end: filters.end } },
          signal,
        }),
      ),
  });
}

/** Drawable points in one window (the playhead's bucket, or the period up to it). */
export function useWindowPoints(filters: EventFilterParams, enabled: boolean) {
  return useQuery({
    queryKey: replayKeys.points(filters),
    enabled,
    placeholderData: keepPreviousData,
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/events/points", {
          params: { query: { ...toQuery(filters), limit: POINT_LIMIT } },
          signal,
        }),
      ),
  });
}

/** The first page of events in a window, oldest first. */
export function useWindowEvents(filters: EventFilterParams, enabled: boolean) {
  return useQuery({
    queryKey: replayKeys.events(filters),
    enabled,
    placeholderData: keepPreviousData,
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/events", {
          params: { query: { ...toQuery(filters), sort: "oldest", limit: LIST_LIMIT } },
          signal,
        }),
      ),
  });
}

/** Link to the CSV export of the filtered period (the browser downloads it). */
export function exportUrl(filters: EventFilterParams): string {
  const params = new URLSearchParams();
  const query = toQuery(filters);
  for (const [key, value] of Object.entries(query)) {
    if (value === undefined) continue;
    if (Array.isArray(value)) for (const v of value) params.append(key, v);
    else params.set(key, value);
  }
  return `/api/v1/events/export?${params.toString()}`;
}
