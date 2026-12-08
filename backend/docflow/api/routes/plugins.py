from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from docflow.api.deps import Services, get_services
from docflow.schemas.plugin import PluginCatalog

router = APIRouter(prefix="/plugins", tags=["plugins"])
ServicesDep = Annotated[Services, Depends(get_services)]


@router.get("", response_model=PluginCatalog)
def list_plugins(services: ServicesDep) -> PluginCatalog:
    """All registered processors, their typed ports, config JSON Schemas and port types."""
    return services.registry.catalog()


@router.post("/reload", response_model=PluginCatalog)
def reload_plugins(services: ServicesDep) -> PluginCatalog:
    """Re-scan plugin directories (pick up newly dropped-in plugins without a restart)."""
    services.registry.discover()
    return services.registry.catalog()
