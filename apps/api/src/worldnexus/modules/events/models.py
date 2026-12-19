"""Events module tables: canonical events, where they happened, what they involve.

Private to the module. ``events`` is part of the shared spine (ADR-0002,
ADR-0017): other modules may hold foreign keys into these tables by table name.
Foreign keys out of this module go only to the spine modules ``geo`` and
``sources``, by table name, without importing their classes.
"""

import itertools
import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from geoalchemy2 import Geography, WKBElement
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from worldnexus.db import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin
from worldnexus.db.types import non_blank, text_enum, unit_interval


class EventStatus(StrEnum):
    ACTIVE = "active"  # happening now, or still relevant
    RESOLVED = "resolved"  # over: the source reports it ended or was lifted
    RETRACTED = "retracted"  # the source withdrew it; kept for audit, hidden by default


class SeverityLevel(StrEnum):
    """Canonical severity, after the OASIS CAP 1.2 severity scale.

    When ``severity_normalized`` is known, the level must match its band
    (see ``SEVERITY_BANDS``); the database enforces the same rule.
    """

    UNKNOWN = "unknown"
    MINOR = "minor"
    MODERATE = "moderate"
    SEVERE = "severe"
    EXTREME = "extreme"


class ConfidenceLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ConfidenceMethod(StrEnum):
    SOURCE = "source"  # stated by the provider (e.g. a reviewed/automatic flag)
    RULE = "rule"  # deterministic scoring rule, e.g. corroborating source count
    MANUAL = "manual"  # set by a maintainer
    AI = "ai"  # model-assessed; must name the model (ADR-0010)


class EvidenceKind(StrEnum):
    WEB_PAGE = "web_page"  # an official page about the event
    BULLETIN = "bulletin"  # an official bulletin, advisory or warning
    DOCUMENT = "document"  # a report or PDF
    IMAGE = "image"  # a photo, map or satellite image
    DATASET = "dataset"  # a data file or API resource


# Lower bounds of each band on the 0-1 scale; a band runs up to the next bound.
SEVERITY_BANDS: tuple[tuple[str, SeverityLevel], ...] = (
    ("0", SeverityLevel.MINOR),
    ("0.25", SeverityLevel.MODERATE),
    ("0.5", SeverityLevel.SEVERE),
    ("0.75", SeverityLevel.EXTREME),
)
CONFIDENCE_BANDS: tuple[tuple[str, ConfidenceLevel], ...] = (
    ("0", ConfidenceLevel.LOW),
    ("0.4", ConfidenceLevel.MEDIUM),
    ("0.75", ConfidenceLevel.HIGH),
)


def band_case_sql(column: str, bands: tuple[tuple[str, StrEnum], ...]) -> str:
    """SQL ``CASE`` mapping a 0-1 ``column`` to its band's level."""
    whens = " ".join(
        f"WHEN {column} < {upper} THEN '{level.value}'"
        for (_, level), (upper, _) in itertools.pairwise(bands)
    )
    return f"CASE {whens} ELSE '{bands[-1][1].value}' END"


class LocationPrecision(StrEnum):
    EXACT = "exact"
    CITY = "city"
    REGION = "region"
    COUNTRY = "country"


class LocationRole(StrEnum):
    PRIMARY = "primary"  # where the event is drawn on the globe
    ORIGIN = "origin"  # e.g. an earthquake epicentre
    AFFECTED = "affected"
    MENTIONED = "mentioned"


class EventSourceRole(StrEnum):
    ORIGIN = "origin"  # the record the event was created from
    CORROBORATING = "corroborating"
    UPDATE = "update"


class EntityType(StrEnum):
    PERSON = "person"
    ORGANIZATION = "organization"
    GROUP = "group"
    FACILITY = "facility"
    PRODUCT = "product"
    OTHER = "other"


class EntityRole(StrEnum):
    ACTOR = "actor"
    TARGET = "target"
    AFFECTED = "affected"
    MENTIONED = "mentioned"


class RelationshipType(StrEnum):
    DUPLICATE_OF = "duplicate_of"
    PART_OF = "part_of"
    CAUSED_BY = "caused_by"
    FOLLOWS = "follows"
    RELATED_TO = "related_to"


