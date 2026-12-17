# syntax=docker/dockerfile:1
# Development image for the WorldNexus web app (apps/web). Build context: apps/web.
# Multi-arch base: runs natively on Apple Silicon (arm64) and x86_64.
FROM node:24-alpine

RUN npm install --global --no-fund --no-audit pnpm@10.28.0

WORKDIR /app

# Dependencies first, so editing source code does not invalidate this layer.
# node_modules is built for the container's OS/arch and kept in a volume,
# never shared with the host.
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

COPY . .

EXPOSE 5173

CMD ["pnpm", "dev"]
