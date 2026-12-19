"""Route for the AI Intelligence Analyst (ADR-0026). HTTP concerns only.

``POST /api/v1/analysis/ask``: answers a question from stored source records,
with citations and limitations. Public like the other read endpoints; model
credentials stay in backend settings. Requests are limited per client IP
(``ANALYST_RATE_LIMIT_PER_MINUTE``) through Redis.
"""

from datetime import UTC, datetime

from fastapi import APIRouter, Request, Response

from worldnexus.api.dependencies import DbSessionDep, RedisDep, SettingsDep
from worldnexus.api.rate_limit import check_rate
from worldnexus.api.responses import ApiResponse, envelope
from worldnexus.modules.analysis import service
from worldnexus.modules.analysis.analyst import Answer
from worldnexus.modules.analysis.schemas import AskRequest

router = APIRouter(prefix="/analysis", tags=["analysis"])


@router.post("/ask", summary="Ask the AI analyst a question")
async def ask(
    body: AskRequest,
    request: Request,
    response: Response,
    session: DbSessionDep,
    settings: SettingsDep,
    redis: RedisDep,
) -> ApiResponse[Answer]:
    """Answers only from stored, current evidence passages. Every sentence that states
    something cites passages (P1, P2...) listed in ``citations`` with their source,
    publication and retrieval dates. ``mode`` says how it was answered: ``model``
    (configured language model, citations validated), ``search`` (no model: the best
    passages quoted) or ``no_evidence`` (nothing stored matches; nothing is guessed)."""
    now = datetime.now(UTC)
    limit = settings.analyst_rate_limit_per_minute
    await check_rate(
        request,
        redis,
        scope="analyst",
        limit=limit,
        now=now,
        message=f"At most {limit} questions per minute; try again in a minute.",
    )
    response.headers["Cache-Control"] = "no-store"
    answer = await service.ask_analyst(
        session, settings, body.question.strip(), event_ids=body.event_ids, now=now
    )
    return envelope(answer)
