"""Links to videos embedded in the news articles events were coded from.

GDELT's Global Knowledge Graph lists the YouTube, Dailymotion and Vimeo URLs it
found in each article: single videos, but also channel links, thumbnails, player
scripts and broken fragments. :func:`video_url` accepts only the address of one
video and rewrites it to that video's public page; everything else is dropped,
never repaired.

A linked video is *not* evidence for the event: an article may embed a video on
a wider or different subject. The API and the UI say so.
"""

import re
from collections.abc import Iterable, Mapping
from typing import Final

from worldnexus.modules.events.read_schemas import VideoLinkOut, VideoPlatform

# The event attribute that holds the links.
VIDEO_LINKS_ATTRIBUTE: Final = "article_videos"
MAX_VIDEOS: Final = 5
_MAX_URL_LENGTH: Final = 500

# (platform, one video's address, its public page). The lookahead makes an id of
# the wrong length fail instead of being cut to a different, valid-looking id.
_PATTERNS: Final[tuple[tuple[VideoPlatform, re.Pattern[str], str], ...]] = (
    (
        "YouTube",
        re.compile(
            r"^https?://(?:(?:www\.|m\.)?youtube(?:-nocookie)?\.com/"
            r"(?:embed/|v/|shorts/|live/|watch\?(?:[^#]*&)?v=)|youtu\.be/)"
            r"(?P<id>[A-Za-z0-9_-]{11})(?![A-Za-z0-9_-])"
        ),
        "https://www.youtube.com/watch?v={id}",
    ),
    (
        "Dailymotion",
        re.compile(
            r"^https?://(?:www\.)?dailymotion\.com/(?:embed/)?video/"
            r"(?P<id>x[a-z0-9]{4,9})(?![A-Za-z0-9])"
        ),
        "https://www.dailymotion.com/video/{id}",
    ),
    (
        "Vimeo",
        re.compile(
            r"^https?://(?:(?:www\.)?vimeo\.com/|player\.vimeo\.com/video/)"
            r"(?P<id>\d{5,12})(?![A-Za-z0-9])"
        ),
        "https://vimeo.com/{id}",
    ),
)
# Player pages whose name is as long as a YouTube video id but which are no video.
_NOT_VIDEO_IDS: Final = frozenset({"videoseries", "live_stream"})


def _parse(raw: str) -> VideoLinkOut | None:
    if len(raw) > _MAX_URL_LENGTH:
        return None
    for platform, pattern, page in _PATTERNS:
        match = pattern.match(raw)
        if match is not None and match["id"] not in _NOT_VIDEO_IDS:
            return VideoLinkOut(platform=platform, url=page.format(id=match["id"]))
    return None


def video_url(raw: str) -> str | None:
    """The public page of the single video ``raw`` addresses, or None."""
    link = _parse(raw.strip())
    return link.url if link is not None else None


def video_urls(embeds: Iterable[str]) -> list[str]:
    """The distinct videos among ``embeds``, in order."""
    return list(dict.fromkeys(url for raw in embeds if (url := video_url(raw)) is not None))


def article_videos(attributes: Mapping[str, object]) -> list[VideoLinkOut]:
    """The videos stored on an event, checked again before they are shown as links."""
    stored = attributes.get(VIDEO_LINKS_ATTRIBUTE)
    if not isinstance(stored, list):
        return []
    links = (_parse(item) for item in stored if isinstance(item, str))
    return [link for link in links if link is not None][:MAX_VIDEOS]
