import { useCallback, useMemo } from "react";
import { useSearchParams } from "react-router";
import { parseGlobalFilters, withGlobalFilter, type GlobalFilters } from "./global-filters";

export function useGlobalFilters() {
  const [params, setParams] = useSearchParams();
  const filters = useMemo(() => parseGlobalFilters(params), [params]);

  const setFilter = useCallback(
    <K extends keyof GlobalFilters>(key: K, value: GlobalFilters[K]) => {
      setParams((current) => withGlobalFilter(current, key, value), { replace: false });
    },
    [setParams],
  );

  return { ...filters, setFilter };
}