class RelationshipMethod(StrEnum):
    SOURCE = "source"  # stated by a source record
    RULE = "rule"  # deterministic matching rule
    MANUAL = "manual"  # a maintainer linked them
    AI = "ai"  # model-suggested; labelled as AI output (ADR-0010)


class LocationStatus(StrEnum):
    """Enrichment's verdict on an event's primary point."""

    VALID = "valid"
    MISSING = "missing"
    SUSPECT = "suspect"  # present but not trusted for proximity matching (e.g. 0, 0)


class CountryMethod(StrEnum):
    """How enrichment found a country (strongest first)."""

    SOURCE = "source"  # the event's country_code, given by the source
    ENTITY = "entity"  # an entity's country_code, given by the source
    PLACE_NAME = "place_name"  # resolved from the location's place name
    ACTOR_CODE = "actor_code"  # a CAMEO actor country code (ISO alpha-3), GDELT
    ACTOR_NAME = "actor_name"  # a GDELT actor name that is a country name
    TEXT = "text"  # named in the title or description: weakest evidence


class SubcategoryMethod(StrEnum):
    SOURCE = "source"
    RULE = "rule"  # exactly one subcategory name found in the title (keyword rule)


class DecisionOutcome(StrEnum):
    """What the deduplication engine decided about a pair of reports (ADR-0021)."""

    DUPLICATE = "duplicate"  # the same event: grouped
    NEAR_DUPLICATE = "near_duplicate"  # very likely the same event: grouped
    POSSIBLE_DUPLICATE = "possible_duplicate"  # might be: recorded for review, not grouped
    DISTINCT = "distinct"

    @property
    def groups(self) -> bool:
        return self in {DecisionOutcome.DUPLICATE, DecisionOutcome.NEAR_DUPLICATE}

    @property
    def rank(self) -> int:
        """Lower is stronger."""
        return list(DecisionOutcome).index(self)


class DecisionRule(StrEnum):
    """Which deduplication rule decided (see ``dedup.py``)."""

    BLOCKED_CATEGORY = "blocked_category"
    BLOCKED_SUBCATEGORY = "blocked_subcategory"
    BLOCKED_TIME = "blocked_time"
    BLOCKED_DISTANCE = "blocked_distance"
    SHARED_IDENTIFIER = "shared_identifier"
    SAME_TITLE_TIME_PLACE = "same_title_time_place"
    WEIGHTED_SCORE = "weighted_score"
    NEEDS_REVIEW = "needs_review"
    LOW_SIMILARITY = "low_similarity"


class ProcessingStepKind(StrEnum):
    """One entry in an event's processing history."""

    CREATED = "created"  # created from a new source record
    UPDATED = "updated"  # rewritten from a changed source record
    RETRACTED = "retracted"  # the source withdrew it
    ENRICHED = "enriched"
    DEDUPLICATED = "deduplicated"  # compared with candidates; decisions stored
    CLUSTER_CREATED = "cluster_created"  # became the first report of a new group
    CLUSTER_JOINED = "cluster_joined"
    CLUSTER_KEPT = "cluster_kept"  # re-checked after an update and still matches its group
    CLUSTER_LEFT = "cluster_left"  # no longer matches its group, or was retracted
    FAILED = "failed"  # enrichment or deduplication raised; the event itself is unaffected


class EventCategory(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """The event taxonomy, e.g. ``natural-disaster`` > ``earthquake``."""

    __tablename__ = "events_category"

    slug: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events_category.id", ondelete="RESTRICT"), index=True
    )

    parent: Mapped["EventCategory | None"] = relationship(
        remote_side="EventCategory.id", back_populates="children"
    )
    children: Mapped[list["EventCategory"]] = relationship(
        back_populates="parent", passive_deletes="all"
    )

    __table_args__ = (
        CheckConstraint("slug ~ '^[a-z0-9][a-z0-9-]*$'", name="slug_format"),
        CheckConstraint(non_blank("name"), name="name_not_blank"),
        CheckConstraint("parent_id IS NULL OR parent_id <> id", name="not_own_parent"),
        # Target of events_event's (subcategory_id, category_id) foreign key, which
        # guarantees an event's subcategory is a child of the event's category.
        UniqueConstraint("id", "parent_id", name="uq_events_category_id_parent_id"),
    )


