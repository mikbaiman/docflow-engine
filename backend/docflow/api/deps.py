"""Service container + FastAPI dependency helpers."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Request

from docflow.config import Settings
from docflow.core.batches import BatchService
from docflow.core.examples import ExampleService
from docflow.core.registry import PluginRegistry
from docflow.core.runs import RunManager
from docflow.storage.base import ArtifactStore
from docflow.storage.local import LocalArtifactStore


@dataclass
class Services:
    settings: Settings
    store: ArtifactStore
    registry: PluginRegistry
    batches: BatchService
    runs: RunManager
    examples: ExampleService

    @classmethod
    def build(cls, settings: Settings) -> Services:
        store = LocalArtifactStore(settings.storage_dir)
        registry = PluginRegistry(settings.plugin_dirs).discover()
        batches = BatchService(store, max_file_bytes=settings.max_upload_bytes)
        runs = RunManager(registry, store, batches, max_workers=settings.max_workers)
        examples = ExampleService(settings.examples_dir, settings.resolved_samples_dir, batches)
        if settings.seed_examples:
            examples.ensure_samples()
        return cls(settings, store, registry, batches, runs, examples)


def get_services(request: Request) -> Services:
    return request.app.state.services
