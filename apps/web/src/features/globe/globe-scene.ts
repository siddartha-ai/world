import {
  AdditiveBlending,
  BackSide,
  BufferAttribute,
  BufferGeometry,
  Color,
  CustomBlending,
  DataTexture,
  DoubleSide,
  Group,
  InstancedBufferAttribute,
  InstancedBufferGeometry,
  LinearFilter,
  LinearSRGBColorSpace,
  Line,
  LineSegments,
  Mesh,
  OneFactor,
  OneMinusSrcAlphaFactor,
  PlaneGeometry,
  Points,
  RedFormat,
  RepeatWrapping,
  ShaderMaterial,
  SphereGeometry,
  TextureLoader,
  Vector3,
  type Camera,
  type IUniform,
  type Object3D,
  type Texture,
} from "three";
import type { GeoGeometryObjects } from "d3-geo";
import dayUrl from "./assets/earth-day.jpg";
import nightUrl from "./assets/earth-night.jpg";
import { direction, GLOBE_RADIUS as RADIUS } from "./geometry";
import type { GlobeColors, GlobeMarker } from "./globe-view";
import { trackPosition, type GlobeAurora, type GlobeTrackPoint } from "./live";
import { subsolarPoint } from "./sun";

/*
 * Everything the globe draws besides globe.gl's own (invisible) pick targets:
 * the Earth from NASA's day and night imagery, borders, atmosphere, stars and
 * the glowing markers. Each layer is one draw call. See docs/frontend/globe.md.
 *
 * Shaders work in display (sRGB) values and write them to the screen as they
 * are, so a token looks the same here as it does in CSS.
 */

const DEG = Math.PI / 180;
/** Longest straight border piece; longer ones would cut below the surface. */
const BORDER_STEP_DEG = 2;
const STAR_COUNT = 1400;
const GROW_MS = 500;
const SELECTED_SCALE = 2.6;

const SUN_GLSL = /* glsl */ `
  uniform vec3 uSun;
  // 0 at night, 1 in daylight, with a twilight between 12 degrees below and 8 above the horizon.
  float daylight(vec3 dir) { return smoothstep(-0.21, 0.14, dot(dir, uSun)); }
`;

const SPHERE_VERTEX = /* glsl */ `
  varying vec3 vDir;
  varying vec3 vView;
  varying vec2 vUv;
  void main() {
    vUv = uv;
    vec4 world = modelMatrix * vec4(position, 1.0);
    vDir = normalize(world.xyz);
    vView = cameraPosition - world.xyz;
    gl_Position = projectionMatrix * viewMatrix * world;
  }
`;

const SPHERE_FRAGMENT = /* glsl */ `
  uniform sampler2D uDay;
  uniform sampler2D uNight;
  // 0 until the images have loaded, then 1.
  uniform float uDayReady;
  uniform float uNightReady;
  uniform vec3 uSea;
  uniform vec3 uGlow;
  varying vec3 vDir;
  varying vec3 vView;
  varying vec2 vUv;
  ${SUN_GLSL}
  void main() {
    vec3 dir = normalize(vDir);
    vec3 view = normalize(vView);
    float height = dot(dir, uSun);
    float day = daylight(dir);
    vec3 ground = mix(uSea, texture2D(uDay, vUv).rgb, uDayReady);
    // Water is the only thing on the day image much bluer than it is red.
    float water = smoothstep(0.03, 0.12, ground.b - ground.r);
    // The image is dark by design; lift it to what a camera would expose for, and calm the sea.
    vec3 lit = pow(ground, vec3(0.82)) * (0.72 + 0.5 * max(height, 0.0));
    lit = mix(lit, lit * 0.55 + vec3(0.07, 0.13, 0.18), water);
    float glint = pow(max(dot(reflect(-uSun, dir), view), 0.0), 24.0);
    lit += vec3(1.0, 0.93, 0.8) * glint * water * 0.12;
    // Low sun reddens the light along the edge of the night.
    lit *= mix(vec3(1.15, 0.8, 0.62), vec3(1.0), smoothstep(0.0, 0.3, height));
    // By night: the ground in dim, nearly gray moonlight, and the lights of cities.
    // On NASA's night image only the lights have much red in them.
    float lamp = smoothstep(0.13, 0.42, texture2D(uNight, vUv).r) * uNightReady;
    vec3 gray = vec3(dot(ground, vec3(0.3, 0.6, 0.1)));
    vec3 dark = mix(gray, ground, 0.3) * vec3(0.24, 0.23, 0.29) + uSea * 0.12;
    vec3 color = mix(dark + vec3(1.0, 0.86, 0.62) * lamp, lit, day);
    // Air: a thin haze that thickens toward the edge of the disc.
    float haze = pow(1.0 - clamp(dot(dir, view), 0.0, 1.0), 3.5);
    color = mix(color, uGlow, haze * mix(0.15, 0.6, day));
    gl_FragColor = vec4(color, 1.0);
  }
`;