class Event(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A canonical event (docs/architecture/canonical-events.md).

    Normalized data only: the provider's original payload stays untouched in
    ``sources_source_record`` and is linked through ``events_event_source``.
    """

    __tablename__ = "events_event"

    # A top-level category (CategoryCode); the service checks it has no parent.
    category_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events_category.id", ondelete="RESTRICT"), nullable=False
    )
    # Must be a child of category_id: enforced by the composite foreign key below.
    subcategory_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[EventStatus] = mapped_column(
        text_enum(EventStatus, "status"), nullable=False, server_default=EventStatus.ACTIVE.value
    )
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    occurred_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # When WorldNexus first ingested a record of this event, and when the event's
    # information last changed at the source. Not the row's created_at/updated_at.
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    last_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    # When WorldNexus last received any record of this event, changed or not (ADR-0021).
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    severity_level: Mapped[SeverityLevel] = mapped_column(
        text_enum(SeverityLevel, "severity_level"),
        nullable=False,
        server_default=SeverityLevel.UNKNOWN.value,
    )
    # The source's own scale (magnitude, category...) and a 0-1 normalization of it.
    severity_native: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    severity_unit: Mapped[str | None] = mapped_column(String(32))
    severity_normalized: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    # Confidence metadata: all of score/level/method/assessed_at, or none of them.
    confidence_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    confidence_level: Mapped[ConfidenceLevel | None] = mapped_column(
        text_enum(ConfidenceLevel, "confidence_level")
    )
    confidence_method: Mapped[ConfidenceMethod | None] = mapped_column(
        text_enum(ConfidenceMethod, "confidence_method")
    )
    confidence_rationale: Mapped[str | None] = mapped_column(String(2000))
    confidence_model_name: Mapped[str | None] = mapped_column(String(200))
    confidence_assessed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The country the event is in or mainly affects, when the source says so.
    country_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("geo_country.id", ondelete="SET NULL"), index=True
    )
    # Any: category-specific fields, validated by a per-category Pydantic schema.
    attributes: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )

    category: Mapped[EventCategory] = relationship(
        foreign_keys=[category_id], primaryjoin="Event.category_id == EventCategory.id"
    )
    subcategory: Mapped[EventCategory | None] = relationship(
        foreign_keys=[subcategory_id],
        primaryjoin="Event.subcategory_id == EventCategory.id",
        viewonly=True,
    )
    evidence: Mapped[list["EventEvidence"]] = relationship(
        back_populates="event", cascade="all, delete-orphan", passive_deletes=True
    )
    locations: Mapped[list["EventLocation"]] = relationship(
        back_populates="event", cascade="all, delete-orphan", passive_deletes=True
    )
    sources: Mapped[list["EventSource"]] = relationship(
        back_populates="event", cascade="all, delete-orphan", passive_deletes=True
    )
    entity_links: Mapped[list["EventEntity"]] = relationship(
        back_populates="event", cascade="all, delete-orphan", passive_deletes=True
    )
    outgoing_relationships: Mapped[list["EventRelationship"]] = relationship(
        foreign_keys="EventRelationship.from_event_id",
        back_populates="from_event",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    incoming_relationships: Mapped[list["EventRelationship"]] = relationship(
        foreign_keys="EventRelationship.to_event_id",
        back_populates="to_event",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    __table_args__ = (
        Index("ix_events_event_occurred_at", "occurred_at"),
        Index("ix_events_event_category_occurred_at", "category_id", "occurred_at"),
        # The public event stream follows (first_seen_at, id) (ADR-0034).
        Index("ix_events_event_first_seen_at_id", "first_seen_at", "id"),
        # Default listings hide retracted events.
        Index(
            "ix_events_event_visible_occurred_at",
            "occurred_at",
            postgresql_where=text("status <> 'retracted'"),
        ),
        # Text search (?q=) is a substring ILIKE: trigram indexes serve it (migration 0013).
        Index(
            "ix_events_event_title_trgm",
            "title",
            postgresql_using="gin",
            postgresql_ops={"title": "gin_trgm_ops"},
        ),
        Index(
            "ix_events_event_description_trgm",
            "description",
            postgresql_using="gin",
            postgresql_ops={"description": "gin_trgm_ops"},
        ),
        CheckConstraint(non_blank("title"), name="title_not_blank"),
        CheckConstraint(
            "occurred_until IS NULL OR occurred_until >= occurred_at", name="period_ordered"
        ),
        CheckConstraint(unit_interval("severity_normalized"), name="severity_normalized_range"),
        CheckConstraint(
            "severity_unit IS NULL OR severity_native IS NOT NULL", name="severity_unit_has_value"
        ),
        CheckConstraint("jsonb_typeof(attributes) = 'object'", name="attributes_object"),
        ForeignKeyConstraint(
            ["subcategory_id", "category_id"],
            ["events_category.id", "events_category.parent_id"],
            name="fk_events_event_subcategory_id",
            ondelete="RESTRICT",
        ),
        Index("ix_events_event_subcategory_id", "subcategory_id"),
        CheckConstraint("last_updated_at >= first_seen_at", name="updated_after_first_seen"),
        CheckConstraint("last_seen_at >= first_seen_at", name="seen_after_first_seen"),
        CheckConstraint(
            # Out-of-range scores are left to severity_normalized_range.
            "severity_normalized IS NULL OR severity_normalized NOT BETWEEN 0 AND 1"
            " OR severity_level = " + band_case_sql("severity_normalized", SEVERITY_BANDS),
            name="severity_level_matches_score",
        ),
        CheckConstraint(unit_interval("confidence_score"), name="confidence_score_range"),
        CheckConstraint(
            "num_nonnulls(confidence_score, confidence_level, confidence_method,"
            " confidence_assessed_at) IN (0, 4)",
            name="confidence_complete",
        ),
        CheckConstraint(
            "confidence_score IS NULL OR confidence_score NOT BETWEEN 0 AND 1"
            " OR confidence_level = " + band_case_sql("confidence_score", CONFIDENCE_BANDS),
            name="confidence_level_matches_score",
        ),
        CheckConstraint(
            "confidence_method IS DISTINCT FROM 'ai' OR confidence_model_name IS NOT NULL",
            name="ai_confidence_names_model",
        ),
        CheckConstraint(
            "confidence_score IS NOT NULL"
            " OR (confidence_rationale IS NULL AND confidence_model_name IS NULL)",
            name="confidence_details_need_score",
        ),
    )


class EventEvidence(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """A document, page, image or dataset cited as evidence for an event.

    Evidence is referenced by URI, not copied. ``source_record_id`` is set when
    the reference was taken from a stored source record.
    """

    __tablename__ = "events_event_evidence"

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events_event.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[EvidenceKind] = mapped_column(text_enum(EvidenceKind, "kind"), nullable=False)
    uri: Mapped[str] = mapped_column(String(2048), nullable=False)
    title: Mapped[str | None] = mapped_column(String(500))
    publisher: Mapped[str | None] = mapped_column(String(200))
    retrieved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # SHA-256 of the referenced content when it was retrieved, to detect later changes.
    content_hash: Mapped[str | None] = mapped_column(String(64))
    source_record_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sources_source_record.id", ondelete="SET NULL")
    )

    event: Mapped[Event] = relationship(back_populates="evidence")

    __table_args__ = (
        UniqueConstraint("event_id", "uri", name="uq_events_event_evidence_uri"),
        Index("ix_events_event_evidence_source_record_id", "source_record_id"),
        CheckConstraint("uri ~ '^https?://[^[:space:]]+$'", name="uri_http"),
        CheckConstraint("title IS NULL OR btrim(title) <> ''", name="title_text"),
        CheckConstraint("publisher IS NULL OR btrim(publisher) <> ''", name="publisher_text"),
        CheckConstraint(
            "content_hash IS NULL OR content_hash ~ '^[0-9a-f]{64}$'", name="content_hash_sha256"
        ),
    )


class EventLocation(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """A point associated with an event. At most one ``is_primary`` point per event."""

    __tablename__ = "events_event_location"

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events_event.id", ondelete="CASCADE"), nullable=False
    )
    # The column type enforces POINT and SRID 4326. PostGIS silently wraps
    # out-of-range lat/lon on input (before any CHECK could see it), so ranges
    # are validated in worldnexus.db.spatial.geography_point instead.
    location: Mapped[WKBElement] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=False), nullable=False
    )
    precision: Mapped[LocationPrecision] = mapped_column(
        text_enum(LocationPrecision, "precision"), nullable=False
    )
    role: Mapped[LocationRole] = mapped_column(text_enum(LocationRole, "role"), nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    # Depth or altitude in metres where the source gives one (negative = below sea level).
    elevation_m: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    place_name: Mapped[str | None] = mapped_column(String(300))
    country_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("geo_country.id", ondelete="SET NULL"), index=True
    )

    event: Mapped[Event] = relationship(back_populates="locations")

    __table_args__ = (
        # Radius, nearest-neighbour and intersection queries on the sphere.
        Index("ix_events_event_location_location", "location", postgresql_using="gist"),
        # Lat/lon bounding-box queries (planar), including antimeridian-crossing boxes.
        Index(
            "ix_events_event_location_location_geom",
            text("(location::geometry)"),
            postgresql_using="gist",
        ),
        Index("ix_events_event_location_event_id", "event_id"),
        Index(
            "uq_events_event_location_primary",
            "event_id",
            unique=True,
            postgresql_where=text("is_primary"),
        ),
        CheckConstraint("place_name IS NULL OR btrim(place_name) <> ''", name="place_name_text"),
    )


class EventSource(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Links an event to each source record that reports it (ADR-0010 provenance)."""

    __tablename__ = "events_event_source"

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events_event.id", ondelete="CASCADE"), nullable=False
    )
    # RESTRICT: a record that an event cites cannot disappear underneath it.
    source_record_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("sources_source_record.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    role: Mapped[EventSourceRole] = mapped_column(
        text_enum(EventSourceRole, "role"), nullable=False
    )

    event: Mapped[Event] = relationship(back_populates="sources")

    __table_args__ = (
        UniqueConstraint("event_id", "source_record_id", name="uq_events_event_source_pair"),
        # Exactly one record created each event.
        Index(
            "uq_events_event_source_origin",
            "event_id",
            unique=True,
            postgresql_where=text("role = 'origin'"),
        ),
        # ...and a record creates at most one event, so re-ingesting it can
        # never produce a duplicate (ADR-0020).
        Index(
            "uq_events_event_source_origin_record",
            "source_record_id",
            unique=True,
            postgresql_where=text("role = 'origin'"),
        ),
    )


