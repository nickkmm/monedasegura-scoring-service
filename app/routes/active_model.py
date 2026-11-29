"""PUT/GET /active-model: which model version the service serves."""

from fastapi import APIRouter, Depends

from app.problems import ProblemError
from app.schemas import ActiveModel, SetActiveModelRequest
from app.serving import ModelRegistry, get_registry
from app.storage import ModelStore, get_store

router = APIRouter(tags=["model"])


@router.put("/active-model", response_model=ActiveModel, operation_id="setActiveModel")
def set_active_model(
    body: SetActiveModelRequest,
    store: ModelStore = Depends(get_store),  # noqa: B008 - FastAPI dependency
    registry: ModelRegistry = Depends(get_registry),  # noqa: B008 - FastAPI dependency
) -> ActiveModel:
    loaded = registry.activate(body.version, body.artifact_uri, body.sha256, store)
    return ActiveModel(version=loaded.version, loaded_at=loaded.loaded_at)


@router.get("/active-model", response_model=ActiveModel, operation_id="getActiveModel")
def get_active_model(
    registry: ModelRegistry = Depends(get_registry),  # noqa: B008 - FastAPI dependency
) -> ActiveModel:
    current = registry.current
    if current is None:
        raise ProblemError(404, "Not Found", "No model loaded")
    return ActiveModel(version=current.version, loaded_at=current.loaded_at)
