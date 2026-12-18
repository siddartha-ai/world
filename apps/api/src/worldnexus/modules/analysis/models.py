"""Analysis module tables: event summaries, claims and the evidence behind them.

Private to the module. Holds derived content, stored apart from source data
(ADR-0010): every AI-produced row records its model and prompt version, and
every claim cites source records through ``analysis_claim_evidence``.
Foreign keys go only to the spine modules ``events`` and ``sources``.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from worldnexus.db import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin
from worldnexus.db.types import non_blank, text_enum, unit_interval


class Producer(StrEnum):
    AI = "ai"
    HUMAN = "human"


class ClaimStatus(StrEnum):
    UNVERIFIED = "unverified"
    SUPPORTED = "supported"
    DISPUTED = "disputed"
    REFUTED = "refuted"


class EvidenceStance(StrEnum):
    SUPPORTS = "supports"
    REFUTES = "refutes"
    CONTEXT = "context"


# Shared CHECK: AI output must say which model and prompt produced it.
_AI_IS_ATTRIBUTED = "producer <> 'ai' OR (model_name IS NOT NULL AND prompt_version IS NOT NULL)"
_LANGUAGE_TAG = "language ~ '^[a-z]{2,3}(-[A-Za-z0-9]{2,8})*$'"


class EventSummary(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """A summary of an event in one language. At most one current summary per language."""

    __tablename__ = "analysis_event_summary"

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events_event.id", ondelete="CASCADE"), nullable=False
    )
    language: Mapped[str] = mapped_column(String(35), nullable=False)
    summary_text: Mapped[str] = mapped_column(Text, nullable=False)
    producer: Mapped[Producer] = mapped_column(text_enum(Producer, "producer"), nullable=False)
    model_provider: Mapped[str | None] = mapped_column(String(100))
    model_name: Mapped[str | None] = mapped_column(String(200))
    prompt_version: Mapped[str | None] = mapped_column(String(100))
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))

    claims: Mapped[list["Claim"]] = relationship(back_populates="summary", passive_deletes=True)

    __table_args__ = (
        Index("ix_analysis_event_summary_event_id", "event_id"),
        Index(
            "uq_analysis_event_summary_current",
            "event_id",
            "language",
            unique=True,
            postgresql_where=text("is_current"),
        ),
        CheckConstraint(_LANGUAGE_TAG, name="language_tag"),
        CheckConstraint(non_blank("summary_text"), name="summary_text_not_blank"),
        CheckConstraint("char_length(summary_text) <= 20000", name="summary_text_length"),
        CheckConstraint(_AI_IS_ATTRIBUTED, name="ai_is_attributed"),
    )


class Claim(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A single checkable statement about an event."""

    __tablename__ = "analysis_claim"

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events_event.id", ondelete="CASCADE"), nullable=False
    )
    summary_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("analysis_event_summary.id", ondelete="SET NULL")
    )
    statement: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[ClaimStatus] = mapped_column(
        text_enum(ClaimStatus, "status"),
        nullable=False,
        server_default=ClaimStatus.UNVERIFIED.value,
    )
    producer: Mapped[Producer] = mapped_column(text_enum(Producer, "producer"), nullable=False)
    model_name: Mapped[str | None] = mapped_column(String(200))
    prompt_version: Mapped[str | None] = mapped_column(String(100))
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))

    summary: Mapped[EventSummary | None] = relationship(back_populates="claims")
    evidence: Mapped[list["ClaimEvidence"]] = relationship(
        back_populates="claim", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (
        Index("ix_analysis_claim_event_id_status", "event_id", "status"),
        Index("ix_analysis_claim_summary_id", "summary_id"),
        CheckConstraint(non_blank("statement"), name="statement_not_blank"),
        CheckConstraint("char_length(statement) <= 2000", name="statement_length"),
        CheckConstraint(unit_interval("confidence"), name="confidence_range"),
        CheckConstraint(_AI_IS_ATTRIBUTED, name="ai_is_attributed"),
    )


class ClaimEvidence(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """A source record cited for or against a claim, with the quoted excerpt."""

    __tablename__ = "analysis_claim_evidence"

    claim_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("analysis_claim.id", ondelete="CASCADE"), nullable=False
    )
    # RESTRICT: cited evidence cannot be deleted while a claim relies on it.
    source_record_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("sources_source_record.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    stance: Mapped[EvidenceStance] = mapped_column(
        text_enum(EvidenceStance, "stance"), nullable=False
    )
    excerpt: Mapped[str | None] = mapped_column(Text)

    claim: Mapped[Claim] = relationship(back_populates="evidence")

    __table_args__ = (
        UniqueConstraint("claim_id", "source_record_id", name="uq_analysis_claim_evidence_pair"),
        CheckConstraint(
            "excerpt IS NULL OR (btrim(excerpt) <> '' AND char_length(excerpt) <= 2000)",
            name="excerpt_text",
        ),
    )