class Entity(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A person, organization or other named thing that events involve."""

    __tablename__ = "events_entity"

    entity_type: Mapped[EntityType] = mapped_column(
        text_enum(EntityType, "entity_type"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    aliases: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default=text("'{}'::text[]")
    )
    description: Mapped[str | None] = mapped_column(Text)
    # Wikidata item id (e.g. Q42): the provider identifier used to merge duplicates.
    wikidata_id: Mapped[str | None] = mapped_column(String(32), unique=True)
    country_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("geo_country.id", ondelete="SET NULL"), index=True
    )

    event_links: Mapped[list["EventEntity"]] = relationship(
        back_populates="entity", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (
        Index("ix_events_entity_type_name", "entity_type", text("lower(name)")),
        CheckConstraint(non_blank("name"), name="name_not_blank"),
        CheckConstraint("wikidata_id ~ '^Q[1-9][0-9]*$'", name="wikidata_id_format"),
    )


class EventEntity(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """An entity's role in an event, optionally tied to the record that says so."""

    __tablename__ = "events_event_entity"

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events_event.id", ondelete="CASCADE"), nullable=False
    )
    entity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events_entity.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[EntityRole] = mapped_column(text_enum(EntityRole, "role"), nullable=False)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    source_record_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sources_source_record.id", ondelete="SET NULL")
    )

    event: Mapped[Event] = relationship(back_populates="entity_links")
    entity: Mapped[Entity] = relationship(back_populates="event_links")

    __table_args__ = (
        UniqueConstraint("event_id", "entity_id", "role", name="uq_events_event_entity_role"),
        Index("ix_events_event_entity_entity_id", "entity_id"),
        Index("ix_events_event_entity_source_record_id", "source_record_id"),
        CheckConstraint(unit_interval("confidence"), name="confidence_range"),
    )


