"""analysis module: the intelligence processing pipeline, summaries and claims (ADR-0024).

Public interface for other modules (CLAUDE.md §3): import only what is listed here.
"""

from worldnexus.modules.analysis.engine import (
    PIPELINE_VERSION,
    STAGE_NAMES,
    JobOutcome,
    PipelineReport,
    enqueue_all_records,
    enqueue_changed_records,
    run_pipeline,
)
from worldnexus.modules.analysis.entity_rules import INDUSTRY_NAMES

__all__ = [
    "INDUSTRY_NAMES",
    "PIPELINE_VERSION",
    "STAGE_NAMES",
    "JobOutcome",
    "PipelineReport",
    "enqueue_all_records",
    "enqueue_changed_records",
    "run_pipeline",
]
