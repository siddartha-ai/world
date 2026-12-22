# ADR-0042: Desktop application with Electron

- **Status:** Accepted
- **Date:** 2026-12-22
- **Deciders:** WorldNexus maintainers (requested by the project owner)

## Context

Playbook Prompt 35 asked us to evaluate and build a cross-platform desktop
client that reuses the existing backend and frontend, with secure configuration
management, updates, local settings, desktop notifications and securely stored
credentials, and to document packaging and release for macOS, Windows and Linux.

What exists: a React web app (`apps/web`) that talks only to its own origin
under `/api/v1`; a FastAPI backend that a user runs themselves (compose, or the
production deployment, ADR-0037); optional API keys (ADR-0034); watchlist alerts
computed in the browser (ADR-0040). The web app is tested in Chromium only, and
its heaviest view is a WebGL globe.

## Options evaluated

| | Electron 45 | Tauri 2 | Installable web app (PWA) |
|---|---|---|---|
| Rendering engine | Bundled Chromium, the engine every web test runs on | System webview: WebView2, WKWebView, WebKitGTK; the WebGL globe and CSS would need testing on three engines | The user's browser |
| Native code | TypeScript (Node.js main process) | Rust | None |
| Credential storage | `safeStorage` (Keychain, DPAPI, libsecret/KWallet) | Plugins or the `keyring` crate | None suitable |
| Notifications | Built in | Plugin | Web notifications while open |
| Automated tests | Playwright drives Electron directly | WebDriver, Linux and Windows only | Existing suite |
| Download size | ~125 MB (AppImage) | ~10 MB | None |
| New toolchain | No | Rust, per-OS webview dev libraries | No |

## Decision

1. **Electron**, in a new `apps/desktop` package. The deciding reasons are
   rendering parity (the globe and every page behave as in the tested
   Chromium), keeping the repository to Python and TypeScript, and testing the
   real app with the Playwright we already use. Size is the accepted cost.
2. **The web app is reused as built.** `apps/web/dist` is bundled and served at
   `worldnexus://app/` by a privileged custom protocol (not `file://`), with the
   production Content-Security-Policy (`connect-src 'self'`). The web app needs
   no build changes: it still calls `/api/v1` on its own origin.
3. **The main process forwards `/api` to the configured server** and adds the
   API key there. The key never enters the renderer, the server needs no CORS
   for the desktop, redirects are refused (so the key cannot follow one to
   another host), and only `GET`, `HEAD` and `POST` with a fixed header list are
   forwarded. Server addresses must be `https://`, or `http://` to localhost.
4. **Credentials:** Electron `safeStorage` encrypts the key with the OS store;
   only ciphertext is written (`credentials.bin`, mode 0600). On Linux without a
   keyring, where `safeStorage` would fall back to a fixed key, the key is held
   in memory for the session and the settings page says so.
5. **Local settings** (server, notifications, update checks) are a validated
   JSON file in the user-data folder, without secrets. Configuration does not
   come from environment variables: the desktop has no `Settings` class, and
   `.env.example` is unchanged.
6. **Renderer hardening:** `contextIsolation`, `sandbox`, no Node.js
   integration; a preload exposes nine functions (no way to read the key back);
   IPC handlers accept calls only from the app's own top frame; navigation away
   from the app and new windows are refused, http(s) links open in the system
   browser; only the notifications permission is granted; `<webview>` is
   blocked; Chromium component updates are off. Packaged builds set Electron
   fuses (no `ELECTRON_RUN_AS_NODE`, `NODE_OPTIONS` or `--inspect`; only an
   integrity-checked `app.asar` loads; encrypted cookies).
7. **Notifications:** the web app's watchlist alerts (ADR-0040) run in the
   background in the desktop app and are shown as native notifications; a click
   opens the watchlist's view. They can be turned off.
8. **Updates are announced, not installed.** Once a day (opt-out) the app asks
   the GitHub releases API for the latest release and, if newer, shows a
   notification and a link to the release page. Automatic installation
   (`electron-updater`) is deferred until releases are code-signed: installing
   unsigned binaries automatically would be a code-execution path we do not
   want.
9. **Packaging** with `electron-builder` (development dependency): DMG and ZIP
   (universal) for macOS, NSIS for Windows (x64, arm64), AppImage and deb for
   Linux (x64, arm64). Process in [docs/desktop/README.md](../desktop/README.md).

New dependencies, all development-only in `apps/desktop`: `electron` 45.8.2
(MIT), `electron-builder` 26.18.0 (MIT), `@playwright/test` 1.66.1 (Apache-2.0,
already used in `e2e/`) and the lint/test tools the web app already uses. The
web app gains no dependency.

## Consequences

- One more package to keep current: Electron releases a major version every
  eight weeks and supports the latest three; Chromium security fixes reach users
  only through new desktop releases, so releases need to follow Electron's.
- Downloads are large (~125 MB) compared with a Tauri build.
- Until signing certificates exist, macOS Gatekeeper and Windows SmartScreen
  warn on first launch, and updates are manual.
- Playwright cannot attach to packaged builds (the inspect fuse is off), so
  packaged builds get a smoke test over a Chromium debugging port instead.

## Alternatives considered

- **Tauri 2**: smaller and with a Rust core, but three rendering engines to
  test for a WebGL-heavy app, a Rust toolchain for contributors, and weaker
  automated testing on macOS. Worth revisiting if download size becomes the
  main complaint.
- **PWA only**: no OS credential store, notifications only while a tab is open,
  no control over updates; the mobile companion already covers the browser case.
- **Loading the remote server's web app in a window**: simpler, but then the
  app runs whatever the server sends with desktop privileges, and the key would
  have to reach the page.