class EventRelationship(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """A directed link: ``from_event`` <relationship_type> ``to_event``."""

    __tablename__ = "events_event_relationship"

    from_event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events_event.id", ondelete="CASCADE"), nullable=False
    )
    to_event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events_event.id", ondelete="CASCADE"), nullable=False
    )
    relationship_type: Mapped[RelationshipType] = mapped_column(
        text_enum(RelationshipType, "relationship_type"), nullable=False
    )
    method: Mapped[RelationshipMethod] = mapped_column(
        text_enum(RelationshipMethod, "method"), nullable=False
    )
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))

    from_event: Mapped[Event] = relationship(
        foreign_keys=[from_event_id], back_populates="outgoing_relationships"
    )
    to_event: Mapped[Event] = relationship(
        foreign_keys=[to_event_id], back_populates="incoming_relationships"
    )

    __table_args__ = (
        UniqueConstraint(
            "from_event_id", "to_event_id", "relationship_type", name="uq_events_event_relationship"
        ),
        Index("ix_events_event_relationship_to_event_id", "to_event_id"),
        CheckConstraint("from_event_id <> to_event_id", name="not_self"),
        CheckConstraint(unit_interval("confidence"), name="confidence_range"),
    )


# --- enrichment and deduplication (ADR-0021) ----------------------------------------


