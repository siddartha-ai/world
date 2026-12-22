import {
  AdditiveBlending,
  BackSide,
  BufferAttribute,
  BufferGeometry,
  CircleGeometry,
  Color,
  CustomBlending,
  DataTexture,
  DoubleSide,
  Group,
  InstancedBufferAttribute,
  InstancedBufferGeometry,
  LinearFilter,
  LinearSRGBColorSpace,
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
  UnsignedByteType,
  Vector3,
  type IUniform,
  type Object3D,
} from "three";
import type { GeoPermissibleObjects, GeoGeometryObjects } from "d3-geo";
import { blurMask, landDots, rasterizeLand, type LandMask } from "./land";
import type { GlobeColors, GlobeMarker } from "./globe-view";
import { subsolarPoint } from "./sun";

/*
 * Everything the globe draws besides globe.gl's own (invisible) pick targets:
 * the shaded sphere, dotted land, borders, atmosphere, stars and the glowing
 * markers. Each layer is one draw call. See docs/frontend/globe.md.
 *
 * Shaders work in display (sRGB) values and write them to the screen as they
 * are, so a token looks the same here as it does in CSS.
 */

/** globe.gl's fixed sphere radius in scene units. */
const RADIUS = 100;
const DEG = Math.PI / 180;
const DOT_STEP_DEG = 1.1;
const DOT_RADIUS_DEG = 0.3;
/** Longest straight border piece; longer ones would cut below the surface. */
const BORDER_STEP_DEG = 2;
const STAR_COUNT = 1400;
const GROW_MS = 500;

/** Scene direction of a place, in globe.gl's axes (y north, z at 0° E). */
function direction(lat: number, lon: number): Vector3 {
  const cos = Math.cos(lat * DEG);
  return new Vector3(cos * Math.sin(lon * DEG), Math.sin(lat * DEG), cos * Math.cos(lon * DEG));
}

const SUN_GLSL = /* glsl */ `
  uniform vec3 uSun;
  // 0 at night, 1 in daylight, with a twilight between 12 degrees below and 8 above the horizon.
  float daylight(vec3 dir) { return smoothstep(-0.21, 0.14, dot(dir, uSun)); }
`;

const SPHERE_VERTEX = /* glsl */ `
  varying vec3 vDir;
  varying vec3 vView;
  void main() {
    vec4 world = modelMatrix * vec4(position, 1.0);
    vDir = normalize(world.xyz);
    vView = cameraPosition - world.xyz;
    gl_Position = projectionMatrix * viewMatrix * world;
  }
`;

const SPHERE_FRAGMENT = /* glsl */ `
  uniform sampler2D uLand;
  uniform sampler2D uCoast;
  uniform vec3 uOcean;
  uniform vec3 uOceanDay;
  uniform vec3 uLandColor;
  uniform vec3 uGlow;
  uniform float uDark;
  varying vec3 vDir;
  varying vec3 vView;
  ${SUN_GLSL}
  void main() {
    vec3 dir = normalize(vDir);
    vec2 uv = vec2(atan(dir.x, dir.z) / 6.28318531 + 0.5, asin(clamp(dir.y, -1.0, 1.0)) / 3.14159265 + 0.5);
    float land = texture2D(uLand, uv).r;
    float coast = texture2D(uCoast, uv).r * (1.0 - land);
    float day = daylight(dir);
    float facing = clamp(dot(dir, normalize(vView)), 0.0, 1.0);
    vec3 color = mix(uOcean, uOceanDay, day);
    color = mix(color, uGlow, coast * mix(0.08, 0.2, day));
    color = mix(color, uLandColor, land * mix(0.45, 0.85, day));
    // The rim catches the atmosphere, more on the sunlit side.
    color = mix(color, uGlow, pow(1.0 - facing, 3.0) * mix(0.15, 0.5, day) * mix(0.5, 1.0, uDark));
    gl_FragColor = vec4(color, 1.0);
  }
`;

const AIR_FRAGMENT = /* glsl */ `
  uniform vec3 uGlow;
  uniform float uDark;
  varying vec3 vDir;
  varying vec3 vView;
  ${SUN_GLSL}
  void main() {
    // Seen from outside, the shell's far side: 0 at its edge, growing toward the planet.
    float depth = clamp(-dot(normalize(vDir), normalize(vView)), 0.0, 1.0);
    float glow = pow(smoothstep(0.0, 0.62, depth), 2.4);
    float strength = glow * mix(0.2, 0.75, daylight(normalize(vDir))) * mix(0.55, 1.0, uDark);
    gl_FragColor = vec4(uGlow * strength, strength * mix(1.0, 0.35, uDark));
  }
`;

