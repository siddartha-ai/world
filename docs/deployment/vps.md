# Deploy on a VPS

One Linux server running Docker Compose. Tested from a clean checkout on
2026-12-19 (x86_64; the images are multi-arch).

## Requirements

- 2 vCPU, 4 GB RAM, 40 GB disk to start (PostgreSQL grows with stored events)
- A 64-bit Linux with Docker Engine 27+ and the Compose plugin v2.24+
  ([install Docker](https://docs.docker.com/engine/install/))
- A domain name with an `A` (and optionally `AAAA`) record pointing at the server
- Inbound TCP 80 and 443 (and UDP 443 for HTTP/3) open; nothing else needs to be

## 1. Prepare the server

```bash
# as root, once
adduser --disabled-password worldnexus && usermod -aG docker worldnexus
ufw allow OpenSSH && ufw allow 80/tcp && ufw allow 443 && ufw enable
```

Note that ports Docker publishes bypass `ufw` rules; the compose file publishes
only 80 and 443, so that is all that is reachable.

## 2. Get the code and configure

```bash
su - worldnexus
git clone https://github.com/siddartha-ai/world.git worldnexus && cd worldnexus
git checkout <release tag>          # or main
cp -n .env.production.example .env.production
cp -n .env.app.example .env.app
chmod 600 .env.production .env.app
```

Edit `.env.production`:

- `DOMAIN`: your host name, e.g. `worldnexus.example.org`
- `POSTGRES_PASSWORD`, `MIGRATOR_DB_PASSWORD`, `APP_DB_PASSWORD`, `REDIS_PASSWORD`:
  four different values from `openssl rand -hex 32`

Edit `.env.app`:

- `METRICS_TOKEN`: `openssl rand -hex 32` (or `METRICS_ENABLED=false`)
- `ADMIN_API_TOKEN`: `openssl rand -hex 32` if you want the operator API
- the `PROVIDER_*_ENABLED` switches for the sources you want, after reading
  their terms in [docs/data-sources](../data-sources/)

## 3. Build and start

```bash
docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build --wait
```

On first start PostgreSQL creates the roles and extensions, `migrate` checks
the configuration and applies every migration, then the API, workers, beat and
Caddy start. Caddy requests a certificate from Let's Encrypt as soon as
`DOMAIN` resolves to the server; until then HTTPS fails and Caddy retries.

`--wait` returns when every service with a health check is healthy. Check:

```bash
docker compose -f docker-compose.prod.yml --env-file .env.production ps
curl -fsS https://$DOMAIN/api/v1/health/ready
```

A shell alias saves typing:

```bash
alias wn='docker compose -f docker-compose.prod.yml --env-file .env.production'
wn logs -f api
```

## 4. Schedule backups

```bash
crontab -e
# 03:15 UTC daily; copy ./backups off the server afterwards (rclone, restic, scp ...)
15 3 * * * cd /home/worldnexus/worldnexus && scripts/backup.sh >> backups/backup.log 2>&1
```

See [operations.md](operations.md) for restore, upgrades and rollback.

## HTTPS details

- Caddy obtains and renews certificates automatically (HTTP-01 or TLS-ALPN-01
  challenge, so ports 80 and 443 must reach it). Certificates and the ACME
  account live in the `caddy-data` volume; keep it, or Caddy re-issues them and
  may hit Let's Encrypt rate limits after repeated rebuilds.
- HTTP redirects to HTTPS (308). Responses carry HSTS (one year, subdomains),
  a strict Content-Security-Policy, `X-Frame-Options: DENY`, `nosniff`,
  `Referrer-Policy: no-referrer` and a restrictive `Permissions-Policy`.
- Behind another TLS-terminating proxy or load balancer, put its address range
  in Caddy's `trusted_proxies` (Caddyfile) so client IPs stay correct.
- `DOMAIN=localhost` uses Caddy's internal CA: useful to try the stack on one
  machine (`curl -k https://localhost/`), never for a public server.

## Trying it locally

The clean-environment test used exactly the steps above with
`DOMAIN=localhost` and `HTTP_BIND=127.0.0.1` in `.env.production`. It checked
the HTTP redirect, security headers, every app page in Chromium with no CSP
violations, `/metrics` blocked at the proxy and token-protected inside,
worker heartbeats, the app role's lack of DDL rights, a backup, a restore and
a rollback by image tag.
