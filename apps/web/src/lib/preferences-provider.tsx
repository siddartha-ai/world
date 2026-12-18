import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import {
  PreferencesContext,
  readStoredPreferences,
  safeStorage,
  STORAGE_KEY,
  useMediaQuery,
  type Preferences,
} from "./preferences";

/** Holds display preferences and applies theme and motion to <html>. */
export function PreferencesProvider({ children }: { children: ReactNode }) {
  const [preferences, setPreferences] = useState<Preferences>(() =>
    readStoredPreferences(safeStorage()),
  );
  const systemLight = useMediaQuery("(prefers-color-scheme: light)");
  const systemReduce = useMediaQuery("(prefers-reduced-motion: reduce)");

  const resolvedTheme =
    preferences.theme === "system" ? (systemLight ? "light" : "dark") : preferences.theme;
  const reducedMotion =
    preferences.motion === "reduce" || (preferences.motion === "system" && systemReduce);

  useEffect(() => {
    const root = document.documentElement;
    if (resolvedTheme === "light") root.dataset.theme = "light";
    else delete root.dataset.theme;
    if (reducedMotion) root.dataset.motion = "reduce";
    else delete root.dataset.motion;
  }, [resolvedTheme, reducedMotion]);

  const setPreference = useCallback(
    <K extends keyof Preferences>(key: K, value: Preferences[K]) => {
      setPreferences((current) => {
        const next = { ...current, [key]: value };
        try {
          safeStorage()?.setItem(STORAGE_KEY, JSON.stringify(next));
        } catch {
          // Quota or privacy mode: keep the preference for this session only.
        }
        return next;
      });
    },
    [],
  );

  const value = useMemo(
    () => ({ preferences, setPreference, resolvedTheme, reducedMotion }),
    [preferences, setPreference, resolvedTheme, reducedMotion],
  );
  return <PreferencesContext value={value}>{children}</PreferencesContext>;
}
