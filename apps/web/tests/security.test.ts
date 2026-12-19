/**
 * Security regression guards from the 2026-12 audit (docs/security/audit-2026-12.md).
 * Source content from feeds is untrusted: it must never become markup or code, and
 * links built from data must pass through safeExternalUrl (http/https only).
 */
/// <reference types="node" />
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative, resolve } from "node:path";

const root = resolve(process.cwd(), "src");

function sourceFiles(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return sourceFiles(path);
    return /\.(ts|tsx)$/.test(name) && !/\.test\.tsx?$/.test(name) ? [path] : [];
  });
}

const files = sourceFiles(root).map((path) => ({
  name: relative(root, path),
  text: readFileSync(path, "utf8"),
}));

describe("untrusted content handling", () => {
  it("never injects HTML or evaluates strings", () => {
    const banned =
      /dangerouslySetInnerHTML|\.innerHTML\s*=|\beval\(|new Function\(|document\.write/;
    expect(files.filter((f) => banned.test(f.text)).map((f) => f.name)).toEqual([]);
  });

  it("only links data-driven URLs through safeExternalUrl (WN-SEC-05)", () => {
    // An href bound to a property path (x.y_url, p.attribution.license_url) is data from
    // the API; it must have been checked. Variables named url/href/home/terms are the
    // checked results; static links and in-app routes use literals.
    const unchecked = /href=\{[a-zA-Z_]+\.[a-zA-Z_.]+\}/g;
    const offenders = files.flatMap((f) =>
      [...f.text.matchAll(unchecked)]
        .map((m) => m[0])
        .filter((m) => m !== "href={link.href}")
        .map((m) => `${f.name}: ${m}`),
    );
    expect(offenders).toEqual([]);
  });
});
