"""Discovering, checking and running plugins (ADR-0038).

Installing a plugin does nothing on its own: only the ids listed in
``PLUGINS_ENABLED`` are imported. Each enabled plugin goes through the same
gates, and a failure at any gate marks that plugin ``failed`` with a reason
while every other plugin and the application carry on:

1. import the entry point; it must be a :class:`Plugin` whose manifest id
   equals the entry-point name;
2. the manifest's ``api_version`` must be compatible with this host;
3. its settings are read from ``PLUGIN_<ID>_*`` only;
4. ``contribute`` is called once; it may not raise;
5. every contribution must be covered by a declared permission, provider
   slugs are namespaced by the plugin id and provider hosts must be among the
   manifest's ``network_hosts``.

Classifiers then run behind :class:`GuardedClassifier`: bounded input, any
exception or malformed answer caught and counted, and a classifier that fails
too often in a row is switched off for the life of the process. Briefing tools
run behind :class:`GuardedTool` in the same way, in a worker thread with a time
limit, because a briefing is built while a reader waits.
"""

import asyncio
import logging
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum
from functools import lru_cache
from importlib.metadata import entry_points
from typing import Final, Protocol

from pydantic import ValidationError

from worldnexus.core.settings import get_settings
from worldnexus.plugins.manifest import (
    MAX_CLASSIFIER_INPUT_CHARS,
    MAX_TOOL_FINDINGS,
    NAME_PATTERN,
    PLUGIN_API_VERSION_TEXT,
    BriefingTool,
    BriefingToolInput,
    CategorySuggestion,
    Classifier,
    ClassifierInput,
    Contributions,
    Finding,
    LayerSpec,
    Permission,
    Plugin,
    PluginManifest,
    env_prefix,
    is_compatible,
)

ENTRY_POINT_GROUP: Final = "worldnexus.plugins"
# A classifier that raises or answers badly this many times in a row is switched off.
MAX_CONSECUTIVE_FAILURES: Final = 5
# A briefing tool that takes longer is left behind and counted as failed.
TOOL_TIMEOUT_SECONDS: Final = 1.0

logger = logging.getLogger("worldnexus.plugins")


class PluginState(StrEnum):
    ACTIVE = "active"  # enabled, checked, contributing
    DISABLED = "disabled"  # installed but not listed in PLUGINS_ENABLED (never imported)
    FAILED = "failed"  # enabled but rejected at one of the gates; see reason
    MISSING = "missing"  # listed in PLUGINS_ENABLED but not installed


class EntryPointLike(Protocol):
    """What the host needs from an entry point (tests pass their own)."""

    @property
    def name(self) -> str: ...

    def load(self) -> object: ...


@dataclass(slots=True)
class PluginStatus:
    id: str
    state: PluginState
    reason: str | None = None
    manifest: PluginManifest | None = None
    contributions: Contributions = field(default_factory=Contributions)

    @property
    def provider_slugs(self) -> tuple[str, ...]:
        return tuple(
            str(getattr(getattr(p, "metadata", None), "slug", "?"))
            for p in self.contributions.providers
        )


@dataclass(frozen=True, slots=True)
class ProviderContribution:
    plugin_id: str
    # Any-typed in Contributions; the sources module checks it is a BaseProvider.
    provider: type[object]


@dataclass(frozen=True, slots=True)
class LayerContribution:
    plugin_id: str
    layer: LayerSpec


@dataclass(frozen=True, slots=True)
class ClassifierOutcome:
    """One guarded classifier call: a suggestion, nothing, or an error (never raised)."""

    plugin_id: str
    plugin_version: str
    classifier: str
    classifier_version: str
    suggestion: CategorySuggestion | None = None
    error: str | None = None


