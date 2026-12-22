"""The plugin system (ADR-0038): what plugin authors import, and the host.

Plugin packages import from here only::

    from worldnexus.plugins import Plugin, PluginManifest, Contributions, ...

The host lives in :mod:`worldnexus.plugins.host`; the testing kit for plugin
authors in :mod:`worldnexus.plugins.testing`. This package imports nothing
from ``worldnexus.modules``, so modules may use it without cycles.
"""

from worldnexus.plugins.host import (
    ENTRY_POINT_GROUP,
    ClassifierOutcome,
    GuardedClassifier,
    GuardedTool,
    LayerContribution,
    PluginHost,
    PluginState,
    PluginStatus,
    ProviderContribution,
    ToolOutcome,
    get_plugin_host,
)
from worldnexus.plugins.manifest import (
    MAX_CLASSIFIER_INPUT_CHARS,
    MAX_TOOL_EVENTS,
    MAX_TOOL_FINDINGS,
    PLUGIN_API_VERSION,
    PLUGIN_API_VERSION_TEXT,
    BriefingTool,
    BriefingToolInput,
    CategorySuggestion,
    Classifier,
    ClassifierInput,
    Contributions,
    Finding,
    LayerSpec,
    Permission,
    Plugin,
    PluginManifest,
    PluginSettings,
    SeverityName,
    ToolEvent,
    env_prefix,
    is_compatible,
)

__all__ = [
    "ENTRY_POINT_GROUP",
    "MAX_CLASSIFIER_INPUT_CHARS",
    "MAX_TOOL_EVENTS",
    "MAX_TOOL_FINDINGS",
    "PLUGIN_API_VERSION",
    "PLUGIN_API_VERSION_TEXT",
    "BriefingTool",
    "BriefingToolInput",
    "CategorySuggestion",
    "Classifier",
    "ClassifierInput",
    "ClassifierOutcome",
    "Contributions",
    "Finding",
    "GuardedClassifier",
    "GuardedTool",
    "LayerContribution",
    "LayerSpec",
    "Permission",
    "Plugin",
    "PluginHost",
    "PluginManifest",
    "PluginSettings",
    "PluginState",
    "PluginStatus",
    "ProviderContribution",
    "SeverityName",
    "ToolEvent",
    "ToolOutcome",
    "env_prefix",
    "get_plugin_host",
    "is_compatible",
]
