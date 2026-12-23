"""The headline and publisher the API returns for an event coded from news."""

from worldnexus.modules.events.articles import MAX_HEADLINE_LENGTH, news_article


def test_the_stored_headline_and_publisher_are_returned() -> None:
    article = news_article(
        {"article_headline": "Fixture headline", "article_publisher": "news.example"}
    )
    assert article is not None
    assert (article.headline, article.publisher) == ("Fixture headline", "news.example")


def test_events_without_a_usable_headline_have_no_article() -> None:
    assert news_article({}) is None
    assert news_article({"article_headline": "", "article_publisher": "news.example"}) is None
    assert news_article({"article_headline": 7}) is None


def test_untrusted_values_are_bounded() -> None:
    article = news_article({"article_headline": "x" * 5000, "article_publisher": ["nope"]})
    assert article is not None
    assert len(article.headline) == MAX_HEADLINE_LENGTH
    assert article.publisher is None
