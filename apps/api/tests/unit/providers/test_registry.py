"""The provider registry and entry-point discovery."""

from importlib.metadata import EntryPoint
from typing import Any

import pytest

from tests.fixtures.mock_providers import MockKeyedProvider, MockObservation, MockOpenProvider
from worldnexus.modules.sources import (
    ENTRY_POINT_GROUP,
    BaseProvider,
    FetchWindow,
    ProviderRegistrationError,
    ProviderRegistry,
    RawRecord,
    UnknownProviderError,
    get_provider_registry,
)

_MODULE = "tests.fixtures.mock_providers"


def _entry_point(name: str, attribute: str) -> EntryPoint:
    return EntryPoint(name=name, value=f"{_MODULE}:{attribute}", group=ENTRY_POINT_GROUP)


def test_register_and_look_up() -> None:
    registry = ProviderRegistry()
    registry.register(MockKeyedProvider)
    registry.register(MockOpenProvider)
    registry.register(MockOpenProvider)  # same class again is harmless

    assert len(registry) == 2
    assert "fixture-open" in registry
    assert registry.get("fixture-keyed") is MockKeyedProvider
    assert [p.metadata.slug for p in registry] == ["fixture-keyed", "fixture-open"]
    with pytest.raises(UnknownProviderError):
        registry.get("fixture-missing")


def test_register_works_as_a_decorator() -> None:
    registry = ProviderRegistry()

    @registry.register
    class Decorated(MockOpenProvider):
        pass

    assert registry.get("fixture-open") is Decorated


def test_duplicate_slugs_are_rejected() -> None:
    registry = ProviderRegistry()
    registry.register(MockOpenProvider)

    class Impostor(MockOpenProvider):
        pass

    with pytest.raises(ProviderRegistrationError, match="fixture-open"):
        registry.register(Impostor)


def test_malformed_providers_are_rejected() -> None:
    registry = ProviderRegistry()

    class Unfinished(BaseProvider[MockObservation]):
        metadata = MockOpenProvider.metadata

        async def fetch(self, window: FetchWindow) -> list[RawRecord]:
            return []

    class NoMetadata(BaseProvider[Any]):
        async def fetch(self, window: FetchWindow) -> list[RawRecord]:
            return []

        def normalize(self, record: RawRecord) -> Any:
            return None

    for bad in (Unfinished, NoMetadata, object, "fixture-open"):
        with pytest.raises(ProviderRegistrationError):
            registry.register(bad)  # type: ignore[arg-type]


def test_entry_points_register_providers() -> None:
    registry = ProviderRegistry()
    registry.load_entry_points(
        [
            _entry_point("fixture-open", "MockOpenProvider"),
            _entry_point("fixture-keyed", "MockKeyedProvider"),
        ]
    )
    assert [p.metadata.slug for p in registry] == ["fixture-keyed", "fixture-open"]


def test_entry_point_name_must_match_the_slug() -> None:
    with pytest.raises(ProviderRegistrationError, match="must equal the provider slug"):
        ProviderRegistry().load_entry_points([_entry_point("fixture-other", "MockOpenProvider")])


def test_process_registry_loads_the_installed_entry_points() -> None:
    # The reviewed providers declared in pyproject.toml (ADR-0020).
    get_provider_registry.cache_clear()
    try:
        assert sorted(p.metadata.slug for p in get_provider_registry()) == [
            "cisa-kev",
            "gdacs-alerts",
            "gdelt-articles",
            "gdelt-events",
            "nasa-iss",
            "noaa-aurora",
            "nvd-cves",
            "nws-alerts",
            "open-meteo",
            "open-meteo-current",
            "usgs-earthquakes",
        ]
    finally:
        get_provider_registry.cache_clear()
