"""New critical vulnerabilities from the NVD CVE API (docs/data-sources/nvd-cves.md).

One raw record per CVE published in the last ``LOOKBACK_DAYS`` days that has a CVSS
v3 rating of "critical", keyed by its CVE id and stored as published. Every run asks
for the whole period, because scores often arrive days after a CVE is published.

The CVSS base score is kept as the native value and the severity level stays
"unknown": the score rates the flaw, not what happened. A dozen such flaws a day
would otherwise outrank earthquakes and wars wherever events are ordered by severity.
"""

import re
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Final, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from worldnexus.modules.events.connectors._common import (
    http_url_or_none,
    origin,
    quantize,
    record_key,
)
from worldnexus.modules.events.schemas import CanonicalEvent
from worldnexus.modules.sources import (
    AccessModel,
    AccessPolicy,
    Attribution,
    BaseProvider,
    FetchWindow,
    InvalidResponseError,
    ProviderDomain,
    ProviderKind,
    ProviderMetadata,
    ProviderSettings,
    RateWindow,
    RawRecord,
    SourceType,
)

SLUG: Final = "nvd-cves"
API_URL: Final = "https://services.nvd.nist.gov/rest/json/cves/2.0"
DETAIL_URL: Final = "https://nvd.nist.gov/vuln/detail/{cve}"
PAGE_SIZE: Final = 2_000  # the API's maximum; 14 days hold about 150
_TITLE_LENGTH: Final = 160


