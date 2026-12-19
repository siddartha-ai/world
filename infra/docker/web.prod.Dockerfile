# syntax=docker/dockerfile:1
# Production image for the WorldNexus web app: the static build served by Caddy,
# which is also the reverse proxy in front of the API and terminates HTTPS
# (ADR-0037). Build context: apps/web; the Caddyfile comes from the "caddy"
# build context (infra/caddy), see docker-compose.prod.yml.

# --- build the static bundle ---------------------------------------------------
FROM node:24-alpine AS build
RUN npm install --global --no-fund --no-audit pnpm@10.28.0
WORKDIR /app
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY . .
# The bundle holds no configuration or secrets: the API is reached at the same
# origin under /api, so nothing environment-specific is baked in.
RUN pnpm build

# --- serve -------------------------------------------------------------------
FROM caddy:2.11-alpine

COPY --from=caddy Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv

# Unprivileged (WN-SEC-07). Ports 80/443 are bound through the container's
# net.ipv4.ip_unprivileged_port_start sysctl (compose), not a capability.
RUN addgroup -S -g 10001 caddy && adduser -S -u 10001 -G caddy -H caddy \
    && mkdir -p /data/caddy /config/caddy \
    && chown -R caddy:caddy /data /config
USER caddy:caddy

EXPOSE 80 443 443/udp

# Answered by the Caddyfile on 127.0.0.1:8081 inside the container only.
HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
    CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8081/healthz"]
