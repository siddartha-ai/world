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
    LayerContribution,
    PluginHost,
    PluginState,
    PluginStatus,
    ProviderContribution,
    get_plugin_host,
)
from worldnexus.plugins.manifest import (
    MAX_CLASSIFIER_INPUT_CHARS,
    PLUGIN_API_VERSION,
    PLUGIN_API_VERSION_TEXT,
    CategorySuggestion,
    Classifier,
    ClassifierInput,
    Contributions,
    LayerSpec,
    Permission,
    Plugin,
    PluginManifest,
    PluginSettings,
    env_prefix,
    is_compatible,
)

__all__ = [
    "ENTRY_POINT_GROUP",
    "MAX_CLASSIFIER_INPUT_CHARS",
    "PLUGIN_API_VERSION",
    "PLUGIN_API_VERSION_TEXT",
    "CategorySuggestion",
    "Classifier",
    "ClassifierInput",
    "ClassifierOutcome",
    "Contributions",
    "GuardedClassifier",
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
    "env_prefix",
    "get_plugin_host",
    "is_compatible",
]
