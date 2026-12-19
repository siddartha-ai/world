import pytest


@pytest.fixture(autouse=True)
def _isolated_env(monkeypatch: pytest.MonkeyPatch, tmp_path: object) -> None:
    """Tests never read the developer's WorldNexus settings or config file."""
    for name in ("WORLDNEXUS_API_URL", "WORLDNEXUS_API_KEY", "WORLDNEXUS_TIMEOUT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("WORLDNEXUS_CONFIG", f"{tmp_path}/config.json")
