"""Data access for the analysis module. Private to the module."""

import uuid
from collections.abc import Sequence

from sqlalchemy import select, update
from sqlalchemy.orm import selectinload

from worldnexus.db.repository import Repository
from worldnexus.modules.analysis.models import Claim, ClaimEvidence, EventSummary


class EventSummaryRepository(Repository[EventSummary]):
    model = EventSummary

    async def add_current(self, summary: EventSummary) -> EventSummary:
        """Store ``summary`` as the current one for its event and language.

        The previous current summary is kept (for audit) and marked not current
        in the same transaction, so the partial unique index never trips.
        """
        await self.session.execute(
            update(EventSummary)
            .where(
                EventSummary.event_id == summary.event_id,
                EventSummary.language == summary.language,
                EventSummary.is_current.is_(True),
            )
            .values(is_current=False)
            .execution_options(synchronize_session="fetch")
        )
        summary.is_current = True
        return await self.add(summary)

    async def current_for_event(self, event_id: uuid.UUID, language: str) -> EventSummary | None:
        statement = select(EventSummary).where(
            EventSummary.event_id == event_id,
            EventSummary.language == language,
            EventSummary.is_current.is_(True),
        )
        return await self.session.scalar(statement)


class ClaimRepository(Repository[Claim]):
    model = Claim

    async def add_evidence(self, evidence: ClaimEvidence) -> ClaimEvidence:
        self.session.add(evidence)
        await self.session.flush()
        return evidence

    async def list_for_event(self, event_id: uuid.UUID) -> Sequence[Claim]:
        """Claims about an event with their evidence loaded."""
        statement = (
            select(Claim)
            .where(Claim.event_id == event_id)
            .options(selectinload(Claim.evidence))
            .order_by(Claim.created_at)
        )
        return (await self.session.scalars(statement)).all()
