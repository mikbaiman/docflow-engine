"""Asynchronous run orchestration: queues runs on a worker pool and tracks their state."""

from __future__ import annotations

import logging
import threading
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import UTC, datetime

from docflow.core.batches import BatchService
from docflow.core.executor import PipelineExecutor
from docflow.core.graph import CompiledPipeline, compile_pipeline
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
        self._futures: dict[str, Future] = {}
        self._lock = threading.Lock()

    def submit(self, pipeline: PipelineSpec, batch_id: str) -> RunView:
        """Validate and enqueue a run.

        Raises ``PipelineValidationError`` or ``BatchNotFoundError``.
        """
        compiled = compile_pipeline(pipeline, self.registry)
        batch = self.batches.get(batch_id)
        if batch is None:
            raise BatchNotFoundError(batch_id)
        run = Run(
            id=uuid.uuid4().hex,
            batch_id=batch_id,
            created_at=datetime.now(UTC),
            pipeline=pipeline,
            order=compiled.order,
            items=[
                ItemRunState(
                    item_id=item.id,
                    filename=item.filename,
                    nodes={n: NodeRunState() for n in compiled.order},
                )
                for item in batch.items
            ],
        )
        with self._lock:
            self._runs[run.id] = run
            view = self._view(run)
        self._futures[run.id] = self._pool.submit(self._execute, run.id, compiled)
        return view

    def get(self, run_id: str) -> RunView | None:
        with self._lock:
            run = self._runs.get(run_id)
            if run is not None:
                return self._view(run)
        raw = self.store.load_document("runs", run_id)
        return self._view(Run.model_validate_json(raw)) if raw else None

    def wait(self, run_id: str, timeout: float | None = None) -> RunView | None:
        future = self._futures.get(run_id)
        if future is not None:
            future.result(timeout=timeout)
        return self.get(run_id)

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)

    # ---------------------------------------------------------------- internals
    @staticmethod
    def _view(run: Run) -> RunView:
        return RunView(**run.model_dump(), node_summary=run.summary())

    def _execute(self, run_id: str, compiled: CompiledPipeline) -> None:
        with self._lock:
            run = self._runs[run_id]
            run.status = RunStatus.RUNNING
        try:
            batch = self.batches.get(run.batch_id)
            assert batch is not None
            for idx, source in enumerate(self.batches.source_items(batch)):

                def on_update(node_id: str, state: NodeRunState, idx: int = idx) -> None:
                    with self._lock:
                        run.items[idx].nodes[node_id] = state

                self.executor.run_item(compiled, source, run_id=run_id, on_update=on_update)
            with self._lock:
                failed = any(
                    s.status in (NodeStatus.FAILED, NodeStatus.SKIPPED)
                    for item in run.items
                    for s in item.nodes.values()
                )
                run.status = RunStatus.FAILED if failed else RunStatus.COMPLETED
        except Exception as exc:  # engine bug - never leave a run stuck in RUNNING
            logger.exception("run %s crashed", run_id)
            with self._lock:
                run.status = RunStatus.FAILED
                run.error = f"{type(exc).__name__}: {exc}"
        finally:
            with self._lock:
                run.finished_at = datetime.now(UTC)
                payload = run.model_dump_json()
            self.store.save_document("runs", run_id, payload)
