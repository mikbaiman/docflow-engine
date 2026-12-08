"""Uploading and storing batches of input images."""

from __future__ import annotations

import io
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from PIL import Image, UnidentifiedImageError

from docflow.core.ports import PortType
from docflow.core.processor import SourceItem
from docflow.schemas.batch import Batch, BatchItem
from docflow.storage.base import ArtifactStore

ALLOWED_FORMATS = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "TIFF": "image/tiff",
    "BMP": "image/bmp",
    "WEBP": "image/webp",
}
_EXTENSIONS = {"JPEG": "jpg", "PNG": "png", "TIFF": "tif", "BMP": "bmp", "WEBP": "webp"}


class InvalidUploadError(ValueError):
    pass


@dataclass(frozen=True)
class UploadedFile:
    filename: str
    data: bytes


class BatchService:
    def __init__(self, store: ArtifactStore, max_file_bytes: int) -> None:
        self.store = store
        self.max_file_bytes = max_file_bytes

    def create(self, files: list[UploadedFile]) -> Batch:
        if not files:
            raise InvalidUploadError("No files uploaded.")
        items: list[BatchItem] = []
        for f in files:
            if len(f.data) > self.max_file_bytes:
                raise InvalidUploadError(f"{f.filename}: file exceeds the upload size limit.")
            try:
                with Image.open(io.BytesIO(f.data)) as img:
                    fmt = img.format or ""
                    width, height, mode = img.width, img.height, img.mode
                    img.verify()
            except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
                raise InvalidUploadError(f"{f.filename}: not a readable image ({exc}).") from exc
            if fmt not in ALLOWED_FORMATS:
                raise InvalidUploadError(f"{f.filename}: unsupported format {fmt or 'unknown'}.")
            ref = self.store.put_bytes(
                f.data,
                port_type=PortType.IMAGE,
                media_type=ALLOWED_FORMATS[fmt],
                extension=_EXTENSIONS[fmt],
            )
            items.append(
                BatchItem(
                    id=uuid.uuid4().hex[:12],
                    filename=f.filename,
                    artifact_id=ref.id,
                    width=width,
                    height=height,
                    mode=mode,
                )
            )
        batch = Batch(id=uuid.uuid4().hex, created_at=datetime.now(UTC), items=items)
        self.store.save_document("batches", batch.id, batch.model_dump_json())
        return batch

    def get(self, batch_id: str) -> Batch | None:
        raw = self.store.load_document("batches", batch_id)
        return Batch.model_validate_json(raw) if raw else None

    def source_items(self, batch: Batch) -> list[SourceItem]:
        return [
            SourceItem(
                item_id=item.id,
                filename=item.filename,
                artifact_id=item.artifact_id,
                path=self.store.local_path(item.artifact_id),
            )
            for item in batch.items
        ]
