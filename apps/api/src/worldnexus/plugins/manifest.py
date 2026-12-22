"""What a plugin declares about itself, and what it may contribute (ADR-0038).

A plugin is an installed Python package that exposes one :class:`Plugin`
under the ``worldnexus.plugins`` entry-point group. Its :class:`PluginManifest`
is checked (identity, plugin API version, permissions) before any of its
contributions are asked for, and each contribution must be covered by a
declared permission.

This file imports nothing from ``worldnexus.modules``: plugin authors depend
on these types, and modules depend on the host, never the other way round.
"""

import re
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any, Final, Literal, Protocol, Self, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# The plugin API this host implements, as (major, minor). A plugin built for
# api_version "M.m" loads when M equals the host's major and m is not newer
# than the host's minor. Minor versions only add; a major version may break.
PLUGIN_API_VERSION: Final = (1, 1)
PLUGIN_API_VERSION_TEXT: Final = f"{PLUGIN_API_VERSION[0]}.{PLUGIN_API_VERSION[1]}"

PLUGIN_ID_PATTERN: Final = r"^[a-z][a-z0-9-]{1,39}$"
NAME_PATTERN: Final = r"^[a-z][a-z0-9-]{0,39}$"
_SEMVER_PATTERN: Final = r"^\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?$"
_HOST_PATTERN: Final = (
    r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*$"
)

# Classifiers see at most this much text; longer text is cut before the call.
MAX_CLASSIFIER_INPUT_CHARS: Final = 20_000

# A briefing tool sees at most this many events and may report this many findings.
MAX_TOOL_EVENTS: Final = 50
MAX_TOOL_FINDINGS: Final = 5


class Permission(StrEnum):
    """What a plugin asks to do. Anything not listed here is never offered.

    No permission grants database sessions, application settings, other
    plugins' or providers' credentials, or administrative routes.
    """

    NETWORK = "network"  # outbound HTTPS, only to the manifest's network_hosts
    INGEST_EVENTS = "ingest_events"  # contribute data providers to the ingestion pipeline
    CLASSIFY_TEXT = "classify_text"  # receive normalized record text and suggest a category
    DEFINE_LAYERS = "define_layers"  # contribute declarative map layers (filters, no code)
    ANALYZE_EVENTS = "analyze_events"  # receive a briefing's public event facts (API 1.1)


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class PluginManifest(_Frozen):
    id: str = Field(pattern=PLUGIN_ID_PATTERN, description="Unique id; equals the entry-point name")
    name: str = Field(min_length=1, max_length=80)
    version: str = Field(pattern=_SEMVER_PATTERN, description="The plugin's own semantic version")
    description: str = Field(min_length=1, max_length=500)
    authors: tuple[str, ...] = Field(min_length=1, max_length=20)
    license: str = Field(min_length=1, max_length=64, description="SPDX identifier, e.g. MIT")
    homepage: HttpUrl | None = None
    api_version: str = Field(
        pattern=r"^\d{1,3}\.\d{1,3}$", description="The plugin API version it was built for"
    )
    permissions: frozenset[Permission] = frozenset()
    network_hosts: frozenset[str] = frozenset()

    @model_validator(mode="after")
    def _network_needs_hosts(self) -> Self:
        if (Permission.NETWORK in self.permissions) != bool(self.network_hosts):
            raise ValueError("network_hosts must be listed exactly when 'network' is requested")
        for host in self.network_hosts:
            if not re.fullmatch(_HOST_PATTERN, host):
                raise ValueError(f"network host must be a lower-case host name, got {host!r}")
        return self


def is_compatible(api_version: str, host: tuple[int, int] = PLUGIN_API_VERSION) -> bool:
    """True when a plugin built for ``api_version`` can run on ``host``."""
    major, _, minor = api_version.partition(".")
    return int(major) == host[0] and int(minor) <= host[1]


class PluginSettings(BaseSettings):
    """A plugin's own configuration, read from ``PLUGIN_<ID>_*`` variables.

    Subclass it to add fields; the host reads it with the plugin's prefix and
    passes it to :attr:`Plugin.contribute`. A plugin never sees other variables.
    """

    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False, frozen=True)


