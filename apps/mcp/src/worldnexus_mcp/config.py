"""Configuration from environment variables. The API key is never logged or returned."""

import os
from collections.abc import Mapping
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, SecretStr, field_validator

DEFAULT_API_URL = "http://localhost:8000"


class McpConfig(BaseModel):
    """Where the WorldNexus API is and how to call it."""

    api_url: str = Field(default=DEFAULT_API_URL, description="WorldNexus base URL")
    api_key: SecretStr | None = Field(default=None, description="Optional X-API-Key")
    timeout_seconds: Annotated[float, Field(gt=0, le=120)] = 15.0
    max_response_bytes: Annotated[int, Field(gt=0, le=50 * 1024 * 1024)] = 5 * 1024 * 1024

    @field_validator("api_url")
    @classmethod
    def _http_url_without_credentials(cls, value: str) -> str:
        parts = urlsplit(value.strip())
        if parts.scheme not in {"http", "https"} or not parts.hostname:
            msg = "WORLDNEXUS_API_URL must be an http(s) URL"
            raise ValueError(msg)
        if parts.username or parts.password:
            msg = "WORLDNEXUS_API_URL must not contain credentials; use WORLDNEXUS_API_KEY"
            raise ValueError(msg)
        if parts.query or parts.fragment:
            msg = "WORLDNEXUS_API_URL must not have a query or fragment"
            raise ValueError(msg)
        return value.strip().rstrip("/")

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "McpConfig":
        source = os.environ if env is None else env
        values: dict[str, object] = {}
        if url := source.get("WORLDNEXUS_API_URL"):
            values["api_url"] = url
        if key := source.get("WORLDNEXUS_API_KEY", "").strip():
            values["api_key"] = SecretStr(key)
        if timeout := source.get("WORLDNEXUS_TIMEOUT_SECONDS"):
            values["timeout_seconds"] = timeout
        if size := source.get("WORLDNEXUS_MAX_RESPONSE_BYTES"):
            values["max_response_bytes"] = size
        return cls.model_validate(values)
