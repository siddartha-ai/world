"""The canonical event format: Pydantic v2 schemas and their validation rules.

Every provider's data is normalized into ``CanonicalEvent`` before it is
stored. The provider's original payload is never changed or merged into
this format; it stays in ``sources_source_record`` and is referenced from
``CanonicalEvent.source_records``.

Specification: docs/architecture/canonical-events.md. Each rule below has an
error code (``CanonicalRuleCode``) so that a quarantined record says exactly
which rule it broke.

Validation is strict: an incomplete or inconsistent record raises
``pydantic.ValidationError`` and is never "fixed up" with guessed values.
Fields that are optional but missing are reported by
``CanonicalEvent.missing_optional_fields`` so the UI can show what is unknown.
"""

import re
import unicodedata
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Any, Final, Literal, Self
from urllib.parse import urlsplit

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    ValidationInfo,
    computed_field,
    field_validator,
    model_validator,
)
from pydantic_core import PydanticCustomError

from worldnexus.modules.events.models import (
    CONFIDENCE_BANDS,
    SEVERITY_BANDS,
    ConfidenceLevel,
    ConfidenceMethod,
    EntityRole,
    EntityType,
    EventSourceRole,
    EventStatus,
    EvidenceKind,
    LocationPrecision,
    SeverityLevel,
)
from worldnexus.modules.events.taxonomy import CategoryCode, subcategories_of

CANONICAL_SCHEMA_VERSION: Final = "1.0"

# Timestamps may be at most this far ahead of "now" (clock skew between hosts).
CLOCK_SKEW_TOLERANCE: Final = timedelta(minutes=5)
# Validation context key holding the reference time, so tests are deterministic.
NOW_CONTEXT_KEY: Final = "now"

MAX_ENTITIES: Final = 200
MAX_SOURCE_RECORDS: Final = 500
MAX_EVIDENCE: Final = 100
MAX_ATTRIBUTES_KEYS: Final = 100


class CanonicalRuleCode(StrEnum):
    """Error codes for cross-field rules. Field-level type errors use Pydantic's own codes."""

    BLANK_TEXT = "blank_text"
    NON_UTC_TIMESTAMP = "non_utc_timestamp"
    TIMESTAMP_IN_FUTURE = "timestamp_in_future"
    PERIOD_REVERSED = "period_reversed"
    LAST_UPDATED_BEFORE_FIRST_SEEN = "last_updated_before_first_seen"
    RESOLVED_BEFORE_END = "resolved_before_end"
    SUBCATEGORY_NOT_IN_CATEGORY = "subcategory_not_in_category"
    SEVERITY_LEVEL_MISMATCH = "severity_level_mismatch"
    SEVERITY_UNIT_WITHOUT_VALUE = "severity_unit_without_value"
    CONFIDENCE_LEVEL_MISMATCH = "confidence_level_mismatch"
    AI_CONFIDENCE_WITHOUT_MODEL = "ai_confidence_without_model"
    COUNTRY_PRECISION_WITHOUT_COUNTRY = "country_precision_without_country"
    NO_SOURCE_RECORDS = "no_source_records"
    ORIGIN_COUNT = "origin_count"
    DUPLICATE_SOURCE_RECORD = "duplicate_source_record"
    DUPLICATE_ENTITY = "duplicate_entity"
    DUPLICATE_EVIDENCE = "duplicate_evidence"
    UNKNOWN_SOURCE_RECORD_REFERENCE = "unknown_source_record_reference"
    UNSAFE_URI = "unsafe_uri"


def _rule_error(code: CanonicalRuleCode, message: str, **context: object) -> PydanticCustomError:
    return PydanticCustomError(code.value, message, context or None)


# --- reusable field types ------------------------------------------------------

_CONTROL_CHARACTERS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")


def _clean_text(value: str) -> str:
    """NFC-normalize, drop control characters (keeping tab/newline) and trim."""
    return _CONTROL_CHARACTERS.sub("", unicodedata.normalize("NFC", value)).strip()


def _single_line(value: str) -> str:
    cleaned = " ".join(_clean_text(value).split())
    if not cleaned:
        raise _rule_error(CanonicalRuleCode.BLANK_TEXT, "must contain non-space characters")
    return cleaned


def _optional_text(value: str | None) -> str | None:
    """Blank optional text becomes None, so "missing" has one representation."""
    if value is None:
        return None
    cleaned = _clean_text(value)
    return cleaned or None


def _utc(value: datetime) -> datetime:
    """Convert an aware datetime to UTC. Naive datetimes are rejected by AwareDatetime."""
    return value.astimezone(UTC)


