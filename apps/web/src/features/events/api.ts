import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api, unwrap, type Schemas } from "@/lib/api";

export type EventSummary = Schemas["EventSummary"];
export type EventDetail = Schemas["EventDetail"];
export type EventCategory = Schemas["CategoryOut"];
export type PointCollection = Schemas["PointCollection"];
export type PointFeature = Schemas["PointFeature"];
export type EventSource = Schemas["SourceOut"];
export type Severity = Schemas["SeverityLevel"];

/** Filters accepted by the events endpoints. Empty arrays mean "any". */
export interface EventFilterParams {
  q?: string;
  categories?: readonly string[];
  countries?: readonly string[];
  severities?: readonly Severity[];
  sources?: readonly string[];
  /** ISO 8601 with offset. */
  start?: string;
  end?: string;
  /** min_lon,min_lat,max_lon,max_lat */
  bbox?: string;
}

function nonEmpty<T>(values: readonly T[] | undefined): T[] | undefined {
  return values && values.length > 0 ? [...values] : undefined;
}

/** The query object for openapi-fetch; arrays become repeated parameters. */
export function toQuery(filters: EventFilterParams) {
  return {
    q: filters.q || undefined,
    category: nonEmpty(filters.categories),
    country: nonEmpty(filters.countries),
    severity: nonEmpty(filters.severities),
    source: nonEmpty(filters.sources),
    start: filters.start,
    end: filters.end,
    bbox: filters.bbox,
  };
}

export const eventKeys = {
  all: ["events"] as const,
  points: (filters: EventFilterParams, limit: number) =>
    ["events", "points", filters, limit] as const,
  detail: (id: string) => ["events", "detail", id] as const,
  categories: ["events", "categories"] as const,
};

const REFRESH_MS = 60_000;
export const GLOBE_POINT_LIMIT = 5000;

/** Event points for the globe, refreshed every minute. */
export function useEventPoints(filters: EventFilterParams, limit = GLOBE_POINT_LIMIT) {
  return useQuery({
    queryKey: eventKeys.points(filters, limit),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/events/points", {
          params: { query: { ...toQuery(filters), limit } },
          signal,
        }),
      ),
    refetchInterval: REFRESH_MS,
    placeholderData: keepPreviousData,
  });
}

export function useEvent(id: string | null) {
  return useQuery({
    queryKey: eventKeys.detail(id ?? ""),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/events/{event_id}", {
          params: { path: { event_id: id ?? "" } },
          signal,
        }),
      ),
    enabled: id !== null,
  });
}

export function useCategories() {
  return useQuery({
    queryKey: eventKeys.categories,
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/events/categories", { signal })),
    staleTime: 60 * 60 * 1000,
  });
}
