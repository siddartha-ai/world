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

const BASE_RADIUS = 0.35;

function severityAltitude(level: SeverityLevel): number {
  return 0.01 + SEVERITY_RANK[level] * 0.012;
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
 * category (the most common one for a cluster), height shows severity, and
 * a cluster's radius grows with the log of its size.
 */
export function buildMarkers(
  points: readonly EventPoint[],
  cellSize: number,
  colorOf: (category: string) => string,
): { markers: GlobeMarker[]; info: Map<string, MarkerInfo> } {
  const markers: GlobeMarker[] = [];
  const info = new Map<string, MarkerInfo>();
  for (const group of aggregate(points, cellSize)) {
    if (group.kind === "single") {
      const p = group.item;
      markers.push({
        id: p.id,
        lat: p.lat,
        lon: p.lon,
        color: colorOf(p.category),
        radius: BASE_RADIUS,
        altitude: severityAltitude(p.severity),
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
        radius: BASE_RADIUS * (1 + Math.log2(group.items.length) * 0.6),
        altitude: severityAltitude(severity),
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
