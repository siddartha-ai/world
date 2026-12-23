"""News module tables (ADR-0043). Private to the module.

``news_article`` holds headlines with a link to the outlet's own page, never the
article text. It is short-lived reference data: rows are deleted after the
provider's retention period and nothing else points at them.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from worldnexus.db import Base, CreatedAtMixin, UUIDPrimaryKeyMixin
from worldnexus.db.types import http_url, non_blank


class Article(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """One article read by a news source, listed under at least one topic."""

    __tablename__ = "news_article"

    source_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sources_source.id", ondelete="RESTRICT"), nullable=False
    )
    external_id: Mapped[str] = mapped_column(String(512), nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    # SHA-256 of the address: an article is stored once, however often it is read.
    url_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    # Groups syndicated copies of one headline (schemas.title_key).
    title_key: Mapped[str] = mapped_column(String(500), nullable=False)
    outlet: Mapped[str] = mapped_column(String(255), nullable=False)
    seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    topics: Mapped[list[str]] = mapped_column(ARRAY(String(32)), nullable=False)
    # Any: a list of {topic, theme, word} objects, why the article is under each topic.
    matches: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    country_codes: Mapped[list[str]] = mapped_column(
        ARRAY(String(2)), nullable=False, server_default=text("'{}'::varchar[]")
    )

    __table_args__ = (
        CheckConstraint(non_blank("title"), name="title_not_blank"),
        CheckConstraint(non_blank("outlet"), name="outlet_not_blank"),
        CheckConstraint(http_url("url"), name="url_http"),
        CheckConstraint("url_hash ~ '^[0-9a-f]{64}$'", name="url_hash_format"),
        CheckConstraint("cardinality(topics) > 0", name="has_topic"),
        CheckConstraint("jsonb_typeof(matches) = 'array'", name="matches_array"),
        Index("ix_news_article_seen_at", "seen_at"),
        Index("ix_news_article_topics", "topics", postgresql_using="gin"),
        Index("ix_news_article_country_codes", "country_codes", postgresql_using="gin"),
        Index("ix_news_article_source_id", "source_id"),
    )
