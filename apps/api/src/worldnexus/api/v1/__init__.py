"""Version 1 of the HTTP API, mounted at ``/api/v1`` (ADR-0008).

Each module's router is included here when its roadmap phase begins.
"""

from fastapi import APIRouter

from worldnexus.api.responses import PROBLEM_RESPONSES
from worldnexus.api.v1 import health
from worldnexus.modules.analysis import (
    analyst_router,
    correlation_router,
    country_router,
    evidence_router,
    impact_router,
)
from worldnexus.modules.analysis import router as analysis_router
from worldnexus.modules.events import router as events_router
from worldnexus.modules.geo import router as geo_router
from worldnexus.modules.scenarios import router as scenarios_router
from worldnexus.modules.sources import router as sources_router

API_V1_PREFIX = "/api/v1"

router = APIRouter(prefix=API_V1_PREFIX, responses=PROBLEM_RESPONSES)
router.include_router(health.router)
router.include_router(sources_router.router)
router.include_router(analysis_router.router)
router.include_router(analyst_router.router)
router.include_router(evidence_router.router)
router.include_router(correlation_router.router)
router.include_router(country_router.router)
router.include_router(impact_router.router)
router.include_router(scenarios_router.router)
router.include_router(geo_router.router)
router.include_router(events_router.router)
