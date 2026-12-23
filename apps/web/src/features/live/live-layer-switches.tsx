import { CloudSun, Satellite, Sparkles, type LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";
import type { LiveLayer } from "./use-live-layers";
import { visibilityStore, type LiveLayerId } from "./visibility";

const ICONS: Record<LiveLayerId, LucideIcon> = {
  aurora: Sparkles,
  station: Satellite,
  weather: CloudSun,
};

interface LiveLayerSwitchesProps {
  layers: readonly LiveLayer[];
  className?: string;
}

/** Switches for the globe's live layers. What each shows is in LiveLayerNotes. */
export function LiveLayerSwitches({ layers, className }: LiveLayerSwitchesProps) {
  return (
    <div
      role="group"
      aria-label="Live layers"
      className={cn("flex flex-col gap-1 type-small", className)}
    >
      {layers.map((layer) => {
        const Icon = ICONS[layer.id];
        return (
          <button
            key={layer.id}
            type="button"
            role="switch"
            aria-checked={layer.on}
            onClick={() => {
              visibilityStore.set((current) => ({ ...current, [layer.id]: !layer.on }));
            }}
            className={cn(
              "flex items-center gap-1.5 rounded-sm border bg-overlay/90 px-2 py-1 hover:bg-surface-2 focus-visible:focus-ring",
              layer.on
                ? "border-border-strong text-foreground"
                : "border-transparent text-foreground-muted line-through",
            )}
          >
            <Icon aria-hidden="true" className="size-3.5" />
            <span className="max-sm:sr-only">{layer.name}</span>
          </button>
        );
      })}
    </div>
  );
}
