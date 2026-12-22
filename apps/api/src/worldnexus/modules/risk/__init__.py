"""risk module: transparent, evaluated risk indicators computed from stored events
(ADR-0041, docs/architecture/risk-intelligence.md).

Public interface for other modules (CLAUDE.md §3): import only what is listed here.
The module owns no tables; it reads counts through the events module.
"""

from worldnexus.modules.risk.indicators import METHOD_VERSION

__all__ = ["METHOD_VERSION"]