const AIR_FRAGMENT = /* glsl */ `
  uniform vec3 uGlow;
  varying vec3 vDir;
  varying vec3 vView;
  ${SUN_GLSL}
  void main() {
    // Seen from outside, the shell's far side: 0 at its edge, growing toward the planet.
    float depth = clamp(-dot(normalize(vDir), normalize(vView)), 0.0, 1.0);
    float glow = pow(smoothstep(0.0, 0.28, depth), 2.0);
    float strength = glow * mix(0.15, 0.7, daylight(normalize(vDir)));
    gl_FragColor = vec4(uGlow * strength, strength * 0.35);
  }
`;

const BORDER_VERTEX = /* glsl */ `
  varying float vFacing;
  void main() {
    vFacing = dot(normalize(cameraPosition - position), normalize(position));
    gl_Position = projectionMatrix * viewMatrix * vec4(position, 1.0);
  }
`;

const BORDER_FRAGMENT = /* glsl */ `
  uniform vec3 uBorder;
  varying float vFacing;
  // Lines bunch up toward the horizon: fade them out there.
  void main() { gl_FragColor = vec4(uBorder, 0.5 * smoothstep(0.02, 0.4, vFacing)); }
`;

/** The aurora forecast, on a shell just above the ground. */
const AURORA_FRAGMENT = /* glsl */ `
  uniform sampler2D uAurora;
  uniform vec3 uAuroraColor;
  uniform vec3 uAuroraStrong;
  varying vec3 vDir;
  ${SUN_GLSL}
  void main() {
    vec3 dir = normalize(vDir);
    // One texel per whole degree, from 0 E and 90 S.
    vec2 degrees = vec2(atan(dir.x, dir.z), asin(clamp(dir.y, -1.0, 1.0))) * ${(1 / DEG).toFixed(6)};
    float value = texture2D(uAurora, vec2((degrees.x + 0.5) / 360.0, (degrees.y + 90.5) / 181.0)).r * 2.55;
    // Nobody sees an aurora in daylight: show the forecast there only faintly.
    float alpha = smoothstep(0.02, 0.4, value) * mix(0.7, 0.2, daylight(dir));
    gl_FragColor = vec4(mix(uAuroraColor, uAuroraStrong, smoothstep(0.35, 0.9, value)) * alpha, alpha * 0.5);
  }
`;

/** The space station's path: solid where it has been, dashed where it is going. */
const TRACK_VERTEX = /* glsl */ `
  attribute float aMinutes;
  varying float vMinutes;
  void main() {
    vMinutes = aMinutes;
    gl_Position = projectionMatrix * viewMatrix * vec4(position, 1.0);
  }
`;

const TRACK_FRAGMENT = /* glsl */ `
  uniform vec3 uTrack;
  uniform float uNow;
  varying float vMinutes;
  void main() {
    bool ahead = vMinutes > uNow;
    if (ahead && fract(vMinutes / 2.0) > 0.55) discard;
    gl_FragColor = vec4(uTrack, ahead ? 0.8 : 0.45);
  }
`;

const STAR_VERTEX = /* glsl */ `
  attribute float aSize;
  uniform float uRatio;
  varying float vAlpha;
  void main() {
    vAlpha = aSize;
    gl_PointSize = (0.8 + aSize * 1.6) * uRatio;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const STAR_FRAGMENT = /* glsl */ `
  uniform vec3 uStar;
  varying float vAlpha;
  void main() {
    float d = length(gl_PointCoord - 0.5);
    gl_FragColor = vec4(uStar, (1.0 - smoothstep(0.2, 0.5, d)) * (0.12 + 0.6 * vAlpha * vAlpha));
  }
