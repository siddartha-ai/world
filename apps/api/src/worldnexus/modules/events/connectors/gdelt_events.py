"""GDELT 2.0 Event Database: events coded from world news (docs/data-sources/gdelt-events.md).

GDELT reads news coverage worldwide and publishes, every 15 minutes, a zipped
tab-separated "export" file of events coded with the CAMEO scheme, each with
the URL of the article it was found in. WorldNexus downloads those files from
GDELT's own Google Cloud Storage bucket over HTTPS (``data.gdeltproject.org``
is that bucket's plain-HTTP alias).

Only rows that map onto the canonical taxonomy without guessing are ingested
(``CAMEO_CATEGORIES``), and only when GDELT located the action at city or
region level. Each such row is one raw record, keyed by ``GLOBALEVENTID``,
whose payload is the row as published with the codebook's column names.
GDELT often codes one real-world event several times from different articles;
those rows have different ids and are not merged here.

For the rows kept, the matching Global Knowledge Graph file is read for the
videos embedded in their source articles (``VIDEO_LINKS``). That file is
optional: without it the events are the same, only without video links.
"""

import csv
import hashlib
import io
import re
import zipfile
import zlib
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from typing import Any, Final

import pycountry
from pydantic import BaseModel, ConfigDict, Field

from worldnexus.modules.events.connectors._common import http_url_or_none, origin, record_key
from worldnexus.modules.events.schemas import CanonicalEvent
from worldnexus.modules.events.videos import MAX_VIDEOS, VIDEO_LINKS_ATTRIBUTE, video_urls
from worldnexus.modules.sources import (
    AccessModel,
    AccessPolicy,
    Attribution,
    BaseProvider,
    FetchWindow,
    InvalidResponseError,
    NormalizationError,
    ProviderDomain,
    ProviderError,
    ProviderHTTPError,
    ProviderKind,
    ProviderMetadata,
    ProviderSettings,
    RateWindow,
    RawRecord,
    SourceType,
)

SLUG: Final = "gdelt-events"
BUCKET_HOST: Final = "storage.googleapis.com"
BUCKET_PREFIX: Final = f"https://{BUCKET_HOST}/data.gdeltproject.org/gdeltv2/"
LASTUPDATE_URL: Final = f"{BUCKET_PREFIX}lastupdate.txt"
# GDELT Translingual: events coded from non-English news that GDELT machine-translated.
TRANSLATION_LASTUPDATE_URL: Final = f"{BUCKET_PREFIX}lastupdate-translation.txt"
INTERVAL: Final = timedelta(minutes=15)
MAX_UNZIPPED_BYTES: Final = 64 * 1024 * 1024
MAX_FIELD_LENGTH: Final = 4_096

_LASTUPDATE_LINE: Final = re.compile(
    r"^(?P<size>\d+) (?P<md5>[0-9a-f]{32}) "
    r"http://data\.gdeltproject\.org/gdeltv2/"
    r"(?P<name>(?P<ts>\d{14})(?P<stream>\.translation)?\.(?P<kind>export|mentions)\.CSV\.zip)$"
)

# GDELT 2.0 Mentions table, in order. Only translingual runs read it, for the
# source article's language (MentionDocTranslationInfo, e.g. "srclc:spa;eng:GT-SPA 1.0").
MENTION_COLUMNS: Final = (
    "GLOBALEVENTID",
    "EventTimeDate",
    "MentionTimeDate",
    "MentionType",
    "MentionSourceName",
    "MentionIdentifier",
    "SentenceID",
    "Actor1CharOffset",
    "Actor2CharOffset",
    "ActionCharOffset",
    "InRawText",
    "Confidence",
    "MentionDocLen",
    "MentionDocTone",
    "MentionDocTranslationInfo",
    "Extras",
)
_TRANSLATION_INFO: Final = re.compile(
    r"^srclc:(?P<lang>[a-z]{3});eng:(?P<engine>[A-Za-z0-9 .-]{1,40})$"
)

