"""Sources module tables: the source registry, raw source records and ingestion runs.

Private to the module. ``sources`` is part of the shared spine (ADR-0017), so
other modules may hold foreign keys into these tables by table name, never by
importing these classes.
"""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from worldnexus.db import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin
from worldnexus.db.types import http_url, non_blank, text_enum


class SourceKind(StrEnum):
    API = "api"
    FEED = "feed"  # RSS, Atom, GeoJSON or similar polled document
    DATASET = "dataset"  # bulk file download
    MANUAL = "manual"  # curated by maintainers, still attributable


class RecordStatus(StrEnum):
    VALID = "valid"
    QUARANTINED = "quarantined"  # failed validation; kept with its reasons, never "fixed up"


class RunStatus(StrEnum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    PARTIAL = "partial"  # finished, some records quarantined
    FAILED = "failed"


class Source(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One external data provider, with the license and terms recorded before ingestion."""

    __tablename__ = "sources_source"

    slug: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    kind: Mapped[SourceKind] = mapped_column(text_enum(SourceKind, "kind"), nullable=False)
    homepage_url: Mapped[str | None] = mapped_column(Text)
    license: Mapped[str] = mapped_column(String(200), nullable=False)
    terms_url: Mapped[str | None] = mapped_column(Text)
    attribution: Mapped[str] = mapped_column(Text, nullable=False)
    # Outbound fetches may only reach these hosts (SSRF allowlist).
    allowed_hosts: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default=text("'{}'::text[]")
    )
    poll_interval_seconds: Mapped[int | None] = mapped_column(Integer)
    rate_limit_per_minute: Mapped[int | None] = mapped_column(Integer)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    # primary | official | news | aggregator | unknown (ADR-0027); never means "verified".
    source_type: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'unknown'")
    )

    records: Mapped[list["SourceRecord"]] = relationship(
        back_populates="source", passive_deletes="all"
    )
    ingestion_runs: Mapped[list["IngestionRun"]] = relationship(
        back_populates="source", passive_deletes="all"
    )

    __table_args__ = (
        CheckConstraint("slug ~ '^[a-z0-9][a-z0-9_-]*$'", name="slug_format"),
        CheckConstraint(non_blank("name"), name="name_not_blank"),
        CheckConstraint(non_blank("license"), name="license_not_blank"),
        CheckConstraint(non_blank("attribution"), name="attribution_not_blank"),
        CheckConstraint(http_url("homepage_url"), name="homepage_url_http"),
        CheckConstraint(http_url("terms_url"), name="terms_url_http"),
        CheckConstraint("poll_interval_seconds > 0", name="poll_interval_positive"),
        CheckConstraint(
            "source_type IN ('primary', 'official', 'news', 'aggregator', 'unknown')",
            name="source_type_known",
        ),
        CheckConstraint("rate_limit_per_minute > 0", name="rate_limit_positive"),
        # An enabled source must say where it may fetch from.
        CheckConstraint(
            "NOT is_enabled OR cardinality(allowed_hosts) > 0", name="enabled_needs_hosts"
        ),
    )


class IngestionRun(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """One execution of a source's ingestion job, kept for audit and health metrics."""

    __tablename__ = "sources_ingestion_run"

    source_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sources_source.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[RunStatus] = mapped_column(
        text_enum(RunStatus, "status"), nullable=False, server_default=RunStatus.RUNNING.value
    )
    task_id: Mapped[str | None] = mapped_column(String(255), unique=True)
    window_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    window_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    records_fetched: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    records_created: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    records_updated: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    records_quarantined: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    error_message: Mapped[str | None] = mapped_column(Text)
    # Any: extra per-run counters (events created/updated/retracted, unchanged
    # records, duration); a flat JSON object of numbers written by the pipeline.
    stats: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )

    source: Mapped[Source] = relationship(back_populates="ingestion_runs")

    __table_args__ = (
        Index("ix_sources_ingestion_run_source_started", "source_id", text("started_at DESC")),
        CheckConstraint(
            "window_end IS NULL OR window_start IS NULL OR window_end >= window_start",
            name="window_ordered",
        ),
        CheckConstraint(
            "finished_at IS NULL OR finished_at >= started_at", name="finished_after_started"
        ),
        # Running exactly when unfinished; a failure always says why.
        CheckConstraint(
            "(status = 'running') = (finished_at IS NULL)", name="finished_iff_not_running"
        ),
        CheckConstraint("status <> 'failed' OR error_message IS NOT NULL", name="failed_has_error"),
        CheckConstraint(
            "records_fetched >= 0 AND records_created >= 0 AND records_updated >= 0"
            " AND records_quarantined >= 0",
            name="counts_non_negative",
        ),
        CheckConstraint(
            "records_created + records_updated + records_quarantined <= records_fetched",
            name="counts_within_fetched",
        ),
        CheckConstraint("jsonb_typeof(stats) = 'object'", name="stats_object"),
    )


class SourceRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One item as the provider published it: the raw payload plus provenance.

    Unique per ``(source_id, external_id)``; re-ingesting the same item updates
    this row instead of creating a duplicate.
    """

    __tablename__ = "sources_source_record"

    source_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sources_source.id", ondelete="RESTRICT"), nullable=False
    )
    ingestion_run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sources_ingestion_run.id", ondelete="SET NULL")
    )
    external_id: Mapped[str] = mapped_column(String(512), nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # SHA-256 of the canonical payload, to detect changed content cheaply.
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    # Any: raw provider JSON, shape varies per source (validated by the connector).
    payload: Mapped[dict[str, Any] | list[Any]] = mapped_column(JSONB, nullable=False)
    status: Mapped[RecordStatus] = mapped_column(
        text_enum(RecordStatus, "status"), nullable=False, server_default=RecordStatus.VALID.value
    )
    # Any: list of {"field", "message"} objects produced by Pydantic validation.
    validation_errors: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB(none_as_null=True))

    source: Mapped[Source] = relationship(back_populates="records")

    __table_args__ = (
        UniqueConstraint("source_id", "external_id", name="uq_sources_source_record_external_id"),
        Index("ix_sources_source_record_fetched_at", "fetched_at"),
        Index("ix_sources_source_record_ingestion_run_id", "ingestion_run_id"),
        # The change feed read by the analysis pipeline (ADR-0024).
        Index("ix_sources_source_record_updated_at_id", "updated_at", "id"),
        Index(
            "ix_sources_source_record_quarantined",
            "source_id",
            postgresql_where=text("status = 'quarantined'"),
        ),
        CheckConstraint(non_blank("external_id"), name="external_id_not_blank"),
        CheckConstraint(http_url("source_url"), name="source_url_http"),
        CheckConstraint("content_hash ~ '^[0-9a-f]{64}$'", name="content_hash_sha256"),
        CheckConstraint("jsonb_typeof(payload) IN ('object', 'array')", name="payload_json"),
        CheckConstraint(
            "(status = 'quarantined') = (validation_errors IS NOT NULL)",
            name="quarantine_has_errors",
        ),
        CheckConstraint(
            "validation_errors IS NULL OR jsonb_typeof(validation_errors) = 'array'",
            name="validation_errors_array",
        ),
    )
