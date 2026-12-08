from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from docflow.api.deps import Services, get_services
from docflow.core.examples import SamplesUnavailableError
from docflow.schemas.batch import Batch
from docflow.schemas.examples import ExampleCatalog

router = APIRouter(prefix="/examples", tags=["examples"])
ServicesDep = Annotated[Services, Depends(get_services)]


@router.get("", response_model=ExampleCatalog)
def list_examples(services: ServicesDep) -> ExampleCatalog:
    """Ready-to-load example workflows and the available synthetic sample images."""
    return services.examples.catalog()


@router.post("/sample-batch", response_model=Batch, status_code=status.HTTP_201_CREATED)
def create_sample_batch(services: ServicesDep) -> Batch:
    """Create a batch from the bundled synthetic sample images."""
    try:
        return services.examples.sample_batch()
    except SamplesUnavailableError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
