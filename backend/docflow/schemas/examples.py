"""Bundled example workflows and sample images."""

from __future__ import annotations

from pydantic import BaseModel

from docflow.schemas.pipeline import PipelineSpec


class ExampleWorkflow(BaseModel):
    id: str
    name: str
    description: str = ""
    pipeline: PipelineSpec


class SampleImage(BaseModel):
    filename: str
    size_bytes: int


class ExampleCatalog(BaseModel):
    workflows: list[ExampleWorkflow]
    sample_images: list[SampleImage]
