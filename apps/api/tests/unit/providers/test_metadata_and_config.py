"""Provider metadata validation and environment configuration."""

import pytest
from pydantic import ValidationError

from tests.fixtures.mock_providers import MockKeyedProvider, MockOpenProvider, mock_metadata
from worldnexus.core.settings import Settings
from worldnexus.modules.sources import (
    AccessPolicy,
    AuthKind,
    AuthSpec,
    RateWindow,
    load_provider_config,
)
from worldnexus.modules.sources.providers.config import parse_rate_limits


def test_metadata_env_prefix_uses_upper_case_and_underscores() -> None:
    assert mock_metadata("fixture-open").env_prefix == "PROVIDER_FIXTURE_OPEN_"


@pytest.mark.parametrize("slug", ["Fixture", "-fixture", "fixture feed", "", "x" * 65])
def test_metadata_rejects_bad_slugs(slug: str) -> None:
    with pytest.raises(ValidationError):
        mock_metadata(slug)


def test_metadata_rejects_hosts_that_are_not_plain_names() -> None:
    base = mock_metadata()
    for host in ["https://feed.example.org", "feed.example.org/path", "Feed.Example.org", "a:80"]:
        with pytest.raises(ValidationError):
            base.model_validate({**base.model_dump(), "allowed_hosts": {host}})


def test_metadata_requires_at_least_one_allowed_host() -> None:
    base = mock_metadata()
    with pytest.raises(ValidationError):
        base.model_validate({**base.model_dump(), "allowed_hosts": set()})


def test_api_key_auth_needs_a_header_or_parameter_name() -> None:
    with pytest.raises(ValidationError):
        AuthSpec(kind=AuthKind.API_KEY_HEADER)
    with pytest.raises(ValidationError):
        AuthSpec(kind=AuthKind.BEARER, name="X-Api-Key")
    assert AuthSpec(kind=AuthKind.API_KEY_QUERY, name="key").credentials_required


def test_optional_credentials_are_not_required() -> None:
    spec = AuthSpec(kind=AuthKind.BEARER, required=False)
    assert spec.uses_credentials
    assert not spec.credentials_required


def test_access_policy_needs_a_budget_and_distinct_periods() -> None:
    with pytest.raises(ValidationError):
        AccessPolicy(model="open", rate_limits=())
    with pytest.raises(ValidationError):
        AccessPolicy(
            model="open",
            rate_limits=(
                RateWindow(requests=1, period_seconds=60),
                RateWindow(requests=2, period_seconds=60),
            ),
        )


def test_parse_rate_limits() -> None:
    assert parse_rate_limits(" 60/60, 10000/86400 ") == (
        RateWindow(requests=60, period_seconds=60),
        RateWindow(requests=10_000, period_seconds=86_400),
    )
    for bad in ["60", "x/60", "0/60", "60/0", ","]:
        with pytest.raises(ValueError, match=r".+"):
            parse_rate_limits(bad)


def test_providers_are_disabled_and_use_documented_limits_by_default(
    offline_settings: Settings,
) -> None:
    config = load_provider_config(MockKeyedProvider, offline_settings)

    assert config.enabled is False
    assert config.api_key is None
    assert config.timeout_seconds == offline_settings.providers_default_timeout_seconds
    assert config.max_retries == offline_settings.providers_default_max_retries
    assert config.rate_limits == MockKeyedProvider.metadata.access.rate_limits


def test_provider_variables_override_defaults(
    offline_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_FIXTURE_KEYED_ENABLED", "true")
    monkeypatch.setenv("PROVIDER_FIXTURE_KEYED_API_KEY", "placeholder-not-a-real-key")
    monkeypatch.setenv("PROVIDER_FIXTURE_KEYED_TIMEOUT_SECONDS", "2.5")
    monkeypatch.setenv("PROVIDER_FIXTURE_KEYED_MAX_RETRIES", "0")
    monkeypatch.setenv("PROVIDER_FIXTURE_KEYED_RATE_LIMITS", "600/60")
    monkeypatch.setenv("PROVIDER_FIXTURE_KEYED_REGION", "xb")

    config = load_provider_config(MockKeyedProvider, offline_settings)

    assert config.enabled is True
    assert config.api_key is not None
    assert config.api_key.get_secret_value() == "placeholder-not-a-real-key"
    assert "placeholder-not-a-real-key" not in repr(config)
    assert config.timeout_seconds == 2.5
    assert config.max_retries == 0
    assert config.rate_limits == (RateWindow(requests=600, period_seconds=60),)
    assert config.settings.model_dump()["region"] == "xb"


def test_variables_of_one_provider_do_not_leak_into_another(
    offline_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_FIXTURE_KEYED_ENABLED", "true")
    assert load_provider_config(MockOpenProvider, offline_settings).enabled is False


def test_blank_api_key_counts_as_missing(
    offline_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_FIXTURE_KEYED_API_KEY", "  ")
    assert load_provider_config(MockKeyedProvider, offline_settings).has_credentials is False


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("ENABLED", "maybe"),
        ("TIMEOUT_SECONDS", "0"),
        ("MAX_RETRIES", "99"),
        ("RATE_LIMITS", "lots"),
    ],
)
def test_invalid_provider_variables_fail_loudly(
    offline_settings: Settings, monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(f"PROVIDER_FIXTURE_OPEN_{name}", value)
    with pytest.raises(ValidationError):
        load_provider_config(MockOpenProvider, offline_settings)
