import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { DesktopBridge, DesktopSettings } from "@/lib/desktop";

/* TanStack Query wrappers over the desktop bridge (lib/desktop.ts). */

export const desktopKeys = {
  info: ["desktop", "info"] as const,
  settings: ["desktop", "settings"] as const,
  credentials: ["desktop", "credentials"] as const,
};

export function useDesktopInfo(bridge: DesktopBridge) {
  return useQuery({
    queryKey: desktopKeys.info,
    queryFn: () => bridge.info(),
    staleTime: Infinity,
  });
}

export function useDesktopSettings(bridge: DesktopBridge) {
  return useQuery({ queryKey: desktopKeys.settings, queryFn: () => bridge.getSettings() });
}

export function useSaveDesktopSettings(bridge: DesktopBridge) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (patch: Partial<DesktopSettings>) => bridge.saveSettings(patch),
    onSuccess: (result) => {
      if (result.ok) {
        client.setQueryData(desktopKeys.settings, result.settings);
        // A new server means new data everywhere.
        void client.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "desktop" });
      }
    },
  });
}

export function useCredentialStatus(bridge: DesktopBridge) {
  return useQuery({ queryKey: desktopKeys.credentials, queryFn: () => bridge.credentialStatus() });
}

export function useSetApiKey(bridge: DesktopBridge) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (key: string) => bridge.setApiKey(key),
    onSuccess: (result) => {
      if (result.ok) client.setQueryData(desktopKeys.credentials, result.status);
    },
  });
}

export function useClearApiKey(bridge: DesktopBridge) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => bridge.clearApiKey(),
    onSuccess: (status) => {
      client.setQueryData(desktopKeys.credentials, status);
    },
  });
}

export function useCheckForUpdates(bridge: DesktopBridge) {
  return useMutation({ mutationFn: () => bridge.checkForUpdates() });
}
