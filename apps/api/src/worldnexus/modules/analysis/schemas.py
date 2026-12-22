"""API schemas of the analysis module (admin pipeline API)."""

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from worldnexus.modules.analysis.models import JobStatus, StageStatus


class StageVersion(BaseModel):
    stage: str
    version: str


class StageHealth(BaseModel):
    stage: str
    version: str
    succeeded_last_24h: int
    mean_duration_ms_last_24h: float | None
    failed_last_24h: int


class PipelineHealth(BaseModel):
    """The processing pipeline at a glance (ADR-0024)."""

    pipeline_version: str
    status: str = Field(description="ok | degraded (failures in the last hour) | stalled | idle")
    jobs_by_status: dict[str, int]
    finished_last_hour: dict[str, int]
    oldest_due_job_created_at: datetime | None
    last_succeeded_at: datetime | None
    stages: list[StageHealth]
    feed_cursor: datetime | None
    llm_provider: str = Field(description="none, or the provider kind; never a credential")
    llm_model: str | None
    llm_configuration_error: str | None
    checked_at: datetime


class JobOut(BaseModel):
    id: uuid.UUID
    source_record_id: uuid.UUID
    source: str | None = Field(description="source slug / external id of the record")
    content_hash: str
    pipeline_version: str
    status: JobStatus
    attempts: int
    max_attempts: int
    next_attempt_at: datetime
    last_error: str | None
    last_error_stage: str | None
    created_at: datetime
    updated_at: datetime
    finished_at: datetime | None


class StageRunOut(BaseModel):
    id: uuid.UUID
    stage: str
    stage_version: str
    attempt: int
    status: StageStatus
    started_at: datetime
    finished_at: datetime
    duration_ms: int
    error_type: str | None
    error_message: str | None
    # Any: the stage's stored output (JSON).
    output: dict[str, Any] | None


class JobDetail(JobOut):
    stage_runs: list[StageRunOut]


class JobPage(BaseModel):
    items: list[JobOut]
    next_cursor: str | None = Field(description="Pass as `cursor` for the next page")


class RetryResult(BaseModel):
    requeued: int


class AskRequest(BaseModel):
    """A question for the AI analyst."""

    question: str = Field(min_length=3, max_length=500)
    event_ids: list[uuid.UUID] = Field(
        default_factory=list,
        max_length=2,
        description="Two event ids to explain how they relate; otherwise leave empty",
    )


# --- evidence and verification (ADR-0027) ---------------------------------------------


class EvidenceOut(BaseModel):
    source_record_id: uuid.UUID
    source_name: str
    source_url: str | None
    source_type: str = Field(description="primary | official | news | aggregator | unknown")
    stance: str = Field(description="supports | refutes | context")
    label: str | None = Field(
        description="primary_source | secondary_reporting | official_statement |"
        " unverified_report; never 'verified'"
    )
    excerpt: str | None
    modality: str | None = Field(description="asserted | reported | speculative")
    published_at: datetime | None
    retrieved_at: datetime | None
    origin_key: str | None = Field(description="Records with the same origin are one source")
    origin_note: str | None
    quality: str | None = Field(description="high | medium | low")
    quality_flags: list[str]


class ClaimHistoryOut(BaseModel):
    at: datetime
    status: str
    is_current: bool
    confidence: float | None
    supporting_reports: int
    contradicting_reports: int
    independent_supporting: int
    independent_contradicting: int
    reason: str
    verification_version: str


class ClaimOut(BaseModel):
    id: uuid.UUID
    statement: str
    basis: str = Field(description="source_reported | rule_derived | ai_inference")
    status: str = Field(description="unverified | supported | disputed | refuted")
    confidence: float | None
    confidence_rationale: str | None
    supporting_reports: int | None
    contradicting_reports: int | None
    independent_supporting: int | None
    independent_contradicting: int | None
    producer: str
    model_name: str | None
    prompt_version: str | None
    assessed_at: datetime | None
    evidence: list[EvidenceOut]
    history: list[ClaimHistoryOut]


class OriginOut(BaseModel):
    key: str
    note: str | None
    source_record_ids: list[uuid.UUID]
    source_names: list[str]


class TranslationOut(BaseModel):
    """A machine translation of a record's text (ADR-0039). Never evidence itself."""

    label: Literal["machine_translation"] = "machine_translation"
    source_language: str
    target_language: str
    text: str
    method: str = Field(description="model")
    model_name: str
    prompt_version: str
    passed_checks: bool = Field(
        description="False when a number was dropped, the length is implausible or the text"
        " came back unchanged"
    )
    checks: dict[str, Any]  # Any: TranslationChecks as JSON
    created_at: datetime


