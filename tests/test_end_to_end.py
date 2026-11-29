import pytest
from factories import make_training_rows
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.main import app
from app.serving import ModelRegistry
from app.storage import get_store

TOKEN = "test-token"
HEADERS = {"X-Service-Token": TOKEN}

client = TestClient(app)


@pytest.fixture
def api(model_store):
    app.state.registry = ModelRegistry()
    app.dependency_overrides[get_settings] = lambda: Settings(scoring_service_token=TOKEN)
    app.dependency_overrides[get_store] = lambda: model_store
    yield model_store
    app.dependency_overrides.pop(get_settings, None)
    app.dependency_overrides.pop(get_store, None)
    app.state.registry = ModelRegistry()


def assert_problem(response, status: int) -> None:
    assert response.status_code == status
    assert response.headers["content-type"].startswith("application/problem+json")


def activate(version: str, artifact_uri: str, sha256: str):
    body = {"version": version, "artifactUri": artifact_uri, "sha256": sha256}
    return client.put("/active-model", json=body, headers=HEADERS)


def test_train_activate_score_lifecycle(api, score_request):
    rows = [row.model_dump(by_alias=True) for row in make_training_rows(2000)]

    # 1. No model yet: degraded health, and /score refuses so callers fall back to rules.
    assert client.get("/health").json() == {"status": "DEGRADED", "activeModel": None}
    assert_problem(client.post("/score", json=score_request, headers=HEADERS), 503)

    # 2. Training stores a candidate but never activates it.
    response = client.post(
        "/retrain", json={"version": "v1", "trigger": "MANUAL", "rows": rows}, headers=HEADERS
    )
    assert response.status_code == 201
    v1 = response.json()
    assert client.get("/health").json() == {"status": "DEGRADED", "activeModel": None}

    # 3. Activating v1 with its own URI and hash brings the service up.
    response = activate("v1", v1["artifactUri"], v1["sha256"])
    assert response.status_code == 200
    assert response.json()["version"] == "v1"
    assert client.get("/health").json() == {"status": "UP", "activeModel": "v1"}

    # 4. /score now answers with v1.
    response = client.post("/score", json=score_request, headers=HEADERS)
    assert response.status_code == 200
    scored = response.json()
    assert scored["modelVersion"] == "v1"
    assert scored["transactionId"] == score_request["transactionId"]
    assert 0 <= scored["score"] <= 1

    # 5. A second version replaces v1; v1 stays readable in the store.
    body = {"version": "v2", "trigger": "MANUAL", "rows": rows, "randomSeed": 7}
    response = client.post("/retrain", json=body, headers=HEADERS)
    assert response.status_code == 201
    v2 = response.json()
    assert activate("v2", v2["artifactUri"], v2["sha256"]).status_code == 200
    response = client.post("/score", json=score_request, headers=HEADERS)
    assert response.json()["modelVersion"] == "v2"
    response = client.get("/models/v1", headers=HEADERS)
    assert response.status_code == 200
    assert response.json()["version"] == "v1"

    # 6. A wrong hash is rejected and v2 keeps serving.
    assert_problem(activate("v1", v1["artifactUri"], "0" * 64), 422)
    assert client.get("/active-model", headers=HEADERS).json()["version"] == "v2"
    assert client.get("/health").json() == {"status": "UP", "activeModel": "v2"}
