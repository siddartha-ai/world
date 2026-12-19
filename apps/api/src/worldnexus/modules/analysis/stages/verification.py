"""Stage 10, verification: claims, their evidence and how independent it is (ADR-0027).

For every event the record feeds, and the other reports grouped with it, the
stage pools the group's current records and:

- reads source-reported claims (counts, magnitudes) from their key statements
  and stores each with supporting, contradicting and context evidence;
- labels the evidence of the event's summary claims;
- groups records into independent origins (same publisher, syndicated or
  copied text, the same wire report or press release);
- assesses every current claim (``supported``, ``disputed``, ``unverified``)
  with confidence and a rationale, and writes a history row whenever the
  assessment changes.

The rules are in ``verification.py``; this stage only reads and stores. Jobs
for different records of the same group take an advisory lock per event, so
they never assess the same claims at once.
"""

import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import ClassVar

from worldnexus.modules.analysis.models import (
    Claim,
    ClaimEvidence,
    ClaimStatus,
    EvidenceLabel,
    EvidenceQuality,
    EvidenceStance,
    Producer,
)
from worldnexus.modules.analysis.repository import RecordMaterial, VerificationRepository
from worldnexus.modules.analysis.stages.base import (
    StageContext,
    StageOutput,
    StageResult,
    StageSkipped,
)
from worldnexus.modules.analysis.stages.deduplication import DeduplicationOutput
from worldnexus.modules.analysis.verification import (
    RULE_MODEL,
    VERIFICATION_VERSION,
    Assessment,
    EvidenceItem,
    RecordEvidence,
    assess,
    cited_evidence,
    claim_statement,
    origins,
    reported_claims,
)
from worldnexus.modules.events import event_digests
from worldnexus.modules.sources import RecordSnapshot, record_snapshots

RETIRED_REASON = "No current record states this value any more."


class EventVerification(StageOutput):
    event_id: str
    records: int
    origins: int
    claims: int
    supported: int
    disputed: int
    unverified: int
    retired: int


class VerificationOutput(StageOutput):
    events: list[EventVerification]


def record_evidence(snapshot: RecordSnapshot, material: RecordMaterial | None) -> RecordEvidence:
    return RecordEvidence(
        record_id=str(snapshot.id),
        source_slug=snapshot.source_slug,
        source_name=snapshot.source_name,
        source_type=snapshot.source_type,
        source_url=snapshot.source_url,
        published_at=snapshot.published_at,
        retrieved_at=snapshot.fetched_at,
        text=material.text if material else "",
        statements=material.statements if material else (),
    )


def evidence_row(item: EvidenceItem) -> ClaimEvidence:
    return ClaimEvidence(
        source_record_id=uuid.UUID(item.record_id),
        stance=EvidenceStance(item.stance),
        excerpt=item.excerpt if item.excerpt and item.excerpt.strip() else None,
        **evidence_metadata(item),
    )


def evidence_metadata(item: EvidenceItem) -> dict[str, object]:
    return {
        "label": EvidenceLabel(item.label),
        "origin_key": item.origin_key[:300],
        "origin_note": item.origin_note[:500],
        "modality": item.modality,
        "published_at": item.published_at,
        "retrieved_at": item.retrieved_at,
        "quality": EvidenceQuality(item.quality),
        "quality_flags": list(item.quality_flags),
    }


class VerificationStage:
    name: ClassVar[str] = "verification"
    version: ClassVar[str] = VERIFICATION_VERSION
    output_model: ClassVar[type[StageOutput]] = VerificationOutput

    async def run(self, context: StageContext) -> StageResult:
        if not context.events:
            return StageResult(
                "skipped", StageSkipped(reason="the record produced no event"), "no event"
            )
        dedup = context.output("deduplication", DeduplicationOutput)
        members = {
            e.event_id: [uuid.UUID(p.event_id) for p in e.peers if p.same_cluster]
            for e in (dedup.events if dedup else [])
        }
        groups = [sorted({e.id, *members.get(str(e.id), [])}) for e in context.events]
        everyone = sorted({event_id for group in groups for event_id in group})
        repo = VerificationRepository(context.session)
        await repo.lock_events(everyone)
        digests = await event_digests(context.session, everyone)
        done: set[uuid.UUID] = set()
        out: list[EventVerification] = []
        for group in groups:
            record_ids = sorted(
                {
                    r
                    for event_id in group
                    if event_id in digests
                    for r in digests[event_id].source_record_ids
                }
            )
            snapshots = await record_snapshots(context.session, record_ids)
            material = await repo.material(record_ids)
            records = [
                record_evidence(snapshots[r], material.get(r))
                for r in record_ids
                if r in snapshots and snapshots[r].status == "valid"
            ]
            for event_id in group:
                if event_id in done or event_id not in digests:
                    continue
                done.add(event_id)
                out.append(
                    await verify_event(
                        repo, event_id, records, now=context.now, job_id=context.job_id
                    )
                )
        disputed = sum(e.disputed for e in out)
        return StageResult(
            "succeeded",
            VerificationOutput(events=out),
            f"{sum(e.claims for e in out)} claim(s) across {len(out)} event(s);"
            f" {disputed} disputed",
        )


