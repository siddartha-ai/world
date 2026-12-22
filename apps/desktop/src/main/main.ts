import { createRequire } from "node:module";
import { join } from "node:path";
import {
  app,
  BrowserWindow,
  ipcMain,
  net,
  Notification,
  protocol,
  safeStorage,
  session,
  shell,
  type IpcMainInvokeEvent,
} from "electron";
import {
  APP_ORIGIN,
  APP_SCHEME,
  CHANNELS,
  type AppInfo,
  type UpdateResult,
} from "../shared/contract.js";
import { forwardApiRequest, isApiPath } from "./api-proxy.js";
import { serveStatic } from "./app-protocol.js";
import { CredentialStore } from "./credentials.js";
import { SettingsFile } from "./settings.js";
import { checkForUpdate, isReleaseUrl, UPDATE_INTERVAL_MS } from "./updates.js";
import { isAppUrl, isSafeExternalUrl, parseNotification } from "./validation.js";

/*
 * WorldNexus desktop (ADR-0042): an Electron shell around the web app. The
 * built web app is served from the app bundle at worldnexus://app/, /api
 * requests go to the configured server through the main process, and the
 * renderer is sandboxed with a narrow preload bridge.
 */

interface PackageMeta {
  worldnexus: { releasesApi: string; releasesPage: string };
}
const meta = createRequire(import.meta.url)("../../package.json") as PackageMeta;

// No Chromium component updates: the app contacts only the configured server
// and, when enabled, the release API.
app.commandLine.appendSwitch("disable-component-update");

protocol.registerSchemesAsPrivileged([
  {
    scheme: APP_SCHEME,
    privileges: {
      standard: true,
      secure: true,
      supportFetchAPI: true,
      stream: true,
      codeCache: true,
    },
  },
]);

const webRoot = app.isPackaged
  ? join(process.resourcesPath, "web")
  : join(app.getAppPath(), "..", "web", "dist");
const settings = new SettingsFile(join(app.getPath("userData"), "settings.json"));
let credentials: CredentialStore;
let mainWindow: BrowserWindow | null = null;

function fromApp(event: IpcMainInvokeEvent): boolean {
  const frame = event.senderFrame;
  return frame !== null && frame.parent === null && isAppUrl(frame.url);
}

/** Registers an IPC handler that refuses callers outside the app's own top frame. */
function handle(channel: string, handler: (...args: unknown[]) => unknown): void {
  ipcMain.handle(channel, (event, ...args: unknown[]) => {
    if (!fromApp(event)) throw new Error("Refused: not the WorldNexus app.");
    return handler(...args);
  });
}

function openInWindow(path: string): void {
  const window = mainWindow;
  if (!window) return;
  if (window.isMinimized()) window.restore();
  window.show();
  window.focus();
  window.webContents.send(CHANNELS.navigate, path);
}

function notify(title: string, body: string, onClick: () => void): void {
  if (!Notification.isSupported()) return;
  const notification = new Notification({ title, body });
  notification.on("click", onClick);
  notification.show();
}

async function runUpdateCheck(): Promise<UpdateResult> {
  return checkForUpdate(
    app.getVersion(),
    meta.worldnexus.releasesApi,
    meta.worldnexus.releasesPage,
    (url, init) => net.fetch(url, init),
  );
}

let lastAutomaticCheck = 0;
async function automaticUpdateCheck(): Promise<void> {
  const current = await settings.read();
  if (!current.checkForUpdates || Date.now() - lastAutomaticCheck < UPDATE_INTERVAL_MS) return;
  lastAutomaticCheck = Date.now();
  const result = await runUpdateCheck();
  if (result.status === "available") {
    notify("WorldNexus update available", `Version ${result.latest} is available.`, () => {
      if (isReleaseUrl(result.url, meta.worldnexus.releasesPage))
        void shell.openExternal(result.url);
    });
  }
}

function registerIpc(): void {
  handle(CHANNELS.info, (): AppInfo => ({
    version: app.getVersion(),
    platform: process.platform,
    releasesPage: meta.worldnexus.releasesPage,
  }));
  handle(CHANNELS.getSettings, () => settings.read());
  handle(CHANNELS.saveSettings, (patch) => settings.save(patch));
  handle(CHANNELS.credentialStatus, () => credentials.status());
  handle(CHANNELS.setApiKey, (key) => credentials.set(key));
  handle(CHANNELS.clearApiKey, () => credentials.clear());
  handle(CHANNELS.checkForUpdates, () => runUpdateCheck());
  handle(CHANNELS.notify, async (request) => {
    const parsed = parseNotification(request);
    if (!parsed || !(await settings.read()).notifications) return false;
    notify(parsed.title, parsed.body, () => {
      openInWindow(parsed.path);
    });
    return true;
  });
}

function registerProtocol(): void {
  protocol.handle(APP_SCHEME, async (request) => {
    const url = new URL(request.url);
    if (`${url.protocol}//${url.host}` !== APP_ORIGIN)
      return new Response("Not found", { status: 404 });
    if (isApiPath(url.pathname)) {
      const current = await settings.read();
      return forwardApiRequest(request, {
        serverUrl: current.serverUrl,
        apiKey: await credentials.apiKey(),
        fetch: (input, init) => net.fetch(input, init),
      });
    }
    if (request.method !== "GET" && request.method !== "HEAD") {
      return new Response("Method not allowed", { status: 405 });
    }
    return serveStatic(webRoot, url.pathname);
  });
}

function hardenSessions(): void {
  // Notifications are the only permission the app's own pages may have.
  session.defaultSession.setPermissionRequestHandler((contents, permission, callback) => {
    callback(permission === "notifications" && isAppUrl(contents.getURL()));
  });
  session.defaultSession.setPermissionCheckHandler((_contents, permission, origin) => {
    return permission === "notifications" && isAppUrl(origin);
  });
  app.on("web-contents-created", (_event, contents) => {
    contents.on("will-attach-webview", (event) => {
      event.preventDefault();
    });
    contents.setWindowOpenHandler(({ url }) => {
      if (isSafeExternalUrl(url)) void shell.openExternal(url);
      return { action: "deny" };
    });
    contents.on("will-navigate", (event, url) => {
      if (isAppUrl(url)) return;
      event.preventDefault();
      if (isSafeExternalUrl(url)) void shell.openExternal(url);
    });
  });
}

async function createWindow(): Promise<void> {
  const window = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 360,
    minHeight: 480,
    show: false,
    title: "WorldNexus",
    autoHideMenuBar: true,
    webPreferences: {
      preload: join(import.meta.dirname, "..", "preload", "preload.cjs"),
      contextIsolation: true,
      sandbox: true,
      nodeIntegration: false,
      webSecurity: true,
      spellcheck: false,
    },
  });
  mainWindow = window;
  window.on("closed", () => {
    mainWindow = null;
  });
  window.once("ready-to-show", () => {
    window.show();
  });
  const configured = (await settings.read()).serverUrl !== null;
  await window.loadURL(`${APP_ORIGIN}${configured ? "/" : "/desktop"}`);
}

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on("second-instance", () => {
    openInWindow("/");
  });
  app.on("window-all-closed", () => {
    if (process.platform !== "darwin") app.quit();
  });
  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) void createWindow();
  });
  void app.whenReady().then(async () => {
    credentials = new CredentialStore(
      safeStorage,
      join(app.getPath("userData"), "credentials.bin"),
      process.platform,
    );
    hardenSessions();
    registerProtocol();
    registerIpc();
    await createWindow();
    void automaticUpdateCheck();
    setInterval(() => void automaticUpdateCheck(), 60 * 60 * 1000).unref();
  });
}