def _as_utc(value: datetime) -> datetime:
    """The API gives UTC times without an offset."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


NvdTime = Annotated[datetime, AfterValidator(_as_utc)]


class NvdCvesSettings(ProviderSettings):
    # PROVIDER_NVD_CVES_LOOKBACK_DAYS: how many days of newly published CVEs each run
    # reads.
    lookback_days: int = Field(default=14, ge=1, le=60)


class _Page(BaseModel):
    totalResults: int = Field(ge=0)
    startIndex: int = Field(ge=0)
    format: Literal["NVD_CVE"]
    # Any: entries are validated one by one so a bad one is quarantined alone.
    vulnerabilities: list[dict[str, Any]] = Field(max_length=PAGE_SIZE)


class _Key(BaseModel):
    """Enough to key and date a CVE; the rest is validated in normalize."""

    id: str = Field(pattern=r"^CVE-\d{4}-\d{4,19}$")
    published: NvdTime
    lastModified: NvdTime


class _Envelope(BaseModel):
    cve: _Key


class _Text(BaseModel):
    lang: str = Field(max_length=16)
    value: str = Field(max_length=20_000)


class _CvssData(BaseModel):
    version: str = Field(max_length=8)
    vectorString: str = Field(max_length=300)
    baseScore: float = Field(ge=0, le=10)
    baseSeverity: str = Field(max_length=16)


class _Metric(BaseModel):
    source: str = Field(max_length=200)
    type: str = Field(max_length=32)
    cvssData: _CvssData


class _Metrics(BaseModel):
    model_config = ConfigDict(extra="allow")  # other CVSS versions, kept in the raw record

    cvssMetricV31: list[_Metric] = Field(default_factory=list)
    cvssMetricV30: list[_Metric] = Field(default_factory=list)


class _Weakness(BaseModel):
    description: list[_Text] = Field(default_factory=list)


class _Cve(_Key):
    model_config = ConfigDict(extra="allow")  # keep fields we do not map

    vulnStatus: str = Field(max_length=64)
    descriptions: list[_Text] = Field(max_length=50)
    metrics: _Metrics = Field(default_factory=_Metrics)
    weaknesses: list[_Weakness] = Field(default_factory=list, max_length=200)

    @property
    def summary(self) -> str:
        """The English description; the API always has one."""
        return next((text.value for text in self.descriptions if text.lang == "en"), "")

    @property
    def rating(self) -> _Metric | None:
        """The critical rating this CVE is listed for, NVD's own or its reporter's."""
        ratings = [*self.metrics.cvssMetricV31, *self.metrics.cvssMetricV30]
        return max(ratings, key=lambda metric: metric.cvssData.baseScore, default=None)


class NvdCvesProvider(BaseProvider[CanonicalEvent | None]):
    settings_model = NvdCvesSettings
    metadata = ProviderMetadata(
        slug=SLUG,
        name="NVD critical vulnerabilities",
        description=(
            "Newly published software and hardware vulnerabilities rated critical, from the "
            "U.S. National Vulnerability Database."
        ),
        domain=ProviderDomain.CYBER,
        publisher="National Institute of Standards and Technology (NIST)",
        homepage_url="https://nvd.nist.gov/",
        documentation_url="https://nvd.nist.gov/developers/vulnerabilities",
        terms_url="https://nvd.nist.gov/developers/terms-of-use",
        attribution=Attribution(
            # The sentence the terms of use require, word for word.
            text=("This product uses the NVD API but is not endorsed or certified by the NVD."),
            url="https://nvd.nist.gov/",
            license="Public domain (U.S. Government work)",
            license_url="https://nvd.nist.gov/developers/terms-of-use",
        ),
        access=AccessPolicy(
            model=AccessModel.OPEN,
            # Without a key: 5 requests in a rolling 30 seconds.
            rate_limits=(
                RateWindow(requests=4, period_seconds=30),
                RateWindow(requests=100, period_seconds=86_400),
            ),
            notes=(
                "No key needed: 5 requests in 30 seconds without one. NVD asks clients to poll at "
                "most every two hours, which is what WorldNexus does, with one request."
            ),
        ),
        allowed_hosts=frozenset({"services.nvd.nist.gov"}),
        review_doc="docs/data-sources/nvd-cves.md",
        kind=ProviderKind.API,
        source_type=SourceType.OFFICIAL,
        poll_interval_seconds=2 * 3600,
    )

    @property
    def lookback_days(self) -> int:
        settings = self.config.settings
        return settings.lookback_days if isinstance(settings, NvdCvesSettings) else 14

    async def fetch(self, window: FetchWindow) -> list[RawRecord]:
        now = self.now().astimezone(UTC)
        start = now - timedelta(days=self.lookback_days)
        # A first run claims one day only, like the KEV connector: two weeks of coverage
        # from one source would make other sources' gaps look polled (ADR-0033).
        self.covers_from(window.start or now - timedelta(days=1))
        page = await self.http.get_model(
            API_URL,
            _Page,
            params={
                "cvssV3Severity": "CRITICAL",
                "pubStartDate": _stamp(start),
                "pubEndDate": _stamp(now),
                "resultsPerPage": PAGE_SIZE,
            },
        )
        if page.totalResults != len(page.vulnerabilities):
            raise InvalidResponseError(
                self.slug,
                f"totalResults is {page.totalResults} but the answer lists "
                f"{len(page.vulnerabilities)} vulnerabilities",
            )
        records: list[RawRecord] = []
        for raw in page.vulnerabilities:
            key = self.validate(_Envelope, raw).cve
            records.append(
                RawRecord(
                    external_id=key.id,
                    payload=raw["cve"],
                    source_url=http_url_or_none(DETAIL_URL.format(cve=key.id)),
                    published_at=key.published,
                    source_updated_at=key.lastModified,
                )
            )
        return records

    def normalize(self, record: RawRecord) -> CanonicalEvent | None:
        cve = _Cve.model_validate(record.payload)
        if cve.vulnStatus == "Rejected":
            return None  # withdrawn: an event created earlier is retracted
        now = self.now()
        rating = cve.rating
        severity: dict[str, Any] = {}
        parts = [cve.summary]
        if rating is not None:
            data = rating.cvssData
            severity = {
                "native_value": quantize(data.baseScore, 1),
                "native_unit": f"CVSS {data.version}",
            }
            parts.append(
                f"Rated {data.baseScore:g} of 10 ({data.baseSeverity.lower()}) on the CVSS "
                f"{data.version} scale by {rating.source}."
            )
        return CanonicalEvent.model_validate(
            {
                "title": f"{cve.id}: {_headline(cve.summary)}",
                "description": "\n\n".join(part for part in parts if part),
                "category": "cybersecurity",
                "subcategory": "vulnerability",
                "severity": severity,
                "status": "active",
                "occurred_at": cve.published,
                "first_seen_at": now,
                "last_updated_at": now,
                "source_records": origin(self.slug, record.external_id),
                "evidence": [
                    {
                        "kind": "web_page",
                        "uri": DETAIL_URL.format(cve=cve.id),
                        "title": f"{cve.id} in the National Vulnerability Database",
                        "publisher": "NIST",
                        "from_record": record_key(self.slug, record.external_id),
                    }
                ],
                "attributes": {
                    "cve_id": cve.id,
                    "nvd_status": cve.vulnStatus,
                    "cvss_vector": rating.cvssData.vectorString if rating else None,
                    "cvss_source": rating.source if rating else None,
                    "cwes": _cwes(cve),
                    "source_updated_at": cve.lastModified.isoformat(),
                    "cross_reference_ids": [f"cve:{cve.id}"],
                },
            }
        )


def _stamp(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _headline(summary: str) -> str:
    """The description's first sentence, cut at a word when it is long."""
    text = " ".join(summary.split())
    sentence = re.split(r"(?<=[a-z0-9)\]])\.\s+(?=[A-Z])", text, maxsplit=1)[0].rstrip(".")
    if len(sentence) <= _TITLE_LENGTH:
        return sentence or "no description yet"
    return f"{sentence[:_TITLE_LENGTH].rsplit(' ', 1)[0].rstrip(' ,;:')}…"


def _cwes(cve: _Cve) -> list[str]:
    found = {text.value for weakness in cve.weaknesses for text in weakness.description}
    return sorted(value for value in found if re.fullmatch(r"CWE-\d{1,6}", value))[:50]


__all__ = ["NvdCvesProvider", "NvdCvesSettings"]