const DOT_VERTEX = /* glsl */ `
  attribute vec3 aDir;
  uniform float uNear;
  varying float vDay;
  ${SUN_GLSL}
  void main() {
    vec3 east = normalize(cross(vec3(0.0, 1.0, 0.0), aDir));
    vec3 north = cross(aDir, east);
    vDay = daylight(aDir);
    float size = mix(0.8, 1.0, vDay) * uNear;
    vec3 at = aDir * ${(RADIUS * 1.002).toFixed(2)} + (east * position.x + north * position.y) * size;
    gl_Position = projectionMatrix * viewMatrix * vec4(at, 1.0);
  }
`;

const DOT_FRAGMENT = /* glsl */ `
  uniform vec3 uDot;
  uniform vec3 uDotDay;
  varying float vDay;
  void main() { gl_FragColor = vec4(mix(uDot, uDotDay, vDay), 1.0); }
`;

const BORDER_VERTEX = /* glsl */ `
  varying float vDay;
  ${SUN_GLSL}
  void main() {
    vDay = daylight(normalize(position));
    gl_Position = projectionMatrix * viewMatrix * vec4(position, 1.0);
  }
`;

const BORDER_FRAGMENT = /* glsl */ `
  uniform vec3 uBorder;
  varying float vDay;
  void main() { gl_FragColor = vec4(uBorder, mix(0.45, 0.85, vDay)); }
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
  uniform float uDark;
  varying float vAlpha;
  void main() {
    float d = length(gl_PointCoord - 0.5);
    gl_FragColor = vec4(uStar, (1.0 - smoothstep(0.2, 0.5, d)) * (0.12 + 0.6 * vAlpha * vAlpha) * uDark);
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
    float size = aShape.x * 10.0 * grown();
    vec3 at = aDir * ${(RADIUS * 1.004).toFixed(2)} + (east * position.x + north * position.y) * size;
    gl_Position = projectionMatrix * viewMatrix * vec4(at, 1.0);
  }
`;

/** The core, its halo, ripples for pulsing markers and a reticle for the selected one. */
const GROUND_FRAGMENT = /* glsl */ `
  uniform float uTime;
  uniform float uMotion;
  uniform float uDark;
  uniform vec3 uSelection;
  varying vec3 vColor;
  varying vec2 vAt;
  varying float vPulse;
  varying float vSelected;
  float ring(float d, float at, float width) { return 1.0 - smoothstep(0.0, width, abs(d - at)); }
  void main() {
    // 1.0 is the quad's edge: five marker radii out.
    float d = length(vAt);
    if (d > 1.0) discard;
    float edge = fwidth(d);
    float core = 1.0 - smoothstep(0.2 - edge, 0.2 + edge, d);
    float halo = pow(1.0 - d, 2.5) * 0.55;
    float ripple = 0.0;
    if (vPulse > 0.5) {
      float t = uTime / 2400.0;
      float a = fract(t);
      float b = fract(t + 0.5);
      float moving = ring(d, 0.2 + a * 0.75, 0.05) * (1.0 - a) + ring(d, 0.2 + b * 0.75, 0.05) * (1.0 - b);
      float still = ring(d, 0.5, 0.05) * 0.8 + ring(d, 0.8, 0.05) * 0.4;
      ripple = mix(still, moving, uMotion);
    }
    vec3 color = mix(vColor, uSelection, vSelected);
    float hot = core * (1.0 - smoothstep(0.0, 0.14, d)) * 0.55 * uDark;
    float alpha = max(core, max(halo, ripple));
    if (vSelected > 0.5) {
      float angle = atan(vAt.y, vAt.x) + uTime * 0.0006 * uMotion;
      float dash = smoothstep(-0.1, 0.1, sin(angle * 4.0));
      alpha = max(alpha, ring(d, 0.62, 0.05 + edge) * dash);
    }
    gl_FragColor = vec4(mix(color, vec3(1.0), hot) * alpha, alpha * mix(1.0, max(core, 0.35), uDark));
  }
`;

/** A strip that stands on the marker and turns around its own axis to face the camera. */
const BEAM_VERTEX = /* glsl */ `
  ${MARKER_GLSL}
  uniform vec3 uSelection;
  void main() {
    vColor = aShape.w > 1.5 ? uSelection : aColor;
    vAt = vec2(position.x * 2.0, position.y + 0.5);
    vec3 base = aDir * ${(RADIUS * 1.004).toFixed(2)};
    vec3 side = normalize(cross(aDir, cameraPosition - base));
    vec3 at = base + side * position.x * aShape.x * 2.4 + aDir * vAt.y * aShape.y * grown();
    gl_Position = projectionMatrix * viewMatrix * vec4(at, 1.0);
  }
`;

