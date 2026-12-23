"""News DTOs: the normalized article and what the API returns (ADR-0044)."""

import re
from datetime import datetime
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from worldnexus.modules.news.topics import Topic, without_site_name


def title_key(title: str) -> str:
    """What two copies of one syndicated headline have in common.

    The trailing site name, case and punctuation are dropped. Used only to list a
    story once; a short headline keeps its suffix, so different ones never merge.
    """
    key = " ".join(re.sub(r"[^\w]+", " ", without_site_name(title).casefold()).split())
    return (key or title.casefold())[:500]


class ArticleTopic(BaseModel):
    """Why an article is listed under a topic."""

    topic: Topic
    theme: str = Field(max_length=200, description="The GDELT theme that matched")
    word: str = Field(max_length=80, description="The headline word that matched")


class ArticleDraft(BaseModel):
    """One article as a connector hands it to ingestion."""

    model_config = ConfigDict(extra="forbid")

    external_id: Annotated[str, Field(min_length=1, max_length=512)]
    url: Annotated[str, Field(pattern=r"^https?://\S+$", max_length=2048)]
    title: Annotated[str, Field(min_length=1, max_length=500)]
    outlet: Annotated[str, Field(min_length=1, max_length=255)]
    seen_at: AwareDatetime
    published_at: AwareDatetime | None
    countries: Annotated[list[Annotated[str, Field(pattern=r"^[A-Z]{2}$")]], Field(max_length=20)]
    topics: Annotated[list[ArticleTopic], Field(min_length=1, max_length=len(Topic))]


# --- API ----------------------------------------------------------------------------


class NewsSourceOut(BaseModel):
    """Who supplied the headlines, and on what terms. Show `attribution` with them."""

    slug: str
    name: str
    license: str
    attribution: str
    homepage_url: str | None
    terms_url: str | None


class CountryMention(BaseModel):
    code: str = Field(description="ISO 3166-1 alpha-2")
    name: str | None


class StoryOut(BaseModel):
    """A headline and the number of stored articles that carry it. WorldNexus has not
    checked what it says; the article is at `url`, on the outlet's own site."""

    id: str
    title: str
    url: str
    outlet: str = Field(description="The outlet's web domain")
    seen_at: datetime = Field(description="When GDELT read the article")
    published_at: datetime | None = Field(
        description="When the page says it was published; null if it does not say"
    )
    topics: list[ArticleTopic]
    countries: list[CountryMention] = Field(description="Countries the article mentions")
    article_count: int = Field(
        description="Stored articles with this headline (syndicated copies included)"
    )


class NewsPageInfo(BaseModel):
    next_cursor: str | None
    limit: int


class NewsPage(BaseModel):
    items: list[StoryOut]
    page: NewsPageInfo
    sources: list[NewsSourceOut]


class NewsCountryCount(CountryMention):
    stories: int


class NewsBucket(BaseModel):
    start: datetime
    stories: int


class NewsStats(BaseModel):
    """Counts over stored headlines: how much was written, not how much happened."""

    start: datetime
    end: datetime
    stories: int = Field(description="Different headlines")
    articles: int
    outlets: int
    countries: list[NewsCountryCount] = Field(description="Most mentioned first, at most 10")
    bucket_seconds: int
    buckets: list[NewsBucket] = Field(description="By the time GDELT read them, empty ones too")
    latest_seen_at: datetime | None = Field(
        description="The newest stored headline of any topic, or null if none is stored"
    )
