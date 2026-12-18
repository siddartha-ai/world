# Modules

Each subdirectory is one bounded context of the modular monolith
([ADR-0002](../../../../../docs/decisions/0002-modular-monolith.md)).
Modules are created when their roadmap phase begins. The exception is the
database schema, which was built early for five modules at the project
owner's request ([ADR-0017](../../../../../docs/decisions/0017-initial-domain-schema.md)).
Those modules have `models.py` and `repository.py` only so far:

| Module | Phase | Exists today |
|---|---|---|
| `sources`, `events` | 2 | tables + repositories |
| `geo` | 3 | `geo_country` + repository |
| `news` | 3 | |
| `weather` | 4 | |
| `markets` | 5 | |
| `cyber` | 6 | |
| `analysis` | 7 | summaries, claims, evidence + repositories |
| `identity` | 8 | `identity_user` + repository |

Schema reference and ER diagram: [docs/architecture/database.md](../../../../../docs/architecture/database.md).
Every module's models are imported by `worldnexus/schema.py` for Alembic and tests.

Required layout for every module:

```
<name>/
  __init__.py     public interface: the ONLY thing other modules may import
  router.py       FastAPI routes; no business logic, no SQL
  schemas.py      Pydantic v2 DTOs
  models.py       SQLAlchemy 2 models; tables named <name>_<entity>
  repository.py   all SQL for this module; flushes, never commits
  service.py      business logic; no HTTP types
  tasks.py        thin, idempotent Celery tasks calling the service
  connectors/     (ingesting modules) one adapter per external source
```

Cross-module foreign keys may only point into `events`, `geo` and `sources`,
and are declared by table name (`ForeignKey("events_event.id")`). Never import
another module's models to build a relationship.
