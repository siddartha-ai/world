"""Typed Python client for the WorldNexus public API (ADR-0036).

>>> from worldnexus_sdk import WorldNexus
>>> with WorldNexus("http://localhost:8000") as client:
...     page = client.events.search("flood", countries=["IN"], limit=10)
"""

__version__ = "0.1.0"

from worldnexus_sdk.client import WorldNexus
from worldnexus_sdk.errors import (
    ApiConnectionError,
    ApiError,
    AuthenticationError,
    ConfigurationError,
    NotFoundError,
    RateLimitError,
    ServerError,
    ValidationError,
    WorldNexusError,
)
from worldnexus_sdk.models import (
    Country,
    Earthquake,
    Event,
    EventDetail,
    Page,
    Provider,
    Source,
    Status,
    WeatherEvent,
)

__all__ = [
    "ApiConnectionError",
    "ApiError",
    "AuthenticationError",
    "ConfigurationError",
    "Country",
    "Earthquake",
    "Event",
    "EventDetail",
    "NotFoundError",
    "Page",
    "Provider",
    "RateLimitError",
    "ServerError",
    "Source",
    "Status",
    "ValidationError",
    "WeatherEvent",
    "WorldNexus",
    "WorldNexusError",
    "__version__",
]
