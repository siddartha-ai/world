import { contextBridge, ipcRenderer, type IpcRendererEvent } from "electron";

/*
 * The only API the web app gets (contextIsolation and sandbox are on). It can
 * read and save settings, set or clear the API key without ever reading it
 * back, check for updates and show notifications. Constants are repeated from
 * src/shared/contract.ts because a sandboxed preload cannot import local files.
 */

const CHANNELS = {
  info: "worldnexus:info",
  getSettings: "worldnexus:settings:get",
  saveSettings: "worldnexus:settings:save",
  credentialStatus: "worldnexus:credentials:status",
  setApiKey: "worldnexus:credentials:set",
  clearApiKey: "worldnexus:credentials:clear",
  checkForUpdates: "worldnexus:updates:check",
  notify: "worldnexus:notify",
  navigate: "worldnexus:navigate",
} as const;

contextBridge.exposeInMainWorld("worldnexusDesktop", {
  version: 1,
  info: () => ipcRenderer.invoke(CHANNELS.info),
  getSettings: () => ipcRenderer.invoke(CHANNELS.getSettings),
  saveSettings: (patch: unknown) => ipcRenderer.invoke(CHANNELS.saveSettings, patch),
  credentialStatus: () => ipcRenderer.invoke(CHANNELS.credentialStatus),
  setApiKey: (key: unknown) => ipcRenderer.invoke(CHANNELS.setApiKey, key),
  clearApiKey: () => ipcRenderer.invoke(CHANNELS.clearApiKey),
  checkForUpdates: () => ipcRenderer.invoke(CHANNELS.checkForUpdates),
  notify: (request: unknown) => ipcRenderer.invoke(CHANNELS.notify, request),
  onNavigate: (callback: (path: string) => void) => {
    const listener = (_event: IpcRendererEvent, path: unknown) => {
      if (typeof path === "string") callback(path);
    };
    ipcRenderer.on(CHANNELS.navigate, listener);
    return () => {
      ipcRenderer.removeListener(CHANNELS.navigate, listener);
    };
  },
});
