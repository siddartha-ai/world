import { useCallback, useMemo } from "react";
import { useSearchParams } from "react-router";
import { parseOverviewState, writeOverviewState, type OverviewState } from "./overview-state";

export function useOverviewState() {
  const [params, setParams] = useSearchParams();
  const state = useMemo(() => parseOverviewState(params), [params]);
  const update = useCallback(
    (patch: Partial<OverviewState>, options?: { replace?: boolean }) => {
      setParams(
        (current) => writeOverviewState(current, { ...parseOverviewState(current), ...patch }),
        { replace: options?.replace ?? false },
      );
    },
    [setParams],
  );
  return [state, update] as const;
}
