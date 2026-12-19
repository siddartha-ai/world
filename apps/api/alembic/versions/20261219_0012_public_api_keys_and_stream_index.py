"""Public API keys and the event stream index.

- ``identity_api_key``: keys for the public API. Only a SHA-256 hash of each key
  is stored, with its short public prefix, an operator-chosen name, an optional
  per-key rate limit and the revocation time. No personal data.
- ``ix_events_event_first_seen_at_id``: the ``(first_seen_at, id)`` keyset that
  ``GET /api/v1/stream/events`` follows.

See ADR-0034.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-19 11:15:09.765188+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "identity_api_key",
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("prefix", sa.String(length=16), nullable=False),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("rate_limit_per_minute", sa.Integer(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("btrim(name) <> ''", name=op.f("ck_identity_api_key_name_not_blank")),
        sa.CheckConstraint(
            "key_hash ~ '^[0-9a-f]{64}$'", name=op.f("ck_identity_api_key_key_hash_format")
        ),
        sa.CheckConstraint(
            "prefix ~ '^[a-z0-9]{8,16}$'", name=op.f("ck_identity_api_key_prefix_format")
        ),
        sa.CheckConstraint(
            "rate_limit_per_minute IS NULL OR rate_limit_per_minute >= 0",
            name=op.f("ck_identity_api_key_rate_limit_not_negative"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_identity_api_key")),
        sa.UniqueConstraint("prefix", name=op.f("uq_identity_api_key_prefix")),
    )
    op.create_index(
        "ix_events_event_first_seen_at_id", "events_event", ["first_seen_at", "id"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_events_event_first_seen_at_id", table_name="events_event")
    op.drop_table("identity_api_key")
