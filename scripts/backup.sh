#!/bin/sh
# Back up a production deployment's database (docs/deployment/operations.md).
#
#   scripts/backup.sh [output-directory]     # default: ./backups
#
# Writes a compressed custom-format pg_dump, named by UTC time, and keeps the
# newest $BACKUP_KEEP files (default 14). Run it from the repository root, on
# the host, e.g. daily from cron. Copy the files off the host: a backup on the
# same disk does not survive losing the disk.
#
# Redis is not backed up: it holds the task queue, rate-limit counters, provider
# health and heartbeats, all of which rebuild themselves.
set -eu

COMPOSE="${COMPOSE:-docker compose -f docker-compose.prod.yml --env-file .env.production}"
OUT="${1:-./backups}"
KEEP="${BACKUP_KEEP:-14}"

mkdir -p "$OUT"
umask 077
file="$OUT/worldnexus-$(date -u +%Y%m%dT%H%M%SZ).dump"

# As the superuser inside the db container: no password leaves the container.
$COMPOSE exec -T db sh -c 'pg_dump --username postgres --format custom --compress 6 "$POSTGRES_DB"' > "$file.partial"
mv "$file.partial" "$file"
echo "Wrote $file ($(wc -c < "$file") bytes)"

# Keep the newest $KEEP dumps.
ls -1t "$OUT"/worldnexus-*.dump 2>/dev/null | tail -n +"$((KEEP + 1))" | while read -r old; do
    rm -f -- "$old"
    echo "Removed old backup $old"
done