class RecordTextOut(BaseModel):
    """The language of a cited record's stored text, and its translations (ADR-0039).
    Excerpts above are always quoted from the original text, never a translation."""

    source_record_id: uuid.UUID
    language: str = Field(description="BCP 47 tag identified from the text; und when unknown")
    language_name: str | None
    translations: list[TranslationOut]


class EventEvidence(BaseModel):
    """Every current claim about an event, with the records behind it (ADR-0027)."""

    event_id: uuid.UUID
    claims: list[ClaimOut]
    origins: list[OriginOut] = Field(
        description="Independent origins among the cited records: copies count once"
    )
    reports: int = Field(description="Distinct source records cited as evidence")
    assessed_at: datetime | None
    records: list[RecordTextOut] = Field(
        default_factory=list,
        description="Language of each cited record's original text, with any labelled"
        " machine translations",
    )


# --- event correlation and knowledge graph (ADR-0028) ---------------------------------


class CorrelationNodeOut(BaseModel):
    event_id: uuid.UUID
    title: str
    category: str
    subcategory: str | None
    severity_level: str
    status: str
    occurred_at: datetime
    place_name: str | None
    country_codes: list[str]
    depth: int = Field(description="0 for the requested event, 1 for its neighbours, 2 beyond")


class CorrelationEvidenceOut(BaseModel):
    lag_hours: float | None = Field(description="Hours from the driver to the exposed event")
    distance_km: float | None
    proximity: str | None = Field(description="point | country | null (not needed)")
    shared_countries: list[str]
    shared_entities: list[str]
    shared_locations: list[str]
    shared_industries: list[str]
    shared_terms: list[str] = Field(description="Shared commodities or CVE identifiers")
    hazard_mentioned: list[str]
    attribution_excerpt: str | None = Field(
        description="The sentence in which a source attributes the exposed event to the driver"
    )
    attribution_record_id: uuid.UUID | None


class CorrelationEdgeOut(BaseModel):
    id: uuid.UUID
    from_event_id: uuid.UUID = Field(description="The driver")
    to_event_id: uuid.UUID = Field(description="The exposed event")
    relation_type: str = Field(
        description="infrastructure_disruption | commodity_exposure | "
        "software_ecosystem_exposure | industry_exposure"
    )
    label: str = Field(
        description="directly_documented | strongly_supported | potential_association | hypothesis"
    )
    confidence: float
    explanation: str
    evidence: CorrelationEvidenceOut
    supporting_record_ids: list[uuid.UUID]
    rule_version: str
    evaluated_at: datetime
    expires_at: datetime
    is_active: bool
    expired: bool = Field(description="Past expires_at and waiting to be re-evaluated")
    inactive_reason: str | None


class EventCorrelationGraph(BaseModel):
    """An event's correlations as a small graph (ADR-0028): events are nodes, correlations
    are directed edges from driver to exposed event. Never causal unless documented."""

    event_id: uuid.UUID
    nodes: list[CorrelationNodeOut]
    edges: list[CorrelationEdgeOut]
    truncated: bool = Field(description="True when the node limit cut the graph short")
    evaluated_at: datetime | None


# --- country intelligence profiles -------------------------------------------------------


class CountryRef(BaseModel):
    code: str = Field(description="ISO 3166-1 alpha-2 code")
    alpha3: str
    name: str


class SourceAttribution(BaseModel):
    source_name: str
    source_url: str | None = Field(description="Link to the original record, http(s) only")
    attribution: str = Field(description="Attribution text the source's terms require")
    license: str
    published_at: datetime | None
    fetched_at: datetime


class ProfileEvent(BaseModel):
    event_id: uuid.UUID
    title: str
    category: str
    subcategory: str | None
    severity_level: str
    status: str
    occurred_at: datetime
    last_seen_at: datetime
    place_name: str | None
    sources: list[SourceAttribution]


class ProfileSection(BaseModel):
    key: str = Field(
        description="recent | natural_disasters | weather | finance | cybersecurity | "
        "technology | energy"
    )
    title: str
    categories: list[str]
    status: str = Field(
        description="available (events listed) | no_events (sources exist, none for this "
        "country in the window) | unavailable (no connected source has produced such data)"
    )
    note: str | None = Field(description="What this section does and does not cover")
    event_count: int
    last_updated_at: datetime | None = Field(description="Latest last-seen time of its events")
    events: list[ProfileEvent]


class CategoryCount(BaseModel):
    category: str
    events: int


class TimelineDay(BaseModel):
    date: date
    total: int
    by_category: dict[str, int]


class RelatedCountry(BaseModel):
    code: str
    name: str | None
    shared_events: int


class RelatedOrganization(BaseModel):
    name: str
    events: int


