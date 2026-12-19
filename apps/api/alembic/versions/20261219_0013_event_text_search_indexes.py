"""Trigram indexes for event text search.

``GET /api/v1/events?q=`` matches a substring of the title or description with
``ILIKE '%…%'``, which a B-tree cannot serve. On 200,000 synthetic events the
search took 113 ms as a sequential scan and 13 ms with these GIN trigram
indexes (docs/deployment/performance.md).

``pg_trgm`` ships with PostgreSQL and is a trusted extension, so the database
owner can create it without superuser rights.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-19 17:30:00.000000+00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.create_index(
        "ix_events_event_title_trgm",
        "events_event",
        ["title"],
        postgresql_using="gin",
        postgresql_ops={"title": "gin_trgm_ops"},
    )
    op.create_index(
        "ix_events_event_description_trgm",
        "events_event",
        ["description"],
        postgresql_using="gin",
        postgresql_ops={"description": "gin_trgm_ops"},
    )


def downgrade() -> None:
    op.drop_index("ix_events_event_description_trgm", table_name="events_event")
    op.drop_index("ix_events_event_title_trgm", table_name="events_event")
    op.execute("DROP EXTENSION IF EXISTS pg_trgm")
