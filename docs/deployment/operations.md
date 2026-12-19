# Operating a deployment

Commands assume the repository root on the server and this alias:

```bash
alias wn='docker compose -f docker-compose.prod.yml --env-file .env.production'
```

## Health checks

| Check | Where | Meaning |
|---|---|---|
| `GET /api/v1/health` | API image `HEALTHCHECK`, load balancers | The process answers (liveness) |
| `GET /api/v1/health/ready` | monitoring, deploy gates | Database and Redis answer, with latency; 503 otherwise |
| `celery inspect ping` | worker containers (compose) | The worker answers on the broker |
| `GET /api/v1/admin/workers` | operator (admin token) | Each queue ran a heartbeat in the last 3 minutes |
| `127.0.0.1:8081/healthz` | Caddy container | Caddy is serving |

`wn ps` shows every container's health. Compose restarts crashed containers
(`restart: unless-stopped`); it does not restart an unhealthy one, so alert
on health (see [observability.md](observability.md)).

## Database migrations

Migrations run in the one-shot `migrate` service on every `up`: it validates
the configuration, connects to PostgreSQL and Redis, then runs
`alembic upgrade head` as `worldnexus_migrator`. The API and workers wait for
it to succeed. To run it by hand:

```bash
wn run --rm migrate                          # check + upgrade
wn run --rm migrate alembic current          # applied revision
wn run --rm migrate alembic history | head   # available revisions
```

Rules for writing migrations so deployments and rollbacks stay safe:

1. **Expand, then contract.** Add columns, tables and indexes in one release;
   remove what the previous release still reads only in a later release. Then
   the previous image keeps working on the new schema, and a rollback needs
   no downgrade.
2. Never rename or drop a column the running release uses.
3. Large index builds on big tables: consider `CREATE INDEX CONCURRENTLY` in
   a migration with `autocommit_block()`.
4. Every migration has a working `downgrade()` (tests run upgrade and
   downgrade on a scratch database).

## Backups

`scripts/backup.sh` writes `backups/worldnexus-<UTC time>.dump`
(`pg_dump` custom format, compressed, mode 600) and keeps the newest 14
(`BACKUP_KEEP`). It runs `pg_dump` as the superuser inside the `db` container,
so no password leaves it.

```bash
scripts/backup.sh               # ./backups
scripts/backup.sh /mnt/backups  # elsewhere
```

- Schedule it daily (cron example in [vps.md](vps.md)) and copy the files off
  the server. A backup on the same disk does not protect against losing it.
- Also back up `.env.production`, `.env.app` (in a password manager or secret
  store) and the `caddy-data` volume (certificates; re-issuable, but rate
  limited).
- Redis is not backed up: queued tasks, rate-limit windows, provider health
  and heartbeats rebuild themselves within minutes.

## Restore

```bash
scripts/restore.sh backups/worldnexus-20261219T031500Z.dump
```

It asks for confirmation (`RESTORE_CONFIRM=yes` skips that), stops Caddy, the
API, workers and beat, restores with `pg_restore --clean --if-exists` as the
superuser, re-applies the role grants, and starts everything again. If the
dump is older than the running images, `migrate` upgrades it on the way up.
Restoring into a new server: deploy as in [vps.md](vps.md) with the same
passwords, then run the script. Tested 2026-12-19: data deleted after the
backup came back and the app role kept its rights.

## Upgrades

```bash
scripts/backup.sh                       # always, before migrating
git fetch --tags && git checkout <new tag>
# set WORLDNEXUS_VERSION=<new tag> in .env.production
wn up -d --build --wait
wn logs --since 10m migrate api
```

Pulling prebuilt images instead: set `IMAGE_REGISTRY` and
`WORLDNEXUS_VERSION`, then `wn pull && wn up -d --wait`.

## Rollback

Images are tagged with `WORLDNEXUS_VERSION`, so the previous release is still
on the host after an upgrade.

1. **Application only** (the usual case, when migrations followed the expand
   rule): set `WORLDNEXUS_VERSION` back to the previous tag and run
   `wn up -d --no-build --wait`. The old images run against the newer schema.
   Tested 2026-12-19 by switching every service to another tag.
2. **Schema too** (a migration must be undone): find the previous release's
   head revision (`wn run --rm migrate alembic history`), downgrade with the
   **new** image, which knows the migration: `wn run --rm migrate alembic
   downgrade <revision>`, then do step 1.
3. **Data damaged**: restore the backup taken before the upgrade
   (`scripts/restore.sh`), then step 1. Data written since that backup is lost.

## Rotating secrets

- Database passwords: edit `.env.production`, then
  `wn exec -T db sh -c 'psql -v ON_ERROR_STOP=1 -U postgres -d "$POSTGRES_DB" -v db="$POSTGRES_DB" -v migrator_password="$MIGRATOR_DB_PASSWORD" -v app_password="$APP_DB_PASSWORD" -f /docker-entrypoint-initdb.d/roles.psql'`
  after `wn up -d db` has given the container the new values, then `wn up -d`.
- Redis password, metrics and admin tokens: edit the file and `wn up -d`.
- Public API keys: `wn exec api python -m worldnexus.apikeys revoke PREFIX`.

## Existing database (no fresh volume)

The role script runs automatically only when the database volume is created.
For a database that already exists (for example one first deployed with the
development compose file), run `roles.psql` as above; it is idempotent. It
transfers ownership of the database and schema to `worldnexus_migrator`;
tables created earlier by another role must be reassigned once:
`REASSIGN OWNED BY <old role> TO worldnexus_migrator;` (as the superuser).
