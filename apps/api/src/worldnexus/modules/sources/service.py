"""Sources module services: what other modules may ask about stored source records."""

import uuid
from collections.abc import Iterable

from sqlalchemy.ext.asyncio import AsyncSession

from worldnexus.modules.sources.repository import RecordLookupRepository

# A source record's natural key: (source slug, provider's external id).
RecordKey = tuple[str, str]


async def resolve_valid_record_ids(
    session: AsyncSession, keys: Iterable[RecordKey]
) -> dict[RecordKey, uuid.UUID]:
    """Map record keys to ids. Unknown and quarantined records are left out of the result."""
    return await RecordLookupRepository(session).valid_ids_by_key(sorted(set(keys)))


async def record_keys_for_ids(
    session: AsyncSession, ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, RecordKey]:
    return await RecordLookupRepository(session).keys_by_id(sorted(set(ids)))
