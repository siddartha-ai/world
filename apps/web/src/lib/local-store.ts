import { useSyncExternalStore } from "react";

/*
 * A value kept in localStorage and shared by every component that reads it:
 * a write in one component re-renders the others, and a write in another tab
 * arrives through the `storage` event. If storage is disabled the value still
 * works in memory for this visit.
 */

export interface LocalStore<T> {
  get: () => T;
  set: (update: (current: T) => T) => void;
  subscribe: (listener: () => void) => () => void;
}

export function createLocalStore<T>(key: string, parse: (raw: string | null) => T): LocalStore<T> {
  let cache: { raw: string | null; value: T } | null = null;
  const listeners = new Set<() => void>();

  function readRaw(): string | null {
    try {
      return window.localStorage.getItem(key);
    } catch {
      return cache?.raw ?? null;
    }
  }

  function get(): T {
    const raw = readRaw();
    if (cache === null || cache.raw !== raw) cache = { raw, value: parse(raw) };
    return cache.value;
  }

  function set(update: (current: T) => T) {
    const value = update(get());
    const raw = JSON.stringify(value);
    cache = { raw, value };
    try {
      window.localStorage.setItem(key, raw);
    } catch {
      // Storage full or disabled: keep the value in memory for this visit.
    }
    for (const listener of listeners) listener();
  }

  function onStorage(event: StorageEvent) {
    if (event.key === null || event.key === key) for (const listener of listeners) listener();
  }

  function subscribe(listener: () => void) {
    if (listeners.size === 0) window.addEventListener("storage", onStorage);
    listeners.add(listener);
    return () => {
      listeners.delete(listener);
      if (listeners.size === 0) window.removeEventListener("storage", onStorage);
    };
  }

  return { get, set, subscribe };
}

export function useLocalStore<T>(store: LocalStore<T>): T {
  return useSyncExternalStore(store.subscribe, store.get, store.get);
}
