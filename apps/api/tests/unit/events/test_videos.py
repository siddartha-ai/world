"""Which addresses count as a link to one video."""

import pytest

from worldnexus.modules.events.videos import MAX_VIDEOS, article_videos, video_url, video_urls

YOUTUBE = "https://www.youtube.com/watch?v=FiPqUjLMuA8"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://youtube.com/embed/FiPqUjLMuA8?si=v4lFK8rPQgUpbUJq", YOUTUBE),
        ("https://youtube.com/watch?v=FiPqUjLMuA8&themeRefresh=1", YOUTUBE),
        ("https://www.youtube.com/watch?list=PL1&v=FiPqUjLMuA8", YOUTUBE),
        ("https://youtube.com/shorts/FiPqUjLMuA8", YOUTUBE),
        ("https://youtu.be/FiPqUjLMuA8", YOUTUBE),
        ("https://youtube.com/watch?v=FiPqUjLMuA8\\u003c/a\\u003e", YOUTUBE),
        ("https://dailymotion.com/video/xawj2pq", "https://www.dailymotion.com/video/xawj2pq"),
        ("https://player.vimeo.com/video/123456789?h=1", "https://vimeo.com/123456789"),
        # Shapes GDELT also lists that are not one video:
        ("https://youtube.com/@NatGeo", None),
        ("https://youtube.com/channel/UC2a35q7eyzkfoIusBzdH4Hw", None),
        ("https://youtube.com/embed/", None),
        ("https://youtube.com/embed/Hu0G8UYUQYUk", None),  # 12 characters: no such id
        ("https://youtube.com/embed/videoseries?list=PLY0i4uuu8exUhzEJDV6V", None),
        ("https://youtube.com/embed/live_stream?channel=UC1", None),
        ("https://youtube.com/vi/ICjSfOvECXw/hqdefault.jpg", None),  # a thumbnail
        ("https://dailymotion.com/libs/player/x5abc", None),
        ("rel=1&#038", None),
        ("", None),
        # Other hosts and schemes:
        ("https://evil.example/youtube.com/embed/FiPqUjLMuA8", None),
        ("https://youtube.com.evil.example/embed/FiPqUjLMuA8", None),
        ("javascript:alert(1)//youtube.com/embed/FiPqUjLMuA8", None),
        ("https://youtube.com/embed/FiPqUjLMuA8" + "?" + "a" * 600, None),
    ],
)
def test_video_url(raw: str, expected: str | None) -> None:
    assert video_url(raw) == expected


def test_the_same_video_is_listed_once() -> None:
    assert video_urls(
        ["https://youtube.com/embed/FiPqUjLMuA8", "https://youtube.com/shorts/FiPqUjLMuA8"]
    ) == [YOUTUBE]


def test_stored_links_are_checked_again_before_they_are_shown() -> None:
    stored = [YOUTUBE, "javascript:alert(1)", 3, "https://example.org/", "https://vimeo.com/12345"]
    shown = article_videos({"article_videos": stored})
    assert [(v.platform, v.url) for v in shown] == [
        ("YouTube", YOUTUBE),
        ("Vimeo", "https://vimeo.com/12345"),
    ]
    assert article_videos({}) == []
    assert article_videos({"article_videos": "nope"}) == []
    assert len(article_videos({"article_videos": [YOUTUBE] * 20})) == MAX_VIDEOS
