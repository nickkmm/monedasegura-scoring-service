import hashlib
import logging
import random
from datetime import datetime

import lightgbm
import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.features import CATEGORIES, to_frame
from app.main import app
from app.schemas import Features
from app.serving import ModelRegistry
from app.storage import get_store

TOKEN = "test-token"
HEADERS = {"X-Service-Token": TOKEN}

client = TestClient(app)


def synthetic_frame(rows: int = 300, seed: int = 7):
    rng = random.Random(seed)
    features = []
    labels = []
    for _ in range(rows):
        label = int(rng.random() < 0.3)
        features.append(
            Features(
                amount=rng.uniform(1000, 50000) * (5 if label else 1),
                amount_vs_avg_30d=rng.uniform(0.5, 2) * (3 if label else 1),
                spend_24h=rng.uniform(0, 200000),
                tx_count_5m=rng.randint(0, 3),
                tx_count_1h=rng.randint(0, 8),
                same_amount_counterparty_10m=rng.randint(0, 2),
                minutes_since_prev=rng.uniform(0, 10080),
                km_from_home=rng.uniform(0, 50),
                km_from_prev=rng.uniform(0, 50),
                implied_speed_kmh=rng.uniform(0, 100),
                hour_of_day=rng.randint(0, 23),
                is_night=rng.random() < 0.3,
                category=rng.choice(CATEGORIES),
                is_new_device=rng.random() < 0.2,
                device_age_days=rng.uniform(0, 400),
                customers_on_device=rng.randint(1, 3),
                failed_logins_1h=rng.randint(0, 2),
                password_changed_24h=rng.random() < 0.1,
                account_age_days=rng.uniform(0, 1000),
            )
        )
        labels.append(label)
    return to_frame(features), labels


def train_model_text(rename_columns: bool = False, reverse_categories: bool = False) -> str:
    frame, labels = synthetic_frame()
    if rename_columns:
        frame = frame.rename(columns=lambda name: f"x_{name}")
    if reverse_categories:
        frame["category"] = frame["category"].cat.reorder_categories(CATEGORIES[::-1])
    params = {
        "objective": "binary",
        "num_leaves": 4,
        "seed": 42,
        "deterministic": True,
        "verbose": -1,
    }
    booster = lightgbm.train(params, lightgbm.Dataset(frame, label=labels), num_boost_round=5)
    return booster.model_to_string()


@pytest.fixture(scope="module")
def model_text():
    return train_model_text()


@pytest.fixture(scope="module")
def renamed_model_text():
    return train_model_text(rename_columns=True)


@pytest.fixture(scope="module")
def reordered_model_text():
    return train_model_text(reverse_categories=True)


@pytest.fixture
def api(model_store):
    app.state.registry = ModelRegistry()
    app.dependency_overrides[get_settings] = lambda: Settings(scoring_service_token=TOKEN)
    app.dependency_overrides[get_store] = lambda: model_store
    yield model_store
    app.dependency_overrides.pop(get_settings, None)
    app.dependency_overrides.pop(get_store, None)
    app.state.registry = ModelRegistry()


def activate(version: str, artifact_uri: str, sha256: str, headers=HEADERS):
    body = {"version": version, "artifactUri": artifact_uri, "sha256": sha256}
    return client.put("/active-model", json=body, headers=headers)


def activate_stored(store, version: str, text: str):
    stored = store.put_model(version, text, {})
    return activate(version, stored.artifact_uri, stored.sha256)


def assert_problem(response, status: int) -> dict:
    assert response.status_code == status
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["status"] == status
    return body


def assert_served(version: str, loaded_at: str | None = None) -> None:
    response = client.get("/active-model", headers=HEADERS)
    assert response.status_code == 200
    body = response.json()
    assert body["version"] == version
    if loaded_at is not None:
        assert body["loadedAt"] == loaded_at
    assert client.get("/health").json() == {"status": "UP", "activeModel": version}


def test_empty_registry_has_no_active_model(api):
    body = assert_problem(client.get("/active-model", headers=HEADERS), 404)

    assert body["detail"] == "No model loaded"
    assert client.get("/health").json() == {"status": "DEGRADED", "activeModel": None}


def test_activate_a_stored_model(api, model_text):
    response = activate_stored(api, "v1", model_text)

    assert response.status_code == 200
    body = response.json()
    assert body["version"] == "v1"
    datetime.fromisoformat(body["loadedAt"])
    assert_served("v1", body["loadedAt"])


