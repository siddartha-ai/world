import { keepPreviousData, useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { api, unwrap, type Schemas } from "@/lib/api";

export type EventSummary = Schemas["EventSummary"];
export type EventDetail = Schemas["EventDetail"];
export type EventCategory = Schemas["CategoryOut"];
export type PointCollection = Schemas["PointCollection"];
export type PointFeature = Schemas["PointFeature"];
export type EventSource = Schemas["SourceOut"];
export type EventStats = Schemas["EventStats"];
export type EventPage = Schemas["EventPage"];
export type RelatedEvents = Schemas["RelatedEvents"];
export type SortOrder = "newest" | "oldest";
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
  list: (filters: EventFilterParams, limit: number) => ["events", "list", filters, limit] as const,
  stats: (filters: EventFilterParams) => ["events", "stats", filters] as const,
  search: (filters: EventFilterParams, sort: string, limit: number) =>
    ["events", "search", filters, sort, limit] as const,
  related: (id: string) => ["events", "related", id] as const,
  sources: ["events", "sources"] as const,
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

/** The newest events matching the filters (first page only), refreshed every minute. */
export function useLatestEvents(filters: EventFilterParams, limit = 8) {
  return useQuery({
    queryKey: eventKeys.list(filters, limit),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/events", {
          params: { query: { ...toQuery(filters), sort: "newest", limit } },
          signal,
        }),
      ),
    refetchInterval: REFRESH_MS,
    placeholderData: keepPreviousData,
  });
}

/** Events to fetch for a feed of `rows` rows, since events from one article share a row. */
export function feedFetchSize(rows: number): number {
  return Math.min(rows * 5, 50);
}

/** Dashboard counts and timeline for the filters, refreshed every minute. */
export function useEventStats(filters: EventFilterParams) {
  return useQuery({
    queryKey: eventKeys.stats(filters),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/events/stats", {
          params: { query: toQuery(filters) },
          signal,
        }),
      ),
    refetchInterval: REFRESH_MS,
    placeholderData: keepPreviousData,
  });
}

export const SEARCH_PAGE_SIZE = 50;

/** Cursor-paginated search over every stored event; filtering and sorting happen in the API. */
export function useEventSearch(
  filters: EventFilterParams,
  sort: SortOrder,
  limit = SEARCH_PAGE_SIZE,
) {
  return useInfiniteQuery({
    queryKey: eventKeys.search(filters, sort, limit),
    queryFn: ({ signal, pageParam }) =>
      unwrap(
        api.GET("/api/v1/events", {
          params: { query: { ...toQuery(filters), sort, limit, cursor: pageParam } },
          signal,
        }),
      ),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => last.page.next_cursor ?? undefined,
    placeholderData: keepPreviousData,
  });
}

/** Other reports grouped with an event by deduplication. */
export function useRelatedEvents(id: string | null) {
  return useQuery({
    queryKey: eventKeys.related(id ?? ""),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/events/{event_id}/related", {
          params: { path: { event_id: id ?? "" } },
          signal,
        }),
      ),
    enabled: id !== null,
  });
}

/** Sources that reported at least one event, for the source filter. */
export function useEventSources() {
  return useQuery({
    queryKey: eventKeys.sources,
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/events/sources", { signal })),
    staleTime: 5 * 60 * 1000,
  });
}
