# infra

- `docker/`: development Dockerfiles (`api.Dockerfile`, shared by api, worker and beat; `web.Dockerfile`; `mcp`, `sdk-*`), see [ADR-0015](../docs/decisions/0015-local-dev-environment.md), and production Dockerfiles (`api.prod.Dockerfile`, `web.prod.Dockerfile`), see [ADR-0037](../docs/decisions/0037-production-deployment-and-observability.md).
- `caddy/Caddyfile`: production reverse proxy, HTTPS and static file server.
- `postgres/init/`: SQL run once when the local database volume is first created.
- `postgres/prod-init/`: production roles and extensions, run once on a new production volume (`roles.psql` can be re-run by hand).

Local orchestration lives in the root `docker-compose.yml`, production in
`docker-compose.prod.yml` ([docs/deployment](../docs/deployment/README.md)).
