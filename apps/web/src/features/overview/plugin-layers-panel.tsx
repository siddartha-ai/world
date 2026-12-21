import { Layers } from "lucide-react";
import { cn } from "@/lib/utils";
import { isLayerActive, layerFilters, usePluginLayers, type PluginLayer } from "./plugin-layers";

interface PluginLayersPanelProps {
  categories: readonly string[];
  severities: readonly string[];
  onApply: (filters: ReturnType<typeof layerFilters>) => void;
  onClear: () => void;
}

/**
 * Layers from enabled plugins. Each one is a named filter over stored events,
 * so picking it only sets the overview's category and severity filters.
 * Nothing renders when no plugin contributes a layer.
 */
export function PluginLayersPanel({
  categories,
  severities,
  onApply,
  onClear,
}: PluginLayersPanelProps) {
  const layers = usePluginLayers();
  if (!layers.data || layers.data.length === 0) return null;
  const state = { categories, severities };

  function choose(layer: PluginLayer) {
    if (isLayerActive(layer, state)) onClear();
    else onApply(layerFilters(layer));
  }

  return (
    <section aria-labelledby="plugin-layers-heading" className="flex flex-col gap-1.5">
      <div className="flex items-baseline justify-between px-1">
        <h2 id="plugin-layers-heading" className="type-label text-foreground-muted">
          Plugin layers
        </h2>
        <span className="type-small text-foreground-subtle">From plugins</span>
      </div>
      <ul className="flex flex-col">
        {layers.data.map((layer) => {
          const active = isLayerActive(layer, state);
          return (
            <li key={layer.id}>
              <button
                type="button"
                aria-pressed={active}
                title={`${layer.description} (plugin ${layer.plugin})`}
                onClick={() => {
                  choose(layer);
                }}
                className={cn(
                  "flex w-full items-center gap-2 rounded-sm px-2 py-1.5 text-left type-body hover:bg-surface-3 focus-visible:focus-ring",
                  active ? "bg-surface-3 text-foreground" : "text-foreground-muted",
                )}
              >
                <Layers aria-hidden className="size-3.5 shrink-0" />
                <span className="min-w-0 flex-1 truncate">{layer.title}</span>
              </button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
