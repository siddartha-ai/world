import { keepPreviousData, useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { api, unwrap, type Schemas } from "@/lib/api";

export type Story = Schemas["StoryOut"];
export type NewsStats = Schemas["NewsStats"];
export type NewsSource = Schemas["NewsSourceOut"];
export type NewsTopic = Schemas["Topic"];

export interface NewsFilters {
  topic: NewsTopic;
  /** ISO 3166-1 alpha-2, or null for all countries. */
  country: string | null;
  /** ISO 8601 with offset. */
  start: string;
  q?: string;
}

function toQuery({ topic, country, start, q }: NewsFilters) {
  return { topic, start, country: country ?? undefined, q: q || undefined };
}

const REFRESH_MS = 60_000;
export const HEADLINE_PAGE_SIZE = 20;

/** Headlines, newest first, a page at a time. */
export function useHeadlines(filters: NewsFilters) {
  return useInfiniteQuery({
    queryKey: ["headlines", "list", filters],
    queryFn: ({ signal, pageParam }) =>
      unwrap(
        api.GET("/api/v1/headlines", {
          params: {
            query: { ...toQuery(filters), limit: HEADLINE_PAGE_SIZE, cursor: pageParam },
          },
          signal,
        }),
      ),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => last.page.next_cursor ?? undefined,
    refetchInterval: REFRESH_MS,
    placeholderData: keepPreviousData,
  });
}

/** Counts, outlets, countries and the timeline for the filters. */
export function useNewsStats(filters: NewsFilters) {
  return useQuery({
    queryKey: ["headlines", "stats", filters],
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/headlines/stats", { params: { query: toQuery(filters) }, signal })),
    refetchInterval: REFRESH_MS,
    placeholderData: keepPreviousData,
  });
}
