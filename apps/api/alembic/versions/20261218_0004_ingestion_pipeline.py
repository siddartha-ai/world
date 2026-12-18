"""Ingestion pipeline: per-run statistics and one event per origin record.

- ``sources_ingestion_run.stats``: extra counters written by the pipeline
  (events created, updated and retracted, unchanged records, duration).
- ``uq_events_event_source_origin_record``: a source record is the origin of
  at most one event, so re-ingesting it can never create a duplicate event.

See ADR-0020.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "sources_ingestion_run",
        sa.Column(
            "stats",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "stats_object", "sources_ingestion_run", "jsonb_typeof(stats) = 'object'"
    )
    op.create_index(
        "uq_events_event_source_origin_record",
        "events_event_source",
        ["source_record_id"],
        unique=True,
        postgresql_where=sa.text("role = 'origin'"),
    )


def downgrade() -> None:
    op.drop_index("uq_events_event_source_origin_record", table_name="events_event_source")
    op.drop_constraint("stats_object", "sources_ingestion_run", type_="check")
    op.drop_column("sources_ingestion_run", "stats")
