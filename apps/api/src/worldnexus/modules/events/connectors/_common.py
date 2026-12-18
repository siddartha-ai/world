"""Small helpers shared by the event connectors."""

from datetime import UTC, datetime
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any

from pydantic import HttpUrl, TypeAdapter, ValidationError

_HTTP_URL: TypeAdapter[HttpUrl] = TypeAdapter(HttpUrl)


def utc_from_epoch_ms(value: int) -> datetime:
    """A UTC datetime from milliseconds since the Unix epoch."""
    return datetime.fromtimestamp(value / 1000, tz=UTC)


def quantize(value: float, places: int) -> Decimal:
    """``value`` as a Decimal rounded to ``places`` decimal places (no binary noise)."""
    return Decimal(repr(value)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_EVEN)


def http_url_or_none(value: str | None) -> HttpUrl | None:
    """The value as an http(s) URL, or None when it is not one. Never repaired."""
    if not value or len(value) > 2048:
        return None
    try:
        url = _HTTP_URL.validate_python(value)
    except ValidationError:
        return None
    return url if url.scheme in {"http", "https"} else None


def origin(slug: str, external_id: str) -> list[dict[str, Any]]:
    """The ``source_records`` list of an event created from one record."""
    return [{"source_slug": slug, "external_id": external_id, "role": "origin"}]


def record_key(slug: str, external_id: str) -> dict[str, str]:
    return {"source_slug": slug, "external_id": external_id}
