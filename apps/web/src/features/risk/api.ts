import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api, unwrap, type Schemas } from "@/lib/api";

export type CountryRisk = Schemas["CountryRisk"];
export type CategoryRisk = Schemas["CategoryRisk"];
export type RiskActivity = Schemas["ActivityOut"];
export type RiskOverview = Schemas["RiskOverview"];
export type RiskWindowDays = 7 | 30;

export const riskKeys = {
  country: (code: string, days: number) => ["risk", "country", code, days] as const,
  overview: (days: number) => ["risk", "overview", days] as const,
};

/** Risk indicators for one country (ADR-0041). They change at most hourly. */
export function useCountryRisk(code: string, days: RiskWindowDays) {
  return useQuery({
    queryKey: riskKeys.country(code, days),
    placeholderData: keepPreviousData,
    staleTime: 10 * 60 * 1000,
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/risk/countries/{code}", {
          params: { path: { code }, query: { window_days: days } },
          signal,
        }),
      ),
  });
}

/** Country and category pairs above their usual range. */
export function useRiskOverview(days: RiskWindowDays) {
  return useQuery({
    queryKey: riskKeys.overview(days),
    placeholderData: keepPreviousData,
    staleTime: 10 * 60 * 1000,
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/api/v1/risk/overview", { params: { query: { window_days: days } }, signal }),
      ),
  });
}
