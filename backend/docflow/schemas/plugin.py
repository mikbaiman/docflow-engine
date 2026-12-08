"""Plugin manifests: the self-description each processor publishes to the UI."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class PortSchema(BaseModel):
    name: str
    type: str
    label: str
    description: str = ""
    optional: bool = False


class PortTypeSchema(BaseModel):
    id: str
    label: str
    color: str
    description: str = ""
    parent: str | None = None
    media_type: str
    previewable: bool = False


class PluginManifest(BaseModel):
    id: str
    name: str
    category: str
    description: str
    version: str
    icon: str
    inputs: list[PortSchema]
    outputs: list[PortSchema]
    config_schema: dict[str, Any]
    execution_mode: str
    interactive: bool = False
    interaction_kind: str | None = None
    provides_batch: bool = False
    source: str


class PluginLoadError(BaseModel):
    source: str
    error: str


class PluginCatalog(BaseModel):
    plugins: list[PluginManifest]
    port_types: list[PortTypeSchema]
    errors: list[PluginLoadError]
