"""sources module: the source registry and raw provider records.

Public interface for other modules (CLAUDE.md §3): import only what is listed here.
"""

from worldnexus.modules.sources.service import (
    RecordKey,
    record_keys_for_ids,
    resolve_valid_record_ids,
)

__all__ = ["RecordKey", "record_keys_for_ids", "resolve_valid_record_ids"]