async def verify_event(
    repo: VerificationRepository,
    event_id: uuid.UUID,
    records: Sequence[RecordEvidence],
    *,
    now: datetime,
    job_id: uuid.UUID,
) -> EventVerification:
    by_id = {r.record_id: r for r in records}
    origin_map = origins(records)
    claims = await repo.current_claims(event_id)
    existing = {c.claim_key: c for c in claims if c.claim_key is not None}
    assessed: list[Claim] = []
    for reported in reported_claims(records):
        claim = existing.pop(reported.key, None)
        if claim is None:
            claim = await repo.add_reported_claim(
                event_id=event_id,
                key=reported.key,
                statement=claim_statement(reported.mention),
                model_name=RULE_MODEL,
                version=VERIFICATION_VERSION,
            )
        await repo.replace_evidence(claim, [evidence_row(i) for i in reported.evidence])
        await apply(
            repo,
            claim,
            assess(reported.evidence, measure=reported.mention.measure),
            reported.evidence,
            now=now,
            job_id=job_id,
        )
        assessed.append(claim)
    retired = 0
    for claim in existing.values():
        claim.is_current = False
        claim.assessed_at = now
        await repo.record_history(
            claim, reason=RETIRED_REASON, record_ids=[], version=VERIFICATION_VERSION, job_id=job_id
        )
        retired += 1
    for claim in claims:
        if claim.claim_key is not None or claim.producer is Producer.HUMAN:
            continue
        rows = {str(row.source_record_id): row for row in claim.evidence}
        items = cited_evidence(by_id, origin_map, [(rid, row.excerpt) for rid, row in rows.items()])
        for item in items:
            row = rows[item.record_id]
            for name, value in evidence_metadata(item).items():
                setattr(row, name, value)
        await apply(repo, claim, assess(items), items, now=now, job_id=job_id)
        assessed.append(claim)
    return EventVerification(
        event_id=str(event_id),
        records=len(records),
        origins=len({o.key for o in origin_map.values()}),
        claims=len(assessed),
        supported=sum(1 for c in assessed if c.status is ClaimStatus.SUPPORTED),
        disputed=sum(1 for c in assessed if c.status is ClaimStatus.DISPUTED),
        unverified=sum(1 for c in assessed if c.status is ClaimStatus.UNVERIFIED),
        retired=retired,
    )


async def apply(
    repo: VerificationRepository,
    claim: Claim,
    assessment: Assessment,
    items: Sequence[EvidenceItem],
    *,
    now: datetime,
    job_id: uuid.UUID,
) -> None:
    """Store ``assessment`` on ``claim``; add a history row if anything changed."""
    status = ClaimStatus(assessment.status)
    before = (
        claim.status,
        claim.confidence,
        claim.supporting_reports,
        claim.contradicting_reports,
        claim.independent_supporting,
        claim.independent_contradicting,
    )
    after = (
        status,
        assessment.confidence,
        assessment.supporting_reports,
        assessment.contradicting_reports,
        assessment.independent_supporting,
        assessment.independent_contradicting,
    )
    first = claim.assessed_at is None
    claim.status = status
    claim.confidence = assessment.confidence
    claim.supporting_reports = assessment.supporting_reports
    claim.contradicting_reports = assessment.contradicting_reports
    claim.independent_supporting = assessment.independent_supporting
    claim.independent_contradicting = assessment.independent_contradicting
    claim.confidence_rationale = assessment.rationale[:2000]
    claim.assessed_at = now
    claim.verification_version = VERIFICATION_VERSION
    if first or before != after:
        await repo.record_history(
            claim,
            reason=("First assessment: " if first else "Assessment changed: ")
            + assessment.rationale,
            record_ids=sorted({uuid.UUID(i.record_id) for i in items}),
            version=VERIFICATION_VERSION,
            job_id=job_id,
        )


__all__ = ["VerificationOutput", "VerificationStage", "verify_event"]
