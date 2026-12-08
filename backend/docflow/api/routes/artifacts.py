from __future__ import annotations

import io
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse, Response
from PIL import Image

from docflow.api.deps import Services, get_services
from docflow.core.imaging import open_first_frame, to_standard_mode
from docflow.core.ports import get_port_type
from docflow.storage.base import ArtifactNotFoundError

router = APIRouter(prefix="/artifacts", tags=["artifacts"])
ServicesDep = Annotated[Services, Depends(get_services)]

_IMMUTABLE = {"Cache-Control": "public, max-age=31536000, immutable"}


@router.get("/{artifact_id}")
def get_artifact(artifact_id: str, services: ServicesDep) -> FileResponse:
    """Raw artifact bytes (artifacts are content-addressed and therefore immutable)."""
    try:
        ref = services.store.get_ref(artifact_id)
        path = services.store.local_path(artifact_id)
    except ArtifactNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Artifact not found") from None
    return FileResponse(path, media_type=ref.media_type, headers=_IMMUTABLE)


@router.get("/{artifact_id}/preview")
def preview_artifact(
    artifact_id: str,
    services: ServicesDep,
    size: Annotated[int, Query(ge=16, le=4096)] = 512,
) -> Response:
    """Browser-friendly PNG rendition of an image artifact, downscaled to ``size`` px."""
    try:
        ref = services.store.get_ref(artifact_id)
    except ArtifactNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Artifact not found") from None
    port_type = get_port_type(ref.port_type)
    if not port_type.previewable:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Artifact has no image preview")

    cache_dir = services.store.scratch_dir("previews")
    cached = cache_dir / f"{artifact_id}_{size}.png"
    if not cached.exists():
        if port_type.preview is not None:
            frame = port_type.preview(services.store.get_value(artifact_id))
        else:
            frame = open_first_frame(services.store.local_path(artifact_id), exif=False)
        frame = to_standard_mode(frame)
        if frame.mode == "1":
            frame = frame.convert("L")  # smooth downscaling instead of nearest-neighbour
        frame.thumbnail((size, size), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        frame.save(buf, format="PNG")
        cached.write_bytes(buf.getvalue())
    return FileResponse(cached, media_type="image/png", headers=_IMMUTABLE)
