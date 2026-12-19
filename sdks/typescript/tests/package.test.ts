import { readFileSync } from "node:fs";

import openapiTS, { astToString } from "openapi-typescript";
import { describe, expect, it } from "vitest";

import { VERSION } from "../src/index.js";

const here = (path: string) => new URL(path, import.meta.url);

describe("package", () => {
  it("VERSION matches package.json", () => {
    const pkg = JSON.parse(readFileSync(here("../package.json"), "utf8")) as { version: string };
    expect(VERSION).toBe(pkg.version);
    expect(pkg.version).toMatch(/^\d+\.\d+\.\d+$/);
  });

  it("src/schema.ts is generated from sdks/openapi.json (run `pnpm generate:api`)", async () => {
    const document = JSON.parse(readFileSync(here("../../openapi.json"), "utf8")) as object;
    const generated = astToString(await openapiTS(document as never));
    const committed = readFileSync(here("../src/schema.ts"), "utf8");
    const body = (text: string) => text.replace(/^\/\*\*[\s\S]*?\*\/\s*/, "").trim();
    expect(body(committed)).toBe(body(generated));
  });
});
