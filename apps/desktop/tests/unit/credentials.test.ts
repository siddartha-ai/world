import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { CredentialStore, validateApiKey, type SafeStorage } from "../../src/main/credentials.js";

/** Reversible stand-in for safeStorage; real encryption is the OS's job. */
function fakeStorage(available: boolean, backend = "gnome_libsecret"): SafeStorage {
  return {
    isEncryptionAvailable: () => available,
    encryptString: (text) => Buffer.from(`enc:${Buffer.from(text).toString("base64")}`),
    decryptString: (data) => Buffer.from(data.toString().slice(4), "base64").toString(),
    getSelectedStorageBackend: () => backend,
  };
}

let dir: string;
beforeEach(async () => {
  dir = await mkdtemp(join(tmpdir(), "wn-cred-"));
});
afterEach(async () => {
  await rm(dir, { recursive: true, force: true });
});

describe("validateApiKey", () => {
  it("accepts printable keys and rejects the rest", () => {
    expect(validateApiKey("  wnk_abc123  ")).toEqual({ key: "wnk_abc123" });
    expect(validateApiKey("")).toEqual({ error: "Enter the API key." });
    expect(validateApiKey("has space")).toHaveProperty("error");
    expect(validateApiKey("line\nbreak")).toHaveProperty("error");
    expect(validateApiKey("x".repeat(600))).toHaveProperty("error");
    expect(validateApiKey(42)).toHaveProperty("error");
  });
});

describe("CredentialStore", () => {
  it("writes only ciphertext when an OS store is available", async () => {
    const path = join(dir, "credentials.bin");
    const store = new CredentialStore(fakeStorage(true), path, "linux");
    expect(await store.status()).toEqual({
      stored: false,
      storage: "keychain",
      backend: "gnome_libsecret",
    });
    expect(await store.set("wnk_secret")).toMatchObject({ ok: true, status: { stored: true } });
    expect((await readFile(path)).toString()).not.toContain("wnk_secret");
    // A new process reads it back.
    expect(await new CredentialStore(fakeStorage(true), path, "linux").apiKey()).toBe("wnk_secret");
    expect(await store.clear()).toMatchObject({ stored: false });
    expect(await new CredentialStore(fakeStorage(true), path, "linux").apiKey()).toBeNull();
  });

  it("keeps the key in memory only without an OS store", async () => {
    const path = join(dir, "credentials.bin");
    for (const storage of [fakeStorage(false), fakeStorage(true, "basic_text")]) {
      const store = new CredentialStore(storage, path, "linux");
      expect(await store.set("wnk_secret")).toMatchObject({
        ok: true,
        status: { stored: true, storage: "session" },
      });
      expect(await store.apiKey()).toBe("wnk_secret");
      await expect(readFile(path)).rejects.toThrow();
      expect(await new CredentialStore(storage, path, "linux").apiKey()).toBeNull();
    }
  });

  it("names the platform store", async () => {
    expect(
      (await new CredentialStore(fakeStorage(true), join(dir, "c"), "darwin").status()).backend,
    ).toBe("macOS Keychain");
    expect(
      (await new CredentialStore(fakeStorage(true), join(dir, "c"), "win32").status()).backend,
    ).toBe("Windows DPAPI");
  });

  it("rejects invalid keys without changing what is stored", async () => {
    const store = new CredentialStore(fakeStorage(true), join(dir, "c"), "linux");
    await store.set("wnk_first");
    expect(await store.set("bad key")).toMatchObject({ ok: false });
    expect(await store.apiKey()).toBe("wnk_first");
  });
});