class GuardedClassifier:
    """Runs one plugin classifier so that it can never break the pipeline."""

    def __init__(self, plugin_id: str, plugin_version: str, classifier: Classifier) -> None:
        self.plugin_id = plugin_id
        self.plugin_version = plugin_version
        self._classifier = classifier
        self.name = str(classifier.name)
        self.version = str(classifier.version)[:40]
        self.consecutive_failures = 0

    @property
    def tripped(self) -> bool:
        return self.consecutive_failures >= MAX_CONSECUTIVE_FAILURES

    def _outcome(
        self, suggestion: CategorySuggestion | None = None, error: str | None = None
    ) -> ClassifierOutcome:
        return ClassifierOutcome(
            self.plugin_id, self.plugin_version, self.name, self.version, suggestion, error
        )

    def classify(self, text: str) -> ClassifierOutcome:
        if self.tripped:
            return self._outcome(
                error=f"switched off after {MAX_CONSECUTIVE_FAILURES} failures in a row"
            )
        item = ClassifierInput(text=text[:MAX_CLASSIFIER_INPUT_CHARS])
        try:
            answer = self._classifier.classify(item)
        except Exception as exc:  # plugin code must never break the pipeline
            return self._fail(f"raised {type(exc).__name__}")
        if answer is not None and not isinstance(answer, CategorySuggestion):
            return self._fail(f"returned {type(answer).__name__}, not CategorySuggestion")
        self.consecutive_failures = 0
        return self._outcome(suggestion=answer)

    def _fail(self, error: str) -> ClassifierOutcome:
        self.consecutive_failures += 1
        logger.warning(
            "plugin classifier failed",
            extra={"fields": {"plugin": self.plugin_id, "classifier": self.name, "error": error}},
        )
        return self._outcome(error=error)


@dataclass(frozen=True, slots=True)
class ToolOutcome:
    """One guarded briefing-tool call: findings, or an error (never raised)."""

    plugin_id: str
    plugin_version: str
    tool: str
    title: str
    findings: tuple[Finding, ...] = ()
    error: str | None = None


class GuardedTool:
    """Runs one briefing tool so that it can neither break nor stall a briefing."""

    def __init__(self, plugin_id: str, plugin_version: str, tool: BriefingTool) -> None:
        self.plugin_id = plugin_id
        self.plugin_version = plugin_version
        self._tool = tool
        self.name = str(tool.name)
        self.title = str(tool.title)
        self.consecutive_failures = 0

    @property
    def tripped(self) -> bool:
        return self.consecutive_failures >= MAX_CONSECUTIVE_FAILURES

    def _outcome(self, findings: tuple[Finding, ...] = (), error: str | None = None) -> ToolOutcome:
        return ToolOutcome(
            self.plugin_id, self.plugin_version, self.name, self.title, findings, error
        )

    def _checked(self, briefing: BriefingToolInput) -> tuple[Finding, ...] | str:
        """The findings, or what is wrong with the answer."""
        try:
            findings = tuple(self._tool.analyze(briefing))
        except Exception as exc:  # plugin code must never break a briefing
            return f"raised {type(exc).__name__}"
        if len(findings) > MAX_TOOL_FINDINGS:
            return f"returned more than {MAX_TOOL_FINDINGS} findings"
        given = {event.id for event in briefing.events}
        for finding in findings:
            if not isinstance(finding, Finding):
                return f"returned {type(finding).__name__}, not Finding"
            if not set(finding.event_ids) <= given:
                return "cited an event it was not given"
        return findings

    async def analyze(self, briefing: BriefingToolInput) -> ToolOutcome:
        if self.tripped:
            return self._outcome(
                error=f"switched off after {MAX_CONSECUTIVE_FAILURES} failures in a row"
            )
        try:
            async with asyncio.timeout(TOOL_TIMEOUT_SECONDS):
                answer = await asyncio.to_thread(self._checked, briefing)
        except TimeoutError:
            answer = f"took longer than {TOOL_TIMEOUT_SECONDS:g} s"
        if isinstance(answer, str):
            self.consecutive_failures += 1
            logger.warning(
                "plugin tool failed",
                extra={"fields": {"plugin": self.plugin_id, "tool": self.name, "error": answer}},
            )
            return self._outcome(error=answer)
        self.consecutive_failures = 0
        return self._outcome(answer)


def _validation_summary(exc: ValidationError) -> str:
    """Field names and messages only: input values (possibly secrets) never appear."""
    parts = [".".join(str(p) for p in error["loc"]) + ": " + error["msg"] for error in exc.errors()]
    return "; ".join(parts)[:300]


