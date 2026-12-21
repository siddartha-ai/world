"""The provider registry (ADR-0019).

Providers are discovered through the ``worldnexus.providers`` entry-point
group, so adding one never edits the framework or the ingestion engine: a
provider declares itself in ``apps/api/pyproject.toml``::

    [project.entry-points."worldnexus.providers"]
    usgs-earthquakes = "worldnexus.modules.events.connectors.usgs:UsgsEarthquakesProvider"

The entry-point name must equal the provider's ``metadata.slug``.
"""

import inspect
import logging
from collections.abc import Iterable, Iterator
from functools import lru_cache
from importlib.metadata import EntryPoint, entry_points
from typing import Any, Final

from worldnexus.modules.sources.providers.base import BaseProvider
from worldnexus.modules.sources.providers.metadata import ProviderMetadata
from worldnexus.plugins import PluginHost, get_plugin_host

ENTRY_POINT_GROUP: Final = "worldnexus.providers"

logger = logging.getLogger("worldnexus.providers")

# Any: the registry holds providers of every output type.
ProviderClass = type[BaseProvider[Any]]


class ProviderRegistrationError(Exception):
    """A provider class is malformed, or its slug is already taken."""


class UnknownProviderError(LookupError):
    def __init__(self, slug: str) -> None:
        super().__init__(slug)
        self.slug = slug


class ProviderRegistry:
    """Provider classes by slug."""

    def __init__(self) -> None:
        self._providers: dict[str, ProviderClass] = {}

    def register(self, provider: ProviderClass) -> ProviderClass:
        """Add ``provider``. Usable as a class decorator (tests do this)."""
        if not (inspect.isclass(provider) and issubclass(provider, BaseProvider)):
            raise ProviderRegistrationError(f"{provider!r} is not a BaseProvider subclass")
        if inspect.isabstract(provider):
            raise ProviderRegistrationError(
                f"{provider.__name__} does not implement fetch and normalize"
            )
        metadata = getattr(provider, "metadata", None)
        if not isinstance(metadata, ProviderMetadata):
            raise ProviderRegistrationError(
                f"{provider.__name__}.metadata must be ProviderMetadata"
            )
        existing = self._providers.get(metadata.slug)
        if existing is not None and existing is not provider:
            raise ProviderRegistrationError(
                f"slug {metadata.slug!r} is used by both {existing.__qualname__}"
                f" and {provider.__qualname__}"
            )
        self._providers[metadata.slug] = provider
        return provider

    def load_entry_points(self, found: Iterable[EntryPoint] | None = None) -> None:
        """Register every provider declared in the ``worldnexus.providers`` group."""
        for entry_point in found if found is not None else entry_points(group=ENTRY_POINT_GROUP):
            provider = entry_point.load()
            slug = getattr(getattr(provider, "metadata", None), "slug", None)
            if slug != entry_point.name:
                raise ProviderRegistrationError(
                    f"entry point {entry_point.name!r} must equal the provider slug ({slug!r})"
                )
            self.register(provider)
            logger.debug("provider registered", extra={"fields": {"provider": slug}})

    def get(self, slug: str) -> ProviderClass:
        try:
            return self._providers[slug]
        except KeyError:
            raise UnknownProviderError(slug) from None

    def __contains__(self, slug: object) -> bool:
        return slug in self._providers

    def __iter__(self) -> Iterator[ProviderClass]:
        return iter([self._providers[slug] for slug in sorted(self._providers)])

    def __len__(self) -> int:
        return len(self._providers)


def register_plugin_providers(registry: ProviderRegistry, host: PluginHost) -> None:
    """Add active plugins' providers (ADR-0038), all or nothing per plugin.

    A plugin whose provider fails the registry's checks is rejected as a whole,
    so it never runs half-registered.
    """
    by_plugin: dict[str, list[ProviderClass]] = {}
    for contribution in host.providers():
        by_plugin.setdefault(contribution.plugin_id, []).append(contribution.provider)  # type: ignore[arg-type]
    for plugin_id, providers in by_plugin.items():
        trial = ProviderRegistry()
        for existing in registry:
            trial.register(existing)
        try:
            for provider in providers:
                trial.register(provider)
        except ProviderRegistrationError as exc:
            host.reject(plugin_id, f"provider rejected: {exc}")
            continue
        for provider in providers:
            registry.register(provider)


@lru_cache
def get_provider_registry() -> ProviderRegistry:
    """The process-wide registry: built-in entry points, then enabled plugins' providers."""
    registry = ProviderRegistry()
    registry.load_entry_points()
    register_plugin_providers(registry, get_plugin_host())
    return registry
