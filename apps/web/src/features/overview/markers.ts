import { aggregate, type GlobeMarker } from "@/features/globe";
import type { PointFeature } from "@/features/events";
import { SEVERITY_RANK, type SeverityLevel } from "@/lib/severity";

/** A drawable event point, flattened from the API's GeoJSON feature. */
export interface EventPoint {
  id: string;
  lat: number;
  lon: number;
  title: string;
  category: string;
  severity: SeverityLevel;
  occurredAt: string;
  placeName: string | null;
}

/**
 * The parts of a point feature this module reads. openapi-fetch widens the
 * schema's `[lon, lat]` tuple to `number[]` in responses, so accept either.
 */
interface FeatureLike {
  id: string;
  geometry: { coordinates: readonly number[] };
  properties: PointFeature["properties"];
}

/**
 * Flatten API features into drawable points. Features whose coordinates are
 * not two finite numbers are skipped rather than drawn at a guessed spot.
 */
export function toEventPoints(features: readonly FeatureLike[]): EventPoint[] {
  const points: EventPoint[] = [];
  for (const f of features) {
    // GeoJSON order is [lon, lat] (RFC 7946).
    const lon = f.geometry.coordinates[0];
    const lat = f.geometry.coordinates[1];
    if (lon === undefined || lat === undefined) continue;
    if (!Number.isFinite(lon) || !Number.isFinite(lat)) continue;
    points.push({
      id: f.id,
      lon,
      lat,
      title: f.properties.title,
      category: f.properties.category,
      severity: f.properties.severity,
      occurredAt: f.properties.occurred_at,
      placeName: f.properties.place_name,
    });
  }
  return points;
}

/** What a globe marker stands for: one event, or a cluster of events. */
export type MarkerInfo =
  | { kind: "event"; point: EventPoint }
  | {
      kind: "cluster";
      points: EventPoint[];
      lat: number;
      lon: number;
      /** Category slug with the most events in the cluster. */
      dominantCategory: string;
      maxSeverity: SeverityLevel;
    };

const BASE_RADIUS = 0.55;
const RECENT_MS = 3_600_000;

function severityAltitude(level: SeverityLevel): number {
  return 0.04 + SEVERITY_RANK[level] * 0.055;
}

/** Zoomed in (smaller cells), markers cover less ground so neighbors stay apart. */
function zoomScale(cellSize: number): number {
  if (cellSize >= 4) return 1;
  if (cellSize >= 2) return 0.7;
  return cellSize >= 1 ? 0.45 : 0.25;
}

/** Ripples mark what is new or serious: the hour before `time`, or severe and extreme events. */
function pulses(point: EventPoint, time: number): boolean {
  if (SEVERITY_RANK[point.severity] >= SEVERITY_RANK.severe) return true;
  const age = time - Date.parse(point.occurredAt);
  return age >= 0 && age <= RECENT_MS;
}

function dominant(points: readonly EventPoint[]): string {
  const counts = new Map<string, number>();
  for (const p of points) counts.set(p.category, (counts.get(p.category) ?? 0) + 1);
  let best = points[0]?.category ?? "";
  let bestCount = 0;
  for (const [category, count] of counts) {
    if (count > bestCount || (count === bestCount && category < best)) {
      best = category;
      bestCount = count;
    }
  }
  return best;
}

function maxSeverity(points: readonly EventPoint[]): SeverityLevel {
  return points.reduce<SeverityLevel>(
    (max, p) => (SEVERITY_RANK[p.severity] > SEVERITY_RANK[max] ? p.severity : max),
    "unknown",
  );
}

/**
 * Globe markers for the points at a clustering cell size. Color shows the
 * category (the most common one for a cluster), beam height shows severity,
 * a cluster's radius grows with the log of its size, and ripples mark events
 * that are recent as of `time` (epoch ms) or severe.
 */
export function buildMarkers(
  points: readonly EventPoint[],
  cellSize: number,
  colorOf: (category: string) => string,
  time: number,
): { markers: GlobeMarker[]; info: Map<string, MarkerInfo> } {
  const markers: GlobeMarker[] = [];
  const info = new Map<string, MarkerInfo>();
  const base = BASE_RADIUS * zoomScale(cellSize);
  for (const group of aggregate(points, cellSize)) {
    if (group.kind === "single") {
      const p = group.item;
      markers.push({
        id: p.id,
        lat: p.lat,
        lon: p.lon,
        color: colorOf(p.category),
        radius: base,
        altitude: severityAltitude(p.severity),
        pulse: pulses(p, time),
      });
      info.set(p.id, { kind: "event", point: p });
    } else {
      const category = dominant(group.items);
      const severity = maxSeverity(group.items);
      markers.push({
        id: group.id,
        lat: group.lat,
        lon: group.lon,
        color: colorOf(category),
        radius: base * (1 + Math.log2(group.items.length) * 0.6),
        altitude: severityAltitude(severity),
        pulse: group.items.some((p) => pulses(p, time)),
      });
      info.set(group.id, {
        kind: "cluster",
        points: group.items,
        lat: group.lat,
        lon: group.lon,
        dominantCategory: category,
        maxSeverity: severity,
      });
    }
  }
  return { markers, info };
}

/** The marker that stands for an event: its own, or the cluster it is in. */
export function markerIdOf(info: ReadonlyMap<string, MarkerInfo>, eventId: string | null) {
  if (eventId === null || info.has(eventId)) return eventId;
  for (const [id, marker] of info) {
    if (marker.kind === "cluster" && marker.points.some((p) => p.id === eventId)) return id;
  }
  return null;
}
