# scripts

Operator and developer scripts. Scripts must be idempotent where they can be,
read configuration from the environment, and never contain credentials.

- `backup.sh`: dump the production database (`docker-compose.prod.yml`) to `./backups`.
- `restore.sh`: restore a dump made by `backup.sh` (destructive; asks first).

Both are described in [docs/deployment/operations.md](../docs/deployment/operations.md).
