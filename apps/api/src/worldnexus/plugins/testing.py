"""Testing kit for plugin authors (ADR-0038).

Use it from a plugin's own test suite::

    from worldnexus.plugins.testing import assert_plugin_valid, classify, load_plugin

    def test_plugin_is_valid():
        assert_plugin_valid(PLUGIN)

    def test_spanish_eruption():
        suggestion = classify(PLUGIN, "Erupción del volcán ...")
        assert suggestion is not None and suggestion.subcategory == "volcanic-eruption"

:func:`load_plugin` runs the plugin through exactly the gates the server uses,
with an environment you pass in, so configuration errors show up in tests.
The sample texts below are synthetic and labelled; they describe no real event.
"""

import asyncio
import os
import uuid
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from worldnexus.modules.events import TAXONOMY, CategoryCode
from worldnexus.modules.sources import BaseProvider
from worldnexus.plugins.host import PluginHost, PluginState, PluginStatus
from worldnexus.plugins.manifest import (
    BriefingToolInput,
    CategorySuggestion,
    Finding,
    Plugin,
    ToolEvent,
)

# SYNTHETIC: generic sentences for smoke-testing classifiers; not real reports.
SAMPLE_TEXTS: tuple[str, ...] = (
    "",
    "FIXTURE: The council met on Tuesday to discuss the budget.",
    "FIXTURE: A strong earthquake shook the coastal region overnight.",
    "FIXTURE: " + "word " * 5_000,
    "FIXTURE: Ünïcödé — 日本語 — العربية — emoji 🌋",
)


_SAMPLE_END = datetime(2026, 1, 20, 12, 0, tzinfo=UTC)


def sample_event(number: int, **values: object) -> ToolEvent:
    """A SYNTHETIC event for tool tests; ``values`` replaces any field."""
    fields: dict[str, object] = {
        "id": uuid.UUID(int=number),
        "title": f"FIXTURE: event {number}",
        "category": "natural-disaster",
        "subcategory": "earthquake",
        "severity_level": "minor",
        "occurred_at": _SAMPLE_END - timedelta(hours=number),
        "place_name": None,
        "country_codes": (),
        "report_count": 1,
        "source_names": ("Fixture feed",),
    }
    return ToolEvent(**(fields | values))  # type: ignore[arg-type]


def sample_briefing(events: Iterable[ToolEvent] = ()) -> BriefingToolInput:
    """A SYNTHETIC one-day briefing holding ``events``."""
    return BriefingToolInput(_SAMPLE_END - timedelta(days=1), _SAMPLE_END, tuple(events))


@dataclass(frozen=True, slots=True)
class FakeEntryPoint:
    """Stands in for an installed entry point, so tests need no installation."""

    name: str
    value: object

    def load(self) -> object:
        return self.value


@contextmanager
def _environment(env: Mapping[str, str]) -> Iterator[None]:
    saved = {key: os.environ.get(key) for key in env}
    os.environ.update(env)
    try:
        yield
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def load_plugin(
    plugin: Plugin, env: Mapping[str, str] | None = None
) -> tuple[PluginHost, PluginStatus]:
    """Load ``plugin`` as the server would, with ``env`` set for the duration."""
    plugin_id = plugin.manifest.id
    with _environment(env or {}):
        host = PluginHost([plugin_id]).load([FakeEntryPoint(plugin_id, plugin)])
    status = next(s for s in host.statuses() if s.id == plugin_id)
    return host, status


def plugin_problems(plugin: Plugin, env: Mapping[str, str] | None = None) -> list[str]:
    """Everything the server would reject, plus checks it can only make later."""
    host, status = load_plugin(plugin, env)
    if status.state is not PluginState.ACTIVE:
        return [f"not loaded: {status.reason}"]
    problems: list[str] = []
    contributions = status.contributions
    for provider in contributions.providers:
        if not (isinstance(provider, type) and issubclass(provider, BaseProvider)):
            problems.append(f"provider {provider!r} is not a BaseProvider subclass")
    known = {code.value for code in CategoryCode}
    for layer in contributions.layers:
        unknown = sorted(set(layer.categories) - known)
        if unknown:
            problems.append(f"layer {layer.id} names unknown categories: {', '.join(unknown)}")
    for guard in host.classifiers():
        for text in SAMPLE_TEXTS:
            outcome = guard.classify(text)
            if outcome.error is not None:
                problems.append(f"classifier {guard.name}: {outcome.error} on a sample text")
                break
            found = outcome.suggestion
            if found is None:
                continue
            if found.category not in known:
                problems.append(
                    f"classifier {guard.name} suggested unknown category {found.category!r}"
                )
            elif found.subcategory is not None and (
                found.subcategory not in TAXONOMY[CategoryCode(found.category)].subcategories
            ):
                problems.append(
                    f"classifier {guard.name} suggested subcategory {found.subcategory!r}"
                    f" outside {found.category}"
                )
    samples = (
        sample_briefing(),
        sample_briefing([sample_event(1)]),
        sample_briefing(sample_event(n, country_codes=("XA",)) for n in range(1, 51)),
    )
    for tool in host.tools():
        for sample in samples:
            result = asyncio.run(tool.analyze(sample))
            if result.error is not None:
                problems.append(f"tool {tool.name}: {result.error} on a sample briefing")
                break
    return problems


def assert_plugin_valid(plugin: Plugin, env: Mapping[str, str] | None = None) -> None:
    """Fail with every problem listed when the plugin would not work on the server."""
    problems = plugin_problems(plugin, env)
    if problems:
        raise AssertionError("plugin problems:\n- " + "\n- ".join(problems))


def classify(
    plugin: Plugin,
    text: str,
    *,
    classifier: str | None = None,
    env: Mapping[str, str] | None = None,
) -> CategorySuggestion | None:
    """Run one of the plugin's classifiers (the first, unless named) through the guard."""
    host, status = load_plugin(plugin, env)
    if status.state is not PluginState.ACTIVE:
        raise AssertionError(f"plugin not loaded: {status.reason}")
    guards = [g for g in host.classifiers() if classifier is None or g.name == classifier]
    if not guards:
        raise AssertionError(f"no classifier named {classifier!r}")
    outcome = guards[0].classify(text)
    if outcome.error is not None:
        raise AssertionError(f"classifier failed: {outcome.error}")
    return outcome.suggestion


def analyze(
    plugin: Plugin,
    events: Iterable[ToolEvent],
    *,
    tool: str | None = None,
    env: Mapping[str, str] | None = None,
) -> tuple[Finding, ...]:
    """Run one of the plugin's briefing tools (the first, unless named) through the guard."""
    host, status = load_plugin(plugin, env)
    if status.state is not PluginState.ACTIVE:
        raise AssertionError(f"plugin not loaded: {status.reason}")
    guards = [t for t in host.tools() if tool is None or t.name == tool]
    if not guards:
        raise AssertionError(f"no tool named {tool!r}")
    outcome = asyncio.run(guards[0].analyze(sample_briefing(events)))
    if outcome.error is not None:
        raise AssertionError(f"tool failed: {outcome.error}")
    return outcome.findings


__all__ = [
    "SAMPLE_TEXTS",
    "FakeEntryPoint",
    "analyze",
    "assert_plugin_valid",
    "classify",
    "load_plugin",
    "plugin_problems",
    "sample_briefing",
    "sample_event",
]
