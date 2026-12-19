"""API keys for the public API (ADR-0034). No FastAPI types here.

Key format: ``wnx_<prefix>_<secret>``, where ``prefix`` is 10 lowercase letters or
digits and ``secret`` 32 random URL-safe bytes. The full key is hashed with
SHA-256 (it carries 256 bits of randomness, so a slow password hash adds
nothing) and compared in constant time.
"""

import hashlib
import hmac
import re
import secrets
import string
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final

from sqlalchemy.ext.asyncio import AsyncSession

from worldnexus.core.errors import AppError
from worldnexus.modules.identity.models import ApiKey
from worldnexus.modules.identity.repository import ApiKeyRepository

KEY_PREFIX: Final = "wnx_"
_PREFIX_ALPHABET: Final = string.ascii_lowercase + string.digits
_PREFIX_LENGTH: Final = 10
_KEY_PATTERN: Final = re.compile(r"^wnx_([a-z0-9]{8,16})_([A-Za-z0-9_-]{20,128})$")


class InvalidApiKeyError(AppError):
    status_code = 401
    title = "Unauthorized"
    code = "invalid_api_key"


class ApiKeyNotFoundError(AppError):
    status_code = 404
    title = "API key not found"
    code = "api_key_not_found"


@dataclass(frozen=True, slots=True)
class ApiKeyInfo:
    """An API key as operators see it: never the key or its hash."""

    id: uuid.UUID
    name: str
    prefix: str
    rate_limit_per_minute: int | None
    created_at: datetime
    revoked_at: datetime | None


@dataclass(frozen=True, slots=True)
class ApiClient:
    """The caller behind a valid key."""

    prefix: str
    name: str
    rate_limit_per_minute: int | None


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def _info(row: ApiKey) -> ApiKeyInfo:
    return ApiKeyInfo(
        id=row.id,
        name=row.name,
        prefix=row.prefix,
        rate_limit_per_minute=row.rate_limit_per_minute,
        created_at=row.created_at,
        revoked_at=row.revoked_at,
    )


async def create_api_key(
    session: AsyncSession, name: str, *, rate_limit_per_minute: int | None = None
) -> tuple[ApiKeyInfo, str]:
    """Store a new key and return it with the key itself, which is not kept.
    The caller commits."""
    cleaned = name.strip()
    if not cleaned or len(cleaned) > 100:
        msg = "A key name must have 1 to 100 characters."
        raise ValueError(msg)
    if rate_limit_per_minute is not None and rate_limit_per_minute < 0:
        msg = "A rate limit cannot be negative."
        raise ValueError(msg)
    prefix = "".join(secrets.choice(_PREFIX_ALPHABET) for _ in range(_PREFIX_LENGTH))
    key = f"{KEY_PREFIX}{prefix}_{secrets.token_urlsafe(32)}"
    row = await ApiKeyRepository(session).add(
        ApiKey(
            name=cleaned,
            prefix=prefix,
            key_hash=_hash(key),
            rate_limit_per_minute=rate_limit_per_minute,
        )
    )
    return _info(row), key


async def list_api_keys(session: AsyncSession) -> list[ApiKeyInfo]:
    return [_info(row) for row in await ApiKeyRepository(session).list_all()]


async def revoke_api_key(session: AsyncSession, prefix: str) -> ApiKeyInfo:
    """Mark a key revoked (idempotent). The caller commits."""
    row = await ApiKeyRepository(session).get_by_prefix(prefix)
    if row is None:
        raise ApiKeyNotFoundError(detail="No API key has this prefix.")
    if row.revoked_at is None:
        row.revoked_at = datetime.now(UTC)
        await session.flush()
    return _info(row)


async def authenticate_api_key(session: AsyncSession, key: str) -> ApiClient:
    """The client behind ``key``; InvalidApiKeyError if it is malformed, unknown or
    revoked (one message for all three, so keys cannot be probed)."""
    invalid = InvalidApiKeyError(detail="The API key is invalid or has been revoked.")
    match = _KEY_PATTERN.fullmatch(key.strip())
    if match is None:
        raise invalid
    row = await ApiKeyRepository(session).get_by_prefix(match.group(1))
    if row is None or row.revoked_at is not None:
        raise invalid
    if not hmac.compare_digest(row.key_hash, _hash(key.strip())):
        raise invalid
    return ApiClient(
        prefix=row.prefix, name=row.name, rate_limit_per_minute=row.rate_limit_per_minute
    )


async def api_key_names(session: AsyncSession, prefixes: list[str]) -> dict[str, str]:
    """Key names by prefix, for usage reports."""
    return await ApiKeyRepository(session).names_by_prefix(prefixes)
