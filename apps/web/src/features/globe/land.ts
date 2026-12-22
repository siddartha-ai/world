import { geoEquirectangular, geoPath, type GeoPermissibleObjects } from "d3-geo";

/*
 * Turns the Natural Earth land outline into what the globe draws: a mask (for
 * the land fill and the coastal glow) and a field of evenly spaced dots.
 */

/** An equirectangular grid of 0 (sea) to 255 (land), north up, from 180° W. */
export interface LandMask {
  width: number;
  height: number;
  data: Uint8Array;
}

const DEG = Math.PI / 180;

/** Rasterizes `land`, or returns null where the browser has no 2D canvas. */
export function rasterizeLand(land: GeoPermissibleObjects, width: number): LandMask | null {
  const height = width / 2;
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext("2d", { willReadFrequently: true });
  if (!context) return null;
  const projection = geoEquirectangular()
    .scale(width / (2 * Math.PI))
    .translate([width / 2, height / 2])
    .precision(0.1);
  context.fillStyle = "white";
  context.beginPath();
  geoPath(projection, context)(land);
  context.fill();
  const rgba = context.getImageData(0, 0, width, height).data;
  const data = new Uint8Array(width * height);
  for (let i = 0; i < data.length; i += 1) data[i] = rgba[i * 4 + 3] ?? 0;
  return { width, height, data };
}

/** Whether a place is on land in the mask. */
export function isLand(mask: LandMask, lat: number, lon: number): boolean {
  const x = Math.min(mask.width - 1, Math.floor(((lon + 180) / 360) * mask.width));
  const y = Math.min(mask.height - 1, Math.floor(((90 - lat) / 180) * mask.height));
  return (mask.data[y * mask.width + x] ?? 0) > 127;
}

/**
 * Dots `step` degrees apart in rows of latitude, on land only. Rows hold fewer
 * dots toward the poles so the spacing on the ground stays even.
 */
export function landDots(mask: LandMask, step: number): { lat: number; lon: number }[] {
  const dots: { lat: number; lon: number }[] = [];
  for (let lat = -90 + step / 2; lat < 90; lat += step) {
    const count = Math.max(1, Math.round((360 * Math.cos(lat * DEG)) / step));
    for (let i = 0; i < count; i += 1) {
      const lon = -180 + ((i + 0.5) * 360) / count;
      if (isLand(mask, lat, lon)) dots.push({ lat, lon });
    }
  }
  return dots;
}

/** Box blur, wrapping at the date line: run on a small mask for a soft coast. */
export function blurMask(mask: LandMask, radius: number): LandMask {
  const { width, height, data } = mask;
  const size = radius * 2 + 1;
  const rows = new Float32Array(data.length);
  const out = new Uint8Array(data.length);
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      let sum = 0;
      for (let d = -radius; d <= radius; d += 1) {
        sum += data[y * width + ((x + d + width) % width)] ?? 0;
      }
      rows[y * width + x] = sum / size;
    }
  }
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      let sum = 0;
      for (let d = -radius; d <= radius; d += 1) {
        sum += rows[Math.min(height - 1, Math.max(0, y + d)) * width + x] ?? 0;
      }
      out[y * width + x] = sum / size;
    }
  }
  return { width, height, data: out };
}
