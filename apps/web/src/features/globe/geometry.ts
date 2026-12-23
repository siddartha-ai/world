import { Vector3, type Camera } from "three";

/** globe.gl's fixed sphere radius in scene units. */
export const GLOBE_RADIUS = 100;
const DEG = Math.PI / 180;
const scratch = new Vector3();

/** Scene direction of a place, in globe.gl's axes (y north, z at 0° E). */
export function direction(lat: number, lon: number): Vector3 {
  const cos = Math.cos(lat * DEG);
  return new Vector3(cos * Math.sin(lon * DEG), Math.sin(lat * DEG), cos * Math.cos(lon * DEG));
}

/** How squarely the ground at `at` (a unit vector) faces the camera: 1 below it, 0 at the horizon. */
export function facing(at: Vector3, camera: Camera): number {
  return scratch.copy(at).multiplyScalar(-GLOBE_RADIUS).add(camera.position).normalize().dot(at);
}

/** Where the ground at `at` appears in a view of the given size, in pixels from its top left. */
export function toScreen(at: Vector3, camera: Camera, width: number, height: number) {
  return scenePointToScreen(scratch.copy(at).multiplyScalar(GLOBE_RADIUS), camera, width, height);
}

/** Where any point of the scene appears. */
export function scenePointToScreen(point: Vector3, camera: Camera, width: number, height: number) {
  scratch.copy(point).project(camera);
  return { x: ((scratch.x + 1) / 2) * width, y: ((1 - scratch.y) / 2) * height };
}
