"""Enrichment and deduplication: derived facts, clusters, decisions, history, ISO countries.

- ``events_event.last_seen_at``: when any record of the event was last received.
- ``events_event_enrichment``: one row of derived facts per event.
- ``events_dedup_decision``: every deduplication decision, with signals and rationale.
- ``events_event_cluster`` / ``events_event_cluster_member``: reports grouped as one event.
- ``events_processing_step``: each event's processing history.
- ``geo_country``: loaded with ISO 3166-1 (Debian iso-codes via pycountry,
  docs/data-sources/iso-3166.md). Rows are inserted only when missing, so a
  later migration can apply a newer list.

See ADR-0021.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import pycountry
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Tables with an updated_at column, kept current by the set_updated_at trigger (0002).
TIMESTAMPED = ("events_event_enrichment", "events_event_cluster")


def _iso_countries() -> list[dict[str, str]]:
    return sorted(
        (
            {
                "iso_alpha2": country.alpha_2,
                "iso_alpha3": country.alpha_3,
                "iso_numeric": country.numeric,
                "name": country.name,
            }
            for country in pycountry.countries
        ),
        key=lambda row: row["iso_alpha2"],
    )


def upgrade() -> None:
    op.add_column(
        "events_event",
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    # Existing events were last seen, at the latest, when they last changed.
    op.execute("UPDATE events_event SET last_seen_at = last_updated_at")
    op.create_check_constraint(
        "seen_after_first_seen", "events_event", "last_seen_at >= first_seen_at"
    )
    op.create_table(
        "events_dedup_decision",
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("candidate_event_id", sa.UUID(), nullable=False),
        sa.Column(
            "outcome",
            sa.Enum(
                "duplicate",
                "near_duplicate",
                "possible_duplicate",
                "distinct",
                name="outcome",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column(
            "rule",
            sa.Enum(
                "blocked_category",
                "blocked_subcategory",
                "blocked_time",
                "blocked_distance",
                "shared_identifier",
                "same_title_time_place",
                "weighted_score",
                "needs_review",
                "low_similarity",
                name="rule",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("score", sa.Numeric(precision=5, scale=4), nullable=False),
        sa.Column("signals", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("rationale", sa.String(length=2000), nullable=False),
        sa.Column("grouped", sa.Boolean(), nullable=False),
        sa.Column("engine_version", sa.String(length=16), nullable=False),
        sa.Column("ingestion_run_id", sa.UUID(), nullable=True),
        sa.Column("id", sa.UUID(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "NOT grouped OR outcome IN ('duplicate', 'near_duplicate')",
            name=op.f("ck_events_dedup_decision_only_duplicates_grouped"),
        ),
        sa.CheckConstraint(
            "btrim(rationale) <> ''", name=op.f("ck_events_dedup_decision_rationale_not_blank")
        ),
        sa.CheckConstraint(
            "jsonb_typeof(signals) = 'object'", name=op.f("ck_events_dedup_decision_signals_object")
        ),
        sa.CheckConstraint(
            "event_id <> candidate_event_id", name=op.f("ck_events_dedup_decision_not_self")
        ),
        sa.CheckConstraint(
            "score IS NULL OR (score >= 0 AND score <= 1)",
            name=op.f("ck_events_dedup_decision_score_range"),
        ),
        sa.ForeignKeyConstraint(
            ["candidate_event_id"],
            ["events_event.id"],
            name=op.f("fk_events_dedup_decision_candidate_event_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events_event.id"],
            name=op.f("fk_events_dedup_decision_event_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["ingestion_run_id"],
            ["sources_ingestion_run.id"],
            name=op.f("fk_events_dedup_decision_ingestion_run_id"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_events_dedup_decision")),
    )
    op.create_index(
        "ix_events_dedup_decision_candidate_event_id",
        "events_dedup_decision",
        ["candidate_event_id"],
        unique=False,
    )
    op.create_index(
        "ix_events_dedup_decision_event_id",
        "events_dedup_decision",
        ["event_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_events_dedup_decision_ingestion_run_id",
        "events_dedup_decision",
        ["ingestion_run_id"],
        unique=False,
    )
    op.create_table(
        "events_event_cluster",
        sa.Column("category_id", sa.UUID(), nullable=False),
        sa.Column("representative_event_id", sa.UUID(), nullable=True),
        sa.Column("report_count", sa.Integer(), nullable=False),
        sa.Column("first_occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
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
            "last_seen_at >= first_seen_at", name=op.f("ck_events_event_cluster_seen_ordered")
        ),
        sa.CheckConstraint(
            "report_count >= 1", name=op.f("ck_events_event_cluster_report_count_positive")
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["events_category.id"],
            name=op.f("fk_events_event_cluster_category_id"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["representative_event_id"],
            ["events_event.id"],
            name=op.f("fk_events_event_cluster_representative_event_id"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_events_event_cluster")),
    )
    op.create_index(
        "ix_events_event_cluster_category_id", "events_event_cluster", ["category_id"], unique=False
    )
    op.create_index(
        "ix_events_event_cluster_last_seen_at",
        "events_event_cluster",
        ["last_seen_at"],
        unique=False,
    )
    op.create_index(
        "ix_events_event_cluster_representative_event_id",
        "events_event_cluster",
        ["representative_event_id"],
        unique=False,
    )
    op.create_table(
        "events_event_enrichment",
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("version", sa.String(length=16), nullable=False),
        sa.Column("normalized_title", sa.String(length=1000), nullable=False),
        sa.Column("title_tokens", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("title_key", sa.String(length=64), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("country_codes", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("primary_country_code", sa.String(length=2), nullable=True),
        sa.Column(
            "primary_country_method",
            sa.Enum(
                "source",
                "entity",
                "place_name",
                "actor_code",
                "actor_name",
                "text",
                name="primary_country_method",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=True,
        ),
        sa.Column(
            "location_status",
            sa.Enum(
                "valid",
                "missing",
                "suspect",
                name="location_status",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("usable_for_proximity", sa.Boolean(), nullable=False),
        sa.Column("day_precision", sa.Boolean(), nullable=False),
        sa.Column("subcategory", sa.String(length=64), nullable=True),
        sa.Column(
            "subcategory_method",
            sa.Enum(
                "source",
                "rule",
                name="subcategory_method",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=True,
        ),
        sa.Column("organizations", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("persons", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("named_locations", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("identifiers", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("enriched_at", sa.DateTime(timezone=True), nullable=False),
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
            "fingerprint ~ '^[0-9a-f]{64}$'",
            name=op.f("ck_events_event_enrichment_fingerprint_sha256"),
        ),
        sa.CheckConstraint(
            "jsonb_typeof(details) = 'object'",
            name=op.f("ck_events_event_enrichment_details_object"),
        ),
        sa.CheckConstraint(
            "primary_country_code IS NULL OR primary_country_code ~ '^[A-Z]{2}$'",
            name=op.f("ck_events_event_enrichment_primary_country_code_format"),
        ),
        sa.CheckConstraint(
            "title_key ~ '^[0-9a-f]{64}$'", name=op.f("ck_events_event_enrichment_title_key_sha256")
        ),
        sa.CheckConstraint(
            "(primary_country_code IS NULL) = (primary_country_method IS NULL)",
            name=op.f("ck_events_event_enrichment_primary_country_has_method"),
        ),
        sa.CheckConstraint(
            "(subcategory IS NULL) = (subcategory_method IS NULL)",
            name=op.f("ck_events_event_enrichment_subcategory_has_method"),
        ),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events_event.id"],
            name=op.f("fk_events_event_enrichment_event_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_events_event_enrichment")),
        sa.UniqueConstraint("event_id", name=op.f("uq_events_event_enrichment_event_id")),
    )
    op.create_index(
        "ix_events_event_enrichment_country_codes",
        "events_event_enrichment",
        ["country_codes"],
        unique=False,
        postgresql_using="gin",
    )
    op.create_index(
        "ix_events_event_enrichment_fingerprint",
        "events_event_enrichment",
        ["fingerprint"],
        unique=False,
    )
    op.create_index(
        "ix_events_event_enrichment_identifiers",
        "events_event_enrichment",
        ["identifiers"],
        unique=False,
        postgresql_using="gin",
    )
    op.create_index(
        "ix_events_event_enrichment_title_key",
        "events_event_enrichment",
        ["title_key"],
        unique=False,
    )
    op.create_table(
        "events_processing_step",
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column(
            "step",
            sa.Enum(
                "created",
                "updated",
                "retracted",
                "enriched",
                "deduplicated",
                "cluster_created",
                "cluster_joined",
                "cluster_kept",
                "cluster_left",
                "failed",
                name="step",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("pipeline_version", sa.String(length=16), nullable=False),
        sa.Column("summary", sa.String(length=1000), nullable=False),
        sa.Column(
            "details",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("ingestion_run_id", sa.UUID(), nullable=True),
        sa.Column("id", sa.UUID(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "btrim(summary) <> ''", name=op.f("ck_events_processing_step_summary_not_blank")
        ),
        sa.CheckConstraint(
            "jsonb_typeof(details) = 'object'",
            name=op.f("ck_events_processing_step_details_object"),
        ),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events_event.id"],
            name=op.f("fk_events_processing_step_event_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["ingestion_run_id"],
            ["sources_ingestion_run.id"],
            name=op.f("fk_events_processing_step_ingestion_run_id"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_events_processing_step")),
    )
    op.create_index(
        "ix_events_processing_step_event_id",
        "events_processing_step",
        ["event_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_events_processing_step_ingestion_run_id",
        "events_processing_step",
        ["ingestion_run_id"],
        unique=False,
    )
    op.create_table(
        "events_event_cluster_member",
        sa.Column("cluster_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("decision_id", sa.UUID(), nullable=True),
        sa.Column("id", sa.UUID(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["cluster_id"],
            ["events_event_cluster.id"],
            name=op.f("fk_events_event_cluster_member_cluster_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["decision_id"],
            ["events_dedup_decision.id"],
            name=op.f("fk_events_event_cluster_member_decision_id"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events_event.id"],
            name=op.f("fk_events_event_cluster_member_event_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_events_event_cluster_member")),
        sa.UniqueConstraint("event_id", name=op.f("uq_events_event_cluster_member_event_id")),
    )
    op.create_index(
        "ix_events_event_cluster_member_cluster_id",
        "events_event_cluster_member",
        ["cluster_id"],
        unique=False,
    )
    op.create_index(
        "ix_events_event_cluster_member_decision_id",
        "events_event_cluster_member",
        ["decision_id"],
        unique=False,
    )

    for table in TIMESTAMPED:
        op.execute(
            f"CREATE TRIGGER trg_{table}_updated_at BEFORE UPDATE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION set_updated_at()"
        )

    countries = sa.table(
        "geo_country",
        sa.column("iso_alpha2", sa.String),
        sa.column("iso_alpha3", sa.String),
        sa.column("iso_numeric", sa.String),
        sa.column("name", sa.String),
    )
    op.execute(postgresql.insert(countries).values(_iso_countries()).on_conflict_do_nothing())


def downgrade() -> None:
    codes = [row["iso_alpha2"] for row in _iso_countries()]
    op.execute(
        sa.text("DELETE FROM geo_country WHERE iso_alpha2 = ANY(:codes)").bindparams(codes=codes)
    )
    for table in reversed(TIMESTAMPED):
        op.execute(f"DROP TRIGGER trg_{table}_updated_at ON {table}")
    op.drop_table("events_event_cluster_member")
    op.drop_table("events_processing_step")
    op.drop_table("events_event_enrichment")
    op.drop_table("events_event_cluster")
    op.drop_table("events_dedup_decision")
    op.drop_constraint("seen_after_first_seen", "events_event", type_="check")
    op.drop_column("events_event", "last_seen_at")
