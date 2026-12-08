"""Executes a compiled pipeline for one batch item, with content-addressed step caching and
human-in-the-loop checkpoints.

``run_item`` is *resumable*: it accepts the item's previous node states and only (re)computes
nodes that are not finished yet. When it reaches an interactive node without user input, the
node is parked in ``AWAITING_USER_INPUT`` and its downstream nodes stay ``PENDING``; nodes on
independent branches are executed normally. Calling ``run_item`` again with ``user_inputs``
for that node resumes the branch.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from collections.abc import Callable, Mapping
from typing import Any

from docflow.core.graph import CompiledPipeline
from docflow.core.processor import BaseProcessor, ProcessContext, SourceItem
from docflow.core.registry import PluginRegistry
from docflow.schemas.run import ArtifactRef, InteractionRequest, NodeRunState, NodeStatus
from docflow.storage.base import ArtifactStore

logger = logging.getLogger(__name__)

NodeUpdate = Callable[[str, NodeRunState], None]

FINISHED = frozenset({NodeStatus.DONE, NodeStatus.CACHED})
TERMINAL = FINISHED | {NodeStatus.FAILED, NodeStatus.SKIPPED}


def cache_key(
    plugin_id: str,
    version: str,
    config: dict[str, Any],
    inputs: dict[str, str],
    source_artifact: str | None,
    source_name: str | None = None,
) -> str:
    """Deterministic key over everything that can influence a step's outputs.

    ``source_name`` (the document's filename) is part of the key because plugins may embed
    it in their outputs (bundle folder names, JSON ``source`` fields).
    """
    payload = json.dumps(
        {
            "plugin": plugin_id,
            "version": version,
            "config": config,
            "inputs": inputs,
            "source": source_artifact,
            "source_name": source_name,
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
        states: Mapping[str, NodeRunState] | None = None,
        user_inputs: Mapping[str, dict[str, Any]] | None = None,
        on_update: NodeUpdate | None = None,
    ) -> dict[str, NodeRunState]:
        """Run (or resume) every node, in topological order, for a single batch item.

        ``states``: previous node states of this item (finished nodes are kept as-is).
        ``user_inputs``: ``{node_id: {response_port: value}}`` for paused interactive nodes.
        """
        notify = on_update or (lambda _node, _state: None)
        user_inputs = user_inputs or {}
        current: dict[str, NodeRunState] = dict(states or {})
        values: dict[str, Any] = {}  # artifact id -> decoded value (per-call memo)

        def load(ref: ArtifactRef) -> Any:
            if ref.id not in values:
                values[ref.id] = self.store.get_value(ref.id)
            return values[ref.id]

        def set_state(node_id: str, state: NodeRunState) -> None:
            current[node_id] = state
            notify(node_id, state)

        for node_id in compiled.order:
            previous = current.get(node_id)
            if previous is not None and previous.status in TERMINAL:
                continue
            if (
                previous is not None
                and previous.status == NodeStatus.AWAITING_USER_INPUT
                and node_id not in user_inputs
            ):
                continue  # still waiting for this node's user

            proc = self.registry.get(compiled.plugin_of(node_id))
            config = compiled.configs[node_id]
            wiring = compiled.incoming.get(node_id, {})
            upstream = [current.get(src, NodeRunState()) for src, _ in wiring.values()]

            if any(s.status in (NodeStatus.FAILED, NodeStatus.SKIPPED) for s in upstream):
                set_state(
                    node_id,
                    NodeRunState(
                        status=NodeStatus.SKIPPED, error="Skipped: an upstream step failed."
                    ),
                )
                continue
            if not all(s.status in FINISHED for s in upstream):
                # Blocked behind a paused interactive node: leave pending, keep going with
                # independent branches.
                if previous is None:
                    set_state(node_id, NodeRunState(status=NodeStatus.PENDING))
                continue

            input_refs = {
                port: current[src].outputs[src_port] for port, (src, src_port) in wiring.items()
            }
            key = cache_key(
                proc.id,
                proc.version,
                config.model_dump(mode="json"),
                {port: ref.id for port, ref in input_refs.items()},
                item.artifact_id if not proc.inputs else None,
                item.filename,
            )
            if proc.cacheable and (cached := self.store.cache_get(key)) is not None:
                set_state(node_id, NodeRunState(status=NodeStatus.CACHED, outputs=cached))
                continue

            set_state(node_id, NodeRunState(status=NodeStatus.RUNNING))
            started = time.perf_counter()
            try:
                proc.ensure_setup()
                context = ProcessContext(
                    run_id=run_id,
                    node_id=node_id,
                    item_id=item.item_id,
                    work_dir=self.store.scratch_dir(run_id, item.item_id, node_id),
                    source=item,
                    user_input=user_inputs.get(node_id),
                    logger=logging.getLogger(f"docflow.plugin.{proc.id}"),
                )
                inputs = {port: load(ref) for port, ref in input_refs.items()}

                if (
                    proc.interactive
                    and context.user_input is None
                    and proc.needs_input(inputs, config)
                ):
                    set_state(node_id, self._pause(proc, inputs, config, context))
                    continue

                result = proc.process(inputs, config, context)
                outputs = self._store_outputs(proc, result)
                for port, ref in outputs.items():
                    values[ref.id] = result[port]
                if proc.cacheable:
                    self.store.cache_put(key, outputs)
                set_state(
                    node_id,
                    NodeRunState(
                        status=NodeStatus.DONE,
                        outputs=outputs,
                        duration_ms=round((time.perf_counter() - started) * 1000, 2),
                    ),
                )
            except Exception as exc:
                logger.exception("node %s (%s) failed on item %s", node_id, proc.id, item.item_id)
                set_state(
                    node_id,
                    NodeRunState(
                        status=NodeStatus.FAILED,
                        error=f"{type(exc).__name__}: {exc}",
                        duration_ms=round((time.perf_counter() - started) * 1000, 2),
                    ),
                )
        return current

    # ------------------------------------------------------------------ internals
    def _pause(
        self,
        proc: BaseProcessor,
        inputs: dict[str, Any],
        config: Any,
        context: ProcessContext,
    ) -> NodeRunState:
        payload_values = proc.prepare_interaction(inputs, config, context)
        payload: dict[str, ArtifactRef] = {}
        for port in proc.editor_ports:
            if port.name in payload_values and payload_values[port.name] is not None:
                payload[port.name] = self.store.put_value(payload_values[port.name], port.type)
            elif not port.optional:
                raise ValueError(f"{proc.id}.prepare_interaction() did not return {port.name!r}")
        return NodeRunState(
            status=NodeStatus.AWAITING_USER_INPUT,
            interaction=InteractionRequest(
                kind=proc.interaction_kind,
                payload=payload,
                response_ports=[p.name for p in proc.response_ports],
                params=proc.interaction_params(config),
            ),
        )

    def _store_outputs(self, proc: BaseProcessor, result: Any) -> dict[str, ArtifactRef]:
        if not isinstance(result, dict):
            raise TypeError(f"{proc.id}.process() must return a dict, got {type(result).__name__}")
        outputs: dict[str, ArtifactRef] = {}
        for port in proc.outputs:
            if port.name not in result or result[port.name] is None:
                if port.optional:
                    continue
                raise ValueError(f"{proc.id}.process() did not return output {port.name!r}")
            outputs[port.name] = self.store.put_value(result[port.name], port.type)
        unknown = set(result) - {p.name for p in proc.outputs}
        if unknown:
            raise ValueError(f"{proc.id}.process() returned undeclared outputs {sorted(unknown)}")
        return outputs