class CountryOverview(BaseModel):
    total_events: int
    by_category: list[CategoryCount]
    first_event_at: datetime | None
    last_updated_at: datetime | None
    unavailable: list[str] = Field(
        description="Facts WorldNexus has no source for (shown as unavailable, never estimated)"
    )


class CountryProfile(BaseModel):
    """What stored, sourced records say about one country over a window. Counts and lists
    only: no scores, ratings or estimates."""

    country: CountryRef
    window_start: datetime
    window_end: datetime
    generated_at: datetime
    overview: CountryOverview
    sections: list[ProfileSection]
    timeline: list[TimelineDay]
    related_countries: list[RelatedCountry]
    related_organizations: list[RelatedOrganization]


class CountryActivityOut(BaseModel):
    code: str
    name: str
    events: int
    last_seen_at: datetime
    lat: float | None = Field(description="Mean of the events' precise points, if any")
    lon: float | None


# --- intelligence briefing -----------------------------------------------------------


class BriefingSummary(BaseModel):
    """The event's stored summary. ``rule``: filled from stored fields; ``ai``: written by
    the configured model from cited passages."""

    text: str
    producer: str
    model_name: str | None
    generated_at: datetime


class BriefingEvent(BaseModel):
    event_id: uuid.UUID
    title: str
    category: str
    subcategory: str | None
    severity_level: str
    occurred_at: datetime
    place_name: str | None
    report_count: int = Field(
        description="Reports deduplication grouped as this event, itself included"
    )
    reason: str = Field(description="The stored facts that decided the event's position")
    summary: BriefingSummary | None = Field(
        description="Null until the analysis pipeline has processed the event"
    )
    sources: list[SourceAttribution]


class BriefingFinding(BaseModel):
    """An observation by an enabled plugin's tool, not by WorldNexus or a source."""

    plugin: str
    tool: str = Field(description="The tool's name, unique within its plugin")
    title: str
    text: str
    event_ids: list[uuid.UUID] = Field(description="The events it rests on")


class Briefing(BaseModel):
    """Notable events of a window, from stored rows only."""

    generated_at: datetime
    window_start: datetime
    window_end: datetime
    total_events: int
    overview: list[str] = Field(description="Sentences restating the window's counts")
    events: list[BriefingEvent]
    findings: list[BriefingFinding] = Field(
        description="From plugin tools (docs/plugins); empty without one"
    )
    method: str = Field(description="How events were chosen and ordered")
    limitations: list[str]


# --- Global Impact Graph (ADR-0031) --------------------------------------------------

ImpactNodeKind = Literal["event", "entity", "country", "industry"]
EvidenceClass = Literal["direct", "inferred", "hypothetical"]


class ImpactEventFacts(BaseModel):
    event_id: uuid.UUID
    category: str
    subcategory: str | None
    severity_level: str
    status: str
    occurred_at: datetime
    last_seen_at: datetime
    place_name: str | None
    country_codes: list[str]


class ImpactNode(BaseModel):
    id: str = Field(
        description="event:<uuid>, country:<alpha-2>, industry:<name> or "
        "entity:<organization|company|location>:<name> (names lower-cased)"
    )
    kind: ImpactNodeKind
    label: str
    entity_type: str | None = Field(default=None, description="For entity nodes")
    country_code: str | None = None
    event: ImpactEventFacts | None = None


class ImpactEdge(BaseModel):
    id: str
    source: str = Field(description="Node id; for correlations the driver event")
    target: str
    relation: str = Field(
        description="located_in, mentions, a correlation relation type "
        "(infrastructure_disruption, ...) or a relationship-stage link type (shared_actor, ...)"
    )
    evidence_class: EvidenceClass = Field(
        description="direct: a source states it; inferred: rules derived it from shared "
        "time, place, names or categories; hypothetical: a weak signal to check. "
        "Never a claim that one event caused another unless a quoted source says so."
    )
    label: str | None = Field(default=None, description="Correlation label, if a correlation")
    confidence: float | None
    explanation: str
    quote: str | None = Field(default=None, description="Source text the edge rests on")
    sources: list[SourceAttribution]
    evaluated_at: datetime | None = None


class ImpactExpansion(BaseModel):
    """One node's neighbourhood: the node, its neighbours and the edges to them."""

    center: ImpactNode
    nodes: list[ImpactNode] = Field(description="Neighbours (the center is not repeated)")
    edges: list[ImpactEdge]
    total_neighbors: int = Field(description="Neighbours available for this node")
    next_cursor: str | None = Field(description="Pass as cursor for the next page, if any")
    generated_at: datetime


class ImpactSeed(BaseModel):
    node: ImpactNode
    correlations: int
