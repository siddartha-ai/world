"""All SQL of the news module. Flushes, never commits."""

import hashlib
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import ColumnElement, delete, func, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from worldnexus.modules.news.models import Article
from worldnexus.modules.news.schemas import ArticleDraft, title_key

_INSERT_CHUNK = 500


@dataclass(frozen=True, slots=True)
class NewsQuery:
    topic: str | None = None
    country: str | None = None
    text: str | None = None
    start: datetime | None = None
    end: datetime | None = None


@dataclass(frozen=True, slots=True)
class NewsCounts:
    stories: int
    articles: int
    outlets: int


def _like(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


class ArticleRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add_new(self, source_id: uuid.UUID, drafts: Sequence[ArticleDraft]) -> int:
        """Store the articles not stored yet; returns how many were."""
        added = 0
        for i in range(0, len(drafts), _INSERT_CHUNK):
            values = [
                {
                    "source_id": source_id,
                    "external_id": d.external_id,
                    "url": d.url,
                    "url_hash": hashlib.sha256(d.url.encode()).hexdigest(),
                    "title": d.title,
                    "title_key": title_key(d.title),
                    "outlet": d.outlet,
                    "seen_at": d.seen_at,
                    "published_at": d.published_at,
                    "topics": [m.topic.value for m in d.topics],
                    "matches": [m.model_dump(mode="json") for m in d.topics],
                    "country_codes": d.countries,
                }
                for d in drafts[i : i + _INSERT_CHUNK]
            ]
            statement = (
                insert(Article)
                .values(values)
                .on_conflict_do_nothing(index_elements=[Article.url_hash])
                .returning(Article.id)
            )
            added += len((await self.session.execute(statement)).all())
        return added

    async def delete_older_than(self, source_id: uuid.UUID, moment: datetime) -> int:
        statement = (
            delete(Article)
            .where(Article.source_id == source_id, Article.seen_at < moment)
            .returning(Article.id)
        )
        return len((await self.session.execute(statement)).all())

    async def latest_seen_at(self, source_id: uuid.UUID | None = None) -> datetime | None:
        statement = select(func.max(Article.seen_at))
        if source_id is not None:
            statement = statement.where(Article.source_id == source_id)
        return await self.session.scalar(statement)

    @staticmethod
    def _conditions(query: NewsQuery) -> list[ColumnElement[bool]]:
        conditions: list[ColumnElement[bool]] = []
        if query.topic is not None:
            conditions.append(Article.topics.contains([query.topic]))
        if query.country is not None:
            conditions.append(Article.country_codes.contains([query.country]))
        if query.text is not None:
            conditions.append(Article.title.ilike(_like(query.text), escape="\\"))
        if query.start is not None:
            conditions.append(Article.seen_at >= query.start)
        if query.end is not None:
            conditions.append(Article.seen_at < query.end)
        return conditions

    async def stories(
        self, query: NewsQuery, *, after: tuple[datetime, uuid.UUID] | None, limit: int
    ) -> list[tuple[Article, int]]:
        """The first article of each headline with its number of copies, newest first."""
        ranked = (
            select(
                Article,
                func.row_number()
                .over(partition_by=Article.title_key, order_by=(Article.seen_at, Article.id))
                .label("position"),
                func.count().over(partition_by=Article.title_key).label("copies"),
            )
            .where(*self._conditions(query))
            .subquery()
        )
        first = aliased(Article, ranked)
        statement = select(first, ranked.c.copies).where(ranked.c.position == 1)
        if after is not None:
            statement = statement.where(tuple_(first.seen_at, first.id) < tuple_(*after))
        statement = statement.order_by(first.seen_at.desc(), first.id.desc()).limit(limit)
        return [(row[0], row[1]) for row in (await self.session.execute(statement)).all()]

    async def counts(self, query: NewsQuery) -> NewsCounts:
        statement = select(
            func.count(Article.title_key.distinct()),
            func.count(),
            func.count(Article.outlet.distinct()),
        ).where(*self._conditions(query))
        row = (await self.session.execute(statement)).one()
        return NewsCounts(stories=row[0], articles=row[1], outlets=row[2])

    async def top_countries(self, query: NewsQuery, *, limit: int) -> list[tuple[str, int]]:
        mentions = (
            select(
                func.unnest(Article.country_codes).label("code"),
                Article.title_key.label("story"),
            )
            .where(*self._conditions(query))
            .subquery()
        )
        stories = func.count(mentions.c.story.distinct())
        statement = (
            select(mentions.c.code, stories)
            .group_by(mentions.c.code)
            .order_by(stories.desc(), mentions.c.code)
            .limit(limit)
        )
        return [(row[0], row[1]) for row in (await self.session.execute(statement)).all()]

    async def histogram(
        self, query: NewsQuery, *, origin: datetime, step: timedelta
    ) -> dict[datetime, int]:
        """Different headlines per bucket (one read again later counts in both)."""
        bucket = func.date_bin(step, Article.seen_at, origin).label("bucket")
        statement = (
            select(bucket, func.count(Article.title_key.distinct()))
            .where(*self._conditions(query))
            .group_by(bucket)
        )
        return {row[0]: row[1] for row in (await self.session.execute(statement)).all()}
