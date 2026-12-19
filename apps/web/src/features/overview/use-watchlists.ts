import { useCallback, useState } from "react";
import {
  addWatchlist,
  parseWatchlists,
  removeWatchlist,
  WATCHLIST_STORAGE_KEY,
  type Watchlist,
} from "./watchlists";

function read(): Watchlist[] {
  try {
    return parseWatchlists(window.localStorage.getItem(WATCHLIST_STORAGE_KEY));
  } catch {
    return [];
  }
}

function write(lists: Watchlist[]) {
  try {
    window.localStorage.setItem(WATCHLIST_STORAGE_KEY, JSON.stringify(lists));
  } catch {
    // Storage full or disabled: the list still works for this visit.
  }
}

/** Watchlists saved in this browser. */
export function useWatchlists() {
  const [lists, setLists] = useState(read);
  const save = useCallback((name: string, search: string) => {
    setLists((current) => {
      const next = addWatchlist(current, name, search, new Date(), crypto.randomUUID());
      write(next);
      return next;
    });
  }, []);
  const remove = useCallback((id: string) => {
    setLists((current) => {
      const next = removeWatchlist(current, id);
      write(next);
      return next;
    });
  }, []);
  return { lists, save, remove };
}
