"""Installed plugins and their map layers (ADR-0038).

``GET /api/v1/plugins`` lists every installed or enabled plugin with its state
and what it contributes; ``GET /api/v1/plugins/layers`` serves the map layers
of active plugins whose categories exist in the taxonomy. Neither exposes
configuration values or exception messages.
"""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field

from worldnexus.api.responses import ApiResponse, envelope
from worldnexus.modules.events import TAXONOMY
from worldnexus.plugins import PLUGIN_API_VERSION_TEXT, PluginHost, PluginStatus, get_plugin_host

router = APIRouter(prefix="/plugins", tags=["plugins"])

logger = logging.getLogger("worldnexus.plugins")

PluginHostDep = Annotated[PluginHost, Depends(get_plugin_host)]


class PluginOut(BaseModel):
    id: str
    state: str = Field(description="active | disabled | failed | missing")
    reason: str | None = Field(description="Why a plugin is not active, when known")
    name: str | None
    version: str | None
    description: str | None
    license: str | None
    homepage: str | None
    api_version: str | None
    permissions: list[str]
    network_hosts: list[str]
    providers: list[str] = Field(description="Provider slugs it contributes")
    classifiers: list[str]
    layers: list[str]
    tools: list[str] = Field(description="Briefing tools it contributes")


class PluginsOut(BaseModel):
    plugin_api_version: str = Field(description="The plugin API this server implements")
    plugins: list[PluginOut]


class LayerOut(BaseModel):
    plugin: str
    id: str = Field(description="Unique across plugins: <plugin>/<layer>")
    title: str
    description: str
    categories: list[str]
    severities: list[str]


def _plugin_out(status: PluginStatus) -> PluginOut:
    m = status.manifest
    c = status.contributions
    return PluginOut(
        id=status.id,
        state=status.state.value,
        reason=status.reason,
        name=m.name if m else None,
        version=m.version if m else None,
        description=m.description if m else None,
        license=m.license if m else None,
        homepage=str(m.homepage) if m and m.homepage else None,
        api_version=m.api_version if m else None,
        permissions=sorted(p.value for p in m.permissions) if m else [],
        network_hosts=sorted(m.network_hosts) if m else [],
        providers=list(status.provider_slugs),
        classifiers=[str(x.name) for x in c.classifiers],
        layers=[layer.id for layer in c.layers],
        tools=[str(tool.name) for tool in c.tools],
    )


@router.get("", summary="Installed plugins")
async def list_plugins(host: PluginHostDep, response: Response) -> ApiResponse[PluginsOut]:
    """Every installed plugin and every id in ``PLUGINS_ENABLED``, with its state."""
    response.headers["Cache-Control"] = "no-store"
    return envelope(
        PluginsOut(
            plugin_api_version=PLUGIN_API_VERSION_TEXT,
            plugins=[_plugin_out(s) for s in host.statuses()],
        )
    )


@router.get("/layers", summary="Map layers from active plugins")
async def list_layers(host: PluginHostDep) -> ApiResponse[list[LayerOut]]:
    """Declarative event filters contributed by plugins. A layer naming a category
    outside the taxonomy is left out (and logged)."""
    known = {code.value for code in TAXONOMY}
    layers = []
    for item in host.layers():
        unknown = sorted(set(item.layer.categories) - known)
        if unknown:
            logger.warning(
                "plugin layer skipped",
                extra={
                    "fields": {"plugin": item.plugin_id, "layer": item.layer.id, "unknown": unknown}
                },
            )
            continue
        layers.append(
            LayerOut(
                plugin=item.plugin_id,
                id=f"{item.plugin_id}/{item.layer.id}",
                title=item.layer.title,
                description=item.layer.description,
                categories=list(item.layer.categories),
                severities=list(item.layer.severities),
            )
        )
    return envelope(layers)
