import { Vector3 } from "three";
import { direction, GLOBE_RADIUS } from "./geometry";

/** Aurora values (0 to 100) per whole degree: rows from 90° S to 90° N, longitudes 0 to 359° E. */
export interface GlobeAurora {
  values: readonly number[];
}

export interface GlobeTrackPoint {
  /** ISO 8601. */
  at: string;
  lat: number;
  lon: number;
  altitude_km: number;
}

export interface GlobeCityWeather {
  lat: number;
  lon: number;
  /** Shown under the city's name. */
  text: string;
}

/** Live things drawn besides the events. Null or absent ones are not drawn. */
export interface GlobeLive {
  aurora?: GlobeAurora | null;
  /** The space station's path, in order of time. */
  station?: readonly GlobeTrackPoint[] | null;
  weather?: readonly GlobeCityWeather[] | null;
}

const EARTH_RADIUS_KM = 6371;

/** Where a track point is in the scene, at its true height. */
export function trackPosition(point: GlobeTrackPoint): Vector3 {
  return direction(point.lat, point.lon).multiplyScalar(
    GLOBE_RADIUS * (1 + point.altitude_km / EARTH_RADIUS_KM),
  );
}

/** The station's position at a moment on its track, or null outside it. */
export function stationAt(
  track: readonly GlobeTrackPoint[],
  now: number,
): { position: Vector3; altitudeKm: number } | null {
  const next = track.findIndex((point) => Date.parse(point.at) > now);
  const a = track[next - 1];
  const b = track[next];
  if (!a || !b) return null;
  const t = (now - Date.parse(a.at)) / (Date.parse(b.at) - Date.parse(a.at));
  const altitudeKm = a.altitude_km + (b.altitude_km - a.altitude_km) * t;
  const [from, to] = [trackPosition(a), trackPosition(b)];
  const height = from.length() + (to.length() - from.length()) * t;
  return { position: from.lerp(to, t).setLength(height), altitudeKm };
}

/** Whether the globe hides a point in the scene from the camera. */
export function hiddenByGlobe(point: Vector3, camera: Vector3): boolean {
  const ray = point.clone().sub(camera);
  const distance = ray.length();
  ray.divideScalar(distance);
  const closest = -camera.dot(ray);
  if (closest <= 0 || closest >= distance) return false;
  return camera.lengthSq() - closest * closest < GLOBE_RADIUS * GLOBE_RADIUS;
}