const BEAM_FRAGMENT = /* glsl */ `
  uniform float uDark;
  varying vec3 vColor;
  varying vec2 vAt;
  void main() {
    float across = abs(vAt.x);
    float alpha = ((1.0 - smoothstep(0.0, 0.35, across)) * 0.9 + (1.0 - across) * 0.3) * pow(1.0 - vAt.y, 1.3);
    gl_FragColor = vec4(vColor * alpha, alpha * mix(1.0, 0.4, uDark));
  }
`;

/** Premultiplied output: glows add light on the dark theme and tint the light one. */
const GLOW = {
  transparent: true,
  depthWrite: false,
  blending: CustomBlending,
  blendSrc: OneFactor,
  blendDst: OneMinusSrcAlphaFactor,
} as const;

function maskTexture(mask: LandMask): DataTexture {
  // Texture rows run south to north, the mask's north to south.
  const { width, height, data } = mask;
  const flipped = new Uint8Array(data.length);
  for (let y = 0; y < height; y += 1) {
    flipped.set(data.subarray(y * width, (y + 1) * width), (height - 1 - y) * width);
  }
  const texture = new DataTexture(flipped, width, height, RedFormat, UnsignedByteType);
  texture.wrapS = RepeatWrapping;
  texture.minFilter = LinearFilter;
  texture.magFilter = LinearFilter;
  texture.unpackAlignment = 1;
  texture.needsUpdate = true;
  return texture;
}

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
  setMarkers(markers: readonly GlobeMarker[], selectedId: string | null): void;
  dispose(): void;
}

export function createGlobeScene(
  land: GeoPermissibleObjects,
  borders: GeoGeometryObjects,
  pixelRatio: number,
): GlobeScene {
  // Shared by reference: setting a value here updates every layer that uses it.
  const color = () => ({ value: new Color() });
  const u = {
    uSun: { value: new Vector3(0, 0, 1) },
    uDark: { value: 1 },
    uTime: { value: 0 },
    uMotion: { value: 1 },
    uNear: { value: 1 },
    uRatio: { value: pixelRatio },
    uOcean: color(),
    uOceanDay: color(),
    uLandColor: color(),
    uDot: color(),
    uDotDay: color(),
    uBorder: color(),
    uGlow: color(),
    uStar: color(),
    uSelection: color(),
  };
  const mask = rasterizeLand(land, 2048);
  const coarse = rasterizeLand(land, 512);
  const empty: LandMask = { width: 1, height: 1, data: new Uint8Array(1) };
  const landTexture = maskTexture(mask ?? empty);
  const coastTexture = maskTexture(coarse ? blurMask(coarse, 5) : empty);
  const uniforms: Record<string, IUniform> = {
    ...u,
    uLand: { value: landTexture },
    uCoast: { value: coastTexture },
  };

  const layers = new Group();
  const owned: { dispose(): void }[] = [landTexture, coastTexture];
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

  add(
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
  add(
    new Mesh(
      new SphereGeometry(RADIUS * 1.18, 96, 64),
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

  const dots = mask ? landDots(mask, DOT_STEP_DEG) : [];
  const dotGeometry = instanced(new CircleGeometry(RADIUS * DOT_RADIUS_DEG * DEG, 6));
  const dotDirections = new Float32Array(dots.length * 3);
  dots.forEach((dot, i) => direction(dot.lat, dot.lon).toArray(dotDirections, i * 3));
  dotGeometry.setAttribute("aDir", new InstancedBufferAttribute(dotDirections, 3));
  dotGeometry.instanceCount = dots.length;
  const dotMesh = add(
    new Mesh(
      dotGeometry,
      new ShaderMaterial({ uniforms, vertexShader: DOT_VERTEX, fragmentShader: DOT_FRAGMENT }),
    ),
    0,
  );
  dotMesh.onBeforeRender = (_renderer, _scene, camera) => {
    // Close up, shrink the dots so they stay a texture and never hide markers.
    const altitude = camera.position.length() / RADIUS - 1;
    u.uNear.value = Math.min(1, Math.max(0.25, altitude / 1.4));
  };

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
      set(u.uOcean, colors.ocean);
      set(u.uOceanDay, colors.oceanDay);
      set(u.uLandColor, colors.land);
      set(u.uDot, colors.dot);
      set(u.uDotDay, colors.dotDay);
      set(u.uBorder, colors.border);
      set(u.uGlow, colors.atmosphere);
      set(u.uStar, colors.star);
      set(u.uSelection, colors.selection);
      u.uDark.value = colors.dark ? 1 : 0;
    },
    setTime(time) {
      const sun = subsolarPoint(time);
      u.uSun.value.copy(direction(sun.lat, sun.lon));
    },
    setMotion(moving) {
      u.uMotion.value = moving ? 1 : 0;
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
      ground.geometry.dispose();
      beams.geometry.dispose();
      quad.dispose();
    },
  };
}
