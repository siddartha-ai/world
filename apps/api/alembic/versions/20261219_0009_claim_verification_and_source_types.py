"""Evidence and source verification (ADR-0027).

- ``sources_source.source_type``: primary, official, news, aggregator or
  unknown, from provider metadata.
- ``analysis_claim``: basis (source_reported, rule_derived, ai_inference),
  claim key, current flag, report and independent-origin counts, confidence
  rationale and assessment time. Existing model-written claims get basis
  ``ai_inference``; claims of replaced summaries stop being current.
- ``analysis_claim_evidence``: label, origin, modality, publication and
  retrieval time, quality and quality flags.
- ``analysis_claim_history``: one row per change of a claim's assessment.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-19 02:34:08.931300+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "analysis_claim_history",
        sa.Column("claim_id", sa.UUID(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "unverified",
                "supported",
                "disputed",
                "refuted",
                name="status",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("is_current", sa.Boolean(), nullable=False),
        sa.Column("confidence", sa.Numeric(precision=5, scale=4), nullable=True),
        sa.Column("supporting_reports", sa.Integer(), nullable=False),
        sa.Column("contradicting_reports", sa.Integer(), nullable=False),
        sa.Column("independent_supporting", sa.Integer(), nullable=False),
        sa.Column("independent_contradicting", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("source_record_ids", postgresql.ARRAY(sa.UUID()), nullable=False),
        sa.Column("verification_version", sa.String(length=32), nullable=False),
        sa.Column("job_id", sa.UUID(), nullable=True),
        sa.Column("id", sa.UUID(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "btrim(reason) <> ''", name=op.f("ck_analysis_claim_history_reason_not_blank")
        ),
        sa.CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name=op.f("ck_analysis_claim_history_confidence_range"),
        ),
        sa.ForeignKeyConstraint(
            ["claim_id"],
            ["analysis_claim.id"],
            name=op.f("fk_analysis_claim_history_claim_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["analysis_processing_job.id"],
            name=op.f("fk_analysis_claim_history_job_id"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_analysis_claim_history")),
    )
    op.create_index(
        "ix_analysis_claim_history_claim_id_created_at",
        "analysis_claim_history",
        ["claim_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_analysis_claim_history_job_id", "analysis_claim_history", ["job_id"], unique=False
    )
    op.add_column(
        "analysis_claim",
        sa.Column(
            "basis",
            sa.Enum(
                "source_reported",
                "rule_derived",
                "ai_inference",
                name="basis",
                native_enum=False,
                create_constraint=True,
            ),
            server_default="rule_derived",
            nullable=False,
        ),
    )
    op.add_column("analysis_claim", sa.Column("claim_key", sa.String(length=120), nullable=True))
    op.add_column(
        "analysis_claim",
        sa.Column("is_current", sa.Boolean(), server_default=sa.text("true"), nullable=False),
    )
    op.add_column("analysis_claim", sa.Column("supporting_reports", sa.Integer(), nullable=True))
    op.add_column("analysis_claim", sa.Column("contradicting_reports", sa.Integer(), nullable=True))
    op.add_column(
        "analysis_claim", sa.Column("independent_supporting", sa.Integer(), nullable=True)
    )
    op.add_column(
        "analysis_claim", sa.Column("independent_contradicting", sa.Integer(), nullable=True)
    )
    op.add_column("analysis_claim", sa.Column("confidence_rationale", sa.Text(), nullable=True))
    op.add_column(
        "analysis_claim", sa.Column("assessed_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "analysis_claim", sa.Column("verification_version", sa.String(length=32), nullable=True)
    )
    op.create_index(
        "uq_analysis_claim_current_key",
        "analysis_claim",
        ["event_id", "claim_key"],
        unique=True,
        postgresql_where=sa.text("is_current AND claim_key IS NOT NULL"),
    )
    op.add_column(
        "analysis_claim_evidence",
        sa.Column(
            "label",
            sa.Enum(
                "primary_source",
                "secondary_reporting",
                "official_statement",
                "unverified_report",
                name="label",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=True,
        ),
    )
    op.add_column(
        "analysis_claim_evidence", sa.Column("origin_key", sa.String(length=300), nullable=True)
    )
    op.add_column(
        "analysis_claim_evidence", sa.Column("origin_note", sa.String(length=500), nullable=True)
    )
    op.add_column(
        "analysis_claim_evidence", sa.Column("modality", sa.String(length=16), nullable=True)
    )
    op.add_column(
        "analysis_claim_evidence",
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "analysis_claim_evidence",
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "analysis_claim_evidence",
        sa.Column(
            "quality",
            sa.Enum(
                "high", "medium", "low", name="quality", native_enum=False, create_constraint=True
            ),
            nullable=True,
        ),
    )
    op.add_column(
        "analysis_claim_evidence",
        sa.Column(
            "quality_flags",
            postgresql.ARRAY(sa.String(length=40)),
            server_default=sa.text("'{}'::varchar[]"),
            nullable=False,
        ),
    )
    op.add_column(
        "sources_source",
        sa.Column(
            "source_type", sa.String(length=16), server_default=sa.text("'unknown'"), nullable=False
        ),
    )
    op.create_check_constraint(
        op.f("ck_sources_source_source_type_known"),
        "sources_source",
        "source_type IN ('primary', 'official', 'news', 'aggregator', 'unknown')",
    )
    op.execute("UPDATE analysis_claim SET basis = 'ai_inference' WHERE producer = 'ai'")
    op.execute(
        "UPDATE analysis_claim c SET is_current = false FROM analysis_event_summary s"
        " WHERE c.summary_id = s.id AND NOT s.is_current"
    )
    op.create_check_constraint(
        op.f("ck_analysis_claim_key_for_source_claims"),
        "analysis_claim",
        "(basis = 'source_reported') = (claim_key IS NOT NULL)",
    )
    op.create_check_constraint(
        op.f("ck_analysis_claim_ai_basis_is_ai"),
        "analysis_claim",
        "basis <> 'ai_inference' OR producer = 'ai'",
    )
    op.create_check_constraint(
        op.f("ck_analysis_claim_counts_non_negative"),
        "analysis_claim",
        "supporting_reports >= 0 AND contradicting_reports >= 0"
        " AND independent_supporting >= 0 AND independent_contradicting >= 0",
    )
    op.create_check_constraint(
        op.f("ck_analysis_claim_independent_at_most_reports"),
        "analysis_claim",
        "independent_supporting <= supporting_reports"
        " AND independent_contradicting <= contradicting_reports",
    )
    op.create_check_constraint(
        op.f("ck_analysis_claim_evidence_modality_known"),
        "analysis_claim_evidence",
        "modality IS NULL OR modality IN ('asserted', 'reported', 'speculative')",
    )


def downgrade() -> None:
    for table, name in (
        ("analysis_claim_evidence", "modality_known"),
        ("analysis_claim", "independent_at_most_reports"),
        ("analysis_claim", "counts_non_negative"),
        ("analysis_claim", "ai_basis_is_ai"),
        ("analysis_claim", "key_for_source_claims"),
        ("sources_source", "source_type_known"),
    ):
        op.drop_constraint(op.f(f"ck_{table}_{name}"), table, type_="check")
    op.drop_column("sources_source", "source_type")
    op.drop_column("analysis_claim_evidence", "quality_flags")
    op.drop_column("analysis_claim_evidence", "quality")
    op.drop_column("analysis_claim_evidence", "retrieved_at")
    op.drop_column("analysis_claim_evidence", "published_at")
    op.drop_column("analysis_claim_evidence", "modality")
    op.drop_column("analysis_claim_evidence", "origin_note")
    op.drop_column("analysis_claim_evidence", "origin_key")
    op.drop_column("analysis_claim_evidence", "label")
    op.drop_index(
        "uq_analysis_claim_current_key",
        table_name="analysis_claim",
        postgresql_where=sa.text("is_current AND claim_key IS NOT NULL"),
    )
    op.drop_column("analysis_claim", "verification_version")
    op.drop_column("analysis_claim", "assessed_at")
    op.drop_column("analysis_claim", "confidence_rationale")
    op.drop_column("analysis_claim", "independent_contradicting")
    op.drop_column("analysis_claim", "independent_supporting")
    op.drop_column("analysis_claim", "contradicting_reports")
    op.drop_column("analysis_claim", "supporting_reports")
    op.drop_column("analysis_claim", "is_current")
    op.drop_column("analysis_claim", "claim_key")
    op.drop_column("analysis_claim", "basis")
    op.drop_index("ix_analysis_claim_history_job_id", table_name="analysis_claim_history")
    op.drop_index(
        "ix_analysis_claim_history_claim_id_created_at", table_name="analysis_claim_history"
    )
    op.drop_table("analysis_claim_history")
