from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app.main import app
from app.serving import LoadedModel, ModelRegistry

client = TestClient(app)


def test_health_reports_degraded_without_a_model():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "DEGRADED", "activeModel": None}


def test_health_reports_the_loaded_version_without_a_token():
    registry = ModelRegistry()
    registry.current = LoadedModel("v1", booster=None, loaded_at=datetime.now(UTC))
    app.state.registry = registry
    try:
        response = client.get("/health")
    finally:
        app.state.registry = ModelRegistry()

    assert response.status_code == 200
    assert response.json() == {"status": "UP", "activeModel": "v1"}
