"""Canonical events: subcategory, severity level, confidence, timestamps, country, evidence.

Extends ``events_event`` to the canonical event format
(docs/architecture/canonical-events.md, ADR-0018), adds ``events_event_evidence``
and seeds the ten-category taxonomy into ``events_category``. The taxonomy is
WorldNexus's own vocabulary, not real-world data, and is copied here as literals
so this migration never changes when application code does;
``worldnexus.modules.events.taxonomy`` must stay in step (a test checks it).

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (slug, name, description, ((subcategory slug, name), ...)) per top-level category.
TAXONOMY: tuple[tuple[str, str, str, tuple[tuple[str, str], ...]], ...] = (
    (
        "geopolitics",
        "Geopolitics",
        "Conflict, political violence, elections, diplomacy and sanctions.",
        (
            ("armed-conflict", "Armed conflict"),
            ("terrorism", "Terrorism"),
            ("civil-unrest", "Civil unrest"),
            ("election", "Election"),
            ("diplomacy", "Diplomacy"),
            ("sanctions", "Sanctions"),
        ),
    ),
    (
        "natural-disaster",
        "Natural disasters",
        "Geophysical and hydrological hazards and their impacts.",
        (
            ("earthquake", "Earthquake"),
            ("volcanic-eruption", "Volcanic eruption"),
            ("tsunami", "Tsunami"),
            ("wildfire", "Wildfire"),
            ("flood", "Flood"),
            ("landslide", "Landslide"),
            ("drought", "Drought"),
        ),
    ),
    (
        "weather",
        "Weather",
        "Meteorological events and official weather warnings.",
        (
            ("tropical-cyclone", "Tropical cyclone"),
            ("severe-thunderstorm", "Severe thunderstorm"),
            ("tornado", "Tornado"),
            ("winter-storm", "Winter storm"),
            ("extreme-heat", "Extreme heat"),
            ("extreme-cold", "Extreme cold"),
            ("heavy-precipitation", "Heavy precipitation"),
        ),
    ),
    (
        "finance",
        "Finance",
        "Markets, monetary policy, economic releases and corporate events.",
        (
            ("market-movement", "Market movement"),
            ("monetary-policy", "Monetary policy"),
            ("economic-indicator", "Economic indicator"),
            ("corporate-action", "Corporate action"),
            ("sovereign-debt", "Sovereign debt"),
        ),
    ),
    (
        "cybersecurity",
        "Cybersecurity",
        "Vulnerabilities, breaches and attacks on computer systems.",
        (
            ("vulnerability", "Vulnerability"),
            ("data-breach", "Data breach"),
            ("ransomware", "Ransomware"),
            ("malware", "Malware"),
            ("ddos", "Denial of service"),
        ),
    ),
    (
        "technology",
        "Technology",
        "Technology services, products, regulation and space launches.",
        (
            ("service-outage", "Service outage"),
            ("product-launch", "Product launch"),
            ("tech-regulation", "Technology regulation"),
            ("space-launch", "Space launch"),
        ),
    ),
    (
        "energy",
        "Energy",
        "Power grids, fuel supply and energy facilities.",
        (
            ("power-outage", "Power outage"),
            ("fuel-supply-disruption", "Fuel supply disruption"),
            ("energy-facility-incident", "Energy facility incident"),
            ("nuclear-incident", "Nuclear incident"),
        ),
    ),
    (
        "maritime",
        "Maritime",
        "Ships, ports, shipping routes and incidents at sea.",
        (
            ("vessel-incident", "Vessel incident"),
            ("piracy", "Piracy"),
            ("port-disruption", "Port disruption"),
            ("shipping-route-disruption", "Shipping route disruption"),
            ("oil-spill", "Oil spill"),
        ),
    ),
    (
        "aviation",
        "Aviation",
        "Aircraft, airports and airspace.",
        (
            ("aircraft-accident", "Aircraft accident"),
            ("aircraft-incident", "Aircraft incident"),
            ("airspace-restriction", "Airspace restriction"),
            ("airport-disruption", "Airport disruption"),
        ),
    ),
    (
        "infrastructure",
        "Infrastructure",
        "Transport, telecommunications, water and built structures.",
        (
            ("transport-disruption", "Transport disruption"),
            ("telecom-outage", "Telecommunications outage"),
            ("water-supply-disruption", "Water supply disruption"),
            ("structural-failure", "Structural failure"),
            ("industrial-accident", "Industrial accident"),
        ),
    ),
)


SEVERITY_CASE = (
    "CASE WHEN severity_normalized < 0.25 THEN 'minor'"
    " WHEN severity_normalized < 0.5 THEN 'moderate'"
    " WHEN severity_normalized < 0.75 THEN 'severe' ELSE 'extreme' END"
)
CONFIDENCE_CASE = (
    "CASE WHEN confidence_score < 0.4 THEN 'low'"
    " WHEN confidence_score < 0.75 THEN 'medium' ELSE 'high' END"
)

# (constraint name without the ck_events_event_ prefix, expression)
EVENT_CHECKS = (
    ("severity_level", "severity_level IN ('unknown', 'minor', 'moderate', 'severe', 'extreme')"),
    ("confidence_level", "confidence_level IN ('low', 'medium', 'high')"),
    ("confidence_method", "confidence_method IN ('source', 'rule', 'manual', 'ai')"),
    ("updated_after_first_seen", "last_updated_at >= first_seen_at"),
    (
        "severity_level_matches_score",
        "severity_normalized IS NULL OR severity_normalized NOT BETWEEN 0 AND 1"
        f" OR severity_level = {SEVERITY_CASE}",
    ),
    (
        "confidence_score_range",
        "confidence_score IS NULL OR (confidence_score >= 0 AND confidence_score <= 1)",
    ),
    (
        "confidence_complete",
        "num_nonnulls(confidence_score, confidence_level, confidence_method,"
        " confidence_assessed_at) IN (0, 4)",
    ),
    (
        "confidence_level_matches_score",
        "confidence_score IS NULL OR confidence_score NOT BETWEEN 0 AND 1"
        f" OR confidence_level = {CONFIDENCE_CASE}",
    ),
    (
        "ai_confidence_names_model",
        "confidence_method IS DISTINCT FROM 'ai' OR confidence_model_name IS NOT NULL",
    ),
    (
        "confidence_details_need_score",
        "confidence_score IS NOT NULL"
        " OR (confidence_rationale IS NULL AND confidence_model_name IS NULL)",
    ),
)


def upgrade() -> None:
    # --- events_category: composite-key target and the seeded taxonomy ---
    op.create_unique_constraint(
        "uq_events_category_id_parent_id", "events_category", ["id", "parent_id"]
    )
    category = sa.table(
        "events_category",
        sa.column("slug", sa.String),
        sa.column("name", sa.String),
        sa.column("description", sa.Text),
        sa.column("parent_id", sa.UUID),
    )
    op.bulk_insert(
        category,
        [
            {"slug": slug, "name": name, "description": description}
            for slug, name, description, _ in TAXONOMY
        ],
    )
    for parent_slug, _, _, subcategories in TAXONOMY:
        for slug, name in subcategories:
            op.execute(
                sa.text(
                    "INSERT INTO events_category (slug, name, parent_id)"
                    " SELECT :slug, :name, id FROM events_category WHERE slug = :parent"
                ).bindparams(slug=slug, name=name, parent=parent_slug)
            )

    # --- events_event: canonical columns ---
    op.add_column("events_event", sa.Column("subcategory_id", sa.UUID(), nullable=True))
    op.add_column(
        "events_event",
        sa.Column(
            "first_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.add_column(
        "events_event",
        sa.Column(
            "last_updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    # Rows written before this migration: the best known first-seen time is when the row was made.
    op.execute("UPDATE events_event SET first_seen_at = created_at, last_updated_at = updated_at")
    op.add_column(
        "events_event",
        sa.Column("severity_level", sa.String(length=8), server_default="unknown", nullable=False),
    )
    op.add_column("events_event", sa.Column("confidence_score", sa.Numeric(precision=5, scale=4)))
    op.add_column("events_event", sa.Column("confidence_level", sa.String(length=6)))
    op.add_column("events_event", sa.Column("confidence_method", sa.String(length=6)))
    op.add_column("events_event", sa.Column("confidence_rationale", sa.String(length=2000)))
    op.add_column("events_event", sa.Column("confidence_model_name", sa.String(length=200)))
    op.add_column("events_event", sa.Column("confidence_assessed_at", sa.DateTime(timezone=True)))
    op.add_column("events_event", sa.Column("country_id", sa.UUID(), nullable=True))

    op.drop_constraint(op.f("ck_events_event_status"), "events_event", type_="check")
    op.create_check_constraint(
        op.f("ck_events_event_status"),
        "events_event",
        "status IN ('active', 'resolved', 'retracted')",
    )
    for name, expression in EVENT_CHECKS:
        op.create_check_constraint(op.f(f"ck_events_event_{name}"), "events_event", expression)

    # Listings hide retracted events, not resolved ones.
    op.drop_index("ix_events_event_active_occurred_at", table_name="events_event")
    op.create_index(
        "ix_events_event_visible_occurred_at",
        "events_event",
        ["occurred_at"],
        postgresql_where=sa.text("status <> 'retracted'"),
    )
    op.create_index("ix_events_event_country_id", "events_event", ["country_id"])
    op.create_index("ix_events_event_subcategory_id", "events_event", ["subcategory_id"])
    op.create_foreign_key(
        "fk_events_event_country_id",
        "events_event",
        "geo_country",
        ["country_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_events_event_subcategory_id",
        "events_event",
        "events_category",
        ["subcategory_id", "category_id"],
        ["id", "parent_id"],
        ondelete="RESTRICT",
    )

    # --- events_event_evidence ---
    op.create_table(
        "events_event_evidence",
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("uri", sa.String(length=2048), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=True),
        sa.Column("publisher", sa.String(length=200), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("content_hash", sa.String(length=64), nullable=True),
        sa.Column("source_record_id", sa.UUID(), nullable=True),
        sa.Column("id", sa.UUID(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('web_page', 'bulletin', 'document', 'image', 'dataset')",
            name=op.f("ck_events_event_evidence_kind"),
        ),
        sa.CheckConstraint(
            "uri ~ '^https?://[^[:space:]]+$'", name=op.f("ck_events_event_evidence_uri_http")
        ),
        sa.CheckConstraint(
            "title IS NULL OR btrim(title) <> ''", name=op.f("ck_events_event_evidence_title_text")
        ),
        sa.CheckConstraint(
            "publisher IS NULL OR btrim(publisher) <> ''",
            name=op.f("ck_events_event_evidence_publisher_text"),
        ),
        sa.CheckConstraint(
            "content_hash IS NULL OR content_hash ~ '^[0-9a-f]{64}$'",
            name=op.f("ck_events_event_evidence_content_hash_sha256"),
        ),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events_event.id"],
            name="fk_events_event_evidence_event_id",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_record_id"],
            ["sources_source_record.id"],
            name="fk_events_event_evidence_source_record_id",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_events_event_evidence"),
        sa.UniqueConstraint("event_id", "uri", name="uq_events_event_evidence_uri"),
    )
    op.create_index(
        "ix_events_event_evidence_source_record_id",
        "events_event_evidence",
        ["source_record_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_events_event_evidence_source_record_id", table_name="events_event_evidence")
    op.drop_table("events_event_evidence")

    op.drop_constraint("fk_events_event_subcategory_id", "events_event", type_="foreignkey")
    op.drop_constraint("fk_events_event_country_id", "events_event", type_="foreignkey")
    op.drop_index("ix_events_event_subcategory_id", table_name="events_event")
    op.drop_index("ix_events_event_country_id", table_name="events_event")
    op.drop_index("ix_events_event_visible_occurred_at", table_name="events_event")
    op.create_index(
        "ix_events_event_active_occurred_at",
        "events_event",
        ["occurred_at"],
        postgresql_where=sa.text("status = 'active'"),
    )
    for name, _ in reversed(EVENT_CHECKS):
        op.drop_constraint(op.f(f"ck_events_event_{name}"), "events_event", type_="check")
    # Fails if any event is 'resolved': decide what those should become before downgrading.
    op.drop_constraint(op.f("ck_events_event_status"), "events_event", type_="check")
    op.create_check_constraint(
        op.f("ck_events_event_status"), "events_event", "status IN ('active', 'retracted')"
    )
    for column in (
        "country_id",
        "confidence_assessed_at",
        "confidence_model_name",
        "confidence_rationale",
        "confidence_method",
        "confidence_level",
        "confidence_score",
        "severity_level",
        "last_updated_at",
        "first_seen_at",
        "subcategory_id",
    ):
        op.drop_column("events_event", column)

    # Remove the seeded taxonomy (fails if events still use it, by design: RESTRICT).
    subcategory_slugs = [slug for *_, subs in TAXONOMY for slug, _ in subs]
    top_level_slugs = [slug for slug, *_ in TAXONOMY]
    for slugs in (subcategory_slugs, top_level_slugs):
        op.execute(
            sa.text("DELETE FROM events_category WHERE slug = ANY(:slugs)").bindparams(slugs=slugs)
        )
    op.drop_constraint("uq_events_category_id_parent_id", "events_category", type_="unique")
