"""The plugin host's gates, isolation and provider registration (ADR-0038).

Every plugin here is a FIXTURE built in the test: ids start with ``fixture-``,
hosts are on example.org, and no real source or data is involved.
"""

from dataclasses import dataclass
from typing import Any

import pytest
from pydantic import Field, SecretStr

from tests.fixtures.mock_providers import MockOpenProvider, mock_metadata
from worldnexus.modules.sources import ProviderRegistry, register_plugin_providers
from worldnexus.plugins import (
    MAX_CLASSIFIER_INPUT_CHARS,
    CategorySuggestion,
    ClassifierInput,
    Contributions,
    GuardedClassifier,
    LayerSpec,
    Permission,
    Plugin,
    PluginHost,
    PluginManifest,
    PluginSettings,
    PluginState,
    is_compatible,
)
from worldnexus.plugins.host import MAX_CONSECUTIVE_FAILURES
from worldnexus.plugins.testing import FakeEntryPoint


def manifest(**overrides: Any) -> PluginManifest:
    values: dict[str, Any] = {
        "id": "fixture-plugin",
        "name": "FIXTURE plugin",
        "version": "1.0.0",
        "description": "A plugin used only in tests.",
        "authors": ("FIXTURE author",),
        "license": "MIT",
        "api_version": "1.0",
    }
    values.update(overrides)
    return PluginManifest(**values)


@dataclass
class Echo:
    """A classifier that suggests a fixed answer (or raises, or misbehaves)."""

    name: str = "echo"
    version: str = "1"
    answer: object = None
    error: Exception | None = None
    seen: int = 0

    def classify(self, item: ClassifierInput) -> CategorySuggestion | None:
        self.seen = len(item.text)
        if self.error is not None:
            raise self.error
        return self.answer  # type: ignore[return-value]


def load(*plugins: tuple[str, object], enabled: list[str] | None = None) -> PluginHost:
    names = [name for name, _ in plugins]
    return PluginHost(names if enabled is None else enabled).load(
        [FakeEntryPoint(name, value) for name, value in plugins]
    )


def state(host: PluginHost, plugin_id: str = "fixture-plugin") -> tuple[PluginState, str | None]:
    status = next(s for s in host.statuses() if s.id == plugin_id)
    return status.state, status.reason


# -- manifest -------------------------------------------------------------------


def test_network_permission_needs_hosts_and_hosts_need_the_permission() -> None:
    with pytest.raises(ValueError, match="network_hosts"):
        manifest(permissions={Permission.NETWORK})
    with pytest.raises(ValueError, match="network_hosts"):
        manifest(network_hosts={"feed.example.org"})
    with pytest.raises(ValueError, match="lower-case host"):
        manifest(permissions={Permission.NETWORK}, network_hosts={"https://feed.example.org"})


@pytest.mark.parametrize(
    ("version", "ok"), [("1.0", True), ("1.1", False), ("0.9", False), ("2.0", False)]
)
def test_plugin_api_compatibility(version: str, ok: bool) -> None:
    assert is_compatible(version, host=(1, 0)) is ok
    assert is_compatible("1.0", host=(1, 3))


# -- gates ------------------------------------------------------------------------


def test_installed_plugins_stay_off_and_are_never_imported() -> None:
    class Exploding:
        @property
        def name(self) -> str:
            return "fixture-plugin"

        def load(self) -> object:
            raise AssertionError("a disabled plugin must not be imported")

    host = PluginHost([]).load([Exploding()])
    assert state(host) == (PluginState.DISABLED, None)
    assert host.classifiers() == ()


def test_enabled_but_not_installed_is_reported_missing() -> None:
    host = PluginHost(["fixture-absent"]).load([])
    assert state(host, "fixture-absent")[0] is PluginState.MISSING


