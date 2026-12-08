"""Asynchronous run orchestration: worker pool, progress state, and human-in-the-loop resume."""

from __future__ import annotations

import logging
import threading
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any

from docflow.core.batches import BatchService, UploadedFile
from docflow.core.executor import PipelineExecutor
from docflow.core.graph import CompiledPipeline, compile_pipeline
from docflow.core.ports import get_port_type
from docflow.core.processor import BatchFetchContext, SourceItem
from docflow.core.registry import PluginRegistry
from docflow.schemas.pipeline import PipelineSpec
from docflow.schemas.run import (
    ItemRunState,
    NodeRunState,
    NodeStatus,
    Run,
    RunStatus,
    RunView,
)
from docflow.storage.base import ArtifactStore

logger = logging.getLogger(__name__)


class BatchNotFoundError(KeyError):
    pass


class BatchRequiredError(ValueError):
    pass


class RunNotFoundError(KeyError):
    pass


class InteractionError(ValueError):
    """Invalid human-in-the-loop submission (node not paused, missing fields...)."""


class RunManager:
    def __init__(
        self,
        registry: PluginRegistry,
        store: ArtifactStore,
        batches: BatchService,
        max_workers: int = 2,
    ) -> None:
        self.registry = registry
        self.store = store
        self.batches = batches
        self.executor = PipelineExecutor(registry, store)
        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="docflow-run")
        self._runs: dict[str, Run] = {}
        self._compiled: dict[str, CompiledPipeline] = {}
        self._jobs: dict[str, list[Future]] = {}
        self._active: dict[str, int] = {}  # run id -> number of jobs in flight
        self._item_locks: dict[tuple[str, str], threading.Lock] = {}
        self._lock = threading.RLock()

    # ---------------------------------------------------------------- public API
    def submit(self, pipeline: PipelineSpec, batch_id: str | None) -> RunView:
        """Validate and enqueue a run.

        Raises ``PipelineValidationError``, ``BatchNotFoundError`` or ``BatchRequiredError``.
        """
        compiled = compile_pipeline(pipeline, self.registry)
        items: list[ItemRunState] = []
        if compiled.batch_provider is None:
            if not batch_id:
                raise BatchRequiredError("Upload images (a batch) or add a batch source node.")
            batch = self.batches.get(batch_id)
            if batch is None:
                raise BatchNotFoundError(batch_id)
            items = [
                ItemRunState(
                    item_id=item.id,
                    filename=item.filename,
                    nodes={n: NodeRunState() for n in compiled.order},
                )
                for item in batch.items
            ]
        run = Run(
            id=uuid.uuid4().hex,
            batch_id=None if compiled.batch_provider else batch_id,
            created_at=datetime.now(UTC),
            pipeline=pipeline,
            order=compiled.order,
            items=items,
        )
        with self._lock:
            self._runs[run.id] = run
            self._compiled[run.id] = compiled
            self._active[run.id] = 1
            view = self._view(run)
        self._track(run.id, self._pool.submit(self._execute, run.id))
        return view

    def resume(
        self, run_id: str, item_id: str, node_id: str, user_input: dict[str, Any]
    ) -> RunView:
        """Submit the user's input for a paused interactive node and resume that branch."""
        with self._lock:
            run = self._load(run_id)
            idx = next((i for i, it in enumerate(run.items) if it.item_id == item_id), None)
            if idx is None:
                raise InteractionError(f"unknown item {item_id!r}")
            state = run.items[idx].nodes.get(node_id)
            if state is None or state.status != NodeStatus.AWAITING_USER_INPUT:
                raise InteractionError(f"node {node_id!r} is not awaiting user input")
            proc = self.registry.get(self._compiled_for(run).plugin_of(node_id))
            missing = [
                p.name for p in proc.response_ports if not p.optional and p.name not in user_input
            ]
            if missing:
                raise InteractionError(f"missing response field(s): {', '.join(missing)}")
            user_input = self._decode_response(proc, user_input)
            # Claim the node immediately so a double submit is rejected.
            run.items[idx].nodes[node_id] = state.model_copy(update={"status": NodeStatus.RUNNING})
            run.status = RunStatus.RUNNING
            run.finished_at = None
            self._active[run_id] = self._active.get(run_id, 0) + 1
            previous = state
            view = self._view(run)
        future = self._pool.submit(self._resume, run_id, idx, node_id, previous, user_input)
        self._track(run_id, future)
        return view

    @staticmethod
    def _decode_response(proc, user_input: dict[str, Any]) -> dict[str, Any]:
        """Raw bytes (e.g. an uploaded PNG) are decoded with the response port's codec."""
        ports = {p.name: p for p in proc.response_ports}
        unknown = set(user_input) - set(ports)
        if unknown:
            raise InteractionError(f"unexpected response field(s): {', '.join(sorted(unknown))}")
        decoded = {}
        for name, value in user_input.items():
            if isinstance(value, bytes | bytearray):
                try:
                    value = get_port_type(ports[name].type).codec.decode(bytes(value))
                except Exception as exc:
                    raise InteractionError(f"cannot decode field {name!r}: {exc}") from exc
            decoded[name] = value
        return decoded

    def get(self, run_id: str) -> RunView | None:
        with self._lock:
            run = self._runs.get(run_id)
            if run is not None:
                return self._view(run)
        raw = self.store.load_document("runs", run_id)
        return self._view(Run.model_validate_json(raw)) if raw else None

    def wait(self, run_id: str, timeout: float | None = None) -> RunView | None:
        """Wait for every job of a run submitted so far (tests, CLI)."""
        while True:
            with self._lock:
                pending = [f for f in self._jobs.get(run_id, []) if not f.done()]
            if not pending:
                return self.get(run_id)
            for future in pending:
                future.result(timeout=timeout)

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)

    # ---------------------------------------------------------------- internals
    @staticmethod
    def _view(run: Run) -> RunView:
        return RunView(**run.model_dump(), node_summary=run.summary())

    def _track(self, run_id: str, future: Future) -> None:
        with self._lock:
            self._jobs.setdefault(run_id, []).append(future)

    def _load(self, run_id: str) -> Run:
        """In-memory run, or one persisted by a previous server process."""
        run = self._runs.get(run_id)
        if run is None:
            raw = self.store.load_document("runs", run_id)
            if raw is None:
                raise RunNotFoundError(run_id)
            run = Run.model_validate_json(raw)
            self._runs[run_id] = run
        return run

    def _compiled_for(self, run: Run) -> CompiledPipeline:
        if run.id not in self._compiled:
            self._compiled[run.id] = compile_pipeline(run.pipeline, self.registry)
        return self._compiled[run.id]

    def _source_items(self, run: Run) -> dict[str, SourceItem]:
        batch = self.batches.get(run.batch_id) if run.batch_id else None
        if batch is None:
            raise BatchNotFoundError(run.batch_id or "<none>")
        return {s.item_id: s for s in self.batches.source_items(batch)}

    def _item_lock(self, run_id: str, item_id: str) -> threading.Lock:
        with self._lock:
            return self._item_locks.setdefault((run_id, item_id), threading.Lock())

    def _run_item(
        self,
        run: Run,
        idx: int,
        source: SourceItem,
        overrides: dict[str, NodeRunState] | None = None,
        **kwargs: Any,
    ) -> None:
        def on_update(node_id: str, state: NodeRunState) -> None:
            with self._lock:
                run.items[idx].nodes[node_id] = state

        with self._item_lock(run.id, source.item_id):
            with self._lock:
                states = dict(run.items[idx].nodes) | (overrides or {})
            self.executor.run_item(
                self._compiled_for(run),
                source,
                run_id=run.id,
                states=states,
                on_update=on_update,
                **kwargs,
            )

    def _fetch_provider_batch(self, run: Run) -> None:
        compiled = self._compiled_for(run)
        node_id = compiled.batch_provider
        assert node_id is not None
        proc = self.registry.get(compiled.plugin_of(node_id))
        proc.ensure_setup()
        files = proc.fetch_batch(
            compiled.configs[node_id],
            BatchFetchContext(
                run_id=run.id,
                work_dir=self.store.scratch_dir(run.id, "_batch"),
                max_file_bytes=self.batches.max_file_bytes,
                logger=logging.getLogger(f"docflow.plugin.{proc.id}"),
            ),
        )
        if not files:
            raise ValueError(f"{proc.name} returned no images")
        batch = self.batches.create([UploadedFile(f.filename, f.data) for f in files])
        with self._lock:
            run.batch_id = batch.id
            run.items = [
                ItemRunState(
                    item_id=item.id,
                    filename=item.filename,
                    nodes={n: NodeRunState() for n in compiled.order},
                )
                for item in batch.items
            ]

    def _execute(self, run_id: str) -> None:
        with self._lock:
            run = self._runs[run_id]
            run.status = RunStatus.RUNNING
        try:
            if run.batch_id is None:
                self._fetch_provider_batch(run)
            sources = self._source_items(run)
            for idx, item in enumerate(list(run.items)):
                self._run_item(run, idx, sources[item.item_id])
        except Exception as exc:  # engine/provider error - never leave a run stuck
            logger.exception("run %s crashed", run_id)
            with self._lock:
                run.error = f"{type(exc).__name__}: {exc}"
        finally:
            self._job_finished(run)

    def _resume(
        self,
        run_id: str,
        idx: int,
        node_id: str,
        previous: NodeRunState,
        user_input: dict[str, Any],
    ) -> None:
        with self._lock:
            run = self._runs[run_id]
        try:
            source = self._source_items(run)[run.items[idx].item_id]
            # The shared state keeps the node claimed (RUNNING) so double submits are rejected;
            # only the executor's private copy sees the paused state it resumes from.
            self._run_item(
                run, idx, source, overrides={node_id: previous}, user_inputs={node_id: user_input}
            )
        except Exception as exc:
            logger.exception("resume of %s/%s failed", run_id, node_id)
            with self._lock:
                run.items[idx].nodes[node_id] = NodeRunState(
                    status=NodeStatus.FAILED, error=f"{type(exc).__name__}: {exc}"
                )
        finally:
            self._job_finished(run)

    def _job_finished(self, run: Run) -> None:
        with self._lock:
            self._active[run.id] = max(0, self._active.get(run.id, 1) - 1)
            states = [s for item in run.items for s in item.nodes.values()]
            if self._active[run.id] > 0:
                run.status = RunStatus.RUNNING
            elif run.error:
                run.status = RunStatus.FAILED
            elif any(s.status == NodeStatus.AWAITING_USER_INPUT for s in states):
                run.status = RunStatus.AWAITING_INPUT
            elif any(s.status in (NodeStatus.FAILED, NodeStatus.SKIPPED) for s in states):
                run.status = RunStatus.FAILED
            else:
                run.status = RunStatus.COMPLETED
            terminal = run.status in (RunStatus.COMPLETED, RunStatus.FAILED)
            run.finished_at = datetime.now(UTC) if terminal else None
            payload = run.model_dump_json()
        self.store.save_document("runs", run.id, payload)
