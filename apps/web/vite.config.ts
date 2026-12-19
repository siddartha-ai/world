/// <reference types="vitest/config" />
import { fileURLToPath, URL } from "node:url";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Where the dev server forwards /api. Compose sets it to the api service; a
// server-side variable, so it never reaches the browser bundle.
const apiProxyTarget = process.env.API_PROXY_TARGET ?? "http://localhost:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  build: {
    rolldownOptions: {
      output: {
        // Framework code changes far less often than the app: separate chunks
        // stay cached across deploys. Lazy-only libraries (globe.gl, three,
        // React Flow) are deliberately not listed, so they stay out of the
        // first load (docs/deployment/performance.md).
        codeSplitting: {
          groups: [
            {
              name: "react",
              test: /node_modules[\\/]\.pnpm[\\/](react|react-dom|scheduler|react-router)@/,
            },
            {
              name: "vendor",
              test: /node_modules[\\/]\.pnpm[\\/](@tanstack\+query-core|@tanstack\+react-query|@radix-ui|@floating-ui|tailwind-merge|lucide-react|openapi-fetch)/,
            },
          ],
        },
      },
    },
  },
  server: {
    // Listen on all interfaces so the dev server is reachable from the
    // Docker host; compose publishes the port on 127.0.0.1 only.
    host: true,
    port: 5173,
    strictPort: true,
    proxy: {
      "/api": { target: apiProxyTarget, changeOrigin: false },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./tests/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}", "tests/**/*.test.{ts,tsx}"],
    coverage: {
      provider: "v8",
      include: ["src/**/*.{ts,tsx}"],
      // Generated API types and test files are not code under test.
      exclude: ["src/**/*.test.{ts,tsx}", "src/lib/api/schema.d.ts", "src/main.tsx"],
      reporter: ["text-summary", "html", "lcov"],
      reportsDirectory: "coverage",
    },
  },
});