class EventEnrichment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Facts derived from an event by the enrichment pipeline; one row per event.

    Derived, never source-stated: the event's own columns are not changed.
    ``details`` holds how each value was derived.
    """

    __tablename__ = "events_event_enrichment"

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("events_event.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    version: Mapped[str] = mapped_column(String(16), nullable=False)
    normalized_title: Mapped[str] = mapped_column(String(1000), nullable=False)
    title_tokens: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    # SHA-256 hex of normalized_title, and of the event's identifying features.
    title_key: Mapped[str] = mapped_column(String(64), nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    country_codes: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    primary_country_code: Mapped[str | None] = mapped_column(String(2))
    primary_country_method: Mapped[CountryMethod | None] = mapped_column(
        text_enum(CountryMethod, "primary_country_method")
    )
    location_status: Mapped[LocationStatus] = mapped_column(
        text_enum(LocationStatus, "location_status"), nullable=False
    )
    usable_for_proximity: Mapped[bool] = mapped_column(Boolean, nullable=False)
    day_precision: Mapped[bool] = mapped_column(Boolean, nullable=False)
    subcategory: Mapped[str | None] = mapped_column(String(64))
    subcategory_method: Mapped[SubcategoryMethod | None] = mapped_column(
        text_enum(SubcategoryMethod, "subcategory_method")
    )
    organizations: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    persons: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    named_locations: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    identifiers: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    # Any: the rationale for each derived value (see Enrichment.details()).
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    enriched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (
        Index("ix_events_event_enrichment_title_key", "title_key"),
        Index("ix_events_event_enrichment_fingerprint", "fingerprint"),
        Index("ix_events_event_enrichment_identifiers", "identifiers", postgresql_using="gin"),
        Index("ix_events_event_enrichment_country_codes", "country_codes", postgresql_using="gin"),
        CheckConstraint("title_key ~ '^[0-9a-f]{64}$'", name="title_key_sha256"),
        CheckConstraint("fingerprint ~ '^[0-9a-f]{64}$'", name="fingerprint_sha256"),
        CheckConstraint(
            "primary_country_code IS NULL OR primary_country_code ~ '^[A-Z]{2}$'",
            name="primary_country_code_format",
        ),
        CheckConstraint(
            "(primary_country_code IS NULL) = (primary_country_method IS NULL)",
            name="primary_country_has_method",
        ),
        CheckConstraint(
            "(subcategory IS NULL) = (subcategory_method IS NULL)",
            name="subcategory_has_method",
        ),
        CheckConstraint("jsonb_typeof(details) = 'object'", name="details_object"),
    )


class EventCluster(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A group of reports that describe the same real-world event.

    Every enriched event belongs to exactly one cluster, alone or with its
    duplicates. Each report stays its own event with its own source records.
    """

    __tablename__ = "events_event_cluster"

    category_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events_category.id", ondelete="RESTRICT"), nullable=False
    )
    # The earliest-seen member; shown for the group.
    representative_event_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events_event.id", ondelete="SET NULL")
    )
    report_count: Mapped[int] = mapped_column(Integer, nullable=False)
    first_occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    members: Mapped[list["EventClusterMember"]] = relationship(
        back_populates="cluster", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (
        Index("ix_events_event_cluster_last_seen_at", "last_seen_at"),
        Index("ix_events_event_cluster_representative_event_id", "representative_event_id"),
        Index("ix_events_event_cluster_category_id", "category_id"),
        CheckConstraint("report_count >= 1", name="report_count_positive"),
        CheckConstraint("last_seen_at >= first_seen_at", name="seen_ordered"),
    )


class EventClusterMember(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """An event's membership of its cluster, and the decision that put it there."""

    __tablename__ = "events_event_cluster_member"

    cluster_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("events_event_cluster.id", ondelete="CASCADE"),
        nullable=False,
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("events_event.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    # NULL for the event that founded the cluster.
    decision_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events_dedup_decision.id", ondelete="SET NULL")
    )

    cluster: Mapped[EventCluster] = relationship(back_populates="members")

    __table_args__ = (
        Index("ix_events_event_cluster_member_cluster_id", "cluster_id"),
        Index("ix_events_event_cluster_member_decision_id", "decision_id"),
    )


class DedupDecision(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """One deduplication decision about a pair of events, with its signals and rationale.

    Append-only: re-processing an event adds new decisions; old ones stay as history.
    """

    __tablename__ = "events_dedup_decision"

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events_event.id", ondelete="CASCADE"), nullable=False
    )
    candidate_event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events_event.id", ondelete="CASCADE"), nullable=False
    )
    outcome: Mapped[DecisionOutcome] = mapped_column(
        text_enum(DecisionOutcome, "outcome"), nullable=False
    )
    rule: Mapped[DecisionRule] = mapped_column(text_enum(DecisionRule, "rule"), nullable=False)
    score: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    # Any: the measured signals (Signals.as_dict()).
    signals: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    rationale: Mapped[str] = mapped_column(String(2000), nullable=False)
    grouped: Mapped[bool] = mapped_column(Boolean, nullable=False)
    engine_version: Mapped[str] = mapped_column(String(16), nullable=False)
    ingestion_run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sources_ingestion_run.id", ondelete="SET NULL")
    )

    __table_args__ = (
        Index("ix_events_dedup_decision_event_id", "event_id", "created_at"),
        Index("ix_events_dedup_decision_candidate_event_id", "candidate_event_id"),
        Index("ix_events_dedup_decision_ingestion_run_id", "ingestion_run_id"),
        CheckConstraint("event_id <> candidate_event_id", name="not_self"),
        CheckConstraint(unit_interval("score"), name="score_range"),
        CheckConstraint(non_blank("rationale"), name="rationale_not_blank"),
        CheckConstraint("jsonb_typeof(signals) = 'object'", name="signals_object"),
        CheckConstraint(
            "NOT grouped OR outcome IN ('duplicate', 'near_duplicate')",
            name="only_duplicates_grouped",
        ),
    )


class ProcessingStep(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """The processing history of an event: one append-only row per step."""

    __tablename__ = "events_processing_step"

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events_event.id", ondelete="CASCADE"), nullable=False
    )
    step: Mapped[ProcessingStepKind] = mapped_column(
        text_enum(ProcessingStepKind, "step"), nullable=False
    )
    pipeline_version: Mapped[str] = mapped_column(String(16), nullable=False)
    summary: Mapped[str] = mapped_column(String(1000), nullable=False)
    # Any: step-specific facts (counts, ids, versions).
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    ingestion_run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sources_ingestion_run.id", ondelete="SET NULL")
    )

    __table_args__ = (
        Index("ix_events_processing_step_event_id", "event_id", "created_at"),
        Index("ix_events_processing_step_ingestion_run_id", "ingestion_run_id"),
        CheckConstraint(non_blank("summary"), name="summary_not_blank"),
        CheckConstraint("jsonb_typeof(details) = 'object'", name="details_object"),
    )
