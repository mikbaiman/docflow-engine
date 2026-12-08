from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from docflow.api.deps import Services, get_services
from docflow.core.graph import PipelineValidationError
from docflow.core.runs import BatchNotFoundError
from docflow.schemas.run import RunRequest, RunView

router = APIRouter(prefix="/runs", tags=["runs"])
ServicesDep = Annotated[Services, Depends(get_services)]


@router.post("", response_model=RunView, status_code=status.HTTP_202_ACCEPTED)
def start_run(request: RunRequest, services: ServicesDep) -> RunView:
    """Validate the pipeline and execute it in the background over every batch item."""
    try:
        return services.runs.submit(request.pipeline, request.batch_id)
    except PipelineValidationError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            {"message": "Pipeline is invalid", "issues": [i.model_dump() for i in exc.issues]},
        ) from exc
    except BatchNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Batch not found") from exc


@router.get("/{run_id}", response_model=RunView)
def get_run(run_id: str, services: ServicesDep) -> RunView:
    run = services.runs.get(run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Run not found")
    return run
