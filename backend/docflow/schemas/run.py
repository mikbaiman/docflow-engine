"""Run state: per batch item, per node execution status and produced artifacts."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from docflow.schemas.pipeline import PipelineSpec


class NodeStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    CACHED = "cached"
    SKIPPED = "skipped"  # an upstream node failed
    FAILED = "failed"
    # Reserved for human-in-the-loop nodes (e.g. a web pixel labeller) in a future phase.
    WAITING = "waiting"


class RunStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"  # at least one item failed


class ArtifactRef(BaseModel):
    id: str
    port_type: str
    media_type: str


class NodeRunState(BaseModel):
    status: NodeStatus = NodeStatus.PENDING
    outputs: dict[str, ArtifactRef] = Field(default_factory=dict)
    error: str | None = None
    duration_ms: float | None = None


class ItemRunState(BaseModel):
    item_id: str
    filename: str
    nodes: dict[str, NodeRunState] = Field(default_factory=dict)


class NodeSummary(BaseModel):
    status: NodeStatus
    done: int = 0
    total: int = 0
    failed: int = 0


class Run(BaseModel):
    id: str
    batch_id: str
    status: RunStatus = RunStatus.QUEUED
    created_at: datetime
    finished_at: datetime | None = None
    pipeline: PipelineSpec
    order: list[str] = Field(default_factory=list)
    items: list[ItemRunState] = Field(default_factory=list)
    error: str | None = None

    def summary(self) -> dict[str, NodeSummary]:
        out: dict[str, NodeSummary] = {}
        for node_id in self.order:
            states = [item.nodes[node_id] for item in self.items if node_id in item.nodes]
            finished = {NodeStatus.DONE, NodeStatus.CACHED}
            done = sum(s.status in finished for s in states)
            failed = sum(s.status in {NodeStatus.FAILED, NodeStatus.SKIPPED} for s in states)
            if any(s.status == NodeStatus.RUNNING for s in states):
                status = NodeStatus.RUNNING
            elif failed:
                status = NodeStatus.FAILED
            elif states and done == len(states):
                all_cached = all(s.status == NodeStatus.CACHED for s in states)
                status = NodeStatus.CACHED if all_cached else NodeStatus.DONE
            elif done:
                status = NodeStatus.RUNNING
            else:
                status = NodeStatus.PENDING
            out[node_id] = NodeSummary(status=status, done=done, total=len(states), failed=failed)
        return out


class RunView(Run):
    """Run plus a per-node aggregate (what the canvas badges display)."""

    node_summary: dict[str, NodeSummary] = Field(default_factory=dict)


class RunRequest(BaseModel):
    pipeline: PipelineSpec
    batch_id: str