`;

/** Attributes and helpers shared by both marker layers. */
const MARKER_GLSL = /* glsl */ `
  attribute vec3 aDir;
  attribute vec3 aColor;
  // x: radius, y: beam height (scene units), z: when it appeared (ms), w: 1 pulses, 2 selected, 3 both.
  attribute vec4 aShape;
  uniform float uTime;
  uniform float uMotion;
  varying vec3 vColor;
  varying vec2 vAt;
  float grown() {
    float t = clamp((uTime - aShape.z) / ${GROW_MS.toFixed(1)}, 0.0, 1.0);
    return mix(1.0, 1.0 - pow(1.0 - t, 3.0), uMotion);
  }
`;

const GROUND_VERTEX = /* glsl */ `
  #define SELECTED_SCALE ${SELECTED_SCALE.toFixed(1)}
  ${MARKER_GLSL}
  varying float vPulse;
  varying float vSelected;
  void main() {
    vColor = aColor;
    vAt = position.xy * 2.0;
    vSelected = step(1.5, aShape.w);
    vPulse = mod(aShape.w, 2.0);
    vec3 east = normalize(cross(vec3(0.0, 1.0, 0.0), aDir));
    vec3 north = cross(aDir, east);
    // The selected marker's rings reach further out than the ripples.
    float size = aShape.x * 10.0 * grown() * mix(1.0, SELECTED_SCALE, vSelected);
    vec3 at = aDir * ${(RADIUS * 1.004).toFixed(2)} + (east * position.x + north * position.y) * size;
    gl_Position = projectionMatrix * viewMatrix * vec4(at, 1.0);
  }
`;

/** The core, its halo, ripples for pulsing markers and three wide rings around the selected one. */
const GROUND_FRAGMENT = /* glsl */ `
  #define SELECTED_SCALE ${SELECTED_SCALE.toFixed(1)}
  uniform float uTime;
  uniform float uMotion;
  uniform vec3 uSelection;
  varying vec3 vColor;
  varying vec2 vAt;
  varying float vPulse;
  varying float vSelected;
  float ring(float d, float at, float width) { return 1.0 - smoothstep(0.0, width, abs(d - at)); }
  void main() {
    float out1 = length(vAt);
    if (out1 > 1.0) discard;
    // 1.0 is five marker radii out; the selected marker's quad is larger.
    float d = out1 * mix(1.0, SELECTED_SCALE, vSelected);
    float edge = fwidth(d);
    float core = 1.0 - smoothstep(0.2 - edge, 0.2 + edge, d);
    float halo = pow(max(1.0 - d, 0.0), 2.5) * 0.55;
    float ripple = 0.0;
    if (vPulse > 0.5 && vSelected < 0.5) {
      float t = uTime / 2400.0;
      float a = fract(t);
      float b = fract(t + 0.5);
      float moving = ring(d, 0.2 + a * 0.75, 0.05) * (1.0 - a) + ring(d, 0.2 + b * 0.75, 0.05) * (1.0 - b);
      float still = ring(d, 0.5, 0.05) * 0.8 + ring(d, 0.8, 0.05) * 0.4;
      ripple = mix(still, moving, uMotion);
    }
    // A pale rim keeps the core readable on every color of ground.
    float rim = ring(d, 0.2, 0.035 + edge) * 0.8;
    float hot = core * (1.0 - smoothstep(0.0, 0.14, d)) * 0.55;
    float solid = max(core, rim);
    float alpha = max(solid, max(halo, ripple));
    vec3 color = vColor;
    if (vSelected > 0.5) {
      float rings = 0.0;
      for (int i = 0; i < 3; i++) {
        float t = mix(float(i) / 3.0 + 0.25, fract(uTime / 4200.0 + float(i) / 3.0), uMotion);
        float fade = smoothstep(0.0, 0.12, t) * (1.0 - t * t);
        rings = max(rings, ring(out1, 0.12 + t * 0.84, 0.014 + fwidth(out1)) * fade);
      }
      color = mix(uSelection, color, step(d, 0.3));
      alpha = max(alpha, rings);
      // Rings cover the ground instead of adding light, to keep their color on bright land.
      solid = max(solid, rings);
    }
    gl_FragColor = vec4(mix(color, vec3(1.0), max(hot, rim)) * alpha, alpha * max(solid, 0.35));
  }
