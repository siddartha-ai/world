import { useQueries } from "@tanstack/react-query";
import { useState } from "react";
import { eventKeys, toQuery } from "@/features/events";
import type { Watchlist } from "@/features/overview";
import { api, unwrap } from "@/lib/api";
import { ALERT_LIMIT, alertStart, type SeenMap } from "./alerts";
import { feedFilters, parseFeedState } from "./filters";

const ALERT_REFRESH_MS = 5 * 60 * 1000;
const HOUR_MS = 60 * 60 * 1000;

export interface WatchlistAlert {
  list: Watchlist;
  /** Matching events since the list was last seen (at most ALERT_LIMIT). */
  count: number;
  /** True when there are more than `count`. */
  more: boolean;
  newestTitle: string | null;
  status: "pending" | "error" | "success";
}

/**
 * New events per watchlist since it was last seen, refreshed every five minutes
 * while the page is visible, or also in the background when device notifications are on.
 */
export function useWatchlistAlerts(
  lists: readonly Watchlist[],
  seen: SeenMap,
  { background = false }: { background?: boolean } = {},
): WatchlistAlert[] {
  // Fixed per mount, so the 30-day floor doesn't change the query key on every render.
  const [now] = useState(() => new Date(Math.floor(Date.now() / HOUR_MS) * HOUR_MS));
  return useQueries({
    queries: lists.map((list) => {
      const filters = {
        ...feedFilters(parseFeedState(new URLSearchParams(list.search))),
        start: alertStart(list, seen, now),
      };
      return {
        queryKey: [...eventKeys.list(filters, ALERT_LIMIT), "alert"] as const,
        queryFn: ({ signal }: { signal: AbortSignal }) =>
          unwrap(
            api.GET("/api/v1/events", {
              params: { query: { ...toQuery(filters), sort: "newest", limit: ALERT_LIMIT } },
              signal,
            }),
          ),
        refetchInterval: ALERT_REFRESH_MS,
        refetchIntervalInBackground: background,
        staleTime: 60 * 1000,
      };
    }),
    combine: (results) =>
      results.map((result, index): WatchlistAlert => {
        const list = lists[index] as Watchlist;
        const items = result.data?.items ?? [];
        return {
          list,
          count: items.length,
          more: Boolean(result.data?.page.next_cursor),
          newestTitle: items[0]?.title ?? null,
          status: result.status,
        };
      }),
  });
}
