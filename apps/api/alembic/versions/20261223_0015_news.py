"""News headlines.

- ``news_article``: headlines of news articles with the outlet, a link to its page,
  the topics each is listed under and why, and the countries it mentions. No article
  text. Rows are deleted after the provider's retention period.

See ADR-0043.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-23 18:34:11.004167+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "news_article",
        sa.Column("source_id", sa.UUID(), nullable=False),
        sa.Column("external_id", sa.String(length=512), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("url_hash", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("title_key", sa.String(length=500), nullable=False),
        sa.Column("outlet", sa.String(length=255), nullable=False),
        sa.Column("seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("topics", postgresql.ARRAY(sa.String(length=32)), nullable=False),
        sa.Column("matches", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "country_codes",
            postgresql.ARRAY(sa.String(length=2)),
            server_default=sa.text("'{}'::varchar[]"),
            nullable=False,
        ),
        sa.Column("id", sa.UUID(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("btrim(outlet) <> ''", name=op.f("ck_news_article_outlet_not_blank")),
        sa.CheckConstraint("btrim(title) <> ''", name=op.f("ck_news_article_title_not_blank")),
        sa.CheckConstraint(
            "jsonb_typeof(matches) = 'array'", name=op.f("ck_news_article_matches_array")
        ),
        sa.CheckConstraint(
            "url IS NULL OR url ~ '^https?://[^[:space:]]+$'", name=op.f("ck_news_article_url_http")
        ),
        sa.CheckConstraint(
            "url_hash ~ '^[0-9a-f]{64}$'", name=op.f("ck_news_article_url_hash_format")
        ),
        sa.CheckConstraint("cardinality(topics) > 0", name=op.f("ck_news_article_has_topic")),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["sources_source.id"],
            name=op.f("fk_news_article_source_id"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_news_article")),
        sa.UniqueConstraint("url_hash", name=op.f("uq_news_article_url_hash")),
    )
    op.create_index(
        "ix_news_article_country_codes",
        "news_article",
        ["country_codes"],
        unique=False,
        postgresql_using="gin",
    )
    op.create_index("ix_news_article_seen_at", "news_article", ["seen_at"], unique=False)
    op.create_index("ix_news_article_source_id", "news_article", ["source_id"], unique=False)
    op.create_index(
        "ix_news_article_topics", "news_article", ["topics"], unique=False, postgresql_using="gin"
    )


def downgrade() -> None:
    op.drop_table("news_article")