def _safe_http_uri(value: str) -> str:
    """An absolute http(s) URI with a host and no embedded credentials."""
    value = value.strip()
    parts = urlsplit(value)
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise _rule_error(CanonicalRuleCode.UNSAFE_URI, "must be an absolute http(s) URL")
    if parts.username is not None or parts.password is not None:
        raise _rule_error(CanonicalRuleCode.UNSAFE_URI, "must not contain credentials")
    if any(character.isspace() for character in value):
        raise _rule_error(CanonicalRuleCode.UNSAFE_URI, "must not contain whitespace")
    return value


Title = Annotated[str, Field(max_length=500), AfterValidator(_single_line)]
OptionalText = Annotated[str | None, Field(max_length=20_000), AfterValidator(_optional_text)]
UtcDatetime = Annotated[AwareDatetime, AfterValidator(_utc)]
UnitInterval = Annotated[Decimal, Field(ge=0, le=1, max_digits=5, decimal_places=4)]
CountryCode = Annotated[str, Field(pattern=r"^[A-Z]{2}$", description="ISO 3166-1 alpha-2")]
HttpUri = Annotated[str, Field(max_length=2048), AfterValidator(_safe_http_uri)]
Sha256Hex = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Slug = Annotated[str, Field(min_length=1, max_length=64, pattern=r"^[a-z0-9][a-z0-9_-]*$")]


def _band(score: Decimal, bands: tuple[tuple[str, StrEnum], ...]) -> StrEnum:
    level = bands[0][1]
    for lower, candidate in bands:
        if score >= Decimal(lower):
            level = candidate
    return level


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_max_length=20_000)


# --- components ----------------------------------------------------------------


class Severity(_Strict):
    """How bad the event is: a canonical level plus the source's own measurement.

    ``score`` is a 0-1 normalization of the native value. When it is known,
    ``level`` must be the band it falls in (minor < 0.25 <= moderate < 0.5 <=
    severe < 0.75 <= extreme). ``unknown`` means the source gives no severity.
    """

    level: SeverityLevel = SeverityLevel.UNKNOWN
    score: UnitInterval | None = None
    native_value: Annotated[Decimal, Field(max_digits=12, decimal_places=4)] | None = None
    native_unit: Annotated[str, Field(min_length=1, max_length=32)] | None = None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.native_unit is not None and self.native_value is None:
            raise _rule_error(
                CanonicalRuleCode.SEVERITY_UNIT_WITHOUT_VALUE,
                "native_unit is set but native_value is missing",
            )
        if self.score is not None:
            expected = _band(self.score, SEVERITY_BANDS)
            if self.level != expected:
                raise _rule_error(
                    CanonicalRuleCode.SEVERITY_LEVEL_MISMATCH,
                    "severity level {level} does not match score {score} (expected {expected})",
                    level=self.level.value,
                    score=str(self.score),
                    expected=expected.value,
                )
        return self


class Confidence(_Strict):
    """How sure WorldNexus is that the event happened as described.

    ``level`` must match the band of ``score`` (low < 0.4 <= medium < 0.75 <=
    high). An AI assessment must name its model (ADR-0010).
    """

    score: UnitInterval
    level: ConfidenceLevel
    method: ConfidenceMethod
    assessed_at: UtcDatetime
    rationale: Annotated[str | None, Field(max_length=2000), AfterValidator(_optional_text)] = None
    model_name: Annotated[str, Field(min_length=1, max_length=200)] | None = None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        expected = _band(self.score, CONFIDENCE_BANDS)
        if self.level != expected:
            raise _rule_error(
                CanonicalRuleCode.CONFIDENCE_LEVEL_MISMATCH,
                "confidence level {level} does not match score {score} (expected {expected})",
                level=self.level.value,
                score=str(self.score),
                expected=expected.value,
            )
        if self.method is ConfidenceMethod.AI and self.model_name is None:
            raise _rule_error(
                CanonicalRuleCode.AI_CONFIDENCE_WITHOUT_MODEL,
                "an AI confidence assessment must record model_name",
            )
        return self


class Location(_Strict):
    """The event's primary point, WGS 84. ``lat``/``lon`` are named explicitly."""

    lat: Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]
    lon: Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]
    precision: LocationPrecision
    place_name: Annotated[str, Field(max_length=300), AfterValidator(_single_line)] | None = None
    # Depth or altitude in metres; negative is below sea level.
    elevation_m: Annotated[Decimal, Field(max_digits=10, decimal_places=2)] | None = None


class SourceRecordRef(_Strict):
    """Points at one stored provider record (``sources_source_record``) by its natural key."""

    source_slug: Slug
    external_id: Annotated[str, Field(min_length=1, max_length=512)]
    role: EventSourceRole

    @property
    def key(self) -> tuple[str, str]:
        return (self.source_slug, self.external_id)

    @field_validator("external_id")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise _rule_error(CanonicalRuleCode.BLANK_TEXT, "must contain non-space characters")
        return value


