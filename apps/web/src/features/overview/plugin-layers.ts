import { useQuery } from "@tanstack/react-query";
import { api, unwrap, type Schemas } from "@/lib/api";
import { isSeverityLevel, type SeverityLevel } from "@/lib/severity";

export type PluginLayer = Schemas["LayerOut"];

const LAYERS_STALE_MS = 5 * 60_000;

/** Map layers contributed by enabled plugins (ADR-0038): named category and severity filters. */
export function usePluginLayers() {
  return useQuery({
    queryKey: ["plugins", "layers"] as const,
    queryFn: ({ signal }) => unwrap(api.GET("/api/v1/plugins/layers", { signal })),
    staleTime: LAYERS_STALE_MS,
  });
}

/** The overview filters a layer stands for; unknown severities are dropped. */
export function layerFilters(layer: PluginLayer): {
  categories: string[];
  severities: SeverityLevel[];
} {
  return {
    categories: [...layer.categories],
    severities: layer.severities.filter(isSeverityLevel),
  };
}

function sameSet(a: readonly string[], b: readonly string[]): boolean {
  return a.length === b.length && a.every((x) => b.includes(x));
}

/** True when the overview's filters are exactly the layer's. */
export function isLayerActive(
  layer: PluginLayer,
  state: { categories: readonly string[]; severities: readonly string[] },
): boolean {
  const filters = layerFilters(layer);
  return (
    sameSet(filters.categories, state.categories) && sameSet(filters.severities, state.severities)
  );
}