def test_import_failure_is_isolated_and_named_without_the_message() -> None:
    class Broken:
        name = "fixture-plugin"

        def load(self) -> object:
            raise ImportError("secret path /home/someone")

    good = Plugin(manifest(id="fixture-good"))
    host = PluginHost(["fixture-plugin", "fixture-good"]).load(
        [Broken(), FakeEntryPoint("fixture-good", good)]
    )
    assert state(host) == (PluginState.FAILED, "could not be imported (ImportError)")
    assert state(host, "fixture-good")[0] is PluginState.ACTIVE


@pytest.mark.parametrize(
    ("value", "reason"),
    [
        (object(), "entry point is not a worldnexus Plugin"),
        (Plugin(manifest(id="fixture-other")), "manifest id 'fixture-other' differs"),
        (Plugin(manifest(api_version="2.0")), "built for plugin API 2.0"),
    ],
)
def test_identity_and_compatibility_gates(value: object, reason: str) -> None:
    status, why = state(load(("fixture-plugin", value)))
    assert status is PluginState.FAILED
    assert why is not None and why.startswith(reason)


class TokenSettings(PluginSettings):
    token: SecretStr
    limit: int = Field(default=3, ge=1, le=10)


def test_settings_come_from_the_plugin_prefix_and_errors_hide_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[PluginSettings] = []

    def contribute(settings: PluginSettings) -> Contributions:
        seen.append(settings)
        return Contributions()

    plugin = Plugin(manifest(), settings_model=TokenSettings, contribute=contribute)
    monkeypatch.setenv("PLUGIN_FIXTURE_PLUGIN_LIMIT", "99")
    monkeypatch.setenv("PLUGIN_FIXTURE_PLUGIN_TOKEN", "do-not-print-me")
    status, reason = state(load(("fixture-plugin", plugin)))
    assert status is PluginState.FAILED
    assert reason is not None and "limit" in reason and "do-not-print-me" not in reason
    assert "99" not in reason

    monkeypatch.setenv("PLUGIN_FIXTURE_PLUGIN_LIMIT", "4")
    assert state(load(("fixture-plugin", plugin)))[0] is PluginState.ACTIVE
    assert isinstance(seen[-1], TokenSettings)
    assert seen[-1].limit == 4
    assert seen[-1].token.get_secret_value() == "do-not-print-me"


def test_contribute_errors_are_isolated() -> None:
    def contribute(_settings: PluginSettings) -> Contributions:
        raise RuntimeError("boom")

    plugin = Plugin(manifest(), contribute=contribute)
    assert state(load(("fixture-plugin", plugin))) == (
        PluginState.FAILED,
        "contribute() raised RuntimeError",
    )


class PluginFeed(MockOpenProvider):
    metadata = mock_metadata("fixture-plugin-feed")


class ForeignFeed(MockOpenProvider):
    metadata = mock_metadata("fixture-elsewhere")


PROVIDER_PERMISSIONS = {Permission.NETWORK, Permission.INGEST_EVENTS}
HOSTS = {"feed.example.org", "mirror.example.org"}


@pytest.mark.parametrize(
    ("permissions", "hosts", "contributions", "reason"),
    [
        (
            {Permission.NETWORK},
            HOSTS,
            Contributions(providers=(PluginFeed,)),
            "contributes providers without permission: ingest_events",
        ),
        (
            PROVIDER_PERMISSIONS,
            HOSTS,
            Contributions(providers=(ForeignFeed,)),
            "provider slug 'fixture-elsewhere' must be",
        ),
        (
            PROVIDER_PERMISSIONS,
            {"feed.example.org"},
            Contributions(providers=(PluginFeed,)),
            "provider fixture-plugin-feed reaches hosts not in network_hosts: mirror.example.org",
        ),
        (
            set(),
            set(),
            Contributions(classifiers=(Echo(),)),
            "contributes classifiers without permission: classify_text",
        ),
        (
            {Permission.CLASSIFY_TEXT},
            set(),
            Contributions(classifiers=(Echo(), Echo())),
            "classifier name 'echo' is invalid or repeated",
        ),
        (
            set(),
            set(),
            Contributions(
                layers=(LayerSpec(id="a", title="A", description="A", categories=("weather",)),)
            ),
            "contributes layers without permission: define_layers",
        ),
    ],
)
def test_contributions_need_permissions(
    permissions: set[Permission], hosts: set[str], contributions: Contributions, reason: str
) -> None:
    plugin = Plugin(
        manifest(permissions=permissions, network_hosts=hosts),
        contribute=lambda _settings: contributions,
    )
    status, why = state(load(("fixture-plugin", plugin)))
    assert status is PluginState.FAILED
    assert why is not None and why.startswith(reason)


