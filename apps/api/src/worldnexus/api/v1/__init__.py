"""Version 1 of the HTTP API, mounted at ``/api/v1`` (ADR-0008).

Each module's router is included here when its roadmap phase begins.
"""

from fastapi import APIRouter, Depends

from worldnexus.api.access import enforce_access
from worldnexus.api.responses import PROBLEM_RESPONSES
from worldnexus.api.v1 import health, plugins, usage, workers
from worldnexus.modules.analysis import (
    analyst_router,
    briefing_router,
    correlation_router,
    country_router,
    evidence_router,
    impact_router,
)
from worldnexus.modules.analysis import router as analysis_router
from worldnexus.modules.events import feeds_router
from worldnexus.modules.events import router as events_router
from worldnexus.modules.geo import router as geo_router
from worldnexus.modules.live import router as live_router
from worldnexus.modules.news import router as news_router
from worldnexus.modules.risk import router as risk_router
from worldnexus.modules.scenarios import router as scenarios_router
from worldnexus.modules.sources import router as sources_router

API_V1_PREFIX = "/api/v1"

router = APIRouter(prefix=API_V1_PREFIX, responses=PROBLEM_RESPONSES)
# Health is for orchestrators: never rate limited.
router.include_router(health.router)

# Everything else: optional API key and rate limits (ADR-0034).
limited = APIRouter(dependencies=[Depends(enforce_access)])
limited.include_router(sources_router.router)
limited.include_router(analysis_router.router)
limited.include_router(usage.router)
limited.include_router(workers.router)
limited.include_router(plugins.router)
limited.include_router(analyst_router.router)
limited.include_router(briefing_router.router)
limited.include_router(evidence_router.router)
limited.include_router(correlation_router.router)
limited.include_router(country_router.router)
limited.include_router(impact_router.router)
limited.include_router(scenarios_router.router)
limited.include_router(risk_router.router)
limited.include_router(geo_router.router)
limited.include_router(live_router.router)
limited.include_router(events_router.router)
limited.include_router(feeds_router.router)
limited.include_router(feeds_router.stream_router)
limited.include_router(news_router.router)
router.include_router(limited)
