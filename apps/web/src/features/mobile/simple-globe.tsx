import {
  geoDistance,
  geoGraticule10,
  geoOrthographic,
  geoPath,
  type GeoPermissibleObjects,
} from "d3-geo";
import { ChevronDown, ChevronLeft, ChevronRight, ChevronUp } from "lucide-react";
import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
  type PointerEvent,
  type ReactNode,
} from "react";
import { Button } from "@/components/ui/button";
import type { SeverityLevel } from "@/lib/severity";
import { cn } from "@/lib/utils";
import { clampLatitude, clusterName, wrapLongitude, type Cluster } from "./clusters";

/*
 * A simplified globe for phones: an SVG orthographic projection (d3-geo) of
 * Natural Earth land at 1:110m with clustered event circles. No WebGL, no
 * animation loop: it redraws only when dragged or turned with the buttons.
 */

const SIZE = 320;
const RADIUS = SIZE / 2 - 4;
const STEP_DEGREES = 20;
const DRAG_DEGREES_PER_PX = 0.45;
const TAP_SLOP_PX = 6;

const SEVERITY_FILL: Record<SeverityLevel, string> = {
  unknown: "fill-severity-unknown",
  minor: "fill-severity-minor",
  moderate: "fill-severity-moderate",
  severe: "fill-severity-severe",
  extreme: "fill-severity-extreme",
};

type Land = GeoPermissibleObjects;
let landCache: Promise<Land> | null = null;

/** Natural Earth land, downloaded once per visit and only when a globe is shown. */
function loadLand(): Promise<Land> {
  landCache ??= Promise.all([import("topojson-client"), import("world-atlas/land-110m.json")]).then(
    ([topojson, atlas]) => topojson.feature(atlas.default, atlas.default.objects.land),
  );
  return landCache;
}

export interface GlobeCenter {
  lat: number;
  lon: number;
}

