import { useEffect, useMemo, useState, type ReactNode } from "react";
import { SeverityBadge } from "@/components/severity";
import { formatCoordinates } from "@/features/events";
import { cellSizeForAltitude, GlobeView, INITIAL_ALTITUDE, type FlyTo } from "@/features/globe";
import { formatDateTime, formatInteger, formatShortDateTime } from "@/lib/format";
import { LiveLayerNotes, LiveLayerSwitches, useLiveLayers } from "@/features/live";
import { useReducedMotion } from "@/lib/preferences";
import { buildMarkers, markerIdOf, type EventPoint, type MarkerInfo } from "./markers";
import { useGlobeColors } from "./use-globe-colors";

/** Close enough to see which cities are near the event. */
const SELECTED_ALTITUDE = 0.6;

interface GlobePanelProps {
  points: readonly EventPoint[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  categoryName: (slug: string) => string;
  flyTo: FlyTo | null;
  /** The moment shown (epoch ms), for replays. Defaults to now, kept current. */
  at?: number;
  /** Layered over the globe: loading, empty and error states. */
  overlay?: ReactNode;
  /** Shown instead of the globe when WebGL is unavailable. */
  fallback: ReactNode;
}

/** The current time, refreshed every minute: the sun moves a quarter degree in that time. */
function useNow(): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => {
      setNow(Date.now());
    }, 60_000);
    return () => {
      clearInterval(timer);
    };
  }, []);
  return now;
}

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
  at,
  overlay,
  fallback,
}: GlobePanelProps) {
  const reducedMotion = useReducedMotion();
  // Live layers show the present, so a replay has none.
  const live = useLiveLayers(at === undefined);
  const now = useNow();
  const time = at ?? now;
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
    () => buildMarkers(points, cellSize, colorOf, time),
    [points, cellSize, colorOf, time],
  );

  // Fly to an event when it is selected, from the globe, a feed or the address.
  const selected = points.find((point) => point.id === selectedId) ?? null;
  const [shownId, setShownId] = useState<string | null>(null);
  if ((selected?.id ?? null) !== shownId) {
    setShownId(selected?.id ?? null);
    if (selected) {
      setTarget({
        lat: selected.lat,
        lon: selected.lon,
        altitude: SELECTED_ALTITUDE,
        key: `event:${selected.id}`,
      });
      setCellSize(cellSizeForAltitude(SELECTED_ALTITUDE));
    }
  }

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
        selectedId={markerIdOf(info, selectedId)}
        colors={colors}
        time={time}
        live={live.globe}
        reducedMotion={reducedMotion}
        onMarkerClick={onMarkerClick}
        onAltitudeChange={(altitude) => {
          setCellSize(cellSizeForAltitude(altitude));
        }}
        flyTo={target}
        renderTooltip={(id) => <MarkerTooltip info={info.get(id)} categoryName={categoryName} />}
        callout={
          selected ? (
            <EventCallout point={selected} categoryName={categoryName(selected.category)} />
          ) : null
        }
        fallback={fallback}
      />
      <ul
        aria-label="How to read the globe"
        className="pointer-events-none absolute bottom-2 left-2 flex flex-col rounded-sm bg-overlay/90 px-2 py-1 type-small text-foreground-muted"
      >
        <li>
          <details className="pointer-events-auto">
            <summary className="cursor-pointer hover:text-foreground focus-visible:focus-ring">
              What the globe shows
            </summary>
            <ul className="pl-3.5">
              <li>Beam height: severity</li>
              <li>Ripples: past hour, or severe</li>
              <li>Wide rings: selected event</li>
              <li>Day and night at {formatShortDateTime(time)}</li>
              <li>Satellite imagery: NASA (not live)</li>
            </ul>
          </details>
        </li>
        {at === undefined ? <LiveLayerNotes layers={live.list} /> : null}
      </ul>
      {at === undefined ? (
        <LiveLayerSwitches layers={live.list} className="absolute top-2 right-2" />
      ) : null}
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

/** The selected event's card on the globe; the detail drawer has the rest. */
function EventCallout({ point, categoryName }: { point: EventPoint; categoryName: string }) {
  return (
    <div className="flex w-72 flex-col gap-1 rounded-md border border-border bg-overlay px-3 py-2 shadow-popover">
      <div className="flex items-center justify-between gap-2">
        <span className="flex items-center gap-1.5 type-small text-foreground-muted">
          <span aria-hidden="true" className="h-3 w-1 rounded-full bg-globe-selection" />
          {categoryName}
        </span>
        <SeverityBadge level={point.severity} />
      </div>
      <span className="line-clamp-2 font-medium break-words text-foreground">{point.title}</span>
      <span className="type-small text-foreground-muted">
        {formatDateTime(point.occurredAt)}
        {point.placeName && !point.title.includes(point.placeName) ? ` · ${point.placeName}` : ""}
      </span>
    </div>
  );
}
