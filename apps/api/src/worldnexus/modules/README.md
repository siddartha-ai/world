# Modules

Each subdirectory is one bounded context of the modular monolith
([ADR-0002](../../../../../docs/decisions/0002-modular-monolith.md)).
Modules are created when their roadmap phase begins. The exception is the
database schema, which was built early for five modules at the project
owner's request ([ADR-0017](../../../../../docs/decisions/0017-initial-domain-schema.md)),
the canonical event format, also at the owner's request
([ADR-0018](../../../../../docs/decisions/0018-canonical-event-format.md)),
and the external data provider framework in `sources`
([ADR-0019](../../../../../docs/decisions/0019-provider-framework.md)).
So far those modules have `models.py` and `repository.py`, plus:

| Module | Phase | Exists today |
|---|---|---|
| `sources` | 2 | tables + repositories; `service.py` with record key ↔ id lookups and provider status; `providers/` framework, `router.py` (`/providers`), `schemas.py` ([ADR-0019](../../../../../docs/decisions/0019-provider-framework.md)) |
| `events` | 2 | tables + repositories; `schemas.py` (canonical event), `taxonomy.py`, `service.py` (store/load canonical events) |
| `geo` | 3 | `geo_country` + repository; `service.py` with country code ↔ id lookups |
| `news` | 3 | `news_article`: headlines by topic, connector, ingestion, `router.py` (`/headlines`) ([ADR-0044](../../../../../docs/decisions/0044-news-headlines-and-domain-pages.md)) |
| `weather` | 4 | |
| `markets` | 5 | |
| `cyber` | 6 | |
| `analysis` | 7 | summaries, claims, evidence + repositories |
| `scenarios` | 7 | Scenario Lab: deterministic models (`engine.py`, `library.py`), `scenarios_scenario`, service and `router.py` (`/scenarios`) ([ADR-0032](../../../../../docs/decisions/0032-scenario-lab.md)) |
| `live` | 2 | live layers on the globe: three providers, orbit math, snapshots in Redis (no tables), `router.py` (`/live`) ([ADR-0043](../../../../../docs/decisions/0043-live-layers.md)) |
| `identity` | 8 | `identity_user` + repository; public API keys (`identity_api_key`, service, `python -m worldnexus.apikeys`, ADR-0034) |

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
