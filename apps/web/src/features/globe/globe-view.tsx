import type { GlobeInstance } from "globe.gl";
import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { cn } from "@/lib/utils";
import { supportsWebGL } from "./webgl";

/*
 * The 3D globe: a thin React wrapper around globe.gl (Three.js). It renders
 * the plain markers it is given and reports interaction; it never fetches
 * data or owns dashboard state (ARCHITECTURE.md §6.3). Performance choices
 * are documented in docs/frontend/globe.md.
 */

export interface GlobeMarker {
  id: string;
  lat: number;
  lon: number;
  /** A resolved CSS color. */
  color: string;
  /** Marker radius in degrees of arc. */
  radius: number;
  /** Marker height in globe radii. */
  altitude: number;
}

export interface GlobeColors {
  background: string;
  ocean: string;
  land: string;
  border: string;
  atmosphere: string;
  selection: string;
}

export interface FlyTo {
  lat: number;
  lon: number;
  altitude: number;
  /** Change it to fly again to the same place. */
  key: string | number;
}

export interface GlobeViewProps {
  markers: readonly GlobeMarker[];
  selectedId?: string | null;
  colors: GlobeColors;
  reducedMotion: boolean;
  onMarkerClick?: (id: string) => void;
  onMarkerHover?: (id: string | null) => void;
  /** Camera altitude after zooming, in globe radii (drives clustering). */
  onAltitudeChange?: (altitude: number) => void;
  flyTo?: FlyTo | null;
  /** Content of the hover tooltip for a marker id. Rendered as React (escaped) text. */
  renderTooltip?: (id: string) => ReactNode;
  /** Accessible name of the globe region. */
  label: string;
  className?: string;
  /** Shown instead of the globe when WebGL is unavailable. */
  fallback?: ReactNode;
}

/** Device pixel ratio cap: 4K-class backing stores cost far more than they show. */
export const MAX_PIXEL_RATIO = 2;
const TRANSITION_MS = 600;
const KEY_ROTATE_DEG = 10;

interface Hover {
  id: string;
  x: number;
  y: number;
}

function markerOf(value: object | null): GlobeMarker | null {
  return value && "id" in value && "lat" in value ? (value as GlobeMarker) : null;
}

