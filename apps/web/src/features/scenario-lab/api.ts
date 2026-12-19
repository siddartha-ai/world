import {
  keepPreviousData,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { api, unwrap, type Schemas } from "@/lib/api";

export type ScenarioModel = Schemas["ScenarioModelSpec"];
export type ScenarioCatalog = Schemas["ScenarioCatalog"];
export type ParameterSpec = Schemas["ParameterSpec"];
export type MetricSpec = Schemas["MetricSpec"];
export type ScenarioRequest = Schemas["ScenarioRequest"];
export type SaveScenarioRequest = Schemas["SaveScenarioRequest"];
export type ScenarioRun = Schemas["ScenarioRun"];
export type SavedScenario = Schemas["SavedScenario"];
export type ScenarioResults = Schemas["ScenarioResults"];
export type CaseResult = Schemas["CaseResult"];
export type SensitivityRow = Schemas["SensitivityRow"];
export type ScenarioListItem = Schemas["ScenarioListItem"];
export type ScenarioPage = Schemas["ScenarioPage"];

export const scenarioKeys = {
  models: ["scenarios", "models"] as const,
  run: (request: ScenarioRequest | null) => ["scenarios", "run", request] as const,
  list: ["scenarios", "list"] as const,
  saved: (id: string) => ["scenarios", "saved", id] as const,
};

/** The scenario models with their parameters, assumptions and formulas. */
export function useScenarioModels() {
  return useQuery({
    queryKey: scenarioKeys.models,
    staleTime: Infinity,
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/scenarios/models", { signal })),
  });
}

/** Computes a scenario (not saved). Keeps the last result while the next one loads. */
export function useScenarioRun(request: ScenarioRequest | null) {
  return useQuery({
    queryKey: scenarioKeys.run(request),
    enabled: request !== null,
    placeholderData: keepPreviousData,
    staleTime: Infinity, // deterministic: same inputs, same results
    queryFn: ({ signal }) =>
      // enabled guarantees a request here
      unwrap(api.POST("/api/v1/scenarios/run", { body: request as ScenarioRequest, signal })),
  });
}

export function useSaveScenario() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: SaveScenarioRequest) => unwrap(api.POST("/api/v1/scenarios", { body })),
    onSuccess: (saved) => {
      client.setQueryData(scenarioKeys.saved(saved.id), saved);
      void client.invalidateQueries({ queryKey: scenarioKeys.list });
    },
  });
}

/** Saved scenarios, newest first, a page at a time. */
export function useSavedScenarios() {
  return useInfiniteQuery({
    queryKey: scenarioKeys.list,
    initialPageParam: null as string | null,
    getNextPageParam: (page: ScenarioPage) => page.next_cursor,
    queryFn: ({ pageParam, signal }): Promise<ScenarioPage> =>
      unwrap(
        api.GET("/api/v1/scenarios", {
          params: { query: { limit: 20, ...(pageParam ? { cursor: pageParam } : {}) } },
          signal,
        }),
      ),
  });
}

export function useSavedScenario(id: string) {
  return useQuery({
    queryKey: scenarioKeys.saved(id),
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/scenarios/{scenario_id}", {
          params: { path: { scenario_id: id } },
          signal,
        }),
      ),
  });
}
