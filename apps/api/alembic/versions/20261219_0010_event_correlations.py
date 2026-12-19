"""Event correlation and knowledge graph.

- ``analysis_event_correlation``: a cross-category relationship from a driver
  event to an exposed event, with its relation type, label (directly
  documented, strongly supported, potential association, hypothesis),
  confidence, evidence, explanation, supporting source records, rule version,
  expiry and whether it is still active (with the reason when not).

See ADR-0028.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-19 03:03:41.707629+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "analysis_event_correlation",
        sa.Column("from_event_id", sa.UUID(), nullable=False),
        sa.Column("to_event_id", sa.UUID(), nullable=False),
        sa.Column(
            "relation_type",
            sa.Enum(
                "infrastructure_disruption",
                "commodity_exposure",
                "software_ecosystem_exposure",
                "industry_exposure",
                name="relation_type",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column(
            "label",
            sa.Enum(
                "directly_documented",
                "strongly_supported",
                "potential_association",
                "hypothesis",
                name="label",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("confidence", sa.Numeric(precision=5, scale=4), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("evidence", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("supporting_record_ids", postgresql.ARRAY(sa.UUID()), nullable=False),
        sa.Column("rule_version", sa.String(length=32), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("inactive_reason", sa.String(length=400), nullable=True),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("job_id", sa.UUID(), nullable=True),
        sa.Column("id", sa.UUID(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "btrim(explanation) <> ''",
            name=op.f("ck_analysis_event_correlation_explanation_not_blank"),
        ),
        sa.CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name=op.f("ck_analysis_event_correlation_confidence_range"),
        ),
        sa.CheckConstraint(
            "expires_at > evaluated_at",
            name=op.f("ck_analysis_event_correlation_expires_after_evaluation"),
        ),
        sa.CheckConstraint(
            "from_event_id <> to_event_id", name=op.f("ck_analysis_event_correlation_not_self")
        ),
        sa.CheckConstraint(
            "is_active OR inactive_reason IS NOT NULL",
            name=op.f("ck_analysis_event_correlation_inactive_has_reason"),
        ),
        sa.ForeignKeyConstraint(
            ["from_event_id"],
            ["events_event.id"],
            name=op.f("fk_analysis_event_correlation_from_event_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["analysis_processing_job.id"],
            name=op.f("fk_analysis_event_correlation_job_id"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["to_event_id"],
            ["events_event.id"],
            name=op.f("fk_analysis_event_correlation_to_event_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_analysis_event_correlation")),
        sa.UniqueConstraint(
            "from_event_id", "to_event_id", "relation_type", name="uq_analysis_event_correlation"
        ),
    )
    op.create_index(
        "ix_analysis_event_correlation_active_expiry",
        "analysis_event_correlation",
        ["expires_at"],
        unique=False,
        postgresql_where=sa.text("is_active"),
    )
    op.create_index(
        "ix_analysis_event_correlation_job_id",
        "analysis_event_correlation",
        ["job_id"],
        unique=False,
    )
    op.create_index(
        "ix_analysis_event_correlation_to_event_id",
        "analysis_event_correlation",
        ["to_event_id"],
        unique=False,
    )
    op.execute(
        "CREATE TRIGGER trg_analysis_event_correlation_updated_at BEFORE UPDATE ON "
        "analysis_event_correlation FOR EACH ROW EXECUTE FUNCTION set_updated_at()"
    )


def downgrade() -> None:
    op.execute(
        "DROP TRIGGER trg_analysis_event_correlation_updated_at ON analysis_event_correlation"
    )
    op.drop_index(
        "ix_analysis_event_correlation_to_event_id", table_name="analysis_event_correlation"
    )
    op.drop_index("ix_analysis_event_correlation_job_id", table_name="analysis_event_correlation")
    op.drop_index(
        "ix_analysis_event_correlation_active_expiry",
        table_name="analysis_event_correlation",
        postgresql_where=sa.text("is_active"),
    )
    op.drop_table("analysis_event_correlation")
