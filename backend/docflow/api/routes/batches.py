from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from docflow.api.deps import Services, get_services
from docflow.core.batches import InvalidUploadError, UploadedFile
from docflow.schemas.batch import Batch

router = APIRouter(prefix="/batches", tags=["batches"])
ServicesDep = Annotated[Services, Depends(get_services)]


@router.post("", response_model=Batch, status_code=status.HTTP_201_CREATED)
def create_batch(
    services: ServicesDep, files: Annotated[list[UploadFile], File(description="Images")]
) -> Batch:
    """Upload one or more images (JPEG, PNG, TIFF, BMP, WebP) as a new batch."""
    limit = services.settings.max_upload_bytes
    uploads = []
    for f in files:
        data = f.file.read(limit + 1)
        uploads.append(UploadedFile(filename=f.filename or "image", data=data))
    try:
        return services.batches.create(uploads)
    except InvalidUploadError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc


@router.get("/{batch_id}", response_model=Batch)
def get_batch(batch_id: str, services: ServicesDep) -> Batch:
    batch = services.batches.get(batch_id)
    if batch is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Batch not found")
    return batch
