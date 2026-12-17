# infra

- `postgres/init/`: SQL run once when the local database volume is first created.
- `docker/`: development Dockerfiles: `api.Dockerfile` (later shared by worker and beat) and `web.Dockerfile`. See [ADR-0015](../docs/decisions/0015-local-dev-environment.md).

Local orchestration lives in the root `docker-compose.yml`.
