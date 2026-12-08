from __future__ import annotations

import io
import re
import zipfile
from pathlib import PurePath
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse

from docflow.api.deps import Services, get_services
from docflow.core.graph import PipelineValidationError
from docflow.core.ports import PortType
from docflow.core.runs import (
    BatchNotFoundError,
    BatchRequiredError,
    InteractionError,
    RunNotFoundError,
)
from docflow.schemas.run import RunRequest, RunView

router = APIRouter(prefix="/runs", tags=["runs"])
ServicesDep = Annotated[Services, Depends(get_services)]


@router.post("", response_model=RunView, status_code=status.HTTP_202_ACCEPTED)
def start_run(request: RunRequest, services: ServicesDep) -> RunView:
    """Validate the pipeline and execute it in the background over every batch item.

    ``batch_id`` may be omitted when the pipeline contains a batch-providing source node
    (e.g. the IIIF importer).
    """
    try:
        return services.runs.submit(request.pipeline, request.batch_id)
    except PipelineValidationError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            {"message": "Pipeline is invalid", "issues": [i.model_dump() for i in exc.issues]},
        ) from exc
    except BatchRequiredError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    except BatchNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Batch not found") from exc


@router.get("/{run_id}", response_model=RunView)
def get_run(run_id: str, services: ServicesDep) -> RunView:
    run = services.runs.get(run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Run not found")
    return run


@router.post("/{run_id}/items/{item_id}/nodes/{node_id}/input", response_model=RunView)
async def submit_user_input(
    run_id: str, item_id: str, node_id: str, request: Request, services: ServicesDep
) -> RunView:
    """Resume a node paused in ``awaiting_user_input``.

    Send ``multipart/form-data`` with one field per response port of the node (files are
    decoded with the port type's codec, e.g. a PNG for ``PIXEL_MASK``).
    """
    limit = services.settings.max_upload_bytes
    values: dict[str, bytes] = {}
    async with request.form(max_part_size=limit) as form:
        for key, value in form.multi_items():
            data = await value.read() if hasattr(value, "read") else str(value).encode()
            if len(data) > limit:
                raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, f"{key} is too large")
            values[key] = data
    try:
        return services.runs.resume(run_id, item_id, node_id, values)
    except RunNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Run not found") from exc
    except InteractionError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc


@router.get("/{run_id}/nodes/{node_id}/download")
def download_node_outputs(run_id: str, node_id: str, services: ServicesDep) -> StreamingResponse:
    """Every output of one node, for every document of the run, as a single .zip.

    Zip outputs (e.g. Bundle Exporter bundles) are merged in rather than nested.
    """
    run = services.runs.get(run_id)
    if run is None or node_id not in run.order:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Run or node not found")
    buf = io.BytesIO()
    written = 0
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as out:
        for item in run.items:
            state = item.nodes.get(node_id)
            if state is None:
                continue
            stem = re.sub(r"[^\w.-]+", "_", PurePath(item.filename).stem)
            for port, ref in state.outputs.items():
                data = services.store.get_bytes(ref.id)
                if ref.port_type == PortType.ARCHIVE_ZIP:
                    with zipfile.ZipFile(io.BytesIO(data)) as inner:
                        for info in inner.infolist():
                            name = info.filename
                            if not name.startswith(f"{stem}/"):
                                name = f"{stem}/{name}"
                            out.writestr(name, inner.read(info))
                else:
                    ext = services.store.local_path(ref.id).suffix
                    out.writestr(f"{stem}/{port}{ext}", data)
                written += 1
    if not written:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This node has no outputs yet")
    buf.seek(0)
    filename = f"docflow_{node_id}_{run_id[:8]}.zip"
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
