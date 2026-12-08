"""Executes a compiled pipeline for one batch item, with content-addressed step caching."""

from __future__ import annotations

import hashlib
import json
import logging
import time
from collections.abc import Callable
from typing import Any

from docflow.core.graph import CompiledPipeline
from docflow.core.processor import ProcessContext, SourceItem
from docflow.core.registry import PluginRegistry
from docflow.schemas.run import ArtifactRef, NodeRunState, NodeStatus
from docflow.storage.base import ArtifactStore

logger = logging.getLogger(__name__)

NodeUpdate = Callable[[str, NodeRunState], None]


def cache_key(
    plugin_id: str,
    version: str,
    config: dict[str, Any],
    inputs: dict[str, str],
    source_artifact: str | None,
) -> str:
    """Deterministic key over everything that can influence a step's outputs."""
    payload = json.dumps(
        {
            "plugin": plugin_id,
            "version": version,
            "config": config,
            "inputs": inputs,
            "source": source_artifact,
        },
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(payload.encode()).hexdigest()


class PipelineExecutor:
    def __init__(self, registry: PluginRegistry, store: ArtifactStore) -> None:
        self.registry = registry
        self.store = store

    def run_item(
        self,
        compiled: CompiledPipeline,
        item: SourceItem,
        *,
        run_id: str,
        on_update: NodeUpdate | None = None,
    ) -> dict[str, NodeRunState]:
        """Run every node (in topological order) for a single batch item."""
        notify = on_update or (lambda _node, _state: None)
        states: dict[str, NodeRunState] = {}
        values: dict[str, Any] = {}  # artifact id -> decoded value (per-item memo)

        def load(ref: ArtifactRef) -> Any:
            if ref.id not in values:
                values[ref.id] = self.store.get_value(ref.id)
            return values[ref.id]

        for node_id in compiled.order:
            proc = self.registry.get(compiled.plugin_of(node_id))
            config = compiled.configs[node_id]
            wiring = compiled.incoming.get(node_id, {})

            upstream = [states[src] for src, _ in wiring.values()]
            if any(s.status not in (NodeStatus.DONE, NodeStatus.CACHED) for s in upstream):
                states[node_id] = NodeRunState(
                    status=NodeStatus.SKIPPED, error="Skipped: an upstream step failed."
                )
                notify(node_id, states[node_id])
                continue

            input_refs = {
                port: states[src].outputs[src_port] for port, (src, src_port) in wiring.items()
            }
            key = cache_key(
                proc.id,
                proc.version,
                config.model_dump(mode="json"),
                {port: ref.id for port, ref in input_refs.items()},
                item.artifact_id if not proc.inputs else None,
            )

            if proc.cacheable and (cached := self.store.cache_get(key)) is not None:
                states[node_id] = NodeRunState(status=NodeStatus.CACHED, outputs=cached)
                notify(node_id, states[node_id])
                continue

            states[node_id] = NodeRunState(status=NodeStatus.RUNNING)
            notify(node_id, states[node_id])
            started = time.perf_counter()
            try:
                proc.ensure_setup()
                context = ProcessContext(
                    run_id=run_id,
                    node_id=node_id,
                    item_id=item.item_id,
                    work_dir=self.store.scratch_dir(run_id, item.item_id, node_id),
                    source=item,
                    logger=logging.getLogger(f"docflow.plugin.{proc.id}"),
                )
                inputs = {port: load(ref) for port, ref in input_refs.items()}
                result = proc.process(inputs, config, context)
                outputs = self._store_outputs(proc, result)
                for port, ref in outputs.items():
                    values[ref.id] = result[port]
                if proc.cacheable:
                    self.store.cache_put(key, outputs)
                states[node_id] = NodeRunState(
                    status=NodeStatus.DONE,
                    outputs=outputs,
                    duration_ms=round((time.perf_counter() - started) * 1000, 2),
                )
            except Exception as exc:
                logger.exception("node %s (%s) failed on item %s", node_id, proc.id, item.item_id)
                states[node_id] = NodeRunState(
                    status=NodeStatus.FAILED,
                    error=f"{type(exc).__name__}: {exc}",
                    duration_ms=round((time.perf_counter() - started) * 1000, 2),
                )
            notify(node_id, states[node_id])
        return states

    def _store_outputs(self, proc, result: Any) -> dict[str, ArtifactRef]:
        if not isinstance(result, dict):
            raise TypeError(f"{proc.id}.process() must return a dict, got {type(result).__name__}")
        outputs: dict[str, ArtifactRef] = {}
        for port in proc.outputs:
            if port.name not in result:
                if port.optional:
                    continue
                raise ValueError(f"{proc.id}.process() did not return output {port.name!r}")
            outputs[port.name] = self.store.put_value(result[port.name], port.type)
        unknown = set(result) - {p.name for p in proc.outputs}
        if unknown:
            raise ValueError(f"{proc.id}.process() returned undeclared outputs {sorted(unknown)}")
        return outputs
