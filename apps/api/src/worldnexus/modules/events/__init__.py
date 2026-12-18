"""events module: the canonical event format and its storage.

Public interface for other modules (CLAUDE.md §3): import only what is listed here.
"""

from worldnexus.modules.events.ingestion import (
    IngestionReport,
    event_provider,
    event_providers,
    ingest_provider,
    run_ingestion,
)
from worldnexus.modules.events.schemas import (
    CANONICAL_SCHEMA_VERSION,
    CanonicalEvent,
    CanonicalRuleCode,
    ValidationIssue,
    parse_canonical_event,
    validation_issues,
)
from worldnexus.modules.events.service import (
    UnresolvedReference,
    UnresolvedReferencesError,
    load_canonical_event,
    record_canonical_event,
)
from worldnexus.modules.events.taxonomy import TAXONOMY, CategoryCode

__all__ = [
    "CANONICAL_SCHEMA_VERSION",
    "TAXONOMY",
    "CanonicalEvent",
    "CanonicalRuleCode",
    "CategoryCode",
    "IngestionReport",
    "UnresolvedReference",
    "UnresolvedReferencesError",
    "ValidationIssue",
    "event_provider",
    "event_providers",
    "ingest_provider",
    "load_canonical_event",
    "parse_canonical_event",
    "record_canonical_event",
    "run_ingestion",
    "validation_issues",
]
