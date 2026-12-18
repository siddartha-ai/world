import { createContext, useContext, useMemo, useSyncExternalStore } from "react";

/*
 * Display preferences, kept in this browser's localStorage. There are no
 * accounts yet (roadmap Phase 8), so nothing is sent to the server.
 */

export type ThemePreference = "dark" | "light" | "system";
export type MotionPreference = "system" | "reduce" | "full";

export interface Preferences {
  theme: ThemePreference;
  motion: MotionPreference;
}

export const DEFAULT_PREFERENCES: Preferences = { theme: "dark", motion: "system" };

export const STORAGE_KEY = "worldnexus.preferences.v1";
const THEMES: readonly ThemePreference[] = ["dark", "light", "system"];
const MOTIONS: readonly MotionPreference[] = ["system", "reduce", "full"];

function isOneOf<T extends string>(options: readonly T[], value: unknown): value is T {
  return typeof value === "string" && (options as readonly string[]).includes(value);
}

/** Reads stored preferences, ignoring anything malformed. */
export function readStoredPreferences(storage: Storage | undefined): Preferences {
  if (!storage) return DEFAULT_PREFERENCES;
  try {
    const parsed: unknown = JSON.parse(storage.getItem(STORAGE_KEY) ?? "{}");
    if (typeof parsed !== "object" || parsed === null) return DEFAULT_PREFERENCES;
    const record = parsed as Record<string, unknown>;
    return {
      theme: isOneOf(THEMES, record.theme) ? record.theme : DEFAULT_PREFERENCES.theme,
      motion: isOneOf(MOTIONS, record.motion) ? record.motion : DEFAULT_PREFERENCES.motion,
    };
  } catch {
    return DEFAULT_PREFERENCES;
  }
}

export function safeStorage(): Storage | undefined {
  try {
    return typeof window === "undefined" ? undefined : window.localStorage;
  } catch {
    return undefined; // storage disabled by the browser
  }
}

function subscribeToMedia(query: string) {
  return (onChange: () => void) => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
      return () => undefined;
    }
    const media = window.matchMedia(query);
    media.addEventListener("change", onChange);
    return () => {
      media.removeEventListener("change", onChange);
    };
  };
}

function mediaMatches(query: string): boolean {
  return (
    typeof window !== "undefined" &&
    typeof window.matchMedia === "function" &&
    window.matchMedia(query).matches
  );
}

/** Live value of a CSS media query. */
export function useMediaQuery(query: string): boolean {
  const subscribe = useMemo(() => subscribeToMedia(query), [query]);
  return useSyncExternalStore(
    subscribe,
    () => mediaMatches(query),
    () => false,
  );
}

export interface PreferencesContextValue {
  preferences: Preferences;
  setPreference: <K extends keyof Preferences>(key: K, value: Preferences[K]) => void;
  /** The effective theme after resolving "system". */
  resolvedTheme: "dark" | "light";
  /** True when animation should be avoided (user setting or OS setting). */
  reducedMotion: boolean;
}

export const PreferencesContext = createContext<PreferencesContextValue | null>(null);

export function usePreferences(): PreferencesContextValue {
  const context = useContext(PreferencesContext);
  if (!context) throw new Error("usePreferences must be used inside PreferencesProvider");
  return context;
}

/** True when animation should be avoided. Safe outside the provider (uses the OS setting). */
export function useReducedMotion(): boolean {
  const context = useContext(PreferencesContext);
  const systemReduce = useMediaQuery("(prefers-reduced-motion: reduce)");
  return context ? context.reducedMotion : systemReduce;
}
