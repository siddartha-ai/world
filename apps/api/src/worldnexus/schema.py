"""Imports every module's models so ``Base.metadata`` describes the whole schema.

Used only by Alembic (``alembic/env.py``) and tests. Application code never
imports this; modules reach each other through their public ``__init__``.
"""

from worldnexus.db import Base
from worldnexus.modules.analysis import models as _analysis_models
from worldnexus.modules.events import models as _events_models
from worldnexus.modules.geo import models as _geo_models
from worldnexus.modules.identity import models as _identity_models
from worldnexus.modules.news import models as _news_models
from worldnexus.modules.scenarios import models as _scenarios_models
from worldnexus.modules.sources import models as _sources_models

MODEL_MODULES = (
    _identity_models,
    _geo_models,
    _sources_models,
    _events_models,
    _analysis_models,
    _scenarios_models,
    _news_models,
)

metadata = Base.metadata

__all__ = ["MODEL_MODULES", "metadata"]
