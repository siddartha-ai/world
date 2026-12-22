import { readFile, stat } from "node:fs/promises";
import { extname, join, normalize, sep } from "node:path";

/*
 * Serves the built web app (apps/web/dist) at worldnexus://app/ with the same
 * security headers as production (infra/caddy/Caddyfile). Paths that are not
 * files fall back to index.html so client-side routes work.
 */

export const CONTENT_SECURITY_POLICY = [
  "default-src 'self'",
  "script-src 'self'",
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "font-src 'self' data:",
  "connect-src 'self'",
  "worker-src 'self' blob:",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");

const CONTENT_TYPES: Record<string, string> = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".mjs": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".webp": "image/webp",
  ".ico": "image/x-icon",
  ".woff2": "font/woff2",
  ".woff": "font/woff",
  ".txt": "text/plain; charset=utf-8",
  ".webmanifest": "application/manifest+json",
};

export const SECURITY_HEADERS: Record<string, string> = {
  "Content-Security-Policy": CONTENT_SECURITY_POLICY,
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer",
};

/**
 * The file under `root` for a URL path, or null when the path escapes the
 * root or cannot be decoded.
 */
export function resolveStaticPath(root: string, pathname: string): string | null {
  let decoded: string;
  try {
    decoded = decodeURIComponent(pathname);
  } catch {
    return null;
  }
  if (decoded.includes("\0")) return null;
  const base = normalize(root.endsWith(sep) ? root : root + sep);
  const target = normalize(join(base, decoded));
  return target.startsWith(base) ? target : null;
}

async function isFile(path: string): Promise<boolean> {
  try {
    return (await stat(path)).isFile();
  } catch {
    return false;
  }
}

function response(body: BodyInit | null, status: number, type: string): Response {
  return new Response(body, { status, headers: { ...SECURITY_HEADERS, "Content-Type": type } });
}

/** A response for a GET of `pathname` under the web root. */
export async function serveStatic(root: string, pathname: string): Promise<Response> {
  const path = resolveStaticPath(root, pathname);
  if (path === null) return response("Bad request", 400, "text/plain; charset=utf-8");
  if (await isFile(path)) {
    const type = CONTENT_TYPES[extname(path).toLowerCase()] ?? "application/octet-stream";
    return response(await readFile(path), 200, type);
  }
  // A missing asset is a 404; anything else is a client-side route.
  if (extname(pathname) !== "" && !pathname.endsWith(".html")) {
    return response("Not found", 404, "text/plain; charset=utf-8");
  }
  const index = join(root, "index.html");
  if (!(await isFile(index))) {
    return response(
      "The web app is not built. Run `pnpm build:web` in apps/desktop.",
      500,
      "text/plain; charset=utf-8",
    );
  }
  return response(await readFile(index), 200, CONTENT_TYPES[".html"] ?? "text/html");
}
