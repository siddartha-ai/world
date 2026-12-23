# scripts

Operator and developer scripts. Scripts must be idempotent where they can be,
read configuration from the environment, and never contain credentials.

- `backup.sh`: dump the production database (`docker-compose.prod.yml`) to `./backups`.
- `restore.sh`: restore a dump made by `backup.sh` (destructive; asks first).
- `test-setup.sh`: tests of [`../setup.sh`](../setup.sh) with a stand-in for docker (CI runs it in bash 3.2).

The first two are described in [docs/deployment/operations.md](../docs/deployment/operations.md).
