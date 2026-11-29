import hashlib
import json
import logging
from datetime import datetime, timedelta

import pytest
from factories import make_training_rows
from fastapi.testclient import TestClient

import app.routes.models as models_route
from app.config import Settings, get_settings
from app.features import CATEGORIES, FEATURE_NAMES
from app.main import app
from app.serving import ModelRegistry
from app.storage import VersionExistsError, get_store

TOKEN = "test-token"
HEADERS = {"X-Service-Token": TOKEN}

client = TestClient(app)


@pytest.fixture(scope="module")
def rows():
    return [row.model_dump(by_alias=True) for row in make_training_rows(500)]


@pytest.fixture
def api(model_store):
    app.state.registry = ModelRegistry()
    app.dependency_overrides[get_settings] = lambda: Settings(scoring_service_token=TOKEN)
    app.dependency_overrides[get_store] = lambda: model_store
    yield model_store
    app.dependency_overrides.pop(get_settings, None)
    app.dependency_overrides.pop(get_store, None)
    app.state.registry = ModelRegistry()


def retrain(rows, version: str = "v1", headers=HEADERS, **extra):
    body = {"version": version, "trigger": "MANUAL", "rows": rows, **extra}
    return client.post("/retrain", json=body, headers=headers)


def read_object(store, key: str) -> bytes:
    return store.client.get_object(Bucket="models", Key=key)["Body"].read()


def assert_problem(response, status: int) -> dict:
    assert response.status_code == status
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["status"] == status
    return body


def test_retrain_stores_and_reports_a_candidate(api, rows):
    response = retrain(rows)

    assert response.status_code == 201
    body = response.json()
    assert body["version"] == "v1"
    assert body["algorithm"] == "LIGHTGBM"
    assert body["featureSchemaVersion"] == "v1"
    assert body["artifactUri"] == "s3://models/v1/model.txt"
    assert body["sha256"] == hashlib.sha256(read_object(api, "v1/model.txt")).hexdigest()
    metrics = body["metrics"]
    assert "prAuc" in metrics
    assert "featureImportance" in metrics
    assert metrics["rows"] == 500
    assert metrics["positives"] == 25
    datetime.fromisoformat(body["trainedAt"])


def test_retrain_writes_full_metadata(api, rows):
    retrain(rows)

    metadata = json.loads(read_object(api, "v1/metadata.json"))
    assert metadata["trigger"] == "MANUAL"
    assert metadata["featureSchemaVersion"] == "v1"
    assert metadata["featureNames"] == list(FEATURE_NAMES)
    assert metadata["categories"] == {"category": list(CATEGORIES)}
    assert metadata["randomSeed"] == 42
    assert metadata["validationFraction"] == 0.2
    assert isinstance(metadata["bestIteration"], int)
    trained_at = datetime.fromisoformat(metadata["trainedAt"])
    assert trained_at.utcoffset() == timedelta(0)


def test_existing_version_is_a_conflict_without_training(api, rows, monkeypatch):
    assert retrain(rows).status_code == 201
    model_bytes = read_object(api, "v1/model.txt")
    calls = []
    monkeypatch.setattr(models_route, "train", lambda *args: calls.append(args))

    body = assert_problem(retrain(rows), 409)

    assert body["detail"] == "Model version v1 already exists"
    assert calls == []
    assert read_object(api, "v1/model.txt") == model_bytes


def test_version_created_during_training_is_a_conflict(api, rows, monkeypatch):
    def put_model(version, model_text, metadata):
        raise VersionExistsError(f"Model version {version!r} already exists")

    monkeypatch.setattr(api, "put_model", put_model)

    body = assert_problem(retrain(rows), 409)

    assert body["detail"] == "Model version v1 already exists"


def test_single_class_rows_are_unprocessable(api, rows):
    negatives = [{**row, "label": 0} for row in rows]

    body = assert_problem(retrain(negatives), 422)

    assert body["detail"]
    assert api.exists("v1") is False


def test_invalid_requests_are_bad_requests(api, rows):
    extra_key = [{**rows[0], "features": {**rows[0]["features"], "scenario": "ATO"}}, *rows[1:]]

    assert_problem(retrain(extra_key), 400)
    assert_problem(retrain(rows, validationFraction=0.9), 400)
    assert_problem(retrain(rows, version="bad version!"), 400)
    assert api.exists("v1") is False


def test_routes_require_the_service_token(api, rows):
    assert_problem(retrain(rows, headers={}), 401)
    assert_problem(client.get("/models/v1"), 401)


def test_get_model_returns_the_stored_metadata(api, rows):
    created = retrain(rows).json()

    response = client.get("/models/v1", headers=HEADERS)

    assert response.status_code == 200
    assert response.json() == created


def test_get_model_errors(api, monkeypatch):
    body = assert_problem(client.get("/models/v9", headers=HEADERS), 404)
    assert body["detail"] == "Model version v9 not found"

    calls = []
    monkeypatch.setattr(api, "get_metadata", lambda version: calls.append(version))
    body = assert_problem(client.get("/models/bad%20version!", headers=HEADERS), 404)
    assert body["detail"] == "Model version bad version! not found"
    assert_problem(client.get(f"/models/{'v' * 21}", headers=HEADERS), 404)
    assert calls == []


def test_retrain_never_activates_the_model(api, rows):
    assert retrain(rows).status_code == 201

    assert client.get("/health").json() == {"status": "DEGRADED", "activeModel": None}


def test_retrain_logs_one_info_line(api, rows, caplog):
    with caplog.at_level(logging.INFO, logger="app.routes.models"):
        assert retrain(rows).status_code == 201

    records = [r for r in caplog.records if r.name == "app.routes.models"]
    assert len(records) == 1
    assert records[0].levelno == logging.INFO
    message = records[0].getMessage()
    assert "v1" in message
    assert "MANUAL" in message


def test_openapi_operation_ids():
    paths = app.openapi()["paths"]

    assert paths["/retrain"]["post"]["operationId"] == "retrainModel"
    assert paths["/retrain"]["post"]["tags"] == ["models"]
    assert paths["/models/{version}"]["get"]["operationId"] == "getModel"
    assert paths["/models/{version}"]["get"]["tags"] == ["models"]
