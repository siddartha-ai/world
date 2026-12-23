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
    background: readCssVar("--globe-space", "#04060c"),
    sea: readCssVar("--globe-sea", "#0b1a33"),
    border: readCssVar("--globe-border", "#e6edf7"),
    atmosphere: readCssVar("--globe-atmosphere", "#7fa9d6"),
    star: readCssVar("--globe-star", "#cfe0ff"),
    selection: readCssVar("--globe-selection", "#f4849a"),
    label: readCssVar("--globe-label", "#f4f7fb"),
    aurora: readCssVar("--globe-aurora", "#3ddc6b"),
    auroraStrong: readCssVar("--globe-aurora-strong", "#ffb347"),
    track: readCssVar("--globe-track", "#ffe9b8"),
    labelHalo: readCssVar("--globe-label-halo", "#0a0f1a"),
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
