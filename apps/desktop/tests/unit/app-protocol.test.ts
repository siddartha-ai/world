import { mkdir, mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import {
  CONTENT_SECURITY_POLICY,
  resolveStaticPath,
  serveStatic,
} from "../../src/main/app-protocol.js";

let root: string;
beforeAll(async () => {
  root = await mkdtemp(join(tmpdir(), "wn-web-"));
  await mkdir(join(root, "assets"));
  await writeFile(join(root, "index.html"), "<!doctype html><title>app</title>");
  await writeFile(join(root, "assets", "app.js"), "console.log(1)");
});
afterAll(async () => {
  await rm(root, { recursive: true, force: true });
});

describe("resolveStaticPath", () => {
  it("stays inside the web root", () => {
    expect(resolveStaticPath(root, "/assets/app.js")).toBe(join(root, "assets", "app.js"));
    expect(resolveStaticPath(root, "/../secret.txt")).toBeNull();
    expect(resolveStaticPath(root, "/%2e%2e/secret.txt")).toBeNull();
    expect(resolveStaticPath(root, "/assets/%E0%A4%A")).toBeNull();
    expect(resolveStaticPath(root, "/a%00b")).toBeNull();
  });
});

describe("serveStatic", () => {
  it("serves files with types and security headers", async () => {
    const response = await serveStatic(root, "/assets/app.js");
    expect(response.status).toBe(200);
    expect(response.headers.get("content-type")).toBe("text/javascript; charset=utf-8");
    expect(response.headers.get("content-security-policy")).toBe(CONTENT_SECURITY_POLICY);
    expect(response.headers.get("x-content-type-options")).toBe("nosniff");
    expect(await response.text()).toBe("console.log(1)");
  });

  it("falls back to index.html for app routes, not for missing assets", async () => {
    const route = await serveStatic(root, "/countries/JP");
    expect(route.status).toBe(200);
    expect(await route.text()).toContain("<title>app</title>");
    expect((await serveStatic(root, "/assets/missing.js")).status).toBe(404);
    expect((await serveStatic(root, "/%2e%2e/secret.txt")).status).toBe(400);
  });

  it("explains a missing build", async () => {
    const empty = await mkdtemp(join(tmpdir(), "wn-empty-"));
    const response = await serveStatic(empty, "/");
    expect(response.status).toBe(500);
    expect(await response.text()).toContain("pnpm build:web");
    await rm(empty, { recursive: true, force: true });
  });
});
