# Alembic migrations

One migration history for the whole monolith. Every schema change gets a
reviewed migration; production migrations are forward-only.

The database URL comes from `DATABASE_URL` (via `worldnexus` `Settings`),
never from `alembic.ini`.

```bash
make migrate                                   # apply all migrations (from repo root)
docker compose run --rm api alembic revision -m "describe change"   # new empty revision
```
