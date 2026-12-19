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

// `theme` is unused in the body; it only ties each read to one theme.
function readGlobeColors(theme: string) {
  const colors: GlobeColors = {
    background: readCssVar("--background", "#080c14"),
    ocean: readCssVar("--surface-1", "#0d121c"),
    land: readCssVar("--surface-3", "#18202f"),
    border: readCssVar("--border-strong", "#36425a"),
    atmosphere: readCssVar("--accent", "#6aa5f2"),
    selection: readCssVar("--focus-ring", "#8fbcff"),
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
