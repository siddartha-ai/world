import { describe, expect, it, vi } from "vitest";
import {
  checkForUpdate,
  compareVersions,
  isReleaseUrl,
  parseVersion,
} from "../../src/main/updates.js";

const API = "https://api.github.com/repos/siddartha-ai/world/releases/latest";
const PAGE = "https://github.com/siddartha-ai/world/releases";

function json(body: unknown, status = 200) {
  return vi.fn().mockResolvedValue(
    new Response(JSON.stringify(body), {
      status,
      headers: { "content-type": "application/json" },
    }),
  );
}

describe("versions", () => {
  it("parses and orders semantic versions", () => {
    const v = (s: string) => {
      const parsed = parseVersion(s);
      if (!parsed) throw new Error(s);
      return parsed;
    };
    expect(parseVersion("v1.2.3")).toEqual([1, 2, 3, ""]);
    expect(parseVersion("1.2")).toBeNull();
    expect(parseVersion("latest")).toBeNull();
    expect(compareVersions(v("0.2.0"), v("0.1.9"))).toBeGreaterThan(0);
    expect(compareVersions(v("0.10.0"), v("0.9.0"))).toBeGreaterThan(0);
    expect(compareVersions(v("1.0.0"), v("1.0.0-beta.1"))).toBeGreaterThan(0);
    expect(compareVersions(v("1.0.0"), v("v1.0.0"))).toBe(0);
  });

  it("opens only this project's release pages", () => {
    expect(isReleaseUrl(`${PAGE}/tag/v0.2.0`, PAGE)).toBe(true);
    expect(isReleaseUrl("https://evil.example/releases/tag/v1", PAGE)).toBe(false);
    expect(isReleaseUrl(`${PAGE}/../../other`, PAGE)).toBe(false);
  });
});

describe("checkForUpdate", () => {
  it("reports a newer release with its page", async () => {
    const fetch = json({
      tag_name: "v0.2.0",
      html_url: `${PAGE}/tag/v0.2.0`,
      draft: false,
      prerelease: false,
    });
    expect(await checkForUpdate("0.1.0", API, PAGE, fetch)).toEqual({
      status: "available",
      current: "0.1.0",
      latest: "0.2.0",
      url: `${PAGE}/tag/v0.2.0`,
    });
    expect(fetch).toHaveBeenCalledWith(API, expect.objectContaining({ redirect: "follow" }));
  });

  it("falls back to the releases page for unexpected links", async () => {
    const result = await checkForUpdate(
      "0.1.0",
      API,
      PAGE,
      json({ tag_name: "v0.2.0", html_url: "https://evil.example" }),
    );
    expect(result).toMatchObject({ status: "available", url: PAGE });
  });

  it("reports current, none published and errors", async () => {
    expect(await checkForUpdate("0.1.0", API, PAGE, json({ tag_name: "v0.1.0" }))).toMatchObject({
      status: "current",
    });
    expect(await checkForUpdate("0.1.0", API, PAGE, json({ message: "Not Found" }, 404))).toEqual({
      status: "none_published",
      current: "0.1.0",
    });
    expect(
      await checkForUpdate("0.1.0", API, PAGE, json({ tag_name: "v9.0.0", prerelease: true })),
    ).toMatchObject({
      status: "none_published",
    });
    expect(await checkForUpdate("0.1.0", API, PAGE, json({}, 500))).toMatchObject({
      status: "error",
    });
    expect(
      await checkForUpdate("0.1.0", API, PAGE, vi.fn().mockRejectedValue(new Error("x"))),
    ).toMatchObject({
      status: "error",
    });
    expect(await checkForUpdate("dev", API, PAGE, json({}))).toMatchObject({ status: "error" });
  });
});