export function SimpleGlobe({
  clusters,
  selectedKey,
  onSelect,
  center,
  onCenterChange,
  label,
}: {
  clusters: readonly Cluster[];
  selectedKey: string | null;
  onSelect: (key: string | null) => void;
  center: GlobeCenter;
  onCenterChange: (center: GlobeCenter) => void;
  label: string;
}) {
  const [land, setLand] = useState<Land | null>(null);
  const drag = useRef<{ x: number; y: number; moved: number; center: GlobeCenter } | null>(null);
  const suppressClick = useRef(false);

  useEffect(() => {
    let live = true;
    loadLand()
      .then((value) => {
        if (live) setLand(value);
      })
      .catch(() => {
        // Without the basemap the circles still show; the list below has every event.
      });
    return () => {
      live = false;
    };
  }, []);

  const { path, projection } = useMemo(() => {
    const p = geoOrthographic()
      .scale(RADIUS)
      .translate([SIZE / 2, SIZE / 2])
      .rotate([-center.lon, -center.lat])
      .clipAngle(90)
      .precision(0.5);
    return { path: geoPath(p), projection: p };
  }, [center.lat, center.lon]);

  const graticule = useMemo(() => path(geoGraticule10()) ?? "", [path]);
  const landPath = useMemo(() => (land ? (path(land) ?? "") : ""), [path, land]);
  const max = Math.max(1, ...clusters.map((c) => c.points.length));
  const visible = clusters.filter(
    (c) => geoDistance([c.lon, c.lat], [center.lon, center.lat]) < Math.PI / 2 - 0.02,
  );

  function turn(dLon: number, dLat: number) {
    onCenterChange({
      lon: wrapLongitude(center.lon + dLon),
      lat: clampLatitude(center.lat + dLat),
    });
  }

  function onPointerDown(event: PointerEvent<SVGSVGElement>) {
    drag.current = { x: event.clientX, y: event.clientY, moved: 0, center };
    suppressClick.current = false;
  }

  function onPointerMove(event: PointerEvent<SVGSVGElement>) {
    const start = drag.current;
    if (!start) return;
    const dx = event.clientX - start.x;
    const dy = event.clientY - start.y;
    start.moved = Math.max(start.moved, Math.hypot(dx, dy));
    if (start.moved < TAP_SLOP_PX) return;
    if (!event.currentTarget.hasPointerCapture(event.pointerId)) {
      event.currentTarget.setPointerCapture(event.pointerId);
    }
    suppressClick.current = true;
    onCenterChange({
      lon: wrapLongitude(start.center.lon - dx * DRAG_DEGREES_PER_PX),
      lat: clampLatitude(start.center.lat + dy * DRAG_DEGREES_PER_PX),
    });
  }

  function onPointerUp() {
    drag.current = null;
  }

  return (
    <div className="flex flex-col items-center gap-2">
      <svg
        viewBox={`0 0 ${String(SIZE)} ${String(SIZE)}`}
        role="group"
        aria-label={label}
        className="aspect-square w-full max-w-sm touch-none select-none"
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
      >
        <circle
          cx={SIZE / 2}
          cy={SIZE / 2}
          r={RADIUS}
          className="fill-surface-1 stroke-border-strong"
          onClick={() => {
            if (!suppressClick.current) onSelect(null);
          }}
        />
        <path
          d={graticule}
          aria-hidden="true"
          className="pointer-events-none fill-none stroke-border-subtle"
          strokeWidth={0.5}
        />
        <path
          d={landPath}
          aria-hidden="true"
          className="pointer-events-none fill-surface-3 stroke-border"
          strokeWidth={0.5}
        />
        {visible.map((cluster) => {
          const xy = projection([cluster.lon, cluster.lat]);
          if (!xy) return null;
          const r = 4 + 10 * Math.sqrt(cluster.points.length / max);
          const selected = cluster.key === selectedKey;
          const name = clusterName(cluster);
          const activate = () => {
            if (suppressClick.current) return;
            onSelect(selected ? null : cluster.key);
          };
          const onKeyDown = (event: KeyboardEvent<SVGGElement>) => {
            if (event.key === "Enter" || event.key === " ") {
              event.preventDefault();
              onSelect(selected ? null : cluster.key);
            }
          };
          return (
            <g
              key={cluster.key}
              role="button"
              tabIndex={0}
              aria-pressed={selected}
              aria-label={name}
              onClick={activate}
              onKeyDown={onKeyDown}
              className="cursor-pointer outline-none [&:focus-visible>circle]:stroke-focus-ring"
            >
              {/* An invisible larger circle keeps small clusters easy to tap. */}
              <circle cx={xy[0]} cy={xy[1]} r={Math.max(r, 11)} className="fill-transparent" />
              <circle
                cx={xy[0]}
                cy={xy[1]}
                r={r}
                strokeWidth={selected ? 3 : 1.5}
                fillOpacity={0.85}
                className={cn(
                  SEVERITY_FILL[cluster.severity],
                  selected ? "stroke-focus-ring" : "stroke-background",
                )}
              />
            </g>
          );
        })}
      </svg>
      <div role="group" aria-label="Turn the globe" className="flex items-center gap-1">
        <TurnButton
          label="Turn west"
          onClick={() => {
            turn(-STEP_DEGREES, 0);
          }}
        >
          <ChevronLeft aria-hidden="true" />
        </TurnButton>
        <TurnButton
          label="Tilt north"
          onClick={() => {
            turn(0, STEP_DEGREES);
          }}
        >
          <ChevronUp aria-hidden="true" />
        </TurnButton>
        <TurnButton
          label="Tilt south"
          onClick={() => {
            turn(0, -STEP_DEGREES);
          }}
        >
          <ChevronDown aria-hidden="true" />
        </TurnButton>
        <TurnButton
          label="Turn east"
          onClick={() => {
            turn(STEP_DEGREES, 0);
          }}
        >
          <ChevronRight aria-hidden="true" />
        </TurnButton>
      </div>
    </div>
  );
}

function TurnButton({
  label,
  onClick,
  children,
}: {
  label: string;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <Button variant="outline" size="icon" className="size-11" aria-label={label} onClick={onClick}>
      {children}
    </Button>
  );
}
