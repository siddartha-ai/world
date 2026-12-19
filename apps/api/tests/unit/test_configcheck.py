"""python -m worldnexus.configcheck: deployment pre-flight (ADR-0037)."""

import pytest

from worldnexus import configcheck

_PLACEHOLDER = "placeholder-password-not-real"


def _production_env(monkeypatch: pytest.MonkeyPatch, **overrides: str) -> None:
    values = {
        "DATABASE_URL": f"postgresql+psycopg://worldnexus_app:{_PLACEHOLDER}@db:5432/worldnexus",
        "REDIS_URL": f"redis://:{_PLACEHOLDER}@redis:6379/0",
        "ENVIRONMENT": "production",
        "CORS_ALLOW_ORIGINS": "https://worldnexus.example.org",
        "METRICS_TOKEN": "placeholder-metrics-token-for-unit-tests",
        "LOG_LEVEL": "INFO",
        **overrides,
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)


def test_a_valid_production_configuration_passes(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _production_env(monkeypatch)
    assert configcheck.main([]) == 0
    assert "Configuration OK (environment: production)" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("override", "message"),
    [
        (
            {"DATABASE_URL": f"postgresql+psycopg://postgres:{_PLACEHOLDER}@db:5432/worldnexus"},
            "non-superuser role",
        ),
        ({"ADMIN_API_TOKEN": "short-token"}, "ADMIN_API_TOKEN"),
    ],
)
def test_errors_name_the_rule_but_never_echo_values(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    override: dict[str, str],
    message: str,
) -> None:
    _production_env(monkeypatch, **override)
    assert configcheck.main([]) == 1
    err = capsys.readouterr().err
    assert message in err
    assert _PLACEHOLDER not in err
    assert "short-token" not in err


def test_connect_reports_unreachable_services_without_secrets(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # Port 9 (discard) on localhost: nothing listens there in the test environment.
    _production_env(
        monkeypatch,
        DATABASE_URL=f"postgresql+psycopg://worldnexus_app:{_PLACEHOLDER}@127.0.0.1:9/worldnexus",
        REDIS_URL=f"redis://:{_PLACEHOLDER}@127.0.0.1:9/0",
    )
    assert configcheck.main(["--connect"]) == 2
    err = capsys.readouterr().err
    assert "DATABASE_URL: cannot connect" in err
    assert "REDIS_URL: cannot connect" in err
    assert _PLACEHOLDER not in err