class RecordKey(_Strict):
    """A source record's natural key, used where the role does not matter."""

    source_slug: Slug
    external_id: Annotated[str, Field(min_length=1, max_length=512)]

    @property
    def key(self) -> tuple[str, str]:
        return (self.source_slug, self.external_id)


class EntityRef(_Strict):
    """A named thing involved in the event, and how it is involved."""

    name: Annotated[str, Field(max_length=300), AfterValidator(_single_line)]
    entity_type: EntityType
    role: EntityRole
    wikidata_id: Annotated[str, Field(pattern=r"^Q[1-9][0-9]*$")] | None = None
    country_code: CountryCode | None = None
    confidence: UnitInterval | None = None
    # The record that names this entity, if known; must be one of the event's records.
    mentioned_in: RecordKey | None = None

    @property
    def identity(self) -> tuple[str, ...]:
        """Two refs with the same identity and role describe the same link."""
        if self.wikidata_id is not None:
            return ("wikidata", self.wikidata_id)
        return (self.entity_type.value, self.name.casefold())


class EvidenceRef(_Strict):
    """A document, page, image or dataset that supports the event, cited by URI."""

    kind: EvidenceKind
    uri: HttpUri
    title: Annotated[str, Field(max_length=500), AfterValidator(_single_line)] | None = None
    publisher: Annotated[str, Field(max_length=200), AfterValidator(_single_line)] | None = None
    retrieved_at: UtcDatetime | None = None
    content_hash: Sha256Hex | None = None
    # The stored record the reference was taken from; must be one of the event's records.
    from_record: RecordKey | None = None


# --- the canonical event ---------------------------------------------------------


