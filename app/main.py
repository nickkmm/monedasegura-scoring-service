"""HTTP entry point. Contract: monedasegura-infra/docs/api/scoring-api.yaml."""

from fastapi import APIRouter, Depends, FastAPI

from app.auth import require_service_token
from app.problems import install_handlers
from app.routes import active_model, models, score
from app.schemas import Health
from app.serving import ModelRegistry, get_registry

app = FastAPI(title="MonedaSegura scoring-api", version="1.0.0")
install_handlers(app)
# Created with the app, not in a lifespan, so it exists for every client; it starts empty.
app.state.registry = ModelRegistry()

# Every route except /health goes on this router, so it requires X-Service-Token.
protected = APIRouter(dependencies=[Depends(require_service_token)])
protected.include_router(active_model.router)
protected.include_router(models.router)
protected.include_router(score.router)


@app.get("/health", response_model=Health, tags=["health"], operation_id="health")
def health(
    registry: ModelRegistry = Depends(get_registry),  # noqa: B008 - FastAPI dependency
) -> Health:
    # UP only while a model is in memory; without one the service is up but cannot score.
    current = registry.current
    if current is None:
        return Health(status="DEGRADED", active_model=None)
    return Health(status="UP", active_model=current.version)


# Last line: include_router copies the routes, so routes added to `protected` must come above it.
app.include_router(protected)
