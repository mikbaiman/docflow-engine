"""Pipeline (DAG) definition exchanged between the UI and the engine."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class NodeSpec(BaseModel):
    id: str = Field(min_length=1)
    plugin: str = Field(min_length=1, description="Plugin id, e.g. 'binarization'.")
    config: dict[str, Any] = Field(default_factory=dict)
    # Free-form UI state (position, label...). Ignored by the engine, round-tripped as-is.
    ui: dict[str, Any] = Field(default_factory=dict)


class EdgeSpec(BaseModel):
    source: str
    source_port: str
    target: str
    target_port: str


class PipelineSpec(BaseModel):
    name: str = "Untitled pipeline"
    nodes: list[NodeSpec] = Field(default_factory=list)
    edges: list[EdgeSpec] = Field(default_factory=list)


class ValidationIssue(BaseModel):
    message: str
    node_id: str | None = None
    edge_index: int | None = None
    field: str | None = None


class ValidationResult(BaseModel):
    valid: bool
    issues: list[ValidationIssue] = Field(default_factory=list)
    order: list[str] = Field(default_factory=list, description="Topological execution order.")
