"""CISA Known Exploited Vulnerabilities catalog (docs/data-sources/cisa-kev.md).

One raw record per catalog entry, keyed by its CVE id and stored as published.
Each becomes a ``cybersecurity/vulnerability`` event dated the day CISA added
it: the catalog says that exploitation is known, not when it happened.

Read from CISA's own mirror on GitHub (``cisagov/kev-data``), which CISA keeps
within minutes of cisa.gov. The catalog gives no severity score, no place and no
country, so events carry none.
"""

from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Final

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from worldnexus.modules.events.connectors._common import http_url_or_none, origin, record_key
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

SLUG: Final = "cisa-kev"
CATALOG_URL: Final = "https://raw.githubusercontent.com/cisagov/kev-data/develop/known_exploited_vulnerabilities.json"
NVD_URL: Final = "https://nvd.nist.gov/vuln/detail/{cve}"
MAX_ENTRIES: Final = 9_000  # 1,863 in December 2026; a batch holds at most 10,000
_CVE: Final = r"^CVE-\d{4}-\d{4,19}$"


class CisaKevSettings(ProviderSettings):
    # PROVIDER_CISA_KEV_MAX_AGE_DAYS: how far back entries are read. The catalog
    # starts in November 2021; older entries are left out, not deleted.
    max_age_days: int = Field(default=365, ge=1, le=10_000)


class _Catalog(BaseModel):
    catalogVersion: str = Field(max_length=32)
    dateReleased: AwareDatetime
    count: int = Field(ge=0)
    # Any: entries are validated one by one so a bad one is quarantined alone.
    vulnerabilities: list[dict[str, Any]] = Field(max_length=MAX_ENTRIES)


class _Key(BaseModel):
    """Enough to key and date an entry; the rest is validated in normalize."""

    cveID: str = Field(pattern=_CVE)
    dateAdded: date


class _Entry(_Key):
    model_config = ConfigDict(extra="allow")  # keep fields we do not map

    vendorProject: str = Field(min_length=1, max_length=200)
    product: str = Field(min_length=1, max_length=300)
    vulnerabilityName: str = Field(min_length=1, max_length=400)
    shortDescription: str = Field(max_length=5_000)
    requiredAction: str = Field(max_length=5_000)
    dueDate: date | None = None
    knownRansomwareCampaignUse: str = Field(default="Unknown", max_length=32)
    cwes: list[str] = Field(default_factory=list, max_length=50)


class CisaKevProvider(BaseProvider[CanonicalEvent]):
    settings_model = CisaKevSettings
    metadata = ProviderMetadata(
        slug=SLUG,
        name="CISA Known Exploited Vulnerabilities",
        description=(
            "Software and hardware vulnerabilities that the U.S. Cybersecurity and "
            "Infrastructure Security Agency knows are being exploited."
        ),
        domain=ProviderDomain.CYBER,
        publisher="U.S. Cybersecurity and Infrastructure Security Agency (CISA)",
        homepage_url="https://www.cisa.gov/known-exploited-vulnerabilities-catalog",
        documentation_url="https://github.com/cisagov/kev-data",
        terms_url="https://www.cisa.gov/sites/default/files/licenses/kev/license.txt",
        attribution=Attribution(
            text="Known Exploited Vulnerabilities catalog: CISA",
            url="https://www.cisa.gov/known-exploited-vulnerabilities-catalog",
            license="CC0 1.0",
            license_url="https://creativecommons.org/publicdomain/zero/1.0/",
        ),
        access=AccessPolicy(
            model=AccessModel.OPEN,
            rate_limits=(
                RateWindow(requests=5, period_seconds=60),
                RateWindow(requests=100, period_seconds=86_400),
            ),
            notes=(
                "No key. No published limit for the file; it is one request of about 2 MB. "
                "CISA updates it on US business days. WorldNexus polls every 6 hours."
            ),
        ),
        allowed_hosts=frozenset({"raw.githubusercontent.com"}),
        review_doc="docs/data-sources/cisa-kev.md",
        kind=ProviderKind.DATASET,
        source_type=SourceType.OFFICIAL,
        poll_interval_seconds=6 * 3600,
    )

    @property
    def max_age_days(self) -> int:
        settings = self.config.settings
        return settings.max_age_days if isinstance(settings, CisaKevSettings) else 365

    async def fetch(self, window: FetchWindow) -> list[RawRecord]:
        catalog = await self.http.get_model(CATALOG_URL, _Catalog)
        if catalog.count != len(catalog.vulnerabilities):
            raise InvalidResponseError(
                self.slug,
                f"catalog count is {catalog.count} but it lists "
                f"{len(catalog.vulnerabilities)} entries",
            )
        # The catalog is complete, but claiming years of coverage would make other
        # sources' gaps look polled (ADR-0033), so a first run claims one day only.
        if window.start is None:
            self.covers_from(self.now() - timedelta(days=1))
        oldest = (self.now() - timedelta(days=self.max_age_days)).date()
        records: list[RawRecord] = []
        for raw in catalog.vulnerabilities:
            entry = self.validate(_Key, raw)
            if entry.dateAdded < oldest:
                continue
            records.append(
                RawRecord(
                    external_id=entry.cveID,
                    payload=raw,
                    source_url=http_url_or_none(NVD_URL.format(cve=entry.cveID)),
                    published_at=_midnight(entry.dateAdded),
                )
            )
        return records

    def normalize(self, record: RawRecord) -> CanonicalEvent:
        entry = _Entry.model_validate(record.payload)
        now = self.now()
        ransomware = entry.knownRansomwareCampaignUse.strip().lower() == "known"
        parts = [entry.shortDescription.strip()]
        if ransomware:
            parts.append("CISA knows of its use in ransomware campaigns.")
        parts.append(f"Required action (US federal agencies): {entry.requiredAction.strip()}")
        if entry.dueDate is not None:
            parts.append(f"Due {entry.dueDate.isoformat()}.")
        return CanonicalEvent.model_validate(
            {
                "title": f"{entry.cveID}: {entry.vulnerabilityName.strip()}",
                "description": "\n\n".join(part for part in parts if part),
                "category": "cybersecurity",
                "subcategory": "vulnerability",
                "status": "active",
                "occurred_at": _midnight(entry.dateAdded),
                "first_seen_at": now,
                "last_updated_at": now,
                "source_records": origin(self.slug, record.external_id),
                "evidence": [
                    {
                        "kind": "web_page",
                        "uri": NVD_URL.format(cve=entry.cveID),
                        "title": f"{entry.cveID} in the National Vulnerability Database",
                        "publisher": "NIST",
                        "from_record": record_key(self.slug, record.external_id),
                    }
                ],
                "attributes": {
                    "cve_id": entry.cveID,
                    "vendor": entry.vendorProject,
                    "product": entry.product,
                    "due_date": entry.dueDate.isoformat() if entry.dueDate else None,
                    "known_ransomware_use": ransomware,
                    "cwes": entry.cwes,
                    # The day CISA listed it; the exploitation itself is not dated.
                    "occurred_at_precision": "day",
                    "cross_reference_ids": [f"cve:{entry.cveID}"],
                },
            }
        )


def _midnight(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=UTC)


__all__ = ["CisaKevProvider", "CisaKevSettings"]
