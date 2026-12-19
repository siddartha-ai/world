import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback } from "react";
import { api, unwrap, type Schemas } from "@/lib/api";

export type ImpactNode = Schemas["ImpactNode"];
export type ImpactEdge = Schemas["ImpactEdge"];
export type ImpactExpansion = Schemas["ImpactExpansion"];
export type ImpactSeed = Schemas["ImpactSeed"];

export const impactKeys = {
  seeds: (days: number) => ["impact-graph", "seeds", days] as const,
  node: (id: string, days: number, cursor: string | null) =>
    ["impact-graph", "node", id, days, cursor] as const,
};

/** Recent events with the most correlations, to start a graph from. */
export function useImpactSeeds(days: number) {
  return useQuery({
    queryKey: impactKeys.seeds(days),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/analysis/impact-graph/seeds", { params: { query: { days } }, signal }),
      ),
  });
}

/** A function that fetches one node's neighbours (one page for hubs), cached by query. */
export function useExpandNode(days: number) {
  const client = useQueryClient();
  return useCallback(
    (id: string, cursor: string | null = null) =>
      client.query({
        queryKey: impactKeys.node(id, days, cursor),
        queryFn: ({ signal }) =>
          unwrap(
            api.GET("/api/v1/analysis/impact-graph/node", {
              params: { query: { id, days, ...(cursor ? { cursor } : {}) } },
              signal,
            }),
          ),
      }),
    [client, days],
  );
}

/** The node a graph starts from, with its neighbours. */
export function useImpactNode(id: string, days: number) {
  return useQuery({
    queryKey: impactKeys.node(id, days, null),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/analysis/impact-graph/node", { params: { query: { id, days } }, signal }),
      ),
  });
}
