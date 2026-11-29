"""HTTP entry point. Contract: monedasegura-infra/docs/api/scoring-api.yaml."""

from fastapi import APIRouter, Depends, FastAPI

from app.auth import require_service_token
from app.problems import install_handlers
from app.schemas import Health

app = FastAPI(title="MonedaSegura scoring-api", version="1.0.0")
install_handlers(app)

# Every route except /health goes on this router, so it requires X-Service-Token.
protected = APIRouter(dependencies=[Depends(require_service_token)])


@app.get("/health", response_model=Health, tags=["health"])
def health() -> Health:
    # No model is trained yet, so the service is up but cannot score.
    return Health(status="DEGRADED", active_model=None)


# Last line: include_router copies the routes, so routes added to `protected` must come above it.
app.include_router(protected)
