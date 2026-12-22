# syntax=docker/dockerfile:1
# Image for checking the desktop app's code (apps/desktop, ADR-0042): unit
# tests, lint, types. Build context: apps/desktop. Electron itself is not
# downloaded: the unit tests do not start it, and packaging runs on each target
# OS (docs/desktop/README.md). Multi-arch base: native on Apple Silicon and x86_64.
FROM node:24-alpine

ENV ELECTRON_SKIP_BINARY_DOWNLOAD=1
RUN npm install --global --no-fund --no-audit pnpm@10.28.0

WORKDIR /app

COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

COPY . .

CMD ["pnpm", "test"]
