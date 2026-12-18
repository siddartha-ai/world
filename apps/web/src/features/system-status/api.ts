import { useQuery } from "@tanstack/react-query";
import { api, ApiError, unwrap, type Schemas } from "@/lib/api";

export type ProviderStatus = Schemas["ProviderStatus"];
export type Readiness = Schemas["Readiness"];
export type Liveness = Schemas["Liveness"];
export type ProviderHealth = Schemas["HealthStatus"];

const STATUS_POLL_MS = 60_000;

export const systemKeys = {
  providers: ["system", "providers"] as const,
  readiness: ["system", "readiness"] as const,
  liveness: ["system", "liveness"] as const,
};

export function useProviders() {
  return useQuery({
    queryKey: systemKeys.providers,
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/providers", { signal })),
    refetchInterval: STATUS_POLL_MS,
  });
}

export function useLiveness() {
  return useQuery({
    queryKey: systemKeys.liveness,
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/health", { signal })),
    refetchInterval: STATUS_POLL_MS,
  });
}

function isReadinessEnvelope(value: unknown): value is { data: Readiness } {
  if (typeof value !== "object" || value === null || !("data" in value)) return false;
  const data: unknown = value.data;
  return typeof data === "object" && data !== null && "status" in data && "checks" in data;
}

/** Readiness answers 503 with a body when a dependency is down: that is data, not an error. */
export function useReadiness() {
  return useQuery({
    queryKey: systemKeys.readiness,
    queryFn: async ({ signal }): Promise<Readiness> => {
      const { data, error, response } = await api.GET("/api/v1/health/ready", { signal });
      if (data) return data.data;
      if (response.status === 503 && isReadinessEnvelope(error)) return error.data;
      throw new ApiError("Readiness could not be read.", response.status);
    },
    refetchInterval: STATUS_POLL_MS,
  });
}
