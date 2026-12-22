import { SEVERITY_RANK, type SeverityLevel } from "@/lib/severity";

/*
 * Grid clustering for the simplified globe: events are grouped into fixed
 * latitude/longitude cells so a phone draws a few hundred circles at most,
 * however many points the API returns. Pure.
 */

export interface MapPoint {
  id: string;
  lat: number;
  lon: number;
  title: string;
  category: string;
  severity: SeverityLevel;
  occurredAt: string;
  placeName: string | null;
}

export interface Cluster {
  key: string;
  lat: number;
  lon: number;
  points: MapPoint[];
  severity: SeverityLevel;
  /** The most frequent place name among the points, if any has one. */
  label: string | null;
}

export const CELL_DEGREES = 6;

export function clusterPoints(points: readonly MapPoint[], cell = CELL_DEGREES): Cluster[] {
  const cells = new Map<string, MapPoint[]>();
  for (const point of points) {
    const key = `${String(Math.floor((point.lat + 90) / cell))}:${String(Math.floor((point.lon + 180) / cell))}`;
    const bucket = cells.get(key);
    if (bucket) bucket.push(point);
    else cells.set(key, [point]);
  }
  const clusters: Cluster[] = [];
  for (const [key, members] of cells) {
    const sorted = [...members].sort((a, b) => b.occurredAt.localeCompare(a.occurredAt));
    clusters.push({
      key,
      lat: mean(members.map((p) => p.lat)),
      lon: meanLongitude(members.map((p) => p.lon)),
      points: sorted,
      severity: members.reduce<SeverityLevel>(
        (worst, p) => (SEVERITY_RANK[p.severity] > SEVERITY_RANK[worst] ? p.severity : worst),
        "unknown",
      ),
      label: mostFrequent(members.map((p) => p.placeName)),
    });
  }
  return clusters.sort((a, b) => b.points.length - a.points.length);
}

function mean(values: number[]): number {
  return values.reduce((sum, v) => sum + v, 0) / values.length;
}

/** Circular mean, so a cell's points near ±180° don't average to 0°. */
function meanLongitude(values: number[]): number {
  const toRad = Math.PI / 180;
  const x = mean(values.map((v) => Math.cos(v * toRad)));
  const y = mean(values.map((v) => Math.sin(v * toRad)));
  return Math.atan2(y, x) / toRad;
}

function mostFrequent(values: (string | null)[]): string | null {
  const counts = new Map<string, number>();
  let best: string | null = null;
  let bestCount = 0;
  for (const value of values) {
    if (!value) continue;
    const count = (counts.get(value) ?? 0) + 1;
    counts.set(value, count);
    if (count > bestCount) {
      best = value;
      bestCount = count;
    }
  }
  return best;
}

/** Keeps a rotation's latitude on the globe (the poles are as far as it tips). */
export function clampLatitude(lat: number): number {
  return Math.max(-80, Math.min(80, lat));
}

/** Wraps a longitude into [-180, 180). */
export function wrapLongitude(lon: number): number {
  return ((((lon + 180) % 360) + 360) % 360) - 180;
}

/** Accessible name of a cluster: its size and, if known, where it is. */
export function clusterName(cluster: Cluster): string {
  const count = cluster.points.length;
  const where = cluster.label ? ` near ${cluster.label}` : "";
  return `${String(count)} ${count === 1 ? "event" : "events"}${where}`;
}
