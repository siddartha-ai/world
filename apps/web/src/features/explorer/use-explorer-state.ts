import { useCallback, useMemo } from "react";
import { useSearchParams } from "react-router";
import { parseExplorerState, writeExplorerState, type ExplorerState } from "./explorer-state";

export function useExplorerState() {
  const [params, setParams] = useSearchParams();
  const state = useMemo(() => parseExplorerState(params), [params]);
  const update = useCallback(
    (patch: Partial<ExplorerState>) => {
      setParams((current) =>
        writeExplorerState(current, { ...parseExplorerState(current), ...patch }),
      );
    },
    [setParams],
  );
  return [state, update] as const;
}
