import { useMemo, useState, type ReactNode } from "react";
import { SeverityBadge } from "@/components/severity";
import { formatCoordinates } from "@/features/events";
import { cellSizeForAltitude, GlobeView, type FlyTo } from "@/features/globe";
import { formatDateTime, formatInteger } from "@/lib/format";
import { useReducedMotion } from "@/lib/preferences";
import { buildMarkers, type EventPoint, type MarkerInfo } from "./markers";
import { useGlobeColors } from "./use-globe-colors";

interface GlobePanelProps {
  points: readonly EventPoint[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  categoryName: (slug: string) => string;
  flyTo: FlyTo | null;
  /** Layered over the globe: loading, empty and error states. */
  overlay?: ReactNode;
  /** Shown instead of the globe when WebGL is unavailable. */
  fallback: ReactNode;
}

const INITIAL_ALTITUDE = 2.4;

/**
 * Dashboard glue around GlobeView: turns event points into clustered markers
 * for the current zoom, renders tooltips and zooms into clusters on click.
 */
export function GlobePanel({
  points,
  selectedId,
  onSelect,
  categoryName,
  flyTo,
  overlay,
  fallback,
}: GlobePanelProps) {
  const reducedMotion = useReducedMotion();
  const { colors, colorOf } = useGlobeColors();
  const [cellSize, setCellSize] = useState(() => cellSizeForAltitude(INITIAL_ALTITUDE));
  const [target, setTarget] = useState<FlyTo | null>(flyTo);
  const [lastFlyKey, setLastFlyKey] = useState(flyTo?.key);
  // A new camera request from the page (e.g. a region) replaces any cluster zoom.
  if (flyTo && flyTo.key !== lastFlyKey) {
    setLastFlyKey(flyTo.key);
    setTarget(flyTo);
  }

  const { markers, info } = useMemo(
    () => buildMarkers(points, cellSize, colorOf),
    [points, cellSize, colorOf],
  );

  function onMarkerClick(id: string) {
    const marker = info.get(id);
    if (!marker) return;
    if (marker.kind === "event") {
      onSelect(marker.point.id);
      return;
    }
    // Zoom far enough in for the cluster to split.
    const altitude = cellSize >= 8 ? 1.2 : cellSize >= 4 ? 0.7 : cellSize >= 2 ? 0.35 : 0.2;
    setTarget({ lat: marker.lat, lon: marker.lon, altitude, key: `${id}:${String(Date.now())}` });
    setCellSize(cellSizeForAltitude(altitude));
  }

  return (
    <div className="relative min-h-0 flex-1">
      <GlobeView
        className="absolute inset-0"
        label={`Globe showing ${formatInteger(points.length)} events`}
        markers={markers}
        selectedId={selectedId}
        colors={colors}
        reducedMotion={reducedMotion}
        onMarkerClick={onMarkerClick}
        onAltitudeChange={(altitude) => {
          setCellSize(cellSizeForAltitude(altitude));
        }}
        flyTo={target}
        renderTooltip={(id) => <MarkerTooltip info={info.get(id)} categoryName={categoryName} />}
        fallback={fallback}
      />
      {overlay}
    </div>
  );
}

function MarkerTooltip({
  info,
  categoryName,
}: {
  info: MarkerInfo | undefined;
  categoryName: (slug: string) => string;
}) {
  if (!info) return null;
  if (info.kind === "cluster") {
    return (
      <div className="flex flex-col gap-1">
        <span className="font-medium">{formatInteger(info.points.length)} events here</span>
        <span className="text-foreground-muted">Mostly {categoryName(info.dominantCategory)}</span>
        <SeverityBadge level={info.maxSeverity} className="self-start" />
        <span className="text-foreground-subtle">Click to zoom in</span>
      </div>
    );
  }
  const p = info.point;
  return (
    <div className="flex flex-col gap-1">
      <span className="font-medium break-words">{p.title}</span>
      <span className="text-foreground-muted">
        {categoryName(p.category)} · {formatDateTime(p.occurredAt)}
      </span>
      <span className="text-foreground-muted">
        {p.placeName ? `${p.placeName} · ` : ""}
        <span className="type-data">{formatCoordinates(p.lat, p.lon)}</span>
      </span>
      <SeverityBadge level={p.severity} className="self-start" />
    </div>
  );
}
