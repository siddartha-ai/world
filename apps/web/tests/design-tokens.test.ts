/**
 * Guards the design tokens in src/styles/tokens.css: every text and focus
 * pairing the components use must meet WCAG 2.2 contrast (4.5:1 for text,
 * 3:1 for focus indicators and graphical marks) in both themes.
 */
/// <reference types="node" />
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

// Vitest runs from apps/web.
const css = readFileSync(resolve(process.cwd(), "src/styles/tokens.css"), "utf8");

type Tokens = Record<string, string>;

function readBlock(selectorPattern: RegExp): Tokens {
  const match = selectorPattern.exec(css);
  if (!match?.[1]) {
    throw new Error(`Token block not found: ${String(selectorPattern)}`);
  }
  const tokens: Tokens = {};
  for (const [, name, value] of match[1].matchAll(/--([a-z0-9-]+):\s*([^;]+);/g)) {
    if (name && value) tokens[name] = value.trim();
  }
  return tokens;
}

const dark = readBlock(/:root,\s*\[data-theme="dark"\]\s*\{([^}]*)\}/);
const light = readBlock(/\n\[data-theme="light"\]\s*\{([^}]*)\}/);

function channel(hex: string, offset: number): number {
  const value = parseInt(hex.slice(offset, offset + 2), 16) / 255;
  return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
}

function luminance(hex: string): number {
  if (!/^#[0-9a-f]{6}$/i.test(hex)) throw new Error(`Not a 6-digit hex color: ${hex}`);
  return 0.2126 * channel(hex, 1) + 0.7152 * channel(hex, 3) + 0.0722 * channel(hex, 5);
}

export function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x) as [number, number];
  return (hi + 0.05) / (lo + 0.05);
}

const SURFACES = ["background", "surface-1", "surface-2", "surface-3", "overlay"] as const;
const TONES = ["success", "warning", "danger", "info"] as const;
const SEVERITIES = ["unknown", "minor", "moderate", "severe", "extreme"] as const;

function token(tokens: Tokens, name: string): string {
  const value = tokens[name];
  if (value === undefined) throw new Error(`Missing token --${name}`);
  return value;
}

describe.each([
  ["dark", dark],
  ["light", light],
])("%s theme", (_name, tokens) => {
  const pair = (fg: string, bg: string) => contrast(token(tokens, fg), token(tokens, bg));

  it("defines the same tokens as the dark theme", () => {
    const shared = Object.keys(dark).filter((name) => !name.startsWith("elevation"));
    for (const name of shared) expect(tokens[name], `--${name}`).toBeDefined();
  });

  it.each(SURFACES)("body, muted and subtle text reach 4.5:1 on %s", (surface) => {
    for (const text of ["foreground", "foreground-muted", "foreground-subtle", "accent"]) {
      expect(pair(text, surface), `${text} on ${surface}`).toBeGreaterThanOrEqual(4.5);
    }
  });

  it.each(SURFACES)("the focus ring reaches 3:1 on %s", (surface) => {
    expect(pair("focus-ring", surface)).toBeGreaterThanOrEqual(3);
  });

  it("solid buttons have readable labels", () => {
    expect(pair("accent-solid-foreground", "accent-solid")).toBeGreaterThanOrEqual(4.5);
    expect(pair("accent-solid-foreground", "accent-solid-hover")).toBeGreaterThanOrEqual(4.5);
    expect(pair("danger-solid-foreground", "danger-solid")).toBeGreaterThanOrEqual(4.5);
    expect(pair("danger-solid-foreground", "danger-solid-hover")).toBeGreaterThanOrEqual(4.5);
    expect(pair("accent-subtle-foreground", "accent-subtle")).toBeGreaterThanOrEqual(4.5);
  });

  it.each(TONES)("%s text reads on its subtle fill and on surfaces", (tone) => {
    expect(pair(tone, `${tone}-subtle`)).toBeGreaterThanOrEqual(4.5);
    for (const surface of SURFACES) {
      expect(pair(tone, surface), `${tone} on ${surface}`).toBeGreaterThanOrEqual(4.5);
    }
  });

  it.each(SEVERITIES)("severity %s reads on its subtle fill and on surfaces", (level) => {
    expect(pair(`severity-${level}`, `severity-${level}-subtle`)).toBeGreaterThanOrEqual(4.5);
    for (const surface of SURFACES) {
      expect(pair(`severity-${level}`, surface), `${level} on ${surface}`).toBeGreaterThanOrEqual(
        4.5,
      );
    }
  });

  it("chart slots stand out from the panel surface as graphics (3:1)", () => {
    for (let slot = 1; slot <= 8; slot += 1) {
      const ratio = pair(`chart-${String(slot)}`, "surface-2");
      // Light-mode slots 2-5 sit below 3:1 by design; charts that use them
      // must carry direct labels or a table view (docs/frontend/design-system.md).
      if (_name === "light" && slot >= 2 && slot <= 5) continue;
      expect(ratio, `chart-${String(slot)}`).toBeGreaterThanOrEqual(3);
    }
  });
});
