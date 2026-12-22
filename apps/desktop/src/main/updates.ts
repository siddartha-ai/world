import type { UpdateResult } from "../shared/contract.js";

/*
 * Update checks: ask the GitHub releases API for the latest published release
 * and compare versions. A newer release is announced with a link to its page;
 * nothing is downloaded or installed by the app (ADR-0042: no automatic
 * installs until releases are code-signed).
 */

export const UPDATE_INTERVAL_MS = 24 * 60 * 60 * 1000;
const TIMEOUT_MS = 15_000;

type Version = [number, number, number, string];

/** Parses "1.2.3", "v1.2.3" or "1.2.3-beta.1"; null for anything else. */
export function parseVersion(raw: string): Version | null {
  const match = /^v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?$/.exec(raw.trim());
  if (!match) return null;
  return [Number(match[1]), Number(match[2]), Number(match[3]), match[4] ?? ""];
}

/** Positive when a > b. A pre-release sorts before its release. */
export function compareVersions(a: Version, b: Version): number {
  for (let i = 0; i < 3; i += 1) {
    const diff = (a[i] as number) - (b[i] as number);
    if (diff !== 0) return diff;
  }
  if (a[3] === b[3]) return 0;
  if (a[3] === "") return 1;
  if (b[3] === "") return -1;
  return a[3] < b[3] ? -1 : 1;
}

/** Only links to this project's release pages are opened. */
export function isReleaseUrl(url: string, releasesPage: string): boolean {
  return url.startsWith(`${releasesPage}/`) && !url.includes("..");
}

export async function checkForUpdate(
  current: string,
  releasesApi: string,
  releasesPage: string,
  fetchJson: (url: string, init: RequestInit) => Promise<Response>,
): Promise<UpdateResult> {
  const mine = parseVersion(current);
  if (!mine) return { status: "error", current, error: "This build has no valid version." };
  let response: Response;
  try {
    response = await fetchJson(releasesApi, {
      headers: { Accept: "application/vnd.github+json" },
      redirect: "follow",
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
  } catch {
    return { status: "error", current, error: "The release server could not be reached." };
  }
  if (response.status === 404) return { status: "none_published", current };
  if (!response.ok) {
    return {
      status: "error",
      current,
      error: `The release server answered ${String(response.status)}.`,
    };
  }
  let body: unknown;
  try {
    body = await response.json();
  } catch {
    return { status: "error", current, error: "The release server sent an invalid answer." };
  }
  const record = typeof body === "object" && body !== null ? (body as Record<string, unknown>) : {};
  const tag = typeof record.tag_name === "string" ? record.tag_name : "";
  const latest = parseVersion(tag);
  if (!latest || record.draft === true || record.prerelease === true) {
    return { status: "none_published", current };
  }
  const latestText = tag.replace(/^v/, "");
  if (compareVersions(latest, mine) <= 0) return { status: "current", current, latest: latestText };
  const htmlUrl = typeof record.html_url === "string" ? record.html_url : "";
  const url = isReleaseUrl(htmlUrl, releasesPage) ? htmlUrl : releasesPage;
  return { status: "available", current, latest: latestText, url };
}