def test_failed_activations_keep_the_served_model(api, model_text, renamed_model_text):
    stored = api.put_model("v1", model_text, {})
    loaded_at = activate("v1", stored.artifact_uri, stored.sha256).json()["loadedAt"]

    body = assert_problem(activate("v2", stored.artifact_uri, "0" * 64), 422)
    assert "SHA-256 mismatch" in body["detail"]
    assert_served("v1", loaded_at)

    assert_problem(activate("v2", "s3://models/missing/model.txt", stored.sha256), 404)
    assert_served("v1", loaded_at)

    junk = api.put_model("junk", "this is not a LightGBM model", {})
    body = assert_problem(activate("junk", junk.artifact_uri, junk.sha256), 422)
    assert body["detail"] == "Invalid model file"
    assert_served("v1", loaded_at)

    renamed = api.put_model("renamed", renamed_model_text, {})
    body = assert_problem(activate("renamed", renamed.artifact_uri, renamed.sha256), 422)
    assert body["detail"] == "Model was trained on a different feature vector"
    assert_served("v1", loaded_at)


def test_model_with_a_different_category_order_is_rejected(api, model_text, reordered_model_text):
    matching = activate_stored(api, "v1", model_text)
    assert matching.status_code == 200
    loaded_at = matching.json()["loadedAt"]

    response = activate_stored(api, "reordered", reordered_model_text)

    body = assert_problem(response, 422)
    assert body["detail"] == "Model was trained on a different feature vector"
    assert_served("v1", loaded_at)


def test_non_utf8_artifact_is_an_invalid_model(api, model_text):
    activate_stored(api, "v1", model_text)
    data = b"\xff\xfe\x00 not text"
    api.client.put_object(Bucket="models", Key="binary/model.txt", Body=data)

    response = activate("binary", "s3://models/binary/model.txt", hashlib.sha256(data).hexdigest())

    assert assert_problem(response, 422)["detail"] == "Invalid model file"
    assert_served("v1")


def test_switch_versions_and_roll_back(api, model_text):
    v1 = api.put_model("v1", model_text, {})
    first = activate("v1", v1.artifact_uri, v1.sha256)
    assert first.status_code == 200

    v2 = activate_stored(api, "v2", model_text)
    assert v2.status_code == 200
    assert_served("v2", v2.json()["loadedAt"])

    rolled_back = activate("v1", v1.artifact_uri, v1.sha256)
    assert rolled_back.status_code == 200
    assert_served("v1", rolled_back.json()["loadedAt"])

    again = activate("v1", v1.artifact_uri, v1.sha256)
    assert again.status_code == 200
    assert again.json()["version"] == "v1"
    assert_served("v1", again.json()["loadedAt"])


def test_bad_requests_keep_the_served_model(api, model_text):
    assert client.get("/health").status_code == 200
    stored = api.put_model("v1", model_text, {})
    loaded_at = activate("v1", stored.artifact_uri, stored.sha256).json()["loadedAt"]
    assert client.get("/health").status_code == 200

    assert_problem(activate("v2", stored.artifact_uri, "abc"), 400)
    assert_served("v1", loaded_at)

    assert_problem(activate("v2", "models/v1/model.txt", stored.sha256), 400)
    assert_served("v1", loaded_at)

    assert_problem(activate("v2", stored.artifact_uri, stored.sha256, headers={}), 401)
    assert_problem(client.get("/active-model"), 401)
    assert_served("v1", loaded_at)


def test_activation_is_logged(api, model_text, caplog):
    stored = api.put_model("v1", model_text, {})

    with caplog.at_level(logging.INFO, logger="app.serving"):
        activate("v1", stored.artifact_uri, stored.sha256)
    records = [record for record in caplog.records if record.name == "app.serving"]
    assert [record.levelno for record in records] == [logging.INFO]
    assert "v1" in records[0].getMessage()

    caplog.clear()
    with caplog.at_level(logging.INFO, logger="app.serving"):
        activate("v2", stored.artifact_uri, "0" * 64)
    records = [record for record in caplog.records if record.name == "app.serving"]
    assert [record.levelno for record in records] == [logging.WARNING]


def test_openapi_operation_ids():
    path = app.openapi()["paths"]["/active-model"]

    assert path["get"]["operationId"] == "getActiveModel"
    assert path["put"]["operationId"] == "setActiveModel"
