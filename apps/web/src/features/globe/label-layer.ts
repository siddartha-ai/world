import { Vector3, type Camera } from "three";
import rawCities from "./assets/city-labels.json";
import rawCountries from "./assets/country-labels.json";
import { direction, facing, GLOBE_RADIUS, scenePointToScreen, toScreen } from "./geometry";
import { hiddenByGlobe, stationAt, type GlobeCityWeather, type GlobeTrackPoint } from "./live";

/*
 * Country and city names, drawn on a 2D canvas over the globe: crisp text at
 * any zoom, and a few dozen fillText calls instead of hundreds of moving
 * elements. Names that would overlap are left out, the most prominent first,
 * and fade in and out as the globe turns or zooms.
 */

export interface MapLabel {
  kind: "country" | "city";
  text: string;
  /** Unit vector of the place in scene space. */
  at: Vector3;
  /** Web-map zoom level from which the name is shown. */
  zoom: number;
}

export interface Box {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface LabelColors {
  label: string;
  labelHalo: string;
  track: string;
}

const DEG = Math.PI / 180;
/** A country gets its name once it is this many pixels from its middle to its nearest edge... */
const MIN_ROOM_PX = 14;
/** ...or whatever its size, from this zoom level. */
const ALL_COUNTRIES_ZOOM = 4.6;
/** Pixels per degree at zoom 0, where web maps show the world on 256 pixels. */
const ZOOM_0_PX = 256 / 360;
/** Names near the horizon would be squeezed over each other: fade them out. */
const HORIZON = 0.35;
const FADE_PER_FRAME = 0.12;
const PADDING_PX = 5;
const COUNTRY = { weight: 600, size: 13 };
const CITY = { weight: 500, size: 12 };
const WEATHER_FONT_PX = 11;
/** A city's weather belongs to the name this close to it (about 30 km). */
const SAME_PLACE = Math.cos(0.3 * DEG);
const DOT_PX = 2;
/** From the middle of a city's dot to its name. */
const DOT_GAP_PX = 6;

/** Every name, in order of priority: countries by size, then cities by prominence. */
export function mapLabels(): MapLabel[] {
  type Row = [string, number, number, number];
  return [
    ...(rawCountries as Row[]).map(([name, lat, lon, room]) => ({
      kind: "country" as const,
      text: name.toUpperCase(),
      at: direction(lat, lon),
      zoom: Math.min(ALL_COUNTRIES_ZOOM, Math.log2(MIN_ROOM_PX / room / ZOOM_0_PX)),
    })),
    ...(rawCities as Row[]).map(([name, lat, lon, zoom]) => ({
      kind: "city" as const,
      text: name,
      at: direction(lat, lon),
      zoom,
    })),
  ];
}

/** Screen areas already taken by names. */
export class Occupied {
  private readonly boxes: Box[] = [];

