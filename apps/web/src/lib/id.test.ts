import { afterEach, describe, expect, it, vi } from "vitest";
import { randomId } from "./id";

describe("randomId", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("works on plain HTTP pages, where crypto.randomUUID does not exist", () => {
    const { crypto } = globalThis;
    vi.stubGlobal("crypto", {
      getRandomValues: (array: Uint8Array<ArrayBuffer>) => crypto.getRandomValues(array),
    });
    expect(randomId()).toMatch(/^[0-9a-f]{32}$/);
    expect(randomId()).not.toBe(randomId());
  });
});