# -- classifier isolation -----------------------------------------------------------


def suggestion(**overrides: Any) -> CategorySuggestion:
    values: dict[str, Any] = {
        "category": "natural-disaster",
        "subcategory": "flood",
        "confidence": 0.7,
        "rationale": "FIXTURE",
    }
    values.update(overrides)
    return CategorySuggestion(**values)


def test_guard_catches_exceptions_and_bad_answers_and_switches_off() -> None:
    raising = GuardedClassifier("fixture-plugin", "1.0.0", Echo(error=ValueError("x")))
    for _ in range(MAX_CONSECUTIVE_FAILURES):
        assert raising.classify("text").error == "raised ValueError"
    assert raising.tripped
    assert raising.classify("text").error is not None
    assert "switched off" in (raising.classify("text").error or "")

    wrong = GuardedClassifier("fixture-plugin", "1.0.0", Echo(answer={"category": "weather"}))
    assert wrong.classify("text").error == "returned dict, not CategorySuggestion"


def test_guard_resets_on_success_and_bounds_input() -> None:
    echo = Echo(answer=suggestion())
    guard = GuardedClassifier("fixture-plugin", "1.0.0", echo)
    guard.consecutive_failures = MAX_CONSECUTIVE_FAILURES - 1
    outcome = guard.classify("x" * (MAX_CLASSIFIER_INPUT_CHARS + 500))
    assert outcome.suggestion == suggestion()
    assert guard.consecutive_failures == 0
    assert echo.seen == MAX_CLASSIFIER_INPUT_CHARS


# -- provider registration ----------------------------------------------------------


def provider_plugin(*providers: type[Any]) -> Plugin:
    return Plugin(
        manifest(permissions=PROVIDER_PERMISSIONS, network_hosts=HOSTS),
        contribute=lambda _settings: Contributions(providers=providers),
    )


def test_plugin_providers_join_the_registry() -> None:
    host = load(("fixture-plugin", provider_plugin(PluginFeed)))
    registry = ProviderRegistry()
    register_plugin_providers(registry, host)
    assert "fixture-plugin-feed" in registry
    assert state(host)[0] is PluginState.ACTIVE


def test_a_rejected_provider_rejects_the_whole_plugin() -> None:
    class NotAProvider:
        metadata = PluginFeed.metadata.model_copy(update={"slug": "fixture-plugin-bad"})

    host = load(("fixture-plugin", provider_plugin(PluginFeed, NotAProvider)))
    registry = ProviderRegistry()
    register_plugin_providers(registry, host)
    assert "fixture-plugin-feed" not in registry
    status, reason = state(host)
    assert status is PluginState.FAILED
    assert reason is not None and reason.startswith("provider rejected:")
    assert host.providers() == []


def test_a_plugin_cannot_take_a_built_in_slug() -> None:
    class Impostor(MockOpenProvider):
        metadata = mock_metadata("fixture-plugin")

    class Original(MockOpenProvider):
        metadata = mock_metadata("fixture-plugin")

    host = load(("fixture-plugin", provider_plugin(Impostor)))
    registry = ProviderRegistry()
    registry.register(Original)
    register_plugin_providers(registry, host)
    assert registry.get("fixture-plugin") is Original
    assert state(host)[0] is PluginState.FAILED
