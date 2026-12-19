"""AI analyst: an audit record per answer.

- ``analysis_analyst_answer``: the question, how it was answered (model,
  search or no_evidence), the model and prompt version, the parsed question,
  the passages retrieved and cited, and any fallback reason.

See ADR-0026.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-19 01:00:23.842940+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "analysis_analyst_answer",
        sa.Column("question", sa.String(length=500), nullable=False),
        sa.Column("mode", sa.String(length=16), nullable=False),
        sa.Column("model_name", sa.String(length=200), nullable=True),
        sa.Column("prompt_version", sa.String(length=100), nullable=True),
        sa.Column("interpreted", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("retrieved_passage_ids", postgresql.ARRAY(sa.UUID()), nullable=False),
        sa.Column("cited_passage_ids", postgresql.ARRAY(sa.UUID()), nullable=False),
        sa.Column("insufficient_evidence", sa.Boolean(), nullable=False),
        sa.Column("fallback_reason", sa.String(length=400), nullable=True),
        sa.Column("id", sa.UUID(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "btrim(question) <> ''", name=op.f("ck_analysis_analyst_answer_question_not_blank")
        ),
        sa.CheckConstraint(
            "mode <> 'model' OR model_name IS NOT NULL",
            name=op.f("ck_analysis_analyst_answer_model_is_named"),
        ),
        sa.CheckConstraint(
            "mode IN ('model', 'search', 'no_evidence')",
            name=op.f("ck_analysis_analyst_answer_mode"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_analysis_analyst_answer")),
    )
    op.create_index(
        "ix_analysis_analyst_answer_created_at",
        "analysis_analyst_answer",
        ["created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_analysis_analyst_answer_created_at", table_name="analysis_analyst_answer")
    op.drop_table("analysis_analyst_answer")
