"""Stage 5, deduplication: which other reports describe the same thing.

Event-level duplicates are decided by the events module's deterministic engine
during ingestion (ADR-0021); this stage reads its clusters and decisions and
does not decide again. It adds one content-level check: other source records
whose normalized text is exactly the same (``normalized_hash``), e.g. one
wire story carried by two feeds.
"""

from decimal import Decimal
from typing import ClassVar

from worldnexus.modules.analysis.repository import ContentRepository
from worldnexus.modules.analysis.stages.base import (
    StageContext,
    StageOutput,
    StageResult,
    StageSkipped,
)
from worldnexus.modules.analysis.stages.normalization import NormalizationOutput
from worldnexus.modules.events import ClusterPeer, cluster_peers

MAX_PEERS = 50


class PeerOut(StageOutput):
    event_id: str
    same_cluster: bool
    outcome: str
    rule: str
    score: Decimal
    rationale: str


class EventDuplicates(StageOutput):
    event_id: str
    cluster_id: str | None
    cluster_report_count: int | None
    peers: list[PeerOut]


class DeduplicationOutput(StageOutput):
    events: list[EventDuplicates]
    same_text_records: list[str]  # other source records with identical normalized text


def peer_out(peer: ClusterPeer) -> PeerOut:
    return PeerOut(
        event_id=str(peer.event_id),
        same_cluster=peer.same_cluster,
        outcome=peer.outcome,
        rule=peer.rule,
        score=peer.score,
        rationale=peer.rationale[:500],
    )


class DeduplicationStage:
    name: ClassVar[str] = "deduplication"
    version: ClassVar[str] = "d1"
    output_model: ClassVar[type[StageOutput]] = DeduplicationOutput

    async def run(self, context: StageContext) -> StageResult:
        normalized = context.output("normalization", NormalizationOutput)
        if normalized is None:
            return StageResult("skipped", StageSkipped(reason="no normalized text"), "no text")
        same_text = await ContentRepository(context.session).records_with_text(
            normalized.normalized_hash, exclude_record=context.record.id
        )
        events: list[EventDuplicates] = []
        for event in context.events:
            peers = await cluster_peers(context.session, event.id)
            events.append(
                EventDuplicates(
                    event_id=str(event.id),
                    cluster_id=str(event.cluster_id) if event.cluster_id else None,
                    cluster_report_count=event.cluster_report_count,
                    peers=[peer_out(p) for p in peers[:MAX_PEERS]],
                )
            )
        output = DeduplicationOutput(
            events=events, same_text_records=[str(r) for r in same_text[:MAX_PEERS]]
        )
        grouped = sum(1 for e in events for p in e.peers if p.same_cluster)
        return StageResult(
            "succeeded",
            output,
            f"{grouped} grouped report(s) across {len(events)} event(s);"
            f" {len(output.same_text_records)} record(s) with identical text",
        )


__all__ = ["DeduplicationOutput", "DeduplicationStage", "EventDuplicates", "PeerOut"]
