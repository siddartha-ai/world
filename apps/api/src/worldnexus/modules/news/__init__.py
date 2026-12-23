"""news module: headlines of news articles, sorted by topic (ADR-0044).

Public interface for other modules (CLAUDE.md §3): import only what is listed here.
"""

from worldnexus.modules.news.ingestion import (
    NewsReport,
    ingest_news,
    news_provider,
    news_providers,
    run_news_ingestion,
)
from worldnexus.modules.news.topics import Topic

__all__ = [
    "NewsReport",
    "Topic",
    "ingest_news",
    "news_provider",
    "news_providers",
    "run_news_ingestion",
]
