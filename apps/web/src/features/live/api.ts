import { useQuery } from "@tanstack/react-query";
import { api, unwrap } from "@/lib/api";

const MINUTE = 60_000;

/** Polled a little more often than the server refreshes them; hidden layers are not fetched. */
export function useAurora(enabled: boolean) {
  return useQuery({
    queryKey: ["live", "aurora"],
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/live/aurora", { signal })),
    refetchInterval: 5 * MINUTE,
    enabled,
  });
}

export function useStation(enabled: boolean) {
  return useQuery({
    queryKey: ["live", "station"],
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/live/station", { signal })),
    refetchInterval: 5 * MINUTE,
    enabled,
  });
}

export function useCityWeather(enabled: boolean) {
  return useQuery({
    queryKey: ["live", "weather"],
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/live/weather", { signal })),
    refetchInterval: 10 * MINUTE,
    enabled,
  });
}
