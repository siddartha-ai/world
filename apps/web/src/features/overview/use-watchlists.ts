import { useCallback } from "react";
import { randomId } from "@/lib/id";
import { createLocalStore, useLocalStore } from "@/lib/local-store";
import {
  addWatchlist,
  parseWatchlists,
  removeWatchlist,
  WATCHLIST_STORAGE_KEY,
} from "./watchlists";

const store = createLocalStore(WATCHLIST_STORAGE_KEY, parseWatchlists);

/** Watchlists saved in this browser, shared by every component (and tab) that shows them. */
export function useWatchlists() {
  const lists = useLocalStore(store);
  const save = useCallback((name: string, search: string) => {
    store.set((current) => addWatchlist(current, name, search, new Date(), randomId()));
  }, []);
  const remove = useCallback((id: string) => {
    store.set((current) => removeWatchlist(current, id));
  }, []);
  return { lists, save, remove };
}
