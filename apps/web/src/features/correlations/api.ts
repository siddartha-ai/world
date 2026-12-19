import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api, unwrap, type Schemas } from "@/lib/api";

export type CorrelationGraph = Schemas["EventCorrelationGraph"];
export type CorrelationNode = Schemas["CorrelationNodeOut"];
export type CorrelationEdge = Schemas["CorrelationEdgeOut"];

export interface GraphOptions {
  depth: 1 | 2;
  includeStale: boolean;
}

export const correlationKeys = {
  event: (eventId: string, options: GraphOptions) =>
    ["analysis", "correlations", eventId, options.depth, options.includeStale] as const,
};

/** One event's cross-category correlations as a graph (ADR-0028). */
export function useEventCorrelations(eventId: string | undefined, options: GraphOptions) {
  return useQuery({
    queryKey: correlationKeys.event(eventId ?? "", options),
    enabled: Boolean(eventId),
    placeholderData: keepPreviousData,
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/analysis/events/{event_id}/correlations", {
          params: {
            path: { event_id: eventId ?? "" },
            query: { depth: options.depth, include_stale: options.includeStale },
          },
          signal,
        }),
      ),
  });
}
