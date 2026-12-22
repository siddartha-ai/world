import { useCallback } from "react";
import { createLocalStore, useLocalStore } from "@/lib/local-store";
import { markSeen, parseSeen, SEEN_STORAGE_KEY } from "./alerts";

const store = createLocalStore(SEEN_STORAGE_KEY, parseSeen);

/** When each watchlist was last looked at on this device. */
export function useSeen() {
  const seen = useLocalStore(store);
  const mark = useCallback((ids: readonly string[], existing: readonly string[]) => {
    store.set((current) => markSeen(current, ids, existing, new Date()));
  }, []);
  return { seen, mark };
}
