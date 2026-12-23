"""The news article an event was coded from: its headline and publisher.

Sources that code events from news (GDELT) also list the article's page title and
site. Both are shown as the publisher wrote them, next to the link to the article;
the article's text is never fetched, stored or shown.
"""

from collections.abc import Mapping
from typing import Final

from worldnexus.modules.events.read_schemas import NewsArticleOut

# The event attributes that hold them.
HEADLINE_ATTRIBUTE: Final = "article_headline"
PUBLISHER_ATTRIBUTE: Final = "article_publisher"
MAX_HEADLINE_LENGTH: Final = 300
MAX_PUBLISHER_LENGTH: Final = 200


def news_article(attributes: Mapping[str, object]) -> NewsArticleOut | None:
    """The article stored on an event, or None when the source listed no headline."""
    headline = attributes.get(HEADLINE_ATTRIBUTE)
    if not isinstance(headline, str) or not headline:
        return None
    publisher = attributes.get(PUBLISHER_ATTRIBUTE)
    return NewsArticleOut(
        headline=headline[:MAX_HEADLINE_LENGTH],
        publisher=publisher[:MAX_PUBLISHER_LENGTH]
        if isinstance(publisher, str) and publisher
        else None,
    )
