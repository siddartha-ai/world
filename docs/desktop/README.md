# Desktop app

> Status: implemented (ADR-0042). Code: `apps/desktop/`. Not yet published:
> there are no signed release builds yet (see [Releasing](#releasing)).

WorldNexus desktop is the web app in its own window for macOS, Windows and
Linux, connected to a WorldNexus server you run (local compose or a production
deployment). It adds what a browser tab can't do well:

- **The API key in the OS credential store** (macOS Keychain, Windows DPAPI,
  libsecret or KWallet on Linux). Web pages never see it.
- **Native notifications** for new events in your saved watchlists, also while
  the window is in the background.
- **Update notices**: once a day the app checks for a newer release and links to
  it. Nothing is downloaded or installed automatically.
- **Local settings** kept on this computer.

It shows exactly what the web app shows: every page is the same code
(`apps/web`), served from the app bundle.

## Using it

1. Install a build (see [Packaging](#packaging)) and open it.
2. The first launch opens **Desktop settings**. Enter the server address, for
   example `https://worldnexus.example.org`, or `http://localhost:8000` for
   `make dev`. Other machines need `https://`. **Save** checks the connection.
3. Optional: an **API key** (`make apikey ARGS="create NAME"` on the server,
   [public-api.md](../api/public-api.md)). It is stored encrypted and cannot be
   shown again, only replaced or removed. If the settings page says "Session
   only", no system keychain was found (common on minimal Linux setups): the key
   works until you quit and is never written to disk. Installing and unlocking
   GNOME Keyring or KWallet fixes that.
4. Watchlists are saved from the Global Overview as in the browser. With
   notifications on, the app checks them every five minutes and notifies you of
   new matching events. Clicking a notification opens that watchlist's view.

The settings page is always one click away (the monitor icon at the end of the
top bar), and at `/desktop`.

### Where things are stored

| What | Where | Notes |
|---|---|---|
| Settings | `<user data>/settings.json` | Server, notifications, update checks. No secrets. Mode 0600 |
| API key | `<user data>/credentials.bin` | Ciphertext from Electron `safeStorage`; absent in session-only mode |
| Watchlists, theme | Browser storage of the app's origin | Same keys as the web app |

`<user data>` is `~/Library/Application Support/WorldNexus` on macOS,
`%APPDATA%\WorldNexus` on Windows and `~/.config/WorldNexus` on Linux.

### Network use

The app connects to the server you set and, when update checks are on, to
`https://api.github.com/repos/siddartha-ai/world/releases/latest` once a day.
Links to sources open in your default browser. Nothing else: Chromium component
updates are turned off.

## How it works

```mermaid
flowchart LR
  subgraph App["WorldNexus desktop"]
    R["Renderer: apps/web build<br/>sandboxed, worldnexus://app/"]
    P["Preload bridge<br/>9 functions"]
    M["Main process<br/>settings, credentials, notifications, updates"]
  end
  S["Your WorldNexus server<br/>/api/v1"]
  K["OS credential store"]
  R -- "fetch /api/v1/..." --> M
  R <-- "IPC" --> P --> M
  M -- "HTTPS + X-API-Key" --> S
  M -- "safeStorage" --> K
```

- `worldnexus://app/` is a privileged custom protocol: files come from the
  bundled `web/` folder with the production Content-Security-Policy, unknown
  paths fall back to `index.html` for client-side routes, and `/api/*` is
  forwarded by the main process (`src/main/api-proxy.ts`) with the API key
  added. Redirects are refused, so the key cannot be sent anywhere else.
- The renderer runs with `contextIsolation` and `sandbox` and no Node.js. The
  preload (`src/preload/preload.cts`) exposes `info`, `getSettings`,
  `saveSettings`, `credentialStatus`, `setApiKey`, `clearApiKey`,
  `checkForUpdates`, `notify` and `onNavigate` as `window.worldnexusDesktop`
  (contract version 1, `src/shared/contract.ts`; the web app checks it in
  `apps/web/src/lib/desktop.ts`). Each IPC handler refuses callers other than
  the app's own top frame and validates its input.
- Navigation away from `worldnexus://app` and new windows are blocked; http(s)
  links go to the system browser. Only the notifications permission is granted.
- Packaged builds set Electron fuses: no `ELECTRON_RUN_AS_NODE`, no
  `NODE_OPTIONS`, no `--inspect`, only an integrity-checked `app.asar`.

## Development

Requires Node.js 24 and pnpm 10, and a running API (`make dev`).

```bash
cd apps/desktop
pnpm install           # downloads Electron for your OS
pnpm build:web         # builds apps/web into apps/web/dist (rerun after web changes)
pnpm start             # compiles the main process and opens the app
```

Checks (also in Docker: `make test-desktop`, `make lint-desktop`,
`make format-desktop`; that image skips the Electron download):

```bash
pnpm test              # unit tests: settings, credentials, protocol, proxy, updates, validation
pnpm lint && pnpm format:check && pnpm typecheck
```

The desktop journey (`tests/e2e/desktop.spec.ts`, journey 11 in
[testing.md](../testing.md)) starts the real app with Playwright against a
running API; it needs a display (`xvfb-run` on Linux) and is not part of
`make e2e`:

```bash
pnpm build:web
DESKTOP_E2E_SERVER=http://127.0.0.1:8001 pnpm test:e2e   # e.g. the seeded e2e API
```

## Packaging

`electron-builder` builds installers from `apps/desktop/electron-builder.yml`.
Build each platform on that platform (macOS signing and DMGs need macOS;
Windows installers are most reliable on Windows).

```bash
cd apps/desktop
pnpm install && pnpm build:web
pnpm package --mac      # release/WorldNexus-<v>-universal.dmg and .zip
pnpm package --win      # release/WorldNexus Setup <v>.exe (x64 and arm64)
pnpm package --linux    # release/WorldNexus-<v>.AppImage and worldnexus-desktop_<v>_amd64.deb (and arm64)
```

Check a build before publishing it. Playwright cannot attach to packaged builds
(the inspect fuse is off), so a smoke test starts the binary with a Chromium
debugging port and checks the bundled web app, the bridge and the sandbox:

```bash
pnpm smoke:packaged release/linux-unpacked/worldnexus-desktop     # Linux: under xvfb-run on servers
pnpm smoke:packaged release/mac-universal/WorldNexus.app/Contents/MacOS/WorldNexus
pnpm smoke:packaged "release/win-unpacked/WorldNexus.exe"
```

Verified here: a Linux x64 AppImage and unpacked build (about 125 MB) built in
the development container, with fuses applied, and passed the smoke test.
macOS and Windows builds have not been produced yet.

### Code signing

Unsigned builds work but warn on first launch (macOS Gatekeeper: right-click,
Open; Windows SmartScreen: More info, Run anyway). For public releases:

| Platform | What you need | How electron-builder gets it |
|---|---|---|
| macOS | Apple Developer ID Application certificate; notarization | `CSC_LINK` (path or base64 of the .p12), `CSC_KEY_PASSWORD`; set `mac.notarize: true` and provide `APPLE_ID`, `APPLE_APP_SPECIFIC_PASSWORD`, `APPLE_TEAM_ID` |
| Windows | An OV/EV code-signing certificate (or a cloud signing service) | `CSC_LINK`/`CSC_KEY_PASSWORD`, or `win.azureSignOptions` for Azure Trusted Signing |
| Linux | Optional: sign checksums with GPG | Publish `SHA256SUMS` and a detached signature |

Keep certificates and passwords in the release environment's secret store,
never in the repository (CLAUDE.md rule 1).

## Releasing

The desktop version is the project version (`apps/desktop/package.json`,
currently 0.1.0) and is released with it.

1. Bump `version` in `apps/desktop/package.json` with the project release and
   add the desktop changes to `CHANGELOG.md`.
2. On macOS, Windows and Linux (or CI runners for each): `pnpm install`,
   `pnpm build:web`, `pnpm package`, then `pnpm smoke:packaged <binary>`.
3. Write `SHA256SUMS` for the files in `release/` (`shasum -a 256 *` /
   `Get-FileHash`), and sign it if you have a release key.
4. Attach the installers, `.zip` and `SHA256SUMS` to the GitHub release for the
   tag (`vX.Y.Z`), published as a normal release, not a draft or pre-release.
5. Running apps notice the new release within a day (or with **Check for
   updates now**) and link to its page; users download and install it.

Automatic installation (`electron-updater` with the `latest*.yml` files
electron-builder can publish) is deliberately off until builds are signed
(ADR-0042). Turning it on means: signing on all three platforms, setting
`publish` in `electron-builder.yml`, and replacing the announce-only check in
`src/main/updates.ts`, in a new ADR.

## Limitations

- Notifications only arrive while the app is running (there is no push server).
- The app talks to one server at a time.
- Large download (Electron bundles Chromium).
- No signed builds or automatic updates yet (above).