class PluginRejectedError(Exception):
    """A plugin failed a gate; the message is the operator-facing reason."""


class PluginHost:
    """The plugins of this process: their states and their checked contributions."""

    def __init__(self, enabled: Iterable[str]) -> None:
        self._enabled = tuple(dict.fromkeys(enabled))
        self._statuses: dict[str, PluginStatus] = {}
        self._guards: dict[str, tuple[GuardedClassifier, ...]] = {}
        self._tools: dict[str, tuple[GuardedTool, ...]] = {}

    def load(self, found: Iterable[EntryPointLike] | None = None) -> "PluginHost":
        installed = {ep.name: ep for ep in (found if found is not None else _entry_points())}
        for name in sorted(installed):
            if name not in self._enabled:
                self._statuses[name] = PluginStatus(name, PluginState.DISABLED)
        for plugin_id in self._enabled:
            entry_point = installed.get(plugin_id)
            if entry_point is None:
                self._statuses[plugin_id] = PluginStatus(
                    plugin_id, PluginState.MISSING, "listed in PLUGINS_ENABLED but not installed"
                )
                continue
            self._statuses[plugin_id] = self._load_one(entry_point)
        for status in self._statuses.values():
            level = logging.WARNING if status.state is PluginState.FAILED else logging.INFO
            logger.log(
                level,
                "plugin loaded" if status.state is PluginState.ACTIVE else "plugin not active",
                extra={
                    "fields": {"plugin": status.id, "state": status.state, "reason": status.reason}
                },
            )
        return self

    def _load_one(self, entry_point: EntryPointLike) -> PluginStatus:
        plugin_id = entry_point.name
        manifest: PluginManifest | None = None
        try:
            try:
                plugin = entry_point.load()
            except Exception as exc:  # a broken plugin must not stop the app
                raise PluginRejectedError(f"could not be imported ({type(exc).__name__})") from exc
            if not isinstance(plugin, Plugin):
                raise PluginRejectedError("entry point is not a worldnexus Plugin")
            manifest = plugin.manifest
            if manifest.id != plugin_id:
                raise PluginRejectedError(f"manifest id {manifest.id!r} differs from entry point")
            if not is_compatible(manifest.api_version):
                raise PluginRejectedError(
                    f"built for plugin API {manifest.api_version};"
                    f" this WorldNexus provides {PLUGIN_API_VERSION_TEXT}"
                )
            try:
                settings = plugin.settings_model(_env_prefix=env_prefix(plugin_id))
            except ValidationError as exc:
                raise PluginRejectedError(
                    f"invalid configuration: {_validation_summary(exc)}"
                ) from exc
            try:
                contributions = plugin.contribute(settings)
            except Exception as exc:  # gate 4, see the module docstring
                raise PluginRejectedError(f"contribute() raised {type(exc).__name__}") from exc
            if not isinstance(contributions, Contributions):
                raise PluginRejectedError("contribute() did not return Contributions")
            check_contributions(manifest, contributions)
        except PluginRejectedError as exc:
            return PluginStatus(plugin_id, PluginState.FAILED, str(exc), manifest)
        self._guards[plugin_id] = tuple(
            GuardedClassifier(plugin_id, manifest.version, c) for c in contributions.classifiers
        )
        self._tools[plugin_id] = tuple(
            GuardedTool(plugin_id, manifest.version, t) for t in contributions.tools
        )
        return PluginStatus(plugin_id, PluginState.ACTIVE, None, manifest, contributions)

    def reject(self, plugin_id: str, reason: str) -> None:
        """Mark an active plugin failed after a later check (provider registration)."""
        status = self._statuses.get(plugin_id)
        if status is None:
            return
        status.state = PluginState.FAILED
        status.reason = reason[:300]
        status.contributions = Contributions()
        self._guards.pop(plugin_id, None)
        self._tools.pop(plugin_id, None)
        logger.warning(
            "plugin rejected", extra={"fields": {"plugin": plugin_id, "reason": status.reason}}
        )

    def statuses(self) -> list[PluginStatus]:
        return [self._statuses[k] for k in sorted(self._statuses)]

    def _active(self) -> list[PluginStatus]:
        return [s for s in self.statuses() if s.state is PluginState.ACTIVE]

    def providers(self) -> list[ProviderContribution]:
        return [
            ProviderContribution(s.id, p) for s in self._active() for p in s.contributions.providers
        ]

    def layers(self) -> list[LayerContribution]:
        return [
            LayerContribution(s.id, layer)
            for s in self._active()
            for layer in s.contributions.layers
        ]

    def classifiers(self) -> tuple[GuardedClassifier, ...]:
        return tuple(g for key in sorted(self._guards) for g in self._guards[key])

    def tools(self) -> tuple[GuardedTool, ...]:
        return tuple(t for key in sorted(self._tools) for t in self._tools[key])