`;

/** A strip that stands on the marker and turns around its own axis to face the camera. */
const BEAM_VERTEX = /* glsl */ `
  ${MARKER_GLSL}
  void main() {
    vColor = aColor;
    vAt = vec2(position.x * 2.0, position.y + 0.5);
    vec3 base = aDir * ${(RADIUS * 1.004).toFixed(2)};
    vec3 side = normalize(cross(aDir, cameraPosition - base));
    vec3 at = base + side * position.x * aShape.x * 2.4 + aDir * vAt.y * aShape.y * grown();
    gl_Position = projectionMatrix * viewMatrix * vec4(at, 1.0);
  }
`;

const BEAM_FRAGMENT = /* glsl */ `
  varying vec3 vColor;
  varying vec2 vAt;
  void main() {
    float across = abs(vAt.x);
    float alpha = ((1.0 - smoothstep(0.0, 0.35, across)) * 0.9 + (1.0 - across) * 0.3) * pow(1.0 - vAt.y, 1.3);
    gl_FragColor = vec4(vColor * alpha, alpha * 0.4);
  }
`;

/** Premultiplied output with a low alpha: glows add light to what is behind them. */
const GLOW = {
  transparent: true,
  depthWrite: false,
  blending: CustomBlending,
  blendSrc: OneFactor,
  blendDst: OneMinusSrcAlphaFactor,
} as const;

/** Border lines as short segments that follow the sphere. */
function borderPositions(borders: GeoGeometryObjects): Float32Array {
  const out: number[] = [];
  const lines = borders.type === "MultiLineString" ? borders.coordinates : [];
  const push = (lon: number, lat: number) => {
    const p = direction(lat, lon).multiplyScalar(RADIUS * 1.0025);
    out.push(p.x, p.y, p.z);
  };
  for (const line of lines) {
    for (let i = 1; i < line.length; i += 1) {
      const [lonA = 0, latA = 0] = line[i - 1] ?? [];
      const [lonB = 0, latB = 0] = line[i] ?? [];
      // The short way round, also across the date line.
      const dLon = ((((lonB - lonA + 180) % 360) + 360) % 360) - 180;
      const dLat = latB - latA;
      const steps = Math.max(
        1,
        Math.ceil(Math.max(Math.abs(dLon), Math.abs(dLat)) / BORDER_STEP_DEG),
      );
      for (let s = 0; s < steps; s += 1) {
        push(lonA + (dLon * s) / steps, latA + (dLat * s) / steps);
        push(lonA + (dLon * (s + 1)) / steps, latA + (dLat * (s + 1)) / steps);
      }
    }
  }
  return new Float32Array(out);
}

/** A fixed, decorative star field (not a star catalogue), the same on every visit. */
function starGeometry(): BufferGeometry {
  let seed = 7;
  const random = () => {
    seed = (seed * 16807) % 2147483647;
    return seed / 2147483647;
  };
  const positions = new Float32Array(STAR_COUNT * 3);
  const sizes = new Float32Array(STAR_COUNT);
  for (let i = 0; i < STAR_COUNT; i += 1) {
    const lat = Math.asin(random() * 2 - 1) / DEG;
    direction(lat, random() * 360)
      .multiplyScalar(RADIUS * 90)
      .toArray(positions, i * 3);
    sizes[i] = random() ** 3;
  }
  const geometry = new BufferGeometry();
  geometry.setAttribute("position", new BufferAttribute(positions, 3));
  geometry.setAttribute("aSize", new BufferAttribute(sizes, 1));
  return geometry;
}

function instanced(base: BufferGeometry): InstancedBufferGeometry {
  const geometry = new InstancedBufferGeometry();
  // Copies: disposing one layer's geometry must not free buffers another still uses.
  geometry.setIndex(base.index?.clone() ?? null);
  geometry.setAttribute("position", base.getAttribute("position").clone());
  return geometry;
}

export interface GlobeScene {
  /** Material for globe.gl's sphere. */
  sphere: ShaderMaterial;
  /** Everything else; add it to the globe's scene. */
  layers: Group;
  setColors(colors: GlobeColors): void;
  /** Light the globe as the sun does at this moment (epoch milliseconds). */
  setTime(time: number): void;
  setMotion(moving: boolean): void;
  setAurora(aurora: GlobeAurora | null): void;
  setStation(track: readonly GlobeTrackPoint[] | null): void;
  setMarkers(markers: readonly GlobeMarker[], selectedId: string | null): void;
  dispose(): void;
}

export interface GlobeSceneOptions {
  borders: GeoGeometryObjects;
  pixelRatio: number;
  /** Runs once per drawn frame. */
  onFrame?: (camera: Camera) => void;
}

export function createGlobeScene({ borders, pixelRatio, onFrame }: GlobeSceneOptions): GlobeScene {
  // Shared by reference: setting a value here updates every layer that uses it.
  const color = () => ({ value: new Color() });
  const u = {
    uSun: { value: new Vector3(0, 0, 1) },
    uTime: { value: 0 },
    uMotion: { value: 1 },
    uRatio: { value: pixelRatio },
    uDayReady: { value: 0 },
    uNightReady: { value: 0 },
    uSea: color(),
    uBorder: color(),
    uGlow: color(),
    uStar: color(),
    uSelection: color(),
    uAuroraColor: color(),
    uAuroraStrong: color(),
    uTrack: color(),
    uNow: { value: 0 },
  };
  const loader = new TextureLoader();
  /** Until it loads, and if it never does, the globe is a plain sea-colored sphere. */
  function image(url: string, ready: { value: number }): Texture {
    const texture = loader.load(url, () => {
      ready.value = 1;
    });
    // Sharper toward the edge of the disc; the renderer lowers it to what the GPU supports.
    texture.anisotropy = 8;
    return texture;
  }
  const day = image(dayUrl, u.uDayReady);
  const night = image(nightUrl, u.uNightReady);
  const auroraMap = new DataTexture(new Uint8Array(360 * 181), 360, 181, RedFormat);
  auroraMap.magFilter = auroraMap.minFilter = LinearFilter;
  auroraMap.wrapS = RepeatWrapping;
  auroraMap.unpackAlignment = 1;
  const uniforms: Record<string, IUniform> = {
    ...u,
    uDay: { value: day },
    uNight: { value: night },
    uAurora: { value: auroraMap },
  };

  const layers = new Group();
  const owned: { dispose(): void }[] = [day, night, auroraMap];
  // Orders are negative so that globe.gl's pick targets (order 0), which write depth, come last.
  function add<T extends Object3D & { geometry: BufferGeometry; material: ShaderMaterial }>(
    object: T,
    order: number,
  ): T {
    object.renderOrder = order;
    object.frustumCulled = false;
    // Hover and click go to globe.gl's markers; never test these thousands of shapes.
    object.raycast = () => undefined;
    owned.push(object.geometry, object.material);
    layers.add(object);
    return object;
  }

  const sphere = new ShaderMaterial({
    uniforms,
    vertexShader: SPHERE_VERTEX,
    fragmentShader: SPHERE_FRAGMENT,
  });
  owned.push(sphere);

  const stars = add(
    new Points(
      starGeometry(),
      new ShaderMaterial({
        uniforms,
        vertexShader: STAR_VERTEX,
        fragmentShader: STAR_FRAGMENT,
        transparent: true,
        depthWrite: false,
        blending: AdditiveBlending,
      }),
    ),
    -5,
  );
  stars.onBeforeRender = (_renderer, _scene, camera) => {
    onFrame?.(camera);
  };
  add(
    new Mesh(
      new SphereGeometry(RADIUS * 1.04, 128, 64),
      new ShaderMaterial({
        uniforms,
        vertexShader: SPHERE_VERTEX,
        fragmentShader: AIR_FRAGMENT,
        side: BackSide,
        ...GLOW,
      }),
    ),
    -4,
  );

  const borderGeometry = new BufferGeometry();
  borderGeometry.setAttribute("position", new BufferAttribute(borderPositions(borders), 3));
  add(
    new LineSegments(
      borderGeometry,
      new ShaderMaterial({
        uniforms,
        vertexShader: BORDER_VERTEX,
        fragmentShader: BORDER_FRAGMENT,
        transparent: true,
        depthWrite: false,
      }),
    ),
    -3,
  );

  const aurora = add(
    new Mesh(
      new SphereGeometry(RADIUS * 1.015, 128, 64),
      new ShaderMaterial({
        uniforms,
        vertexShader: SPHERE_VERTEX,
        fragmentShader: AURORA_FRAGMENT,
        ...GLOW,
      }),
    ),
    -2.6,
  );
  const track = add(
    new Line(
      new BufferGeometry(),
      new ShaderMaterial({
        uniforms,
        vertexShader: TRACK_VERTEX,
        fragmentShader: TRACK_FRAGMENT,
        transparent: true,
        depthWrite: false,
      }),
    ),
    -2.5,
  );
  aurora.visible = false;
  track.visible = false;
  let trackStart = 0;
  track.onBeforeRender = () => {
    u.uNow.value = (Date.now() - trackStart) / 60_000;
  };

  const quad = new PlaneGeometry(1, 1);
  const ground = add(
    new Mesh(
      instanced(quad),
      new ShaderMaterial({
        uniforms,
        vertexShader: GROUND_VERTEX,
        fragmentShader: GROUND_FRAGMENT,
        ...GLOW,
      }),
    ),
    -2,
  );
  const beams = add(
    new Mesh(
      instanced(quad),
      new ShaderMaterial({
        uniforms,
        vertexShader: BEAM_VERTEX,
        fragmentShader: BEAM_FRAGMENT,
        side: DoubleSide,
        ...GLOW,
      }),
    ),
    -1,
  );
  ground.onBeforeRender = () => {
    u.uTime.value = performance.now() - started;
  };

  // Shader floats are 32-bit: count from now, not from the epoch.
  const started = performance.now();
  let bornAt = new Map<string, number>();

  ground.visible = false;
  beams.visible = false;

  return {
    sphere,
    layers,
    setColors(colors) {
      // Keep the token's own sRGB numbers (see the note at the top of this file).
      const set = (uniform: { value: Color }, value: string) =>
        uniform.value.setStyle(value, LinearSRGBColorSpace);
      set(u.uSea, colors.sea);
      set(u.uBorder, colors.border);
      set(u.uGlow, colors.atmosphere);
      set(u.uStar, colors.star);
      set(u.uSelection, colors.selection);
      set(u.uAuroraColor, colors.aurora);
      set(u.uAuroraStrong, colors.auroraStrong);
      set(u.uTrack, colors.track);
    },
    setTime(time) {
      const sun = subsolarPoint(time);
      u.uSun.value.copy(direction(sun.lat, sun.lon));
    },
    setMotion(moving) {
      u.uMotion.value = moving ? 1 : 0;
    },
    setAurora(next) {
      aurora.visible = next !== null;
      if (!next) return;
      (auroraMap.image.data as Uint8Array).set(next.values);
      auroraMap.needsUpdate = true;
    },
    setStation(points) {
      track.visible = points !== null && points.length > 1;
      if (!points || !track.visible) return;
      trackStart = Date.parse(points[0]?.at ?? "");
      const positions = new Float32Array(points.length * 3);
      const minutes = new Float32Array(points.length);
      points.forEach((point, i) => {
        trackPosition(point).toArray(positions, i * 3);
        minutes[i] = (Date.parse(point.at) - trackStart) / 60_000;
      });
      track.geometry.dispose();
      track.geometry = new BufferGeometry();
      track.geometry.setAttribute("position", new BufferAttribute(positions, 3));
      track.geometry.setAttribute("aMinutes", new BufferAttribute(minutes, 1));
    },
    setMarkers(markers, selectedId) {
      const now = performance.now() - started;
      const directions = new Float32Array(markers.length * 3);
      const colors = new Float32Array(markers.length * 3);
      const shapes = new Float32Array(markers.length * 4);
      const born = new Map<string, number>();
      const parsed = new Color();
      markers.forEach((marker, i) => {
        const since = bornAt.get(marker.id) ?? now;
        born.set(marker.id, since);
        direction(marker.lat, marker.lon).toArray(directions, i * 3);
        parsed.setStyle(marker.color, LinearSRGBColorSpace).toArray(colors, i * 3);
        shapes[i * 4] = marker.radius * DEG * RADIUS;
        shapes[i * 4 + 1] = marker.altitude * RADIUS;
        shapes[i * 4 + 2] = since;
        shapes[i * 4 + 3] = (marker.pulse ? 1 : 0) + (marker.id === selectedId ? 2 : 0);
      });
      bornAt = born;
      for (const mesh of [ground, beams]) {
        const old = mesh.geometry;
        const next = instanced(quad);
        next.setAttribute("aDir", new InstancedBufferAttribute(directions, 3));
        next.setAttribute("aColor", new InstancedBufferAttribute(colors, 3));
        next.setAttribute("aShape", new InstancedBufferAttribute(shapes, 4));
        next.instanceCount = markers.length;
        mesh.geometry = next;
        mesh.visible = markers.length > 0;
        old.dispose();
      }
    },
    dispose() {
      for (const item of owned) item.dispose();
      track.geometry.dispose();
      ground.geometry.dispose();
      beams.geometry.dispose();
      quad.dispose();
    },
  };
}
