/*
 * Screen-space aggregation for the globe. Far out, nearby points merge into
 * one cluster marker per grid cell; zoomed in, every point is drawn. This
 * bounds the number of WebGL objects (and hover hit-tests) regardless of how
 * many events match, which matters more on integrated laptop GPUs than the
 * point count itself. See docs/frontend/globe.md.
 */

export interface Locatable {
  id: string;
  lat: number;
  lon: number;
}

export type Aggregate<T extends Locatable> =
  | { kind: "single"; id: string; lat: number; lon: number; item: T }
  | { kind: "cluster"; id: string; lat: number; lon: number; items: T[] };

/**
 * Grid cell size in degrees for a camera altitude (in globe radii, as
 * globe.gl reports it). 0 means "do not cluster".
 */
export function cellSizeForAltitude(altitude: number): number {
  if (altitude >= 2.2) return 8;
  if (altitude >= 1.4) return 4;
  if (altitude >= 0.8) return 2;
  if (altitude >= 0.4) return 1;
  return 0;
}

const DEG = Math.PI / 180;

/** Mean position on the sphere (correct across the antimeridian). */
export function sphericalMean(points: readonly { lat: number; lon: number }[]): {
  lat: number;
  lon: number;
} {
  let x = 0;
  let y = 0;
  let z = 0;
  for (const p of points) {
    const lat = p.lat * DEG;
    const lon = p.lon * DEG;
    x += Math.cos(lat) * Math.cos(lon);
    y += Math.cos(lat) * Math.sin(lon);
    z += Math.sin(lat);
  }
  const lon = Math.atan2(y, x) / DEG;
  const lat = Math.atan2(z, Math.hypot(x, y)) / DEG;
  return { lat, lon };
}

function cellKey(lat: number, lon: number, size: number): string {
  const row = Math.floor((lat + 90) / size);
  // Widen cells toward the poles so they cover similar ground distances.
  const rowCenter = -90 + (row + 0.5) * size;
  const width = Math.min(360, size / Math.max(Math.cos(rowCenter * DEG), 0.15));
  const col = Math.floor((lon + 180) / width);
  return `${String(row)}:${String(col)}`;
}

/**
 * Groups points into grid cells of `cellSize` degrees. A cell with one point
 * stays a single; a cell with several becomes a cluster at their mean
 * position. Output order is stable for a given input order.
 */
export function aggregate<T extends Locatable>(
  items: readonly T[],
  cellSize: number,
): Aggregate<T>[] {
  if (cellSize <= 0) {
    return items.map((item) => ({
      kind: "single",
      id: item.id,
      lat: item.lat,
      lon: item.lon,
      item,
    }));
  }
  const cells = new Map<string, T[]>();
  for (const item of items) {
    const key = cellKey(item.lat, item.lon, cellSize);
    const cell = cells.get(key);
    if (cell) cell.push(item);
    else cells.set(key, [item]);
  }
  const result: Aggregate<T>[] = [];
  for (const [key, members] of cells) {
    const [first] = members;
    if (!first) continue;
    if (members.length === 1) {
      result.push({ kind: "single", id: first.id, lat: first.lat, lon: first.lon, item: first });
    } else {
      const center = sphericalMean(members);
      result.push({
        kind: "cluster",
        id: `cluster:${String(cellSize)}:${key}`,
        ...center,
        items: members,
      });
    }
  }
  return result;
}