def check_contributions(manifest: PluginManifest, contributions: Contributions) -> None:
    """Gate 5: each contribution covered by a permission and within its declared scope."""
    granted = manifest.permissions
    if contributions.providers:
        missing = {Permission.INGEST_EVENTS, Permission.NETWORK} - granted
        if missing:
            needed = ", ".join(sorted(missing))
            raise PluginRejectedError(f"contributes providers without permission: {needed}")
    for provider in contributions.providers:
        metadata = getattr(provider, "metadata", None)
        slug = getattr(metadata, "slug", None)
        if not isinstance(slug, str) or not (
            slug == manifest.id or slug.startswith(manifest.id + "-")
        ):
            raise PluginRejectedError(
                f"provider slug {slug!r} must be {manifest.id!r} or start with '{manifest.id}-'"
            )
        hosts: frozenset[str] = getattr(metadata, "allowed_hosts", frozenset())
        outside = sorted(set(hosts) - manifest.network_hosts)
        if outside:
            raise PluginRejectedError(
                f"provider {slug} reaches hosts not in network_hosts: {', '.join(outside)}"
            )
    if contributions.classifiers and Permission.CLASSIFY_TEXT not in granted:
        raise PluginRejectedError("contributes classifiers without permission: classify_text")
    names: set[str] = set()
    for classifier in contributions.classifiers:
        if not isinstance(classifier, Classifier):
            raise PluginRejectedError("a classifier lacks name, version or classify()")
        name = classifier.name
        if not isinstance(name, str) or not re.fullmatch(NAME_PATTERN, name) or name in names:
            raise PluginRejectedError(f"classifier name {name!r} is invalid or repeated")
        names.add(name)
    if contributions.layers and Permission.DEFINE_LAYERS not in granted:
        raise PluginRejectedError("contributes layers without permission: define_layers")
    layer_ids = [layer.id for layer in contributions.layers]
    if len(layer_ids) != len(set(layer_ids)):
        raise PluginRejectedError("layer ids repeat")
    if contributions.tools and Permission.ANALYZE_EVENTS not in granted:
        raise PluginRejectedError("contributes tools without permission: analyze_events")
    tool_names: set[str] = set()
    for tool in contributions.tools:
        if not isinstance(tool, BriefingTool):
            raise PluginRejectedError("a tool lacks name, version, title or analyze()")
        name, title = tool.name, tool.title
        if not isinstance(name, str) or not re.fullmatch(NAME_PATTERN, name) or name in tool_names:
            raise PluginRejectedError(f"tool name {name!r} is invalid or repeated")
        if not isinstance(title, str) or not 1 <= len(title) <= 60:
            raise PluginRejectedError(f"tool {name} needs a title of 1 to 60 characters")
        tool_names.add(name)


def _entry_points() -> list[EntryPointLike]:
    return list(entry_points(group=ENTRY_POINT_GROUP))


@lru_cache
def get_plugin_host() -> PluginHost:
    """The process-wide host, loaded from entry points and PLUGINS_ENABLED once."""
    return PluginHost(get_settings().plugins_enabled).load()


__all__ = [
    "ENTRY_POINT_GROUP",
    "MAX_CONSECUTIVE_FAILURES",
    "ClassifierOutcome",
    "EntryPointLike",
    "GuardedClassifier",
    "GuardedTool",
    "LayerContribution",
    "PluginHost",
    "PluginRejectedError",
    "PluginState",
    "PluginStatus",
    "ProviderContribution",
    "ToolOutcome",
    "check_contributions",
    "get_plugin_host",
]
