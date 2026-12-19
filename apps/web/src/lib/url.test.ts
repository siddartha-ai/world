import { safeExternalUrl } from "./url";

describe("safeExternalUrl", () => {
  it("keeps http and https URLs", () => {
    expect(safeExternalUrl("https://example.org/a?b=1")).toBe("https://example.org/a?b=1");
    expect(safeExternalUrl("http://example.org")).toBe("http://example.org/");
  });

  it("rejects other schemes, relative and malformed values", () => {
    expect(safeExternalUrl("javascript:alert(1)")).toBeUndefined();
    expect(safeExternalUrl("data:text/html,hi")).toBeUndefined();
    expect(safeExternalUrl("/relative")).toBeUndefined();
    expect(safeExternalUrl("")).toBeUndefined();
    expect(safeExternalUrl(null)).toBeUndefined();
  });
});
