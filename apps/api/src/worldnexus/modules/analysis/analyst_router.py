"""Route for the AI Intelligence Analyst (ADR-0026). HTTP concerns only.

``POST /api/v1/analysis/ask``: answers a question from stored source records,
with citations and limitations. Public like the other read endpoints; model
credentials stay in backend settings. Requests are limited per client IP
(``ANALYST_RATE_LIMIT_PER_MINUTE``) through Redis.
"""

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Request, Response
from redis.exceptions import RedisError

from worldnexus.api.dependencies import DbSessionDep, RedisDep, SettingsDep
from worldnexus.api.responses import ApiResponse, envelope
from worldnexus.core.errors import AppError
from worldnexus.modules.analysis import service
from worldnexus.modules.analysis.analyst import Answer
from worldnexus.modules.analysis.schemas import AskRequest

logger = logging.getLogger(__name__)


class AnalystRateLimitedError(AppError):
    status_code = 429
    title = "Too Many Requests"
    code = "rate_limited"


router = APIRouter(prefix="/analysis", tags=["analysis"])


async def _check_rate(request: Request, redis: RedisDep, limit: int, now: datetime) -> None:
    if limit <= 0:
        return
    client = request.client.host if request.client else "unknown"
    key = f"worldnexus:analyst:rate:{client}:{now.strftime('%Y%m%d%H%M')}"
    try:
        async with redis.pipeline(transaction=True) as pipe:
            pipe.incr(key)
            pipe.expire(key, 120)
            count, _ = await pipe.execute()
    except RedisError:
        # Losing the limiter must not take the analyst down; it is logged.
        logger.warning("analyst rate limiter unavailable")
        return
    if int(count) > limit:
        raise AnalystRateLimitedError(
            f"At most {limit} questions per minute; try again in a minute."
        )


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
    await _check_rate(request, redis, settings.analyst_rate_limit_per_minute, now)
    response.headers["Cache-Control"] = "no-store"
    answer = await service.ask_analyst(
        session, settings, body.question.strip(), event_ids=body.event_ids, now=now
    )
    return envelope(answer)
