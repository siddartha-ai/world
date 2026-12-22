import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { desktopBridge, type DesktopBridge, type DesktopSettings } from "@/lib/desktop";
import { envelope, mockApi } from "../../../tests/api-mock";
import { renderRoutes } from "../../../tests/render";
import { DesktopIntegration } from "./desktop-integration";
import { DesktopSettingsPage } from "./settings-page";

/* A fake bridge standing in for the Electron preload (apps/desktop). */
function fakeBridge(overrides: Partial<DesktopBridge> = {}) {
  let settings: DesktopSettings = { serverUrl: null, notifications: true, checkForUpdates: true };
  let stored = false;
  let navigate: ((path: string) => void) | null = null;
  const bridge: DesktopBridge = {
    version: 1,
    info: vi.fn(() =>
      Promise.resolve({
        version: "0.1.0",
        platform: "linux",
        releasesPage: "https://github.com/siddartha-ai/world/releases",
      }),
    ),
    getSettings: vi.fn(() => Promise.resolve(settings)),
    saveSettings: vi.fn((patch: Partial<DesktopSettings>) => {
      if (patch.serverUrl?.startsWith("http://example")) {
        return Promise.resolve({ ok: false as const, error: "Use https://." });
      }
      settings = { ...settings, ...patch };
      return Promise.resolve({ ok: true as const, settings });
    }),
    credentialStatus: vi.fn(() =>
      Promise.resolve({ stored, storage: "keychain" as const, backend: "gnome_libsecret" }),
    ),
    setApiKey: vi.fn(() => {
      stored = true;
      return Promise.resolve({
        ok: true as const,
        status: { stored, storage: "keychain" as const, backend: "gnome_libsecret" },
      });
    }),
    clearApiKey: vi.fn(() => {
      stored = false;
      return Promise.resolve({ stored, storage: "keychain" as const, backend: "gnome_libsecret" });
    }),
    checkForUpdates: vi.fn(() =>
      Promise.resolve({
        status: "available" as const,
        current: "0.1.0",
        latest: "0.2.0",
        url: "https://github.com/siddartha-ai/world/releases/tag/v0.2.0",
      }),
    ),
    notify: vi.fn(() => Promise.resolve(true)),
    onNavigate: vi.fn((callback: (path: string) => void) => {
      navigate = callback;
      return () => {
        navigate = null;
      };
    }),
    ...overrides,
  };
  return { bridge, emitNavigate: (path: string) => navigate?.(path) };
}

afterEach(() => {
  vi.unstubAllGlobals();
  Reflect.deleteProperty(window, "worldnexusDesktop");
  localStorage.clear();
});

describe("desktopBridge", () => {
  it("is null in a browser and checks the shape of the global", () => {
    expect(desktopBridge()).toBeNull();
    Object.assign(window, { worldnexusDesktop: { version: 2 } });
    expect(desktopBridge()).toBeNull();
    const { bridge } = fakeBridge();
    Object.assign(window, { worldnexusDesktop: bridge });
    expect(desktopBridge()).toBe(bridge);
  });
});

describe("DesktopSettingsPage", () => {
  it("explains itself in a browser", () => {
    renderRoutes([{ path: "/", element: <DesktopSettingsPage /> }]);
    expect(screen.getByText("Only in the desktop app")).toBeInTheDocument();
  });

  it("saves the server, manages the key and checks for updates", async () => {
    const user = userEvent.setup();
    const { bridge } = fakeBridge();
    Object.assign(window, { worldnexusDesktop: bridge });
    mockApi({
      "/api/v1/health": () =>
        envelope({ status: "ok", version: "0.1.0", environment: "development" }),
    });
    renderRoutes([{ path: "/", element: <DesktopSettingsPage /> }]);

    const address = await screen.findByLabelText("Server address");
    await user.type(address, "http://example.org");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Use https://.")).toBeInTheDocument();

    await user.clear(address);
    await user.type(address, "https://wn.example");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Connected to WorldNexus 0.1.0.")).toBeInTheDocument();
    expect(bridge.saveSettings).toHaveBeenLastCalledWith({ serverUrl: "https://wn.example" });

    expect(screen.getByText(/No API key stored/)).toBeInTheDocument();
    await user.type(screen.getByLabelText("API key", { selector: "input" }), "wnk_test");
    await user.click(screen.getByRole("button", { name: "Save key" }));
    expect(
      await screen.findByText(/An API key is stored, encrypted by gnome_libsecret/),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("API key", { selector: "input" })).toHaveValue("");
    await user.click(screen.getByRole("button", { name: "Remove key" }));
    expect(await screen.findByText(/No API key stored/)).toBeInTheDocument();

    await user.click(screen.getByRole("checkbox", { name: /Notify me/ }));
    await waitFor(() => {
      expect(screen.getByRole("checkbox", { name: /Notify me/ })).not.toBeChecked();
    });

    await user.click(screen.getByRole("button", { name: "Check for updates now" }));
    expect(await screen.findByText(/Version 0.2.0 is available/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Open the release page/ })).toHaveAttribute(
      "href",
      "https://github.com/siddartha-ai/world/releases/tag/v0.2.0",
    );
    expect(await screen.findByText(/WorldNexus desktop 0.1.0 \(linux\)/)).toBeInTheDocument();
  });
});

describe("DesktopIntegration", () => {
  it("notifies when a watchlist gets new events and opens pages on request", async () => {
    localStorage.setItem(
      "worldnexus.watchlists.v1",
      JSON.stringify([
        {
          id: "w1",
          name: "Quakes",
          search: "cat=natural-disaster",
          createdAt: "2026-12-01T00:00:00Z",
        },
      ]),
    );
    let count = 1;
    mockApi({
      "/api/v1/events": () =>
        envelope({
          items: Array.from({ length: count }, (_, i) => ({
            id: `e${String(i)}`,
            title: `Event ${String(i)}`,
          })),
          page: { next_cursor: null, limit: 20 },
        }),
    });
    const { bridge, emitNavigate } = fakeBridge();
    const { router, queryClient } = renderRoutes([
      { path: "/", element: <DesktopIntegration bridge={bridge} /> },
      { path: "/countries/:code", element: <p>country page</p> },
    ]);
    await waitFor(() => {
      expect(bridge.onNavigate).toHaveBeenCalled();
    });
    // The first result only sets the baseline.
    await waitFor(() => {
      expect(queryClient.isFetching()).toBe(0);
    });
    expect(bridge.notify).not.toHaveBeenCalled();
    count = 3;
    await act(async () => {
      await queryClient.refetchQueries();
    });
    await waitFor(() => {
      expect(bridge.notify).toHaveBeenCalledWith({
        title: "WorldNexus watchlist",
        body: '3 new events in "Quakes"',
        path: "/?cat=natural-disaster",
      });
    });
    act(() => {
      emitNavigate("/countries/JP");
    });
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/countries/JP");
    });
  });
});
