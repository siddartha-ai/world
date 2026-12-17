# infra

- `postgres/init/`: SQL run once when the local database volume is first created.
- `docker/`: Dockerfiles for the api (shared by worker and beat) and web images, added in Phase 1.

Local orchestration lives in the root `docker-compose.yml`.
