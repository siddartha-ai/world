import type { GlobeInstance } from "globe.gl";
import { Pause, Play } from "lucide-react";
import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import type { Camera } from "three";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { placeCallout } from "./callout";
import type { GlobeScene } from "./globe-scene";
import type { LabelLayer } from "./label-layer";
import type { GlobeLive } from "./live";
import { supportsWebGL } from "./webgl";

/*
 * The 3D globe: a thin React wrapper around globe.gl (Three.js), which
 * handles the camera and picking, and our own layers (globe-scene.ts), which
 * do the drawing. It renders the plain markers it is given and reports interaction; it never fetches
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
  /** Height of the marker's light beam in globe radii. */
  altitude: number;
  /** Draws ripples around the marker. The caller decides, and explains, what they mean. */
  pulse?: boolean;
}

export interface GlobeColors {
  background: string;
  /** The sphere until NASA's imagery has loaded. */
  sea: string;
  border: string;
  atmosphere: string;
  star: string;
  selection: string;
  /** Country names and the outline that keeps them readable. */
  label: string;
  labelHalo: string;
  /** The aurora forecast, from likely to very likely. */
  aurora: string;
  auroraStrong: string;
  /** The space station and its path. */
  track: string;
}

export interface FlyTo {
  lat: number;
  lon: number;
  altitude: number;
  /** Change it to fly again to the same place. */
  key: string | number;
  /** Whole-world views may keep turning; anything closer stops to stay on target. */
  keepRotating?: boolean;
}

export interface GlobeViewProps {
  markers: readonly GlobeMarker[];
  selectedId?: string | null;
  colors: GlobeColors;
  /** The moment (epoch ms) whose real day and night the globe shows. */
  time: number;
  reducedMotion: boolean;
  onMarkerClick?: (id: string) => void;
  onMarkerHover?: (id: string | null) => void;
  /** Camera altitude after zooming, in globe radii (drives clustering). */
  onAltitudeChange?: (altitude: number) => void;
  flyTo?: FlyTo | null;
  /** Content of the hover tooltip for a marker id. Rendered as React (escaped) text. */
  renderTooltip?: (id: string) => ReactNode;
  /** A card joined by a line to the selected marker, hidden while that is out of sight. */
  callout?: ReactNode;
  /** Live things besides the events: aurora, space station, city weather. */
  live?: GlobeLive;
  /** Accessible name of the globe region. */
  label: string;
  className?: string;
  /** Shown instead of the globe when WebGL is unavailable. */
  fallback?: ReactNode;
}

