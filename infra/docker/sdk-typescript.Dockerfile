# syntax=docker/dockerfile:1
# Image for checking the TypeScript SDK (sdks/typescript, ADR-0036). Build context: sdks/typescript.
# Multi-arch base: runs natively on Apple Silicon (arm64) and x86_64.
FROM node:24-alpine

RUN npm install --global --no-fund --no-audit pnpm@10.28.0

# The compose service mounts ./sdks at /sdks (types are generated from sdks/openapi.json).
WORKDIR /sdks/typescript

COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

COPY . .

CMD ["pnpm", "test"]
