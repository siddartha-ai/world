"""Machine translations of record content.

- ``analysis_translation``: an English machine translation of one record
  content's normalized text, labelled with the model and prompt version, the
  language identified before translating and the one the model reported, and
  the outcome of reference-free checks (numbers kept, plausible length,
  changed). One per content and target language. The original text in
  ``analysis_record_content`` is never changed; rows are deleted with it.

See ADR-0039.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-21 07:40:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "analysis_translation",
        sa.Column("content_id", sa.UUID(), nullable=False),
        sa.Column("source_language", sa.String(length=35), nullable=False),
        sa.Column("model_source_language", sa.String(length=35), nullable=True),
        sa.Column("target_language", sa.String(length=35), nullable=False),
        sa.Column("translated_text", sa.Text(), nullable=False),
        sa.Column("method", sa.String(length=32), nullable=False),
        sa.Column("model_name", sa.String(length=200), nullable=False),
        sa.Column("prompt_version", sa.String(length=64), nullable=False),
        sa.Column("passed", sa.Boolean(), nullable=False),
        sa.Column("checks", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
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
            "btrim(translated_text) <> ''",
            name=op.f("ck_analysis_translation_translated_text_not_blank"),
        ),
        sa.CheckConstraint(
            "jsonb_typeof(checks) = 'object'", name=op.f("ck_analysis_translation_checks_object")
        ),
        sa.CheckConstraint(
            "method IN ('model')", name=op.f("ck_analysis_translation_method_known")
        ),
        sa.ForeignKeyConstraint(
            ["content_id"],
            ["analysis_record_content.id"],
            name=op.f("fk_analysis_translation_content_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_analysis_translation")),
        sa.UniqueConstraint(
            "content_id", "target_language", name=op.f("uq_analysis_translation_content_id")
        ),
    )


def downgrade() -> None:
    op.drop_table("analysis_translation")
