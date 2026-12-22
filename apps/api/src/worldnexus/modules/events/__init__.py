"""events module: the canonical event format and its storage.

Public interface for other modules (CLAUDE.md §3): import only what is listed here.
"""

from worldnexus.modules.events.country import (
    CategoryActivity,
    CountryActivity,
    WindowCount,
    categories_with_events,
    category_totals,
    country_activity,
    country_category_activity,
    country_daily_counts,
    country_events,
    country_related,
    country_severity_counts,
    source_first_occurrences,
    window_counts,
)
from worldnexus.modules.events.digests import (
    ClusterPeer,
    EventDigest,
    cluster_peers,
    event_digests,
    event_digests_for_records,
    events_in_categories,
    events_sharing_actors,
    nearby_events,
)
from worldnexus.modules.events.filters import event_filters
from worldnexus.modules.events.ingestion import (
    IngestionReport,
    event_provider,
    event_providers,
    ingest_provider,
    run_ingestion,
)
from worldnexus.modules.events.models import SeverityLevel
from worldnexus.modules.events.processing import (
    PIPELINE_VERSION,
    ProcessingResult,
    process_event,
    process_pending,
    run_enrichment,
)
from worldnexus.modules.events.read_service import (
    EventFilters,
    NotableEvent,
    event_stats,
    notable_events,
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
    "PIPELINE_VERSION",
    "TAXONOMY",
    "CanonicalEvent",
    "CanonicalRuleCode",
    "CategoryActivity",
    "CategoryCode",
    "ClusterPeer",
    "CountryActivity",
    "EventDigest",
    "EventFilters",
    "IngestionReport",
    "NotableEvent",
    "ProcessingResult",
    "SeverityLevel",
    "UnresolvedReference",
    "UnresolvedReferencesError",
    "ValidationIssue",
    "WindowCount",
    "categories_with_events",
    "category_totals",
    "cluster_peers",
    "country_activity",
    "country_category_activity",
    "country_daily_counts",
    "country_events",
    "country_related",
    "country_severity_counts",
    "event_digests",
    "event_digests_for_records",
    "event_filters",
    "event_provider",
    "event_providers",
    "event_stats",
    "events_in_categories",
    "events_sharing_actors",
    "ingest_provider",
    "load_canonical_event",
    "nearby_events",
    "notable_events",
    "parse_canonical_event",
    "process_event",
    "process_pending",
    "record_canonical_event",
    "run_enrichment",
    "run_ingestion",
    "source_first_occurrences",
    "validation_issues",
    "window_counts",
]