/** Device pixel ratio cap: 4K-class backing stores cost far more than they show. */
export const MAX_PIXEL_RATIO = 2;
/** Camera altitude before any zoom, in globe radii: the whole globe with a little sky. */
export const INITIAL_ALTITUDE = 1.85;
const TRANSITION_MS = 600;
const KEY_ROTATE_DEG = 10;
/** Pick targets are a little larger than the drawn core, for easier aiming. */
const PICK_SCALE = 1.5;
/** Practically invisible, but not fully transparent: globe.gl hides those from picking. */
const PICK_COLOR = "rgba(128,128,128,0.004)";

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
  time,
  reducedMotion,
  onMarkerClick,
  onMarkerHover,
  onAltitudeChange,
  flyTo,
  renderTooltip,
  callout,
  live,
  label,
  className,
  fallback,
}: GlobeViewProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mountRef = useRef<HTMLDivElement>(null);
  const globeRef = useRef<GlobeInstance | null>(null);
  const sceneRef = useRef<GlobeScene | null>(null);
  const labelCanvasRef = useRef<HTMLCanvasElement>(null);
  const labelsRef = useRef<LabelLayer | null>(null);
  const calloutRef = useRef<HTMLDivElement>(null);
  const calloutLineRef = useRef<SVGLineElement>(null);
  const pointerRef = useRef({ x: 0, y: 0 });
  const [webgl] = useState(supportsWebGL);
  const [ready, setReady] = useState(false);
  const [hover, setHover] = useState<Hover | null>(null);
  const [rotating, setRotating] = useState(() => !flyTo || flyTo.keepRotating === true);
  const [pointerOver, setPointerOver] = useState(false);
  const [lastFlyKey, setLastFlyKey] = useState(flyTo?.key);
  if (flyTo && flyTo.key !== lastFlyKey) {
    setLastFlyKey(flyTo.key);
    if (!flyTo.keepRotating) setRotating(false);
  }

  // Latest callbacks, read from globe.gl handlers without re-binding them.
  const handlers = useRef({ onMarkerClick, onMarkerHover, onAltitudeChange });
  useEffect(() => {
    handlers.current = { onMarkerClick, onMarkerHover, onAltitudeChange };
  });
  const selected = markers.find((marker) => marker.id === selectedId) ?? null;
  const selectedRef = useRef(selected);
  useEffect(() => {
    selectedRef.current = selected;
  });

  // Create the globe once; dispose of every GPU resource on unmount.
  useEffect(() => {
    const mount = mountRef.current;
    const labelCanvas = labelCanvasRef.current;
    if (!webgl || !mount || !labelCanvas) return;
    let disposed = false;
    let instance: GlobeInstance | null = null;
    let scene: GlobeScene | null = null;

    void Promise.all([
      import("globe.gl"),
      import("./globe-scene"),
      import("./label-layer"),
      import("./geometry"),
      import("topojson-client"),
      import("world-atlas/countries-50m.json"),
    ]).then(
      ([
        { default: Globe },
        { createGlobeScene },
        { createLabelLayer },
        { direction, facing, toScreen },
        topojson,
        atlas,
      ]) => {
        if (disposed) return;
        const { countries } = atlas.default.objects;
        const pixelRatio = Math.min(window.devicePixelRatio || 1, MAX_PIXEL_RATIO);
        const labels = createLabelLayer(labelCanvas);
        labels?.resize(mount.clientWidth, mount.clientHeight, pixelRatio);
        scene = createGlobeScene({
          borders: topojson.mesh(atlas.default, countries),
          pixelRatio,
          onFrame: (camera) => {
            labels?.draw(camera);
            drawCallout(camera);
          },
        });
        // Moved outside React, on every frame, so that the card keeps up with the globe.
        function drawCallout(camera: Camera) {
          const [card, line, marker] = [
            calloutRef.current,
            calloutLineRef.current,
            selectedRef.current,
          ];
          if (!card || !line || !mount) return;
          const at = marker && direction(marker.lat, marker.lon);
          const visible = at !== null && facing(at, camera) > 0.1;
          card.style.visibility = line.style.visibility = visible ? "visible" : "hidden";
          if (!visible) return;
          const view = { width: mount.clientWidth, height: mount.clientHeight };
          const point = toScreen(at, camera, view.width, view.height);
          const size = { width: card.offsetWidth, height: card.offsetHeight };
          const { left, top, end } = placeCallout(point, size, view);
          card.style.transform = `translate(${left.toFixed(1)}px, ${top.toFixed(1)}px)`;
          line.setAttribute("x1", String(point.x));
          line.setAttribute("y1", String(point.y));
          line.setAttribute("x2", String(end.x));
          line.setAttribute("y2", String(end.y));
        }
        const globe = new Globe(mount, {
          rendererConfig: { antialias: true, alpha: false, powerPreference: "default" },
          animateIn: false,
        });
        instance = globe;
        globe.renderer().setPixelRatio(pixelRatio);
        globe
          .width(mount.clientWidth)
          .height(mount.clientHeight)
          .showGraticules(false)
          .showAtmosphere(false)
          .globeCurvatureResolution(2)
          .globeMaterial(scene.sphere)
          .pointLat("lat")
          .pointLng("lon")
          .pointResolution(8)
          .pointsMerge(false)
          .pointColor(() => PICK_COLOR)
          .pointRadius((m: object) => (m as GlobeMarker).radius * PICK_SCALE)
          .pointAltitude((m: object) => (m as GlobeMarker).altitude)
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
        globe.scene().add(scene.layers);
        const controls = globe.controls();
        controls.autoRotateSpeed = 0.25;
        // Stop drifting once the user takes control.
        controls.addEventListener("start", () => {
          setRotating(false);
        });
        globe.pointOfView({ lat: 20, lng: 10, altitude: INITIAL_ALTITUDE }, 0);
        globeRef.current = globe;
        sceneRef.current = scene;
        labelsRef.current = labels;
        setReady(true);
      },
    );

    return () => {
      disposed = true;
      if (instance) {
        const renderer = instance.renderer();
        instance.pauseAnimation();
        instance._destructor();
        scene?.dispose();
        renderer.dispose();
        renderer.forceContextLoss();
        globeRef.current = null;
        sceneRef.current = null;
        labelsRef.current = null;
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
    if (!ready) return;
    globeRef.current?.backgroundColor(colors.background);
    sceneRef.current?.setColors(colors);
    labelsRef.current?.setColors(colors);
  }, [ready, colors]);

  // Day and night.
  useEffect(() => {
    if (ready) sceneRef.current?.setTime(time);
  }, [ready, time]);

  // Motion preference.
  useEffect(() => {
    const globe = globeRef.current;
    if (!ready || !globe) return;
    globe.controls().enableDamping = !reducedMotion;
    globe.pointsTransitionDuration(0);
    sceneRef.current?.setMotion(!reducedMotion);
    labelsRef.current?.setMotion(!reducedMotion);
  }, [ready, reducedMotion]);

  // Rotation waits while the pointer is over the globe, so markers hold still to be clicked.
  useEffect(() => {
    const globe = globeRef.current;
    if (!ready || !globe) return;
    globe.controls().autoRotate = rotating && !reducedMotion && !pointerOver;
  }, [ready, rotating, reducedMotion, pointerOver]);

  // Markers and selection.
  useEffect(() => {
    if (ready) sceneRef.current?.setMarkers(markers, selectedId);
  }, [ready, markers, selectedId]);
  useEffect(() => {
    if (ready) globeRef.current?.pointsData([...markers]);
  }, [ready, markers]);

  // Live layers.
  const { aurora = null, station = null, weather = null } = live ?? {};
  useEffect(() => {
    if (ready) sceneRef.current?.setAurora(aurora);
  }, [ready, aurora]);
  useEffect(() => {
    if (!ready) return;
    sceneRef.current?.setStation(station);
    labelsRef.current?.setStation(station);
  }, [ready, station]);
  useEffect(() => {
    if (ready) labelsRef.current?.setWeather(weather);
  }, [ready, weather]);

  // Camera moves requested by the page (region filters, selections).
  useEffect(() => {
    const globe = globeRef.current;
    if (!ready || !globe || !flyTo) return;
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
      const [width, height] = [entry.contentRect.width, entry.contentRect.height].map(
        Math.round,
      ) as [number, number];
      const globe = globeRef.current;
      globe?.width(width).height(height);
      labelsRef.current?.resize(width, height, globe?.renderer().getPixelRatio() ?? 1);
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
    setRotating(false);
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
      <div
        ref={mountRef}
        className="absolute inset-0"
        data-testid="globe-mount"
        onPointerEnter={() => {
          setPointerOver(true);
        }}
        onPointerLeave={() => {
          setPointerOver(false);
        }}
      />
      <canvas
        ref={labelCanvasRef}
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 size-full"
      />
      {callout && selected ? (
        <>
          <svg aria-hidden="true" className="pointer-events-none absolute inset-0 size-full">
            <line
              ref={calloutLineRef}
              className="invisible stroke-globe-selection"
              strokeWidth={1.5}
            />
          </svg>
          <div
            ref={calloutRef}
            className="pointer-events-none invisible absolute top-0 left-0 z-10"
          >
            {callout}
          </div>
        </>
      ) : null}
      {ready && !reducedMotion ? (
        <Button
          size="icon-sm"
          variant="outline"
          className="absolute right-2 bottom-2 bg-overlay/90"
          aria-label={rotating ? "Pause rotation" : "Resume rotation"}
          title={rotating ? "Pause rotation" : "Resume rotation"}
          onClick={() => {
            setRotating(!rotating);
          }}
        >
          {rotating ? <Pause aria-hidden="true" /> : <Play aria-hidden="true" />}
        </Button>
      ) : null}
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
