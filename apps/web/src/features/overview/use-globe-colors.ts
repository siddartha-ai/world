import { useMemo } from "react";
import { categoryColorVar } from "@/features/events";
import type { GlobeColors } from "@/features/globe";
import { readCssVar } from "@/lib/css";
import { usePreferences } from "@/lib/preferences";

/** Globe and category colors from the design tokens, re-read when the theme changes. */
export function useGlobeColors() {
  const { resolvedTheme } = usePreferences();
  // The theme is the memo key: the tokens change with data-theme on <html>.
  return useMemo(() => readGlobeColors(resolvedTheme), [resolvedTheme]);
}

// The CSS variables already reflect `theme`; passing it ties each read to one theme.
function readGlobeColors(theme: string) {
  const colors: GlobeColors = {
    background: readCssVar("--background", "#080c14"),
    ocean: readCssVar("--globe-ocean", "#080e1a"),
    oceanDay: readCssVar("--globe-ocean-day", "#0f1f3a"),
    land: readCssVar("--globe-land", "#141e31"),
    dot: readCssVar("--globe-dot", "#2c3b55"),
    dotDay: readCssVar("--globe-dot-day", "#637da3"),
    border: readCssVar("--globe-border", "#50668a"),
    atmosphere: readCssVar("--globe-atmosphere", "#4d9bff"),
    star: readCssVar("--globe-star", "#cfe0ff"),
    selection: readCssVar("--focus-ring", "#8fbcff"),
    dark: theme === "dark",
  };
  const cache = new Map<string, string>();
  const colorOf = (category: string): string => {
    let color = cache.get(category);
    if (!color) {
      color = readCssVar(categoryColorVar(category));
      cache.set(category, color);
    }
    return color;
  };
  return { theme, colors, colorOf };
}
