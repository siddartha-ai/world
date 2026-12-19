#!/bin/sh
# Production database roles (ADR-0037, WN-SEC-06). Runs once, as the
# PostgreSQL superuser, when the database volume is first created. For an
# existing database, run infra/postgres/prod-init/roles.psql with psql instead
# (docs/deployment/operations.md).
#
#   worldnexus_migrator  owns the schema; used only by the one-shot migrate job.
#   worldnexus_app       reads and writes rows; used by the API and workers.
#
# Neither role is a superuser, can create roles or databases, or bypass RLS.
# Passwords come from the environment (Docker secrets or .env.production).
set -eu

: "${MIGRATOR_DB_PASSWORD:?set MIGRATOR_DB_PASSWORD}"
: "${APP_DB_PASSWORD:?set APP_DB_PASSWORD}"

psql -v ON_ERROR_STOP=1 \
    --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    -v db="$POSTGRES_DB" \
    -v migrator_password="$MIGRATOR_DB_PASSWORD" \
    -v app_password="$APP_DB_PASSWORD" \
    -f /docker-entrypoint-initdb.d/roles.psql
