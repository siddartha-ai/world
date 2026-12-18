"""Version 1 of the HTTP API, mounted at ``/api/v1`` (ADR-0008).

Each module's router is included here when its roadmap phase begins.
"""

from fastapi import APIRouter

from worldnexus.api.responses import PROBLEM_RESPONSES
from worldnexus.api.v1 import health

API_V1_PREFIX = "/api/v1"

router = APIRouter(prefix=API_V1_PREFIX, responses=PROBLEM_RESPONSES)
router.include_router(health.router)
