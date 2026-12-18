"""Intelligence processing pipeline: jobs, stage runs, content, entities, passages, links.

- ``analysis_pipeline_cursor``: position in the source record change feed.
- ``analysis_processing_job`` / ``analysis_stage_run``: one job per record version and
  pipeline version, with each stage's status, timing, version, output or error.
- ``analysis_record_content``: extracted text (verbatim) and its normalized form.
- ``analysis_classification`` / ``analysis_extracted_entity``: derived per content.
- ``analysis_evidence_passage``: citable passages with provenance and full-text search.
- ``analysis_event_link``: rule-found relationships between events.
- ``analysis_event_summary`` / ``analysis_claim``: ``producer`` gains ``rule``; machine
  output (model or rule set) must name what produced it.
- ``sources_source_record``: index on ``(updated_at, id)`` for the change feed.

See ADR-0024.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-18 16:05:17.104456+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Tables with an updated_at column, kept current by the set_updated_at trigger (0002).
TIMESTAMPED = ("analysis_pipeline_cursor", "analysis_processing_job")
PRODUCER_TABLES = ("analysis_event_summary", "analysis_claim")


def _producer_constraints(values: str, attributed: str) -> None:
    for table in PRODUCER_TABLES:
        op.drop_constraint(op.f(f"ck_{table}_producer"), table, type_="check")
        op.create_check_constraint(op.f(f"ck_{table}_producer"), table, f"producer IN ({values})")
        op.drop_constraint(op.f(f"ck_{table}_ai_is_attributed"), table, type_="check")
        op.create_check_constraint(op.f(f"ck_{table}_ai_is_attributed"), table, attributed)


def upgrade() -> None:
    op.create_table(
        "analysis_pipeline_cursor",
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("position_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("position_id", sa.UUID(), nullable=True),
        sa.Column("id", sa.UUID(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_analysis_pipeline_cursor")),
        sa.UniqueConstraint("name", name=op.f("uq_analysis_pipeline_cursor_name")),
    )
    op.create_table(
        "analysis_processing_job",
        sa.Column("source_record_id", sa.UUID(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("pipeline_version", sa.String(length=100), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "running",
                "succeeded",
                "failed",
                "dead",
                "superseded",
                name="status",
                native_enum=False,
                create_constraint=True,
            ),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column(
            "next_attempt_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_by", sa.String(length=200), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("last_error_stage", sa.String(length=64), nullable=True),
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
            "(status = 'running') = (locked_at IS NOT NULL)",
            name=op.f("ck_analysis_processing_job_locked_iff_running"),
        ),
        sa.CheckConstraint(
            "content_hash ~ '^[0-9a-f]{64}$'",
            name=op.f("ck_analysis_processing_job_content_hash_sha256"),
        ),
        sa.CheckConstraint(
            "status NOT IN ('failed', 'dead') OR last_error IS NOT NULL",
            name=op.f("ck_analysis_processing_job_failure_has_error"),
        ),
        sa.CheckConstraint(
            "attempts >= 0 AND max_attempts >= 1",
            name=op.f("ck_analysis_processing_job_attempts_range"),
        ),
        sa.ForeignKeyConstraint(
            ["source_record_id"],
            ["sources_source_record.id"],
            name=op.f("fk_analysis_processing_job_source_record_id"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_analysis_processing_job")),
        sa.UniqueConstraint(
            "source_record_id",
            "content_hash",
            "pipeline_version",
            name="uq_analysis_processing_job_record_version",
        ),
    )
    op.create_index(
        "ix_analysis_processing_job_due",
        "analysis_processing_job",
        ["status", "next_attempt_at"],
        unique=False,
    )
    op.create_index(
        "ix_analysis_processing_job_updated_at",
        "analysis_processing_job",
        ["updated_at"],
        unique=False,
    )
    op.create_table(
        "analysis_event_link",
        sa.Column("from_event_id", sa.UUID(), nullable=False),
        sa.Column("to_event_id", sa.UUID(), nullable=False),
        sa.Column(
            "link_type",
            sa.Enum(
                "same_incident",
                "possibly_same_incident",
                "shared_actor",
                "co_located",
                name="link_type",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("rule", sa.String(length=64), nullable=False),
        sa.Column("rule_version", sa.String(length=32), nullable=False),
        sa.Column("score", sa.Numeric(precision=5, scale=4), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("evidence", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("job_id", sa.UUID(), nullable=True),
        sa.Column("id", sa.UUID(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "from_event_id <> to_event_id", name=op.f("ck_analysis_event_link_not_self")
        ),
        sa.CheckConstraint(
            "score IS NULL OR (score >= 0 AND score <= 1)",
            name=op.f("ck_analysis_event_link_score_range"),
        ),
        sa.ForeignKeyConstraint(
            ["from_event_id"],
            ["events_event.id"],
            name=op.f("fk_analysis_event_link_from_event_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["analysis_processing_job.id"],
            name=op.f("fk_analysis_event_link_job_id"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["to_event_id"],
            ["events_event.id"],
            name=op.f("fk_analysis_event_link_to_event_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_analysis_event_link")),
        sa.UniqueConstraint(
            "from_event_id",
            "to_event_id",
            "link_type",
            "rule_version",
            name="uq_analysis_event_link_pair",
        ),
    )
    op.create_index(
        "ix_analysis_event_link_to_event_id", "analysis_event_link", ["to_event_id"], unique=False
    )
    op.create_index(
        "ix_analysis_event_link_job_id", "analysis_event_link", ["job_id"], unique=False
    )
    op.create_table(
        "analysis_record_content",
        sa.Column("job_id", sa.UUID(), nullable=False),
        sa.Column("source_record_id", sa.UUID(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("original_fields", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("normalized_text", sa.Text(), nullable=False),
        sa.Column("normalized_hash", sa.String(length=64), nullable=False),
        sa.Column("language", sa.String(length=35), nullable=False),
        sa.Column("is_current", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("id", sa.UUID(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "jsonb_typeof(original_fields) = 'array'",
            name=op.f("ck_analysis_record_content_original_fields_array"),
        ),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["analysis_processing_job.id"],
            name=op.f("fk_analysis_record_content_job_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_record_id"],
            ["sources_source_record.id"],
            name=op.f("fk_analysis_record_content_source_record_id"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_analysis_record_content")),
        sa.UniqueConstraint("job_id", name=op.f("uq_analysis_record_content_job_id")),
    )
    op.create_index(
        op.f("ix_analysis_record_content_normalized_hash"),
        "analysis_record_content",
        ["normalized_hash"],
        unique=False,
    )
    op.create_index(
        op.f("ix_analysis_record_content_source_record_id"),
        "analysis_record_content",
        ["source_record_id"],
        unique=False,
    )
    op.create_index(
        "uq_analysis_record_content_current",
        "analysis_record_content",
        ["source_record_id"],
        unique=True,
        postgresql_where=sa.text("is_current"),
    )
    op.create_table(
        "analysis_stage_run",
        sa.Column("job_id", sa.UUID(), nullable=False),
        sa.Column("stage", sa.String(length=64), nullable=False),
        sa.Column("stage_version", sa.String(length=32), nullable=False),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "succeeded",
                "skipped",
                "failed",
                name="status",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column(
            "output", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True
        ),
        sa.Column("error_type", sa.String(length=200), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("id", sa.UUID(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status <> 'failed' OR error_message IS NOT NULL",
            name=op.f("ck_analysis_stage_run_failed_has_error"),
        ),
        sa.CheckConstraint(
            "finished_at >= started_at AND duration_ms >= 0",
            name=op.f("ck_analysis_stage_run_timing"),
        ),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["analysis_processing_job.id"],
            name=op.f("fk_analysis_stage_run_job_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_analysis_stage_run")),
    )
    op.create_index(
        "ix_analysis_stage_run_failed",
        "analysis_stage_run",
        ["created_at"],
        unique=False,
        postgresql_where=sa.text("status = 'failed'"),
    )
    op.create_index(
        "ix_analysis_stage_run_job_stage", "analysis_stage_run", ["job_id", "stage"], unique=False
    )
    op.create_table(
        "analysis_classification",
        sa.Column("content_id", sa.UUID(), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=True),
        sa.Column("subcategory", sa.String(length=64), nullable=True),
        sa.Column("confidence", sa.Numeric(precision=5, scale=4), nullable=False),
        sa.Column("uncertain", sa.Boolean(), nullable=False),
        sa.Column("method", sa.String(length=32), nullable=False),
        sa.Column("classifier_version", sa.String(length=100), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("id", sa.UUID(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name=op.f("ck_analysis_classification_confidence_range"),
        ),
        sa.CheckConstraint(
            "subcategory IS NULL OR category IS NOT NULL",
            name=op.f("ck_analysis_classification_subcategory_needs_category"),
        ),
        sa.ForeignKeyConstraint(
            ["content_id"],
            ["analysis_record_content.id"],
            name=op.f("fk_analysis_classification_content_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_analysis_classification")),
        sa.UniqueConstraint("content_id", name=op.f("uq_analysis_classification_content_id")),
    )
    op.create_table(
        "analysis_evidence_passage",
        sa.Column("content_id", sa.UUID(), nullable=False),
        sa.Column("source_record_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=True),
        sa.Column("source_slug", sa.String(length=64), nullable=False),
        sa.Column("source_name", sa.String(length=200), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("category", sa.String(length=64), nullable=True),
        sa.Column(
            "country_codes",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
        ),
        sa.Column("field", sa.String(length=200), nullable=False),
        sa.Column("passage_index", sa.Integer(), nullable=False),
        sa.Column("char_start", sa.Integer(), nullable=False),
        sa.Column("char_end", sa.Integer(), nullable=False),
        sa.Column("passage", sa.Text(), nullable=False),
        sa.Column(
            "flags",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
        ),
        sa.Column("is_current", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            sa.Computed("to_tsvector('english'::regconfig, passage)", persisted=True),
            nullable=False,
        ),
        sa.Column("id", sa.UUID(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "btrim(passage) <> ''", name=op.f("ck_analysis_evidence_passage_passage_not_blank")
        ),
        sa.CheckConstraint(
            "source_url IS NULL OR source_url ~ '^https?://[^[:space:]]+$'",
            name=op.f("ck_analysis_evidence_passage_source_url_http"),
        ),
        sa.CheckConstraint(
            "char_length(passage) <= 4000", name=op.f("ck_analysis_evidence_passage_passage_length")
        ),
        sa.CheckConstraint(
            "char_start >= 0 AND char_end > char_start",
            name=op.f("ck_analysis_evidence_passage_span"),
        ),
        sa.ForeignKeyConstraint(
            ["content_id"],
            ["analysis_record_content.id"],
            name=op.f("fk_analysis_evidence_passage_content_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events_event.id"],
            name=op.f("fk_analysis_evidence_passage_event_id"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["source_record_id"],
            ["sources_source_record.id"],
            name=op.f("fk_analysis_evidence_passage_source_record_id"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_analysis_evidence_passage")),
        sa.UniqueConstraint(
            "content_id", "passage_index", name="uq_analysis_evidence_passage_index"
        ),
    )
    op.create_index(
        "ix_analysis_evidence_passage_countries",
        "analysis_evidence_passage",
        ["country_codes"],
        unique=False,
        postgresql_using="gin",
    )
    op.create_index(
        "ix_analysis_evidence_passage_current_time",
        "analysis_evidence_passage",
        ["occurred_at"],
        unique=False,
        postgresql_where=sa.text("is_current"),
    )
    op.create_index(
        "ix_analysis_evidence_passage_event_id",
        "analysis_evidence_passage",
        ["event_id"],
        unique=False,
    )
    op.create_index(
        "ix_analysis_evidence_passage_search",
        "analysis_evidence_passage",
        ["search_vector"],
        unique=False,
        postgresql_using="gin",
    )
    op.create_index(
        "ix_analysis_evidence_passage_source_record_id",
        "analysis_evidence_passage",
        ["source_record_id"],
        unique=False,
    )
    op.create_table(
        "analysis_extracted_entity",
        sa.Column("content_id", sa.UUID(), nullable=False),
        sa.Column("entity_type", sa.String(length=32), nullable=False),
        sa.Column("surface_text", sa.String(length=500), nullable=False),
        sa.Column("normalized", sa.String(length=500), nullable=False),
        sa.Column("char_start", sa.Integer(), nullable=True),
        sa.Column("char_end", sa.Integer(), nullable=True),
        sa.Column("confidence", sa.Numeric(precision=5, scale=4), nullable=False),
        sa.Column("uncertain", sa.Boolean(), nullable=False),
        sa.Column("method", sa.String(length=32), nullable=False),
        sa.Column("extractor_version", sa.String(length=100), nullable=False),
        sa.Column("attributes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("id", sa.UUID(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "btrim(surface_text) <> ''",
            name=op.f("ck_analysis_extracted_entity_surface_text_not_blank"),
        ),
        sa.CheckConstraint(
            "(char_start IS NULL) = (char_end IS NULL) AND (char_start IS NULL OR "
            "(char_start >= 0 AND char_end > char_start))",
            name=op.f("ck_analysis_extracted_entity_span"),
        ),
        sa.CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name=op.f("ck_analysis_extracted_entity_confidence_range"),
        ),
        sa.ForeignKeyConstraint(
            ["content_id"],
            ["analysis_record_content.id"],
            name=op.f("fk_analysis_extracted_entity_content_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_analysis_extracted_entity")),
    )
    op.create_index(
        "ix_analysis_extracted_entity_content_id",
        "analysis_extracted_entity",
        ["content_id"],
        unique=False,
    )
    op.create_index(
        "ix_analysis_extracted_entity_type_normalized",
        "analysis_extracted_entity",
        ["entity_type", "normalized"],
        unique=False,
    )
    op.create_index(
        "ix_sources_source_record_updated_at_id",
        "sources_source_record",
        ["updated_at", "id"],
        unique=False,
    )
    for table in TIMESTAMPED:
        op.execute(
            f"CREATE TRIGGER trg_{table}_updated_at BEFORE UPDATE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION set_updated_at()"
        )
    _producer_constraints(
        "'ai', 'human', 'rule'",
        "producer = 'human' OR (model_name IS NOT NULL AND prompt_version IS NOT NULL)",
    )


def downgrade() -> None:
    # Rule-produced summaries and claims cannot be represented before 0006.
    for table in ("analysis_claim", "analysis_event_summary"):
        op.execute(f"DELETE FROM {table} WHERE producer = 'rule'")  # noqa: S608 - fixed names
    _producer_constraints(
        "'ai', 'human'",
        "producer <> 'ai' OR (model_name IS NOT NULL AND prompt_version IS NOT NULL)",
    )
    for table in reversed(TIMESTAMPED):
        op.execute(f"DROP TRIGGER trg_{table}_updated_at ON {table}")
    op.drop_index("ix_sources_source_record_updated_at_id", table_name="sources_source_record")
    op.drop_index(
        "ix_analysis_extracted_entity_type_normalized", table_name="analysis_extracted_entity"
    )
    op.drop_index("ix_analysis_extracted_entity_content_id", table_name="analysis_extracted_entity")
    op.drop_table("analysis_extracted_entity")
    op.drop_index(
        "ix_analysis_evidence_passage_source_record_id", table_name="analysis_evidence_passage"
    )
    op.drop_index(
        "ix_analysis_evidence_passage_search",
        table_name="analysis_evidence_passage",
        postgresql_using="gin",
    )
    op.drop_index("ix_analysis_evidence_passage_event_id", table_name="analysis_evidence_passage")
    op.drop_index(
        "ix_analysis_evidence_passage_current_time",
        table_name="analysis_evidence_passage",
        postgresql_where=sa.text("is_current"),
    )
    op.drop_index(
        "ix_analysis_evidence_passage_countries",
        table_name="analysis_evidence_passage",
        postgresql_using="gin",
    )
    op.drop_table("analysis_evidence_passage")
    op.drop_table("analysis_classification")
    op.drop_index("ix_analysis_stage_run_job_stage", table_name="analysis_stage_run")
    op.drop_index(
        "ix_analysis_stage_run_failed",
        table_name="analysis_stage_run",
        postgresql_where=sa.text("status = 'failed'"),
    )
    op.drop_table("analysis_stage_run")
    op.drop_index(
        "uq_analysis_record_content_current",
        table_name="analysis_record_content",
        postgresql_where=sa.text("is_current"),
    )
    op.drop_index(
        op.f("ix_analysis_record_content_source_record_id"), table_name="analysis_record_content"
    )
    op.drop_index(
        op.f("ix_analysis_record_content_normalized_hash"), table_name="analysis_record_content"
    )
    op.drop_table("analysis_record_content")
    op.drop_index("ix_analysis_event_link_job_id", table_name="analysis_event_link")
    op.drop_index("ix_analysis_event_link_to_event_id", table_name="analysis_event_link")
    op.drop_table("analysis_event_link")
    op.drop_index("ix_analysis_processing_job_updated_at", table_name="analysis_processing_job")
    op.drop_index("ix_analysis_processing_job_due", table_name="analysis_processing_job")
    op.drop_table("analysis_processing_job")
    op.drop_table("analysis_pipeline_cursor")
