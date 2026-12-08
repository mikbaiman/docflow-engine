from fastapi import APIRouter

from docflow.api.routes import artifacts, batches, pipelines, plugins, runs

api_router = APIRouter()
for module in (plugins, batches, pipelines, runs, artifacts):
    api_router.include_router(module.router)

__all__ = ["api_router"]