# GDELT 2.0 Global Knowledge Graph (codebook 2.1): only the article's address and the
# videos found in it are read. GDELT separates the videos with semicolons.
GKG_COLUMN_COUNT: Final = 27
GKG_DOCUMENT_COLUMN: Final = 4  # V2DOCUMENTIDENTIFIER
GKG_VIDEOS_COLUMN: Final = 21  # V2SOCIALVIDEOEMBEDS
VIDEOS_FIELD: Final = "V2SOCIALVIDEOEMBEDS"
# A video on more articles than this in one 15-minute file is a site-wide player
# (some sites put the same videos on every page), not part of the article.
MAX_ARTICLES_PER_VIDEO: Final = 2

# GDELT 2.0 Event Database codebook, export file columns in order.
COLUMNS: Final = (
    "GLOBALEVENTID",
    "SQLDATE",
    "MonthYear",
    "Year",
    "FractionDate",
    "Actor1Code",
    "Actor1Name",
    "Actor1CountryCode",
    "Actor1KnownGroupCode",
    "Actor1EthnicCode",
    "Actor1Religion1Code",
    "Actor1Religion2Code",
    "Actor1Type1Code",
    "Actor1Type2Code",
    "Actor1Type3Code",
    "Actor2Code",
    "Actor2Name",
    "Actor2CountryCode",
    "Actor2KnownGroupCode",
    "Actor2EthnicCode",
    "Actor2Religion1Code",
    "Actor2Religion2Code",
    "Actor2Type1Code",
    "Actor2Type2Code",
    "Actor2Type3Code",
    "IsRootEvent",
    "EventCode",
    "EventBaseCode",
    "EventRootCode",
    "QuadClass",
    "GoldsteinScale",
    "NumMentions",
    "NumSources",
    "NumArticles",
    "AvgTone",
    "Actor1Geo_Type",
    "Actor1Geo_FullName",
    "Actor1Geo_CountryCode",
    "Actor1Geo_ADM1Code",
    "Actor1Geo_ADM2Code",
    "Actor1Geo_Lat",
    "Actor1Geo_Long",
    "Actor1Geo_FeatureID",
    "Actor2Geo_Type",
    "Actor2Geo_FullName",
    "Actor2Geo_CountryCode",
    "Actor2Geo_ADM1Code",
    "Actor2Geo_ADM2Code",
    "Actor2Geo_Lat",
    "Actor2Geo_Long",
    "Actor2Geo_FeatureID",
    "ActionGeo_Type",
    "ActionGeo_FullName",
    "ActionGeo_CountryCode",
    "ActionGeo_ADM1Code",
    "ActionGeo_ADM2Code",
    "ActionGeo_Lat",
    "ActionGeo_Long",
    "ActionGeo_FeatureID",
    "DATEADDED",
    "SOURCEURL",
)

# CAMEO codes (by prefix) -> (subcategory or None, CAMEO label). Only codes
# whose meaning matches a geopolitics subcategory are ingested; the longest
# matching prefix wins. Root 18 (assault) has no exact subcategory.
CAMEO_CATEGORIES: Final[dict[str, tuple[str | None, str]]] = {
    "14": ("civil-unrest", "Protest"),
    "163": ("sanctions", "Embargo, boycott or sanctions"),
    "18": (None, "Assault"),
    "19": ("armed-conflict", "Fight"),
    "20": ("armed-conflict", "Use of unconventional mass violence"),
}

# ActionGeo_Type -> location precision. 1 (country only) is not ingested:
# a country-precision point needs a country code from geo_country.
_GEO_PRECISION: Final = {"2": "region", "3": "city", "4": "city", "5": "region"}


def cameo_match(event_code: str) -> tuple[str | None, str] | None:
    for length in (3, 2):
        match = CAMEO_CATEGORIES.get(event_code[:length])
        if match is not None:
            return match
    return None


