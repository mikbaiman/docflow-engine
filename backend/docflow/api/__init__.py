from fastapi import APIRouter

from docflow.api.routes import artifacts, batches, examples, pipelines, plugins, runs

api_router = APIRouter()
for module in (plugins, batches, pipelines, runs, artifacts, examples):
    api_router.include_router(module.router)

__all__ = ["api_router"]
