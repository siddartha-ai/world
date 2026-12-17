# Modules

Each subdirectory is one bounded context of the modular monolith
([ADR-0002](../../../../../docs/decisions/0002-modular-monolith.md)).
**No modules exist yet.** They are created when their roadmap phase begins:

| Module | Phase |
|---|---|
| `sources`, `events` | 2 |
| `news`, `geo` | 3 |
| `weather` | 4 |
| `markets` | 5 |
| `cyber` | 6 |
| `analysis` | 7 |
| `identity` | 8 |

Required layout for every module:

```
<name>/
  __init__.py     public interface: the ONLY thing other modules may import
  router.py       FastAPI routes; no business logic, no SQL
  schemas.py      Pydantic v2 DTOs
  models.py       SQLAlchemy 2 models; tables named <name>_<entity>
  repository.py   all SQL for this module
  service.py      business logic; no HTTP types
  tasks.py        thin, idempotent Celery tasks calling the service
  connectors/     (ingesting modules) one adapter per external source
```
