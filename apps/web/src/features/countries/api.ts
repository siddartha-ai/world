import { keepPreviousData, useQueries, useQuery } from "@tanstack/react-query";
import { api, unwrap, type Schemas } from "@/lib/api";

export type CountryProfile = Schemas["CountryProfile"];
export type ProfileSection = Schemas["ProfileSection"];
export type ProfileEvent = Schemas["ProfileEvent"];
export type CountryActivity = Schemas["CountryActivityOut"];

export const countryKeys = {
  profile: (code: string, days: number) => ["countries", "profile", code, days] as const,
  activity: (days: number) => ["countries", "activity", days] as const,
};

function fetchProfile(code: string, days: number, signal: AbortSignal) {
  return unwrap(
    api.GET("/api/v1/countries/{code}/profile", {
      params: { path: { code }, query: { days } },
      signal,
    }),
  );
}

/** One country's intelligence profile over the last `days` days. */
export function useCountryProfile(code: string, days: number) {
  return useQuery({
    queryKey: countryKeys.profile(code, days),
    placeholderData: keepPreviousData,
    queryFn: ({ signal }) => fetchProfile(code, days, signal),
  });
}

/** Several profiles at once, for comparison. */
export function useCountryProfiles(codes: readonly string[], days: number) {
  return useQueries({
    queries: codes.map((code) => ({
      queryKey: countryKeys.profile(code, days),
      queryFn: ({ signal }: { signal: AbortSignal }) => fetchProfile(code, days, signal),
    })),
  });
}

/** Countries with events in the window, for the geographic selector. */
export function useCountryActivity(days: number) {
  return useQuery({
    queryKey: countryKeys.activity(days),
    placeholderData: keepPreviousData,
    queryFn: ({ signal }) =>
      unwrap(api.GET("/api/v1/countries/activity", { params: { query: { days } }, signal })),
  });
}