class GdeltEventsSettings(ProviderSettings):
    # PROVIDER_GDELT_EVENTS_MAX_FILES_PER_RUN: after a gap (worker down), how
    # many missed 15-minute files one run may fetch to catch up, newest first.
    max_files_per_run: int = Field(default=4, ge=1, le=96)
    # PROVIDER_GDELT_EVENTS_TRANSLINGUAL: also read GDELT Translingual, events
    # coded from news in 65 languages that GDELT machine-translated (ADR-0039).
    translingual: bool = False
    # PROVIDER_GDELT_EVENTS_VIDEO_LINKS: also read the Global Knowledge Graph file
    # (3 to 6 MB every 15 minutes) for videos embedded in the source articles.
    video_links: bool = True


def source_language(translation_info: str) -> tuple[str, str] | None:
    """``("es", "GT-SPA 1.0")`` from GDELT's ``srclc:spa;eng:GT-SPA 1.0``; None if absent.

    The ISO 639-3 code becomes a BCP 47 tag (the two-letter code where one exists).
    """
    match = _TRANSLATION_INFO.match(translation_info.strip())
    if match is None:
        return None
    code = match["lang"]
    language = pycountry.languages.get(alpha_3=code)
    if language is None:
        return None
    return getattr(language, "alpha_2", code), match["engine"]


class _Row(BaseModel):
    """The columns WorldNexus maps, as typed values. Validated per record."""

    model_config = ConfigDict(extra="ignore")

    GLOBALEVENTID: str = Field(pattern=r"^\d{1,20}$")
    SQLDATE: str = Field(pattern=r"^\d{8}$")
    Actor1Name: str = Field(max_length=255)
    Actor1CountryCode: str = Field(default="", max_length=3)
    Actor2Name: str = Field(max_length=255)
    Actor2CountryCode: str = Field(default="", max_length=3)
    IsRootEvent: int = Field(ge=0, le=1)
    EventCode: str = Field(pattern=r"^\d{2,4}$")
    EventRootCode: str = Field(pattern=r"^\d{2}$")
    QuadClass: int = Field(ge=1, le=4)
    GoldsteinScale: float = Field(ge=-10, le=10)
    NumMentions: int = Field(ge=0)
    NumSources: int = Field(ge=0)
    NumArticles: int = Field(ge=0)
    AvgTone: float = Field(ge=-100, le=100)
    ActionGeo_Type: str = Field(pattern=r"^[2-5]$")
    ActionGeo_FullName: str = Field(min_length=1, max_length=300)
    ActionGeo_CountryCode: str = Field(max_length=2)
    ActionGeo_Lat: float = Field(ge=-90, le=90, allow_inf_nan=False)
    ActionGeo_Long: float = Field(ge=-180, le=180, allow_inf_nan=False)
    ActionGeo_FeatureID: str = Field(max_length=64)
    DATEADDED: str = Field(pattern=r"^\d{14}$")
    SOURCEURL: str = Field(max_length=MAX_FIELD_LENGTH)
    # Present on translingual records only: the mention row's translation info.
    MentionDocTranslationInfo: str = Field(default="", max_length=100)
    # Present when the source article embeds videos: their addresses, as GDELT lists them.
    V2SOCIALVIDEOEMBEDS: str = Field(default="", max_length=MAX_FIELD_LENGTH)


def _language_name(tag: str) -> str:
    language = pycountry.languages.get(alpha_2=tag) or pycountry.languages.get(alpha_3=tag)
    return str(getattr(language, "name", tag)) if language is not None else tag


def _timestamp(value: str) -> datetime:
    return datetime.strptime(value, "%Y%m%d%H%M%S").replace(tzinfo=UTC)


