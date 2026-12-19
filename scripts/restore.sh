#!/bin/sh
# Restore a production database from a backup made by scripts/backup.sh
# (docs/deployment/operations.md). DESTRUCTIVE: replaces the current data.
#
#   scripts/restore.sh backups/worldnexus-20261219T030000Z.dump
#
# Stops the API, workers and beat, restores into the existing database as the
# superuser, re-applies the role grants, and starts everything again. The
# migrate job then upgrades the schema if the dump is older than the images.
set -eu

COMPOSE="${COMPOSE:-docker compose -f docker-compose.prod.yml --env-file .env.production}"
dump="${1:?usage: scripts/restore.sh <dump file>}"
[ -f "$dump" ] || { echo "No such file: $dump" >&2; exit 1; }

if [ "${RESTORE_CONFIRM:-}" != "yes" ]; then
    printf 'This replaces ALL data in the production database with %s.\nType "restore" to continue: ' "$dump"
    read -r answer
    [ "$answer" = "restore" ] || { echo "Aborted."; exit 1; }
fi

$COMPOSE stop caddy api worker analysis-worker beat
$COMPOSE up -d --wait db

# --clean --if-exists drops each object before recreating it; objects keep the
# owner recorded in the dump (the migrator role).
$COMPOSE exec -T db sh -c 'pg_restore --username postgres --dbname "$POSTGRES_DB" --clean --if-exists --no-privileges --exit-on-error' < "$dump"
$COMPOSE exec -T db sh -c 'psql -v ON_ERROR_STOP=1 --username postgres --dbname "$POSTGRES_DB" -v db="$POSTGRES_DB" -v migrator_password="$MIGRATOR_DB_PASSWORD" -v app_password="$APP_DB_PASSWORD" -f /docker-entrypoint-initdb.d/roles.psql' > /dev/null

$COMPOSE up -d --wait
echo "Restored $dump."
