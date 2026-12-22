import { describe, expect, it } from "vitest";
import {
  isAppPath,
  isAppUrl,
  isSafeExternalUrl,
  parseNotification,
} from "../../src/main/validation.js";

describe("validation", () => {
  it("accepts only in-app paths", () => {
    expect(isAppPath("/?cat=conflict")).toBe(true);
    expect(isAppPath("/countries/JP")).toBe(true);
    for (const bad of [
      "//evil.example",
      "https://evil.example",
      "countries",
      "/\\evil",
      "/a\nb",
      5,
    ]) {
      expect(isAppPath(bad)).toBe(false);
    }
  });

  it("recognises the app origin", () => {
    expect(isAppUrl("worldnexus://app/countries")).toBe(true);
    expect(isAppUrl("worldnexus://other/")).toBe(false);
    expect(isAppUrl("https://app/")).toBe(false);
    expect(isAppUrl("not a url")).toBe(false);
  });

  it("hands only http(s) links to the browser", () => {
    expect(isSafeExternalUrl("https://earthquake.usgs.gov/x")).toBe(true);
    expect(isSafeExternalUrl("javascript:alert(1)")).toBe(false);
    expect(isSafeExternalUrl("file:///etc/passwd")).toBe(false);
    expect(isSafeExternalUrl("https://u:p@example.org")).toBe(false);
  });

  it("cleans notification requests", () => {
    expect(parseNotification({ title: " WorldNexus\n", body: "3 new events", path: "/" })).toEqual({
      title: "WorldNexus",
      body: "3 new events",
      path: "/",
    });
    expect(parseNotification({ title: "t", body: "x".repeat(500), path: "/" })?.body).toHaveLength(
      400,
    );
    expect(parseNotification({ title: "t", body: "b", path: "https://evil.example" })).toBeNull();
    expect(parseNotification({ title: "", body: "b", path: "/" })).toBeNull();
    expect(parseNotification("nope")).toBeNull();
  });
});
