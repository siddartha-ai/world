"""live module: the globe's live layers (aurora, space station, city weather; ADR-0043).

Public interface for other modules (CLAUDE.md §3): import only what is listed here.
"""

from worldnexus.modules.live.service import LIVE_LAYERS, LiveLayer, poll_interval, refresh_layer

__all__ = ["LIVE_LAYERS", "LiveLayer", "poll_interval", "refresh_layer"]
