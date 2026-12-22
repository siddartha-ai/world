import { mkdir, readFile, rm, writeFile } from "node:fs/promises";
import { dirname } from "node:path";
import type { CredentialResult, CredentialStatus } from "../shared/contract.js";

/*
 * The API key. With an OS credential store it is encrypted with Electron
 * safeStorage (macOS Keychain, Windows DPAPI, libsecret or KWallet on Linux)
 * and only the ciphertext is written to disk. Without one (Linux with no
 * keyring, where safeStorage would fall back to a hard-coded key) it is kept in
 * memory for this session and never written. The key never goes to the web
 * app: the main process adds it to API requests (api-proxy.ts).
 */

/** The parts of Electron's safeStorage used here, so tests can pass a fake. */
export interface SafeStorage {
  isEncryptionAvailable(): boolean;
  encryptString(plainText: string): Buffer;
  decryptString(encrypted: Buffer): string;
  getSelectedStorageBackend?: () => string;
}

const MAX_KEY_LENGTH = 512;
// Printable ASCII without spaces: what a header value can carry safely.
const KEY_PATTERN = /^[\x21-\x7e]+$/;
// Linux backends that are not an OS credential store.
const WEAK_BACKENDS = new Set(["basic_text", "unknown"]);

export function validateApiKey(raw: unknown): { key: string } | { error: string } {
  if (typeof raw !== "string") return { error: "Invalid API key." };
  const key = raw.trim();
  if (!key) return { error: "Enter the API key." };
  if (key.length > MAX_KEY_LENGTH) return { error: "The API key is too long." };
  if (!KEY_PATTERN.test(key)) return { error: "The API key contains characters it cannot have." };
  return { key };
}

export class CredentialStore {
  private sessionKey: string | null = null;
  private cachedKey: string | null | undefined;

  constructor(
    private readonly safeStorage: SafeStorage,
    private readonly path: string,
    private readonly platform: NodeJS.Platform,
  ) {}

  private backend(): string {
    if (this.platform === "darwin") return "macOS Keychain";
    if (this.platform === "win32") return "Windows DPAPI";
    return this.safeStorage.getSelectedStorageBackend?.() ?? "unknown";
  }

  /** True when keys can be kept by the OS credential store. */
  persistent(): boolean {
    if (!this.safeStorage.isEncryptionAvailable()) return false;
    return !(this.platform === "linux" && WEAK_BACKENDS.has(this.backend()));
  }

  async status(): Promise<CredentialStatus> {
    return {
      stored: (await this.apiKey()) !== null,
      storage: this.persistent() ? "keychain" : "session",
      backend: this.backend(),
    };
  }

  /** The key for API requests, or null. */
  async apiKey(): Promise<string | null> {
    if (this.sessionKey !== null) return this.sessionKey;
    if (this.cachedKey !== undefined) return this.cachedKey;
    if (!this.persistent()) return null;
    try {
      this.cachedKey = this.safeStorage.decryptString(await readFile(this.path));
    } catch {
      this.cachedKey = null;
    }
    return this.cachedKey;
  }

  async set(raw: unknown): Promise<CredentialResult> {
    const result = validateApiKey(raw);
    if ("error" in result) return { ok: false, error: result.error };
    if (this.persistent()) {
      await mkdir(dirname(this.path), { recursive: true });
      await writeFile(this.path, this.safeStorage.encryptString(result.key), { mode: 0o600 });
      this.cachedKey = result.key;
      this.sessionKey = null;
    } else {
      this.sessionKey = result.key;
    }
    return { ok: true, status: await this.status() };
  }

  async clear(): Promise<CredentialStatus> {
    this.sessionKey = null;
    this.cachedKey = null;
    await rm(this.path, { force: true });
    return this.status();
  }
}
