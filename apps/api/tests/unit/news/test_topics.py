"""The topic rule: a theme and a headline word must agree. Titles are test input."""

import pytest

from worldnexus.modules.news.schemas import title_key
from worldnexus.modules.news.topics import Topic, match_topics, without_site_name


@pytest.mark.parametrize(
    ("title", "themes", "topics"),
    [
        ("Ransomware gang claims records from credit union", ["CYBER_ATTACK"], [Topic.CYBER]),
        ("Flood warning issued for the coast", ["NATURAL_DISASTER_FLOOD"], [Topic.CLIMATE]),
        # The theme alone is not enough: a football team called the Pirates.
        ("Pirates win the cup final", ["MARITIME_PIRACY"], []),
        # Nor is the word alone.
        ("Striker storms off after flood of goals", ["TAX_FNCACT_STRIKER"], []),
        # The outlet's name is not the headline.
        (
            "Residents urge sheriff to end agreement - Crawford County Avalanche",
            ["NATURAL_DISASTER_AVALANCHE"],
            [],
        ),
        ("Class action filed after data breach at bank", ["CYBER_ATTACK"], []),  # legal notice
        ("", ["CYBER_ATTACK"], []),
    ],
)
def test_theme_and_headline_word_must_both_match(
    title: str, themes: list[str], topics: list[Topic]
) -> None:
    assert [m.topic for m in match_topics(title, themes)] == topics


def test_a_match_says_what_matched() -> None:
    [match] = match_topics("Ransomware hits a hospital group", ["TAX_X", "CYBER_ATTACK"])
    assert (match.theme, match.word) == ("CYBER_ATTACK", "Ransomware")


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Bank of Japan raises rates again | Reuters", "Bank of Japan raises rates again"),
        ("Rates rise at the bank - News - Example Times", "Rates rise at the bank"),
        ("Oil up | Markets", "Oil up | Markets"),  # too short to cut safely
        ("Mid-Atlantic storm closes well-known port", "Mid-Atlantic storm closes well-known port"),
    ],
)
def test_the_site_name_is_dropped_from_long_headlines(title: str, expected: str) -> None:
    assert without_site_name(title) == expected


def test_copies_of_one_headline_share_a_key() -> None:
    key = title_key("Gold set for second weekly fall as Fed rate concerns loom")
    assert title_key("Gold Set for Second Weekly Fall as Fed Rate Concerns Loom | Example") == key
    assert title_key("Gold set for third weekly fall as Fed rate concerns loom") != key
    assert title_key("!!!") == "!!!"  # nothing but punctuation still has a key
    assert len(title_key("word " * 300)) <= 500
