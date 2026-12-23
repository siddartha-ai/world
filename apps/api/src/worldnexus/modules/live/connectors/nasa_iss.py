"""NASA's predicted trajectory of the space station (docs/data-sources/nasa-iss.md).

A CCSDS Orbit Ephemeris Message in its plain text form: ``KEY = value`` lines,
then one state vector per line (time, position in km, velocity in km/s),
covering about two weeks in four-minute steps.
"""

from datetime import UTC, datetime, timedelta
from itertools import pairwise
from typing import Final

from worldnexus.modules.live.schemas import Ephemeris, StateVector
from worldnexus.modules.sources import (
    AccessModel,
    AccessPolicy,
    Attribution,
    BaseProvider,
    FetchWindow,
    InvalidResponseError,
    NormalizationError,
    ProviderDomain,
    ProviderKind,
    ProviderMetadata,
    RateWindow,
    RawRecord,
    SourceType,
)

SLUG: Final = "nasa-iss"
EPHEMERIS_URL: Final = (
    "https://nasa-public-data.s3.amazonaws.com/iss-coords/current/ISS_OEM/ISS.OEM_J2K_EPH.txt"
)
# Without these the numbers would mean something else.
_EXPECTED: Final = {
    "OBJECT_ID": "1998-067-A",
    "CENTER_NAME": "EARTH",
    "REF_FRAME": "EME2000",
    "TIME_SYSTEM": "UTC",
}
# What is kept: enough past for the drawn track, enough future to outlast failed polls.
KEEP_PAST: Final = timedelta(hours=2)
KEEP_FUTURE: Final = timedelta(hours=48)


class NasaIssProvider(BaseProvider[Ephemeris]):
    metadata = ProviderMetadata(
        slug=SLUG,
        name="NASA space station trajectory",
        description="The predicted path of the International Space Station.",
        domain=ProviderDomain.GEO,
        publisher="NASA Johnson Space Center",
        homepage_url="https://spotthestation.nasa.gov/",
        documentation_url="https://data.nasa.gov/dataset/iss-coords-2022-02-20",
        terms_url="https://data.nasa.gov/dataset/iss-coords-2022-02-20",
        attribution=Attribution(
            text="Space station trajectory: NASA",
            url="https://spotthestation.nasa.gov/",
            license="Public domain (U.S. Government work)",
        ),
        access=AccessPolicy(
            model=AccessModel.OPEN,
            rate_limits=(
                RateWindow(requests=4, period_seconds=60),
                RateWindow(requests=48, period_seconds=86_400),
            ),
            notes="No documented limit. NASA updates the file a few times a week.",
        ),
        allowed_hosts=frozenset({"nasa-public-data.s3.amazonaws.com"}),
        review_doc="docs/data-sources/nasa-iss.md",
        kind=ProviderKind.DATASET,
        source_type=SourceType.OFFICIAL,
        poll_interval_seconds=6 * 3_600,
    )

    async def fetch(self, window: FetchWindow) -> list[RawRecord]:
        # Always the current file; ``window`` does not apply.
        response = await self.http.request("GET", EPHEMERIS_URL)
        try:
            text = response.content.decode("ascii")
        except UnicodeDecodeError as exc:
            raise InvalidResponseError(self.slug, "the trajectory is not plain text") from exc
        if not text.startswith("CCSDS_OEM_VERS"):
            raise InvalidResponseError(self.slug, "the answer is not an orbit ephemeris message")
        return [
            RawRecord(
                external_id="current",
                payload={"lines": text.splitlines()},
                source_url=EPHEMERIS_URL,
            )
        ]

    def normalize(self, record: RawRecord) -> Ephemeris:
        lines = record.payload["lines"] if isinstance(record.payload, dict) else []
        header: dict[str, str] = {}
        states: list[StateVector] = []
        now = self.now()
        for line in lines:
            if line.startswith("COMMENT"):
                continue
            key, separator, value = line.partition("=")
            if separator:
                header[key.strip()] = value.strip().upper()
                continue
            fields = line.split()
            if len(fields) != 7:
                continue  # blank lines and META_START / META_STOP
            at = datetime.fromisoformat(fields[0]).replace(tzinfo=UTC)
            if not now - KEEP_PAST <= at <= now + KEEP_FUTURE:
                continue
            x, y, z, vx, vy, vz = (float(field) for field in fields[1:])
            states.append(StateVector(at=at, position=(x, y, z), velocity=(vx, vy, vz)))
        wrong = [key for key, value in _EXPECTED.items() if header.get(key) != value]
        if wrong:
            raise NormalizationError(self.slug, f"unexpected {', '.join(wrong)}")
        if len(states) < 2:
            raise NormalizationError(self.slug, "the trajectory does not cover the present")
        if any(b.at <= a.at for a, b in pairwise(states)):
            raise NormalizationError(self.slug, "the states are not in order of time")
        return Ephemeris(states=states)
