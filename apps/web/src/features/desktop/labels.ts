import type { DesktopCredentialStatus, DesktopUpdateResult } from "@/lib/desktop";

export function credentialText(status: DesktopCredentialStatus): string {
  if (status.storage === "keychain") {
    return status.stored
      ? `An API key is stored, encrypted by ${status.backend}.`
      : `No API key stored. A key you add is encrypted by ${status.backend}.`;
  }
  return status.stored
    ? "An API key is set for this session only: no system keychain was found, so it is not saved and must be entered again after a restart."
    : "No system keychain was found, so a key you add is kept for this session only and never written to disk.";
}

export function updateText(result: DesktopUpdateResult): string {
  switch (result.status) {
    case "current":
      return `You have the latest version (${result.current}).`;
    case "available":
      return `Version ${result.latest} is available (you have ${result.current}).`;
    case "none_published":
      return `No release has been published yet. You have ${result.current}.`;
    case "error":
      return `Could not check for updates: ${result.error}`;
  }
}
