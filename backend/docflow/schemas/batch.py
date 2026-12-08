"""Uploaded batches of input images."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class BatchItem(BaseModel):
    id: str
    filename: str
    artifact_id: str
    width: int
    height: int
    mode: str


class Batch(BaseModel):
    id: str
    created_at: datetime
    items: list[BatchItem]