export function GlobeView({
  markers,
  selectedId = null,
  colors,
  reducedMotion,
  onMarkerClick,
  onMarkerHover,
  onAltitudeChange,
  flyTo,
  renderTooltip,
  label,
  className,
  fallback,
}: GlobeViewProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mountRef = useRef<HTMLDivElement>(null);
  const globeRef = useRef<GlobeInstance | null>(null);
  const pointerRef = useRef({ x: 0, y: 0 });
  const [webgl] = useState(supportsWebGL);
  const [ready, setReady] = useState(false);
  const [hover, setHover] = useState<Hover | null>(null);

  // Latest callbacks, read from globe.gl handlers without re-binding them.
  const handlers = useRef({ onMarkerClick, onMarkerHover, onAltitudeChange });
  useEffect(() => {
    handlers.current = { onMarkerClick, onMarkerHover, onAltitudeChange };
  });

  // Create the globe once; dispose of every GPU resource on unmount.
  useEffect(() => {
    const mount = mountRef.current;
    if (!webgl || !mount) return;
    let disposed = false;
    let instance: GlobeInstance | null = null;

    void Promise.all([
      import("globe.gl"),
      import("three"),
      import("topojson-client"),
      import("world-atlas/countries-110m.json"),
    ]).then(([{ default: Globe }, three, topojson, atlas]) => {
      if (disposed) return;
      const countries = topojson.feature(atlas.default, atlas.default.objects.countries);
      const globe = new Globe(mount, {
        rendererConfig: { antialias: true, alpha: false, powerPreference: "default" },
        animateIn: false,
      });
      instance = globe;
      globe.renderer().setPixelRatio(Math.min(window.devicePixelRatio || 1, MAX_PIXEL_RATIO));
      globe
        .width(mount.clientWidth)
        .height(mount.clientHeight)
        .showGraticules(true)
        .globeMaterial(new three.MeshPhongMaterial({ shininess: 0 }))
        .polygonsData("features" in countries ? countries.features : [])
        .polygonSideColor(() => "rgba(0,0,0,0)")
        .polygonAltitude(0.004)
        .polygonsTransitionDuration(0)
        .pointLat("lat")
        .pointLng("lon")
        .pointResolution(8)
        .pointsMerge(false)
        .onPointHover((point) => {
          const marker = markerOf(point);
          mount.style.cursor = marker ? "pointer" : "";
          setHover(marker ? { id: marker.id, ...pointerRef.current } : null);
          handlers.current.onMarkerHover?.(marker?.id ?? null);
        })
        .onPointClick((point) => {
          const marker = markerOf(point);
          if (marker) handlers.current.onMarkerClick?.(marker.id);
        })
        .onZoom((pov) => {
          handlers.current.onAltitudeChange?.(pov.altitude);
        });
      const controls = globe.controls();
      controls.autoRotateSpeed = 0.25;
      // Stop drifting once the user takes control.
      controls.addEventListener("start", () => {
        controls.autoRotate = false;
      });
      globe.pointOfView({ lat: 20, lng: 10, altitude: 2.4 }, 0);
      globeRef.current = globe;
      setReady(true);
    });

    return () => {
      disposed = true;
      if (instance) {
        const renderer = instance.renderer();
        instance.pauseAnimation();
        instance._destructor();
        renderer.dispose();
        renderer.forceContextLoss();
        globeRef.current = null;
      }
      mount.replaceChildren();
    };
  }, [webgl]);

  // The canvas is decorative for assistive technology; the region is labelled.
  useEffect(() => {
    if (!ready) return;
    mountRef.current?.querySelector("canvas")?.setAttribute("aria-hidden", "true");
  }, [ready]);

  // Colors follow the theme.
  useEffect(() => {
    const globe = globeRef.current;
    if (!ready || !globe) return;
    globe
      .backgroundColor(colors.background)
      .atmosphereColor(colors.atmosphere)
      .atmosphereAltitude(0.12)
      .polygonCapColor(() => colors.land)
      .polygonStrokeColor(() => colors.border);
    const material = globe.globeMaterial() as { color?: { set: (c: string) => void } };
    material.color?.set(colors.ocean);
  }, [ready, colors]);

  // Motion preference.
  useEffect(() => {
    const globe = globeRef.current;
    if (!ready || !globe) return;
    const controls = globe.controls();
    controls.autoRotate = !reducedMotion;
    controls.enableDamping = !reducedMotion;
    globe.pointsTransitionDuration(reducedMotion ? 0 : 250);
  }, [ready, reducedMotion]);

  // Markers and selection.
  useEffect(() => {
    const globe = globeRef.current;
    if (!ready || !globe) return;
    globe
      .pointColor((m: object) => {
        const marker = m as GlobeMarker;
        return marker.id === selectedId ? colors.selection : marker.color;
      })
      .pointRadius((m: object) => {
        const marker = m as GlobeMarker;
        return marker.id === selectedId ? marker.radius * 1.6 : marker.radius;
      })
      .pointAltitude((m: object) => (m as GlobeMarker).altitude)
      .pointsData([...markers]);
  }, [ready, markers, selectedId, colors.selection]);

  // Camera moves requested by the page (region filters, selections).
  useEffect(() => {
    const globe = globeRef.current;
    if (!ready || !globe || !flyTo) return;
    globe.controls().autoRotate = false;
    globe.pointOfView(
      { lat: flyTo.lat, lng: flyTo.lon, altitude: flyTo.altitude },
      reducedMotion ? 0 : TRANSITION_MS,
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps -- fly only when the target changes
  }, [ready, flyTo?.key]);

  // Size follows the container.
  useEffect(() => {
    const container = containerRef.current;
    if (!ready || !container) return;
    const observer = new ResizeObserver(([entry]) => {
      if (!entry) return;
      globeRef.current
        ?.width(Math.round(entry.contentRect.width))
        .height(Math.round(entry.contentRect.height));
    });
    observer.observe(container);
    return () => {
      observer.disconnect();
    };
  }, [ready]);

  // Don't render frames nobody can see (background tab, scrolled away).
  useEffect(() => {
    const container = containerRef.current;
    if (!ready || !container) return;
    let visible = true;
    const update = () => {
      const globe = globeRef.current;
      if (!globe) return;
      if (visible && document.visibilityState === "visible") globe.resumeAnimation();
      else globe.pauseAnimation();
    };
    const observer = new IntersectionObserver(([entry]) => {
      visible = entry?.isIntersecting ?? true;
      update();
    });
    observer.observe(container);
    document.addEventListener("visibilitychange", update);
    return () => {
      observer.disconnect();
      document.removeEventListener("visibilitychange", update);
    };
  }, [ready]);

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const globe = globeRef.current;
    if (!globe) return;
    const pov = globe.pointOfView();
    const next = { ...pov };
    switch (event.key) {
      case "ArrowLeft":
        next.lng -= KEY_ROTATE_DEG;
        break;
      case "ArrowRight":
        next.lng += KEY_ROTATE_DEG;
        break;
      case "ArrowUp":
        next.lat = Math.min(85, pov.lat + KEY_ROTATE_DEG);
        break;
      case "ArrowDown":
        next.lat = Math.max(-85, pov.lat - KEY_ROTATE_DEG);
        break;
      case "+":
      case "=":
        next.altitude = Math.max(0.15, pov.altitude * 0.75);
        break;
      case "-":
        next.altitude = Math.min(5, pov.altitude / 0.75);
        break;
      default:
        return;
    }
    event.preventDefault();
    globe.controls().autoRotate = false;
    globe.pointOfView(next, reducedMotion ? 0 : 200);
    if (next.altitude !== pov.altitude) handlers.current.onAltitudeChange?.(next.altitude);
  }

  if (!webgl) {
    return (
      <div
        className={cn("flex items-center justify-center", className)}
        role="region"
        aria-label={label}
      >
        {fallback}
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      role="region"
      aria-label={label}
      aria-roledescription="interactive globe"
      aria-describedby="globe-keys"
      tabIndex={0}
      onKeyDown={onKeyDown}
      onPointerMove={(event) => {
        const rect = event.currentTarget.getBoundingClientRect();
        pointerRef.current = { x: event.clientX - rect.left, y: event.clientY - rect.top };
        setHover((current) => (current ? { ...current, ...pointerRef.current } : current));
      }}
      onPointerLeave={() => {
        setHover(null);
      }}
      className={cn("relative overflow-hidden focus-visible:focus-ring", className)}
    >
      <p id="globe-keys" className="sr-only">
        Use the arrow keys to rotate, plus and minus to zoom. The list view shows the same events.
      </p>
      <div ref={mountRef} className="absolute inset-0" data-testid="globe-mount" />
      {hover && renderTooltip ? (
        <div
          role="tooltip"
          className="pointer-events-none absolute z-10 max-w-72 rounded-sm border border-border bg-overlay px-2 py-1.5 text-xs text-foreground shadow-popover"
          style={{ left: hover.x + 14, top: hover.y + 14 }}
        >
          {renderTooltip(hover.id)}
        </div>
      ) : null}
    </div>
  );
}
