from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from docflow.api.deps import Services, get_services
from docflow.core.graph import validate_pipeline
from docflow.schemas.pipeline import PipelineSpec, ValidationResult

router = APIRouter(prefix="/pipelines", tags=["pipelines"])
ServicesDep = Annotated[Services, Depends(get_services)]


@router.post("/validate", response_model=ValidationResult)
def validate(pipeline: PipelineSpec, services: ServicesDep) -> ValidationResult:
    """Check plugins, configs, port types, required inputs and acyclicity."""
    return validate_pipeline(pipeline, services.registry)
