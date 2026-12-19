"""AI-assisted extraction: extraction runs and key statements.

- ``analysis_extraction_run``: how one record version's content was interpreted
  (model, verified against the text, or rules), with versions, event time,
  uncertain fields, rejected model items and any fallback reason.
- ``analysis_statement``: key factual statements, verbatim with offsets, and
  their modality (asserted, reported, speculative).

See ADR-0025.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-18 19:11:16.026996+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "analysis_extraction_run",
        sa.Column("content_id", sa.UUID(), nullable=False),
        sa.Column("job_id", sa.UUID(), nullable=False),
        sa.Column("method", sa.String(length=16), nullable=False),
        sa.Column("model_name", sa.String(length=200), nullable=False),
        sa.Column("prompt_version", sa.String(length=100), nullable=True),
        sa.Column("rules_version", sa.String(length=100), nullable=False),
        sa.Column("event_time_text", sa.String(length=200), nullable=True),
        sa.Column("event_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("event_time_precision", sa.String(length=16), nullable=True),
        sa.Column("event_time_uncertain", sa.Boolean(), nullable=False),
        sa.Column("uncertain_fields", postgresql.ARRAY(sa.String(length=64)), nullable=False),
        sa.Column("rejected", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("fallback_reason", sa.String(length=400), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("id", sa.UUID(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "jsonb_typeof(rejected) = 'array'",
            name=op.f("ck_analysis_extraction_run_rejected_array"),
        ),
        sa.CheckConstraint(
            "method = 'rule' OR prompt_version IS NOT NULL",
            name=op.f("ck_analysis_extraction_run_model_has_prompt_version"),
        ),
        sa.CheckConstraint(
            "method IN ('model', 'rule')", name=op.f("ck_analysis_extraction_run_method")
        ),
        sa.ForeignKeyConstraint(
            ["content_id"],
            ["analysis_record_content.id"],
            name=op.f("fk_analysis_extraction_run_content_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["analysis_processing_job.id"],
            name=op.f("fk_analysis_extraction_run_job_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_analysis_extraction_run")),
        sa.UniqueConstraint("content_id", name=op.f("uq_analysis_extraction_run_content_id")),
    )
    op.create_index(
        op.f("ix_analysis_extraction_run_job_id"),
        "analysis_extraction_run",
        ["job_id"],
        unique=False,
    )
    op.create_table(
        "analysis_statement",
        sa.Column("run_id", sa.UUID(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("statement", sa.Text(), nullable=False),
        sa.Column("char_start", sa.Integer(), nullable=False),
        sa.Column("char_end", sa.Integer(), nullable=False),
        sa.Column(
            "modality",
            sa.Enum(
                "asserted",
                "reported",
                "speculative",
                name="modality",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("attributed_to", sa.String(length=200), nullable=True),
        sa.Column("method", sa.String(length=16), nullable=False),
        sa.Column("cues", postgresql.ARRAY(sa.String(length=40)), nullable=False),
        sa.Column("modality_overridden", sa.Boolean(), nullable=False),
        sa.Column("id", sa.UUID(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "btrim(statement) <> ''", name=op.f("ck_analysis_statement_statement_not_blank")
        ),
        sa.CheckConstraint(
            "char_length(statement) <= 2000", name=op.f("ck_analysis_statement_statement_length")
        ),
        sa.CheckConstraint(
            "char_start >= 0 AND char_end > char_start", name=op.f("ck_analysis_statement_span")
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["analysis_extraction_run.id"],
            name=op.f("fk_analysis_statement_run_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_analysis_statement")),
        sa.UniqueConstraint("run_id", "position", name=op.f("uq_analysis_statement_run_id")),
    )
    op.create_index(
        op.f("ix_analysis_statement_run_id"), "analysis_statement", ["run_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_analysis_statement_run_id"), table_name="analysis_statement")
    op.drop_table("analysis_statement")
    op.drop_index(op.f("ix_analysis_extraction_run_job_id"), table_name="analysis_extraction_run")
    op.drop_table("analysis_extraction_run")
