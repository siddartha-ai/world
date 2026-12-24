"""GDELT Global Knowledge Graph: news headlines by topic (docs/data-sources/gdelt-articles.md).

GDELT reads world news and publishes, every 15 minutes, one zipped tab-separated
file with a row per article: its address, headline, outlet, the themes GDELT's
software tagged it with and the places it mentions. Only articles that belong to a
WorldNexus topic (``news/topics.py``) are kept, and only as headline, outlet and
link: the article itself is never fetched, stored or copied.

The English-language stream only: the topic rule reads English headlines.
"""

import hashlib
import html
import io
import re
import zipfile
import zlib
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Final

from pydantic import Field

from worldnexus.core.text import clean_line
from worldnexus.modules.geo import resolve_place_country
from worldnexus.modules.news.schemas import ArticleDraft, ArticleTopic
from worldnexus.modules.news.topics import match_topics
from worldnexus.modules.sources import (
    AccessModel,
    AccessPolicy,
    Attribution,
    BaseProvider,
    FetchWindow,
    InvalidResponseError,
    ProviderDomain,
    ProviderHTTPError,
    ProviderKind,
    ProviderMetadata,
    ProviderSettings,
    RateWindow,
    RawRecord,
    SourceType,
)

SLUG: Final = "gdelt-articles"
BUCKET_HOST: Final = "storage.googleapis.com"
BUCKET_PREFIX: Final = f"https://{BUCKET_HOST}/data.gdeltproject.org/gdeltv2/"
LASTUPDATE_URL: Final = f"{BUCKET_PREFIX}lastupdate.txt"
INTERVAL: Final = timedelta(minutes=15)
MAX_UNZIPPED_BYTES: Final = 128 * 1024 * 1024  # a busy file unzips to about 20 MB
# An article first read this long after it was published is an archive page, not news.
MAX_ARTICLE_AGE: Final = timedelta(days=7)
MAX_COUNTRIES: Final = 20

_LASTUPDATE_LINE: Final = re.compile(
    r"^(?P<size>\d+) (?P<md5>[0-9a-f]{32}) "
    r"http://data\.gdeltproject\.org/gdeltv2/(?P<name>(?P<ts>\d{14})\.gkg\.csv\.zip)$"
)

# GKG 2.1 codebook columns that are read, by position.
COLUMN_COUNT: Final = 27
RECORD_ID: Final = 0
COLLECTION: Final = 2  # 1 = the open web; others are not addressed by URL
OUTLET: Final = 3
DOCUMENT: Final = 4
THEMES: Final = 7
LOCATIONS: Final = 9
EXTRAS: Final = 26
_TITLE: Final = re.compile(r"<PAGE_TITLE>(.*?)</PAGE_TITLE>", re.DOTALL)
_PUBLISHED: Final = re.compile(r"<PAGE_PRECISEPUBTIMESTAMP>(\d{14})</PAGE_PRECISEPUBTIMESTAMP>")


class GdeltArticlesSettings(ProviderSettings):
    # PROVIDER_GDELT_ARTICLES_MAX_FILES_PER_RUN: how many 15-minute files (3 to 6 MB
    # each) a run may read: on the first run, and to catch up after downtime.
    max_files_per_run: int = Field(default=4, ge=1, le=96)
    # PROVIDER_GDELT_ARTICLES_RETENTION_DAYS: older headlines are deleted.
    retention_days: int = Field(default=30, ge=1, le=365)


def _timestamp(value: str) -> datetime | None:
    try:
        return datetime.strptime(value, "%Y%m%d%H%M%S").replace(tzinfo=UTC)
    except ValueError:
        return None


@lru_cache(maxsize=20_000)
def _country(place: str) -> str | None:
    match = resolve_place_country(place)
    return match.alpha2 if match else None


