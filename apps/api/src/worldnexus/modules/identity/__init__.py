"""identity module: people and API keys.

Public interface for other modules (CLAUDE.md §3): import only what is listed here.
"""

from worldnexus.modules.identity.service import (
    ApiClient,
    ApiKeyInfo,
    ApiKeyNotFoundError,
    InvalidApiKeyError,
    api_key_names,
    authenticate_api_key,
    create_api_key,
    list_api_keys,
    revoke_api_key,
)

__all__ = [
    "ApiClient",
    "ApiKeyInfo",
    "ApiKeyNotFoundError",
    "InvalidApiKeyError",
    "api_key_names",
    "authenticate_api_key",
    "create_api_key",
    "list_api_keys",
    "revoke_api_key",
]