  /** Takes the area (given by its center) unless it overlaps one already taken. */
  take(box: Box): boolean {
    const free = this.boxes.every(
      (other) =>
        Math.abs(box.x - other.x) * 2 >= box.width + other.width + PADDING_PX * 2 ||
        Math.abs(box.y - other.y) * 2 >= box.height + other.height + PADDING_PX,
    );
    if (free) this.boxes.push(box);
    return free;
  }
}

export interface LabelLayer {
  setColors(colors: LabelColors): void;
  resize(width: number, height: number, pixelRatio: number): void;
  setWeather(weather: readonly GlobeCityWeather[] | null): void;
  setStation(track: readonly GlobeTrackPoint[] | null): void;
  /** When false, names appear and disappear at once instead of fading. */
  setMotion(moving: boolean): void;
  draw(camera: Camera): void;
}

/** Draws into `canvas`, or returns null where the browser has no 2D canvas. */
export function createLabelLayer(canvas: HTMLCanvasElement): LabelLayer | null {
  const context = canvas.getContext("2d");
  if (!context) return null;
  const family = getComputedStyle(canvas).fontFamily;
  const fonts = {
    country: `${String(COUNTRY.weight)} ${String(COUNTRY.size)}px ${family}`,
    weather: `400 ${String(WEATHER_FONT_PX)}px ${family}`,
    city: `${String(CITY.weight)} ${String(CITY.size)}px ${family}`,
  };
  // `width` is measured when first needed; `side` is where a city's name stands from its dot.
  const labels = mapLabels().map((label) => ({
    ...label,
    opacity: 0,
    width: 0,
    side: 1,
    weather: "",
  }));
  // The web font may arrive later than the globe.
  void document.fonts.ready.then(() => {
    for (const label of labels) label.width = 0;
  });

  let colors: LabelColors = { label: "white", labelHalo: "black", track: "white" };
  let track: readonly GlobeTrackPoint[] | null = null;
  let [width, height, moving] = [0, 0, true];

  /** The station, its name and height, where it is right now, kept clear of names. */
  const drawStation = (camera: Camera, occupied: Occupied) => {
    const station = track && stationAt(track, Date.now());
    if (!station || hiddenByGlobe(station.position, camera.position)) return;
    const { x, y } = scenePointToScreen(station.position, camera, width, height);
    const text = `Space station · ${String(Math.round(station.altitudeKm))} km`;
    context.font = fonts.city;
    const textWidth = context.measureText(text).width;
    // Beside the station, on the side where there is room.
    const left = x + 15 + textWidth > width ? x - 15 - textWidth : x + 15;
    occupied.take({ x: (x + left + textWidth / 2) / 2, y, width: textWidth + 32, height: 16 });
    context.fillStyle = colors.track;
    // Two solar panels either side of the modules.
    for (const [dx, dy, w, h] of [
      [-9, -4, 6, 8],
      [3, -4, 6, 8],
      [-3, -1, 6, 2],
      [-1.5, -5, 3, 10],
    ] as const) {
      context.strokeRect(x + dx, y + dy, w, h);
      context.fillRect(x + dx, y + dy, w, h);
    }
    context.strokeText(text, left, y);
    context.fillText(text, left, y);
    context.fillStyle = colors.label;
  };

  return {
    setStation(next) {
      track = next;
    },
    setWeather(next) {
      const places = (next ?? []).map((w) => ({ at: direction(w.lat, w.lon), text: w.text }));
      for (const label of labels) {
        const here =
          label.kind === "city" ? places.find((p) => p.at.dot(label.at) > SAME_PLACE) : undefined;
        if (label.weather !== (here?.text ?? "")) label.width = 0;
        label.weather = here?.text ?? "";
      }
    },
    setColors(next) {
      colors = next;
    },
    setMotion(next) {
      moving = next;
    },
    resize(nextWidth, nextHeight, pixelRatio) {
      [width, height] = [nextWidth, nextHeight];
      canvas.width = Math.round(width * pixelRatio);
      canvas.height = Math.round(height * pixelRatio);
      context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
    },
    draw(camera) {
      context.clearRect(0, 0, width, height);
      const altitude = camera.position.length() / GLOBE_RADIUS - 1;
      // Pixels per degree under the camera; projectionMatrix[5] is 1 / tan(fov / 2).
      const pxPerDegree = ((height / 2) * camera.projectionMatrix.elements[5] * DEG) / altitude;
      const zoom = Math.log2(pxPerDegree / ZOOM_0_PX);

      context.textBaseline = "middle";
      context.lineJoin = "round";
      context.lineWidth = 3;
      context.fillStyle = colors.label;
      context.strokeStyle = colors.labelHalo;
      const occupied = new Occupied();
      drawStation(camera, occupied);
      const step = moving ? FADE_PER_FRAME : 1;
      for (const label of labels) {
        const wanted = label.zoom <= zoom;
        if (!wanted && label.opacity === 0) continue;
        const front = facing(label.at, camera);
        if (front < HORIZON) {
          label.opacity = 0;
          continue;
        }
        const { x, y } = toScreen(label.at, camera, width, height);
        const country = label.kind === "country";
        context.font = fonts[label.kind];
        if (label.width === 0) {
          label.width = context.measureText(label.text).width;
          if (label.weather) {
            context.font = fonts.weather;
            label.width = Math.max(label.width, context.measureText(label.weather).width);
            context.font = fonts[label.kind];
          }
        }
        // The weather stands on a second line, so that name and dot stay side by side.
        const extra = label.weather ? WEATHER_FONT_PX + 3 : 0;
        const boxAt = (side: number): Box => ({
          // A city's box covers its dot too.
          x: country ? x : x + (side * (label.width + DOT_GAP_PX - DOT_PX)) / 2,
          y: y + extra / 2,
          width: country ? label.width : label.width + DOT_GAP_PX + DOT_PX,
          height: (country ? COUNTRY.size : CITY.size) + extra,
        });
        let fits = wanted && occupied.take(boxAt(label.side));
        // A name only changes sides while it is invisible, so it never jumps.
        if (!fits && wanted && !country && label.opacity === 0) {
          label.side = -label.side;
          fits = occupied.take(boxAt(label.side));
        }
        label.opacity = Math.max(0, Math.min(1, label.opacity + (fits ? step : -step)));
        if (label.opacity === 0) continue;

        context.globalAlpha = label.opacity * Math.min(1, (front - HORIZON) / 0.2);
        let left = x - label.width / 2;
        if (!country) left = label.side > 0 ? x + DOT_GAP_PX : x - DOT_GAP_PX - label.width;
        context.strokeText(label.text, left, y);
        context.fillText(label.text, left, y);
        if (label.weather) {
          context.font = fonts.weather;
          const under = y + (CITY.size + WEATHER_FONT_PX) / 2 + 3;
          context.strokeText(label.weather, left, under);
          context.fillText(label.weather, left, under);
        }
        if (!country) {
          context.beginPath();
          context.arc(x, y, DOT_PX, 0, Math.PI * 2);
          context.stroke();
          context.fill();
        }
      }
      context.globalAlpha = 1;
    },
  };
}