def mentioned_countries(locations: str) -> list[str]:
    """ISO codes of the countries in a GKG location list, in order of first mention.

    Read from the place *names*: GDELT's own codes are FIPS 10-4, which collide
    with ISO. A place whose name does not settle its country is left out.
    """
    found: dict[str, None] = {}
    for block in locations.split(";"):
        parts = block.split("#")
        if len(parts) > 1 and (code := _country(parts[1])):
            found.setdefault(code)
    return list(found)[:MAX_COUNTRIES]


class GdeltArticlesProvider(BaseProvider[ArticleDraft]):
    settings_model = GdeltArticlesSettings
    metadata = ProviderMetadata(
        slug=SLUG,
        name="GDELT news headlines",
        description=(
            "Headlines, outlets and links of English-language news articles that the GDELT "
            "Project read, sorted into WorldNexus topics. Published every 15 minutes."
        ),
        domain=ProviderDomain.NEWS,
        publisher="The GDELT Project",
        homepage_url="https://www.gdeltproject.org/",
        documentation_url="https://www.gdeltproject.org/data.html#documentation",
        terms_url="https://www.gdeltproject.org/about.html#termsofuse",
        attribution=Attribution(
            text="News headlines via the GDELT Project (https://www.gdeltproject.org/)",
            url="https://www.gdeltproject.org/",
            license="GDELT terms of use: unlimited and unrestricted use with citation",
            license_url="https://www.gdeltproject.org/about.html#termsofuse",
        ),
        access=AccessPolicy(
            model=AccessModel.OPEN,
            rate_limits=(
                RateWindow(requests=10, period_seconds=60),
                RateWindow(requests=500, period_seconds=86_400),
            ),
            notes=(
                "No key and no published request limit. One file of 3 to 6 MB every 15 "
                "minutes, about 400 MB a day."
            ),
        ),
        allowed_hosts=frozenset({BUCKET_HOST}),
        review_doc="docs/data-sources/gdelt-articles.md",
        kind=ProviderKind.DATASET,
        source_type=SourceType.AGGREGATOR,
        poll_interval_seconds=900,
    )

    @property
    def settings(self) -> GdeltArticlesSettings:
        settings = self.config.settings
        return settings if isinstance(settings, GdeltArticlesSettings) else GdeltArticlesSettings()

    async def fetch(self, window: FetchWindow) -> list[RawRecord]:
        name, latest, size, md5 = await self._latest_file()
        records: dict[str, RawRecord] = {}  # by article address: a file can repeat one
        for stamp in self._files_to_fetch(latest, window):
            if stamp == latest:
                content = (await self.http.request("GET", BUCKET_PREFIX + name)).content
                digest = hashlib.md5(content, usedforsecurity=False).hexdigest()
                if len(content) != size or digest != md5:
                    raise InvalidResponseError(
                        self.slug, f"{name} does not match the size and MD5 in lastupdate.txt"
                    )
                file = name
            else:
                file = f"{stamp:%Y%m%d%H%M%S}.gkg.csv.zip"
                older = await self._older_file(file)
                if older is None:
                    continue
                content = older
            for record in self._records(file, content, stamp):
                records.setdefault(str(record.source_url), record)
        return list(records.values())

    async def _latest_file(self) -> tuple[str, datetime, int, str]:
        response = await self.http.request("GET", LASTUPDATE_URL)
        for line in response.content.decode("ascii", errors="replace").splitlines():
            match = _LASTUPDATE_LINE.match(line.strip())
            stamp = _timestamp(match["ts"]) if match else None
            if match and stamp:
                return match["name"], stamp, int(match["size"]), match["md5"]
        raise InvalidResponseError(self.slug, "lastupdate.txt lists no gkg file")

    async def _older_file(self, name: str) -> bytes | None:
        """A file's bytes; None when it is missing (GDELT skips intervals)."""
        try:
            return (await self.http.request("GET", BUCKET_PREFIX + name)).content
        except ProviderHTTPError as exc:
            if exc.status_code != 404:
                raise
            self.logger.warning(
                "gdelt file missing", extra={"fields": {"provider": self.slug, "file": name}}
            )
            return None

    def _files_to_fetch(self, latest: datetime, window: FetchWindow) -> list[datetime]:
        """The newest file and the ones missed since ``window.start``, oldest first."""
        # The window starts at the newest stored ``seen_at``, which lies inside the quarter
        # hour of the file it came from when that file was out early (see ``_records``).
        read = None if window.start is None else window.start + (latest - window.start) % INTERVAL
        stamps = [latest]
        while len(stamps) < self.settings.max_files_per_run:
            previous = stamps[-1] - INTERVAL
            if read is not None and previous <= read:
                break
            stamps.append(previous)
        return stamps[::-1]

    def _records(self, name: str, content: bytes, stamp: datetime) -> list[RawRecord]:
        """The file's articles that belong to a topic, reduced to the columns used."""
        records: list[RawRecord] = []
        # A file is named after the end of its 15 minutes and can be out before that.
        seen_at = min(stamp, self.now())
        text = self._unzip(name, content).decode("utf-8", errors="replace")
        for line_number, line in enumerate(text.split("\n"), start=1):
            if not line:
                continue
            fields = line.split("\t")
            if len(fields) != COLUMN_COUNT:
                raise InvalidResponseError(
                    self.slug,
                    f"{name} line {line_number} has {len(fields)} columns, expected {COLUMN_COUNT}",
                )
            title = _TITLE.search(fields[EXTRAS])
            url = fields[DOCUMENT]
            if title is None or fields[COLLECTION] != "1" or not _is_web_address(url):
                continue
            headline = clean_line(html.unescape(title[1]))
            themes = [theme for theme in fields[THEMES].split(";") if theme]
            if not match_topics(headline, themes):
                continue
            published = _PUBLISHED.search(fields[EXTRAS])
            published_at = _timestamp(published[1]) if published else None
            if published_at is not None and stamp - published_at > MAX_ARTICLE_AGE:
                continue
            records.append(
                RawRecord(
                    external_id=fields[RECORD_ID],
                    payload={
                        "title": headline,
                        "outlet": fields[OUTLET],
                        "themes": sorted(set(themes)),
                        "countries": mentioned_countries(fields[LOCATIONS]),
                        "seen_at": seen_at.isoformat(),
                        # Published after it was read: the site's clock is wrong.
                        "published_at": published_at.isoformat()
                        if published_at is not None and published_at <= seen_at
                        else None,
                    },
                    source_url=url,
                    published_at=published_at,
                )
            )
        return records

    def _unzip(self, name: str, content: bytes) -> bytes:
        expected = name.removesuffix(".zip")
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                members = archive.infolist()
                if len(members) != 1 or members[0].filename != expected:
                    raise InvalidResponseError(self.slug, f"{name} must contain exactly {expected}")
                with archive.open(members[0]) as handle:
                    data = handle.read(MAX_UNZIPPED_BYTES + 1)
        except (zipfile.BadZipFile, zlib.error) as exc:
            raise InvalidResponseError(self.slug, f"{name} is not a readable zip archive") from exc
        if len(data) > MAX_UNZIPPED_BYTES:
            raise InvalidResponseError(self.slug, f"{expected} is larger than allowed")
        return data

    def normalize(self, record: RawRecord) -> ArticleDraft:
        payload = record.payload if isinstance(record.payload, dict) else {}
        matches = match_topics(str(payload.get("title")), payload.get("themes") or [])
        return ArticleDraft.model_validate(
            {
                "external_id": record.external_id,
                "url": str(record.source_url),
                "title": payload.get("title"),
                "outlet": payload.get("outlet"),
                "seen_at": payload.get("seen_at"),
                "published_at": payload.get("published_at"),
                "countries": payload.get("countries"),
                "topics": [
                    ArticleTopic(topic=m.topic, theme=m.theme, word=m.word) for m in matches
                ],
            }
        )


def _is_web_address(url: str) -> bool:
    return re.fullmatch(r"https?://[^\s<>\"]{4,2030}", url) is not None


__all__ = ["GdeltArticlesProvider", "GdeltArticlesSettings", "mentioned_countries"]
