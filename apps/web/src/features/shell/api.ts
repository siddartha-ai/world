import { useQuery } from "@tanstack/react-query";
import { api, unwrap, type Schemas } from "@/lib/api";

export type Country = Schemas["CountryOut"];

/** ISO 3166-1 countries from the API. They change only with a migration. */
export function useCountries() {
  return useQuery({
    queryKey: ["geo", "countries"],
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/countries", { signal })),
    staleTime: 60 * 60 * 1000,
  });
}
