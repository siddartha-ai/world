"""scenarios module: the Scenario Lab's deterministic what-if models (ADR-0032).

Public interface for other modules (CLAUDE.md §3): import only what is listed here.
Nothing else in the backend reads scenario results; they are hypothetical model
output, kept apart from observations.
"""

from worldnexus.modules.scenarios.engine import DISCLAIMER

__all__ = ["DISCLAIMER"]