class CanonicalEvent(_Strict):
    """One event in the WorldNexus canonical format, independent of any provider."""

    schema_version: Literal["1.0"] = CANONICAL_SCHEMA_VERSION
    id: uuid.UUID | None = Field(
        default=None, description="Assigned by the database (UUIDv7); None before storage."
    )
    title: Title
    description: OptionalText = None
    category: CategoryCode
    subcategory: Annotated[str, Field(max_length=64)] | None = None
    severity: Severity = Field(default_factory=Severity)
    status: EventStatus = EventStatus.ACTIVE
    occurred_at: UtcDatetime
    occurred_until: UtcDatetime | None = None
    first_seen_at: UtcDatetime
    last_updated_at: UtcDatetime
    location: Location | None = None
    country_code: CountryCode | None = None
    entities: Annotated[list[EntityRef], Field(max_length=MAX_ENTITIES)] = Field(
        default_factory=list
    )
    source_records: Annotated[list[SourceRecordRef], Field(max_length=MAX_SOURCE_RECORDS)]
    evidence: Annotated[list[EvidenceRef], Field(max_length=MAX_EVIDENCE)] = Field(
        default_factory=list
    )
    confidence: Confidence | None = None
    # Any: category-specific fields (e.g. an earthquake's magnitude type); JSON object only.
    attributes: Annotated[dict[str, Any], Field(max_length=MAX_ATTRIBUTES_KEYS)] = Field(
        default_factory=dict
    )

    # --- field rules ---

    @field_validator("subcategory")
    @classmethod
    def _subcategory_slug(cls, value: str | None) -> str | None:
        return None if value is None or not value.strip() else value.strip()

    @field_validator("first_seen_at", "last_updated_at")
    @classmethod
    def _not_in_future(cls, value: datetime, info: ValidationInfo) -> datetime:
        # occurred_at/occurred_until may lie ahead: scheduled events and forecasts.
        now = _reference_now(info)
        if value > now + CLOCK_SKEW_TOLERANCE:
            raise _rule_error(
                CanonicalRuleCode.TIMESTAMP_IN_FUTURE,
                "{field} {value} is in the future",
                field=info.field_name,
                value=value.isoformat(),
            )
        return value

    # --- cross-field rules ---

    @model_validator(mode="after")
    def _consistent(self, info: ValidationInfo) -> Self:
        self._check_taxonomy()
        self._check_time(info)
        self._check_place()
        self._check_provenance()
        return self

    def _check_taxonomy(self) -> None:
        if self.subcategory is not None and self.subcategory not in subcategories_of(self.category):
            raise _rule_error(
                CanonicalRuleCode.SUBCATEGORY_NOT_IN_CATEGORY,
                "subcategory {subcategory} is not part of category {category}",
                subcategory=self.subcategory,
                category=self.category.value,
            )

    def _check_time(self, info: ValidationInfo) -> None:
        if self.occurred_until is not None and self.occurred_until < self.occurred_at:
            raise _rule_error(
                CanonicalRuleCode.PERIOD_REVERSED, "occurred_until is before occurred_at"
            )
        if self.last_updated_at < self.first_seen_at:
            raise _rule_error(
                CanonicalRuleCode.LAST_UPDATED_BEFORE_FIRST_SEEN,
                "last_updated_at is before first_seen_at",
            )
        if (
            self.status is EventStatus.RESOLVED
            and self.occurred_until is not None
            and self.occurred_until > _reference_now(info) + CLOCK_SKEW_TOLERANCE
        ):
            raise _rule_error(
                CanonicalRuleCode.RESOLVED_BEFORE_END,
                "a resolved event cannot end in the future",
            )

    def _check_place(self) -> None:
        if (
            self.location is not None
            and self.location.precision is LocationPrecision.COUNTRY
            and self.country_code is None
        ):
            raise _rule_error(
                CanonicalRuleCode.COUNTRY_PRECISION_WITHOUT_COUNTRY,
                "a country-precision location needs country_code",
            )

    def _check_provenance(self) -> None:
        if not self.source_records:
            raise _rule_error(
                CanonicalRuleCode.NO_SOURCE_RECORDS,
                "an event needs at least one source record (ADR-0010)",
            )
        origins = sum(ref.role is EventSourceRole.ORIGIN for ref in self.source_records)
        if origins != 1:
            raise _rule_error(
                CanonicalRuleCode.ORIGIN_COUNT,
                "exactly one source record must have role origin, found {count}",
                count=origins,
            )
        keys = [ref.key for ref in self.source_records]
        if len(set(keys)) != len(keys):
            raise _rule_error(
                CanonicalRuleCode.DUPLICATE_SOURCE_RECORD, "a source record is listed twice"
            )
        entity_links = [(ref.identity, ref.role) for ref in self.entities]
        if len(set(entity_links)) != len(entity_links):
            raise _rule_error(
                CanonicalRuleCode.DUPLICATE_ENTITY, "an entity is listed twice with the same role"
            )
        uris = [ref.uri for ref in self.evidence]
        if len(set(uris)) != len(uris):
            raise _rule_error(
                CanonicalRuleCode.DUPLICATE_EVIDENCE, "an evidence URI is listed twice"
            )
        known = set(keys)
        cited = [ref.mentioned_in for ref in self.entities] + [
            ref.from_record for ref in self.evidence
        ]
        for record in cited:
            if record is not None and record.key not in known:
                raise _rule_error(
                    CanonicalRuleCode.UNKNOWN_SOURCE_RECORD_REFERENCE,
                    "{source_slug}/{external_id} is cited but not in source_records",
                    source_slug=record.source_slug,
                    external_id=record.external_id,
                )

    # --- derived ---

    @computed_field  # type: ignore[prop-decorator]  # pydantic's documented pattern
    @property
    def missing_optional_fields(self) -> list[str]:
        """Optional parts the source did not provide, so consumers can show them as unknown."""
        missing = [
            name
            for name, value in (
                ("description", self.description),
                ("subcategory", self.subcategory),
                ("occurred_until", self.occurred_until),
                ("location", self.location),
                ("country_code", self.country_code),
                ("confidence", self.confidence),
            )
            if value is None
        ]
        if self.severity.level is SeverityLevel.UNKNOWN:
            missing.append("severity")
        missing.extend(
            name
            for name, items in (("entities", self.entities), ("evidence", self.evidence))
            if not items
        )
        return missing


def _reference_now(info: ValidationInfo) -> datetime:
    context = info.context if isinstance(info.context, dict) else {}
    now = context.get(NOW_CONTEXT_KEY)
    if isinstance(now, datetime):
        if now.tzinfo is None:
            msg = "validation context 'now' must be timezone-aware"
            raise ValueError(msg)
        return now
    return datetime.now(UTC)


# --- validating untrusted input ----------------------------------------------------


class ValidationIssue(BaseModel):
    """One problem with a record, in the shape stored in ``validation_errors`` (quarantine)."""

    model_config = ConfigDict(frozen=True)

    field: str
    code: str
    message: str


def validation_issues(error: ValidationError) -> list[ValidationIssue]:
    """Flatten a Pydantic error into quarantine-ready issues. Input values are never echoed."""
    return [
        ValidationIssue(
            field=".".join(str(part) for part in item["loc"]) or "<event>",
            code=item["type"],
            message=item["msg"],
        )
        for item in error.errors(include_url=False, include_input=False)
    ]


def parse_canonical_event(
    data: object, *, now: datetime | None = None
) -> CanonicalEvent | list[ValidationIssue]:
    """Validate untrusted normalized data. Returns the event, or the issues to quarantine with."""
    context = {NOW_CONTEXT_KEY: now} if now is not None else None
    try:
        return CanonicalEvent.model_validate(data, context=context)
    except ValidationError as error:
        return validation_issues(error)