def env_prefix(plugin_id: str) -> str:
    return "PLUGIN_" + plugin_id.upper().replace("-", "_") + "_"


@dataclass(frozen=True, slots=True)
class ClassifierInput:
    """What a classifier is given: normalized text, already cut to a bounded length."""

    text: str


class CategorySuggestion(_Frozen):
    """A classifier's answer. Validated against the taxonomy by the host."""

    category: str = Field(min_length=1, max_length=64)
    subcategory: str | None = Field(default=None, min_length=1, max_length=64)
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str = Field(min_length=1, max_length=300)


@runtime_checkable
class Classifier(Protocol):
    """Suggests a taxonomy category for a record's text. Pure: no I/O, no state."""

    name: str
    version: str

    def classify(self, item: ClassifierInput) -> CategorySuggestion | None: ...


SeverityName = Literal["unknown", "minor", "moderate", "severe", "extreme"]


class LayerSpec(_Frozen):
    """A declarative map layer: a named filter over stored events. Carries no code."""

    id: str = Field(pattern=NAME_PATTERN)
    title: str = Field(min_length=1, max_length=60)
    description: str = Field(min_length=1, max_length=300)
    categories: tuple[str, ...] = Field(min_length=1, max_length=10)
    severities: tuple[SeverityName, ...] = Field(default=(), max_length=5)


@dataclass(frozen=True, slots=True)
class ToolEvent:
    """One event as a briefing tool sees it: facts the public API also serves."""

    id: uuid.UUID
    title: str
    category: str
    subcategory: str | None
    severity_level: SeverityName
    occurred_at: datetime
    place_name: str | None
    country_codes: tuple[str, ...]
    report_count: int
    source_names: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class BriefingToolInput:
    """What a briefing tool is given: the window and its notable events, in order."""

    window_start: datetime
    window_end: datetime
    events: tuple[ToolEvent, ...]


class Finding(_Frozen):
    """One observation about the events given. It must name the events it rests on."""

    text: str = Field(min_length=1, max_length=300)
    event_ids: tuple[uuid.UUID, ...] = Field(min_length=1, max_length=MAX_TOOL_EVENTS)


@runtime_checkable
class BriefingTool(Protocol):
    """Reads a briefing's events and reports findings. Pure: no I/O, no state."""

    name: str
    version: str
    title: str

    def analyze(self, briefing: BriefingToolInput) -> Sequence[Finding]: ...


@dataclass(frozen=True, slots=True)
class Contributions:
    """What an enabled plugin adds. Each kind needs its permission."""

    # Any: BaseProvider subclasses; the sources module checks them on registration.
    providers: tuple[type[Any], ...] = ()
    classifiers: tuple[Classifier, ...] = ()
    layers: tuple[LayerSpec, ...] = ()
    tools: tuple[BriefingTool, ...] = ()


def _nothing(_settings: PluginSettings) -> Contributions:
    return Contributions()


@dataclass(frozen=True, slots=True)
class Plugin:
    """The object a plugin package exposes under the ``worldnexus.plugins`` entry points."""

    manifest: PluginManifest
    settings_model: type[PluginSettings] = PluginSettings
    contribute: Callable[[PluginSettings], Contributions] = field(default=_nothing)


__all__ = [
    "MAX_CLASSIFIER_INPUT_CHARS",
    "MAX_TOOL_EVENTS",
    "MAX_TOOL_FINDINGS",
    "NAME_PATTERN",
    "PLUGIN_API_VERSION",
    "PLUGIN_API_VERSION_TEXT",
    "BriefingTool",
    "BriefingToolInput",
    "CategorySuggestion",
    "Classifier",
    "ClassifierInput",
    "Contributions",
    "Finding",
    "LayerSpec",
    "Permission",
    "Plugin",
    "PluginManifest",
    "PluginSettings",
    "SeverityName",
    "ToolEvent",
    "env_prefix",
    "is_compatible",
]