class GdeltEventsProvider(BaseProvider[CanonicalEvent]):
    settings_model = GdeltEventsSettings
    metadata = ProviderMetadata(
        slug=SLUG,
        name="GDELT 2.0 Event Database",
        description=(
            "Protests, fighting, mass violence and sanctions machine-coded by the GDELT "
            "Project from world news coverage, published every 15 minutes."
        ),
        domain=ProviderDomain.NEWS,
        publisher="The GDELT Project",
        homepage_url="https://www.gdeltproject.org/",
        documentation_url="https://www.gdeltproject.org/data.html#documentation",
        terms_url="https://www.gdeltproject.org/about.html#termsofuse",
        attribution=Attribution(
            text="Event data from the GDELT Project (https://www.gdeltproject.org/)",
            url="https://www.gdeltproject.org/",
            license="GDELT terms of use: unlimited and unrestricted use with citation",
            license_url="https://www.gdeltproject.org/about.html#termsofuse",
        ),
        access=AccessPolicy(
            model=AccessModel.OPEN,
            # GDELT publishes no request limit for its files. One run is one
            # lastupdate.txt request plus one file (more only when catching up).
            rate_limits=(
                RateWindow(requests=10, period_seconds=60),
                RateWindow(requests=1_000, period_seconds=86_400),
            ),
            notes=(
                "No key and no published request limit. A new export file is published every "
                "15 minutes; WorldNexus polls every 15 minutes."
            ),
        ),
        allowed_hosts=frozenset({BUCKET_HOST}),
        review_doc="docs/data-sources/gdelt-events.md",
        kind=ProviderKind.DATASET,
        source_type=SourceType.AGGREGATOR,
        poll_interval_seconds=900,
    )

    @property
    def settings(self) -> GdeltEventsSettings:
        settings = self.config.settings
        return settings if isinstance(settings, GdeltEventsSettings) else GdeltEventsSettings()

    async def fetch(self, window: FetchWindow) -> list[RawRecord]:
        records, reached = await self._fetch_stream(window, translingual=False)
        english = len(records)
        if self.settings.translingual:
            translated, translated_from = await self._fetch_stream(window, translingual=True)
            records.extend(translated)
            reached = max(reached, translated_from)
        self.covers_from(reached)
        if self.settings.video_links:  # last, so it never takes request budget from events
            records[:english] = await self._with_videos(records[:english])
        return records

    async def _with_videos(self, records: list[RawRecord]) -> list[RawRecord]:
        """The records, with the videos of their source articles added to the payload.

        Optional data: any failure is logged and leaves the remaining records as they are.
        """
        stamps = {record.published_at for record in records if record.published_at is not None}
        videos: dict[str, str] = {}
        for stamp in sorted(stamps, reverse=True):
            name = f"{stamp:%Y%m%d%H%M%S}.gkg.csv.zip"
            try:
                content = await self._download(name, None)
                if content is not None:
                    videos |= self._article_videos(name, content)
            except ProviderError as exc:
                self.logger.warning(
                    "gdelt video links unavailable",
                    extra={"fields": {"provider": self.slug, "file": name, "error": exc.code}},
                )
                break
        found: list[RawRecord] = []
        for record in records:
            payload = record.payload
            if isinstance(payload, dict) and payload["SOURCEURL"] in videos:
                payload = {**payload, VIDEOS_FIELD: videos[payload["SOURCEURL"]]}
                record = record.model_copy(update={"payload": payload})
            found.append(record)
        return found

    def _article_videos(self, name: str, content: bytes) -> dict[str, str]:
        """Article URL -> its embedded videos (GDELT's entries), from a GKG file."""
        text = self._unzip(name, content).decode("utf-8", errors="replace")
        embeds: dict[str, dict[str, str]] = {}  # article -> {video page: entry}
        for line_number, line in enumerate(text.split("\n"), start=1):
            if not line:
                continue
            fields = line.split("\t")
            if len(fields) != GKG_COLUMN_COUNT:
                raise InvalidResponseError(
                    self.slug,
                    f"{name} line {line_number} has {len(fields)} columns, "
                    f"expected {GKG_COLUMN_COUNT}",
                )
            article = embeds.setdefault(fields[GKG_DOCUMENT_COLUMN], {})
            for entry in fields[GKG_VIDEOS_COLUMN].split(";"):
                for url in video_urls([entry]):
                    article.setdefault(url, entry)
        articles_per_video = Counter(url for article in embeds.values() for url in article)
        found: dict[str, str] = {}
        for document, article in embeds.items():
            kept = [
                entry
                for url, entry in article.items()
                if articles_per_video[url] <= MAX_ARTICLES_PER_VIDEO
            ]
            if kept:
                found[document] = ";".join(kept[:MAX_VIDEOS])
        return found

    async def _fetch_stream(
        self, window: FetchWindow, *, translingual: bool
    ) -> tuple[list[RawRecord], datetime]:
        """A stream's records and the start of the oldest 15-minute file read."""
        latest = await self._latest_files(translingual=translingual)
        latest_ts = latest["export"][1]
        infix = ".translation" if translingual else ""
        records: list[RawRecord] = []
        stamps = self._files_to_fetch(latest_ts, window)
        for stamp in stamps:
            name = f"{stamp:%Y%m%d%H%M%S}{infix}.export.CSV.zip"
            content = await self._download(name, latest.get("export"))
            if content is None:
                continue
            languages: dict[tuple[str, str], str] = {}
            if translingual:
                mentions_name = name.replace(".export.", ".mentions.")
                mentions = await self._download(mentions_name, latest.get("mentions"))
                if mentions is not None:
                    languages = self._translation_info(mentions_name, mentions)
            records.extend(self._records(name, content, languages, translingual=translingual))
        return records, stamps[0] - INTERVAL

    async def _download(
        self, name: str, latest: tuple[str, datetime, int, str] | None
    ) -> bytes | None:
        """A file's bytes; None when an older file is missing (GDELT skips intervals)."""
        is_latest = latest is not None and latest[0] == name
        try:
            response = await self.http.request("GET", BUCKET_PREFIX + name)
        except ProviderHTTPError as exc:
            if exc.status_code == 404 and not is_latest:
                self.logger.warning(
                    "gdelt file missing", extra={"fields": {"provider": self.slug, "file": name}}
                )
                return None
            raise
        if latest is not None and is_latest:
            self._check_integrity(response.content, latest[2], latest[3])
        return response.content

    async def _latest_files(
        self, *, translingual: bool
    ) -> dict[str, tuple[str, datetime, int, str]]:
        """The newest export (and mentions) file of a stream, as (name, time, size, MD5)."""
        url = TRANSLATION_LASTUPDATE_URL if translingual else LASTUPDATE_URL
        listing = url.rsplit("/", 1)[1]
        response = await self.http.request("GET", url)
        try:
            text = response.content.decode("ascii")
        except UnicodeDecodeError as exc:
            raise InvalidResponseError(self.slug, f"{listing} is not ASCII text") from exc
        found: dict[str, tuple[str, datetime, int, str]] = {}
        for line in text.splitlines():
            match = _LASTUPDATE_LINE.match(line.strip())
            if match and bool(match["stream"]) == translingual:
                found[match["kind"]] = (
                    match["name"],
                    _timestamp(match["ts"]),
                    int(match["size"]),
                    match["md5"],
                )
        if "export" not in found:
            raise InvalidResponseError(self.slug, f"{listing} lists no export file")
        return found

    def _files_to_fetch(self, latest: datetime, window: FetchWindow) -> list[datetime]:
        """Export timestamps to read: the newest, plus missed ones since ``window.start``."""
        if window.start is None or window.start >= latest:
            return [latest]
        stamps: list[datetime] = []
        stamp = latest
        while stamp > window.start and len(stamps) < self.settings.max_files_per_run:
            stamps.append(stamp)
            stamp -= INTERVAL
        return sorted(stamps)

    def _check_integrity(self, content: bytes, size: int, md5: str) -> None:
        digest = hashlib.md5(content, usedforsecurity=False).hexdigest()
        if len(content) != size or digest != md5:
            raise InvalidResponseError(
                self.slug, "export file does not match the size and MD5 in lastupdate.txt"
            )

    def _translation_info(self, name: str, content: bytes) -> dict[tuple[str, str], str]:
        """(event id, article URL) -> MentionDocTranslationInfo, from a mentions file."""
        found: dict[tuple[str, str], str] = {}
        for row in self._rows(name, content, MENTION_COLUMNS):
            info = row["MentionDocTranslationInfo"]
            if info:
                found.setdefault((row["GLOBALEVENTID"], row["MentionIdentifier"]), info[:100])
        return found

    def _records(
        self,
        name: str,
        content: bytes,
        languages: dict[tuple[str, str], str] | None = None,
        *,
        translingual: bool = False,
    ) -> list[RawRecord]:
        rows = self._rows(name, content, COLUMNS)
        records: list[RawRecord] = []
        for row in rows:
            event_code = row["EventCode"]
            if cameo_match(event_code) is None:
                continue
            if row["ActionGeo_Type"] not in _GEO_PRECISION:
                continue
            if not row["ActionGeo_Lat"] or not row["ActionGeo_Long"]:
                continue
            added = row["DATEADDED"]
            if translingual:
                # The mention that is the event's own source article carries its language.
                info = (languages or {}).get((row["GLOBALEVENTID"], row["SOURCEURL"]))
                row = {**row, "MentionDocTranslationInfo": info or ""}
            records.append(
                RawRecord(
                    external_id=row["GLOBALEVENTID"],
                    payload=row,
                    source_url=http_url_or_none(row["SOURCEURL"]),
                    published_at=_timestamp(added) if re.fullmatch(r"\d{14}", added) else None,
                )
            )
        return records

    def _unzip(self, name: str, content: bytes) -> bytes:
        """The single file inside a GDELT zip, size-limited."""
        try:
            archive = zipfile.ZipFile(io.BytesIO(content))
        except zipfile.BadZipFile as exc:
            raise InvalidResponseError(self.slug, f"{name} is not a zip archive") from exc
        members = archive.infolist()
        expected = name.removesuffix(".zip")
        if len(members) != 1 or members[0].filename != expected:
            raise InvalidResponseError(self.slug, f"{name} must contain exactly {expected}")
        if members[0].file_size > MAX_UNZIPPED_BYTES:
            raise InvalidResponseError(self.slug, f"{expected} is larger than allowed")
        try:
            with archive.open(members[0]) as handle:
                data = handle.read(MAX_UNZIPPED_BYTES + 1)
        except (zipfile.BadZipFile, zlib.error) as exc:
            raise InvalidResponseError(self.slug, f"{name} is damaged") from exc
        if len(data) > MAX_UNZIPPED_BYTES:
            raise InvalidResponseError(self.slug, f"{expected} is larger than allowed")
        return data

    def _rows(self, name: str, content: bytes, columns: tuple[str, ...]) -> list[dict[str, str]]:
        data = self._unzip(name, content)
        expected = name.removesuffix(".zip")
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise InvalidResponseError(self.slug, f"{expected} is not UTF-8") from exc
        rows: list[dict[str, str]] = []
        reader = csv.reader(io.StringIO(text), delimiter="\t", quoting=csv.QUOTE_NONE)
        for line_number, fields in enumerate(reader, start=1):
            if len(fields) != len(columns):
                raise InvalidResponseError(
                    self.slug,
                    f"{expected} line {line_number} has {len(fields)} columns, "
                    f"expected {len(columns)}",
                )
            rows.append(
                {
                    column: value[:MAX_FIELD_LENGTH]
                    for column, value in zip(columns, fields, strict=True)
                }
            )
        return rows

    def normalize(self, record: RawRecord) -> CanonicalEvent:
        row = _Row.model_validate(record.payload)
        match = cameo_match(row.EventCode)
        if match is None:  # filtered in fetch; kept as a guard for replays
            raise NormalizationError(self.slug, f"CAMEO code {row.EventCode} is not mapped")
        subcategory, label = match
        place = row.ActionGeo_FullName
        try:
            day = datetime.combine(
                date(int(row.SQLDATE[:4]), int(row.SQLDATE[4:6]), int(row.SQLDATE[6:])),
                datetime.min.time(),
                tzinfo=UTC,
            )
        except ValueError as exc:
            raise NormalizationError(self.slug, "SQLDATE is not a calendar date") from exc
        actors = [name for name in (row.Actor1Name, row.Actor2Name) if name]
        translated = source_language(row.MentionDocTranslationInfo)
        now = self.now()
        url = http_url_or_none(row.SOURCEURL)
        description = (
            f"Machine-coded by the GDELT Project from news coverage: CAMEO event "
            f"{row.EventCode} ({label}) in {place}"
            + (f", actors: {' / '.join(actors)}" if actors else "")
            + f". Seen in {row.NumArticles} article(s) from {row.NumSources} source(s)."
            " The date is the day of the event as coded by GDELT."
            + (
                f" Coded from a {_language_name(translated[0])}-language article that GDELT"
                f" machine-translated ({translated[1]}); the article itself is not translated here."
                if translated
                else ""
            )
        )
        attributes: dict[str, Any] = {
            "cameo_event_code": row.EventCode,
            "cameo_root_code": row.EventRootCode,
            "quad_class": row.QuadClass,
            "goldstein_scale": row.GoldsteinScale,
            "num_mentions": row.NumMentions,
            "num_sources": row.NumSources,
            "num_articles": row.NumArticles,
            "avg_tone": row.AvgTone,
            "is_root_event": bool(row.IsRootEvent),
            "actor1_name": row.Actor1Name or None,
            "actor2_name": row.Actor2Name or None,
            # CAMEO actor country codes (ISO alpha-3 for countries); read by enrichment.
            "actor1_country_code": row.Actor1CountryCode or None,
            "actor2_country_code": row.Actor2CountryCode or None,
            "action_geo_type": int(row.ActionGeo_Type),
            "action_geo_country_fips": row.ActionGeo_CountryCode or None,
            "action_geo_feature_id": row.ActionGeo_FeatureID or None,
            "occurred_at_precision": "day",
            "date_added": _timestamp(row.DATEADDED).isoformat(),
            # Translingual records: the source article's language and GDELT's engine.
            "source_language": translated[0] if translated else None,
            "source_translation": f"GDELT {translated[1]}" if translated else None,
            VIDEO_LINKS_ATTRIBUTE: video_urls(row.V2SOCIALVIDEOEMBEDS.split(";")) or None,
        }
        return CanonicalEvent.model_validate(
            {
                "title": f"{label} in {place}",
                "description": description,
                "category": "geopolitics",
                "subcategory": subcategory,
                "status": "active",
                "occurred_at": day,
                "first_seen_at": now,
                "last_updated_at": now,
                "location": {
                    "lat": row.ActionGeo_Lat,
                    "lon": row.ActionGeo_Long,
                    "precision": _GEO_PRECISION[row.ActionGeo_Type],
                    "place_name": place,
                },
                "source_records": origin(self.slug, record.external_id),
                "evidence": [
                    {
                        "kind": "web_page",
                        "uri": str(url),
                        "title": "News article GDELT coded this event from",
                        "from_record": record_key(self.slug, record.external_id),
                    }
                ]
                if url is not None
                else [],
                "attributes": {k: v for k, v in attributes.items() if v is not None},
            }
        )


__all__ = [
    "CAMEO_CATEGORIES",
    "COLUMNS",
    "MENTION_COLUMNS",
    "GdeltEventsProvider",
    "GdeltEventsSettings",
    "source_language",
]
