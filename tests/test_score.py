import lightgbm
import numpy as np
import pytest
from factories import make_features, make_training_rows
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.features import to_frame, to_row
from app.main import app
from app.serving import ModelRegistry
from app.storage import get_store
from app.training import train

TOKEN = "test-token"
HEADERS = {"X-Service-Token": TOKEN}

client = TestClient(app)


@pytest.fixture(scope="module")
def model_text():
    return train(make_training_rows(n=2000, fraud_rate=0.05, seed=0), random_seed=42).model_text


@pytest.fixture
def api(model_store):
    app.state.registry = ModelRegistry()
    app.dependency_overrides[get_settings] = lambda: Settings(scoring_service_token=TOKEN)
    app.dependency_overrides[get_store] = lambda: model_store
    yield model_store
    app.dependency_overrides.pop(get_settings, None)
    app.dependency_overrides.pop(get_store, None)
    app.state.registry = ModelRegistry()


@pytest.fixture
def active(api, model_text):
    activate_stored(api, "v1", model_text)
    return api


def activate_stored(store, version: str, text: str) -> None:
    stored = store.put_model(version, text, {})
    body = {"version": version, "artifactUri": stored.artifact_uri, "sha256": stored.sha256}
    assert client.put("/active-model", json=body, headers=HEADERS).status_code == 200


def score(body, headers=HEADERS):
    return client.post("/score", json=body, headers=headers)


def body_for(features, transaction_id="7f0b6a4e-2c1d-4b7e-9a51-3f7d2a9c1e10") -> dict:
    return {"transactionId": transaction_id, "features": features.model_dump(mode="json")}


def assert_problem(response, status: int) -> dict:
    assert response.status_code == status
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["status"] == status
    return body


def test_no_model_loaded_returns_503(api, score_request):
    body = assert_problem(score(score_request), 503)

    assert body["title"] == "Service Unavailable"
    assert body["detail"] == "No model loaded"


def test_scores_with_the_active_model(active, score_request):
    response = score(score_request)

    assert response.status_code == 200
    body = response.json()
    assert body["transactionId"] == "7f0b6a4e-2c1d-4b7e-9a51-3f7d2a9c1e10"
    assert 0 <= body["score"] <= 1
    assert round(body["score"], 4) == body["score"]
    assert body["modelVersion"] == "v1"
    assert isinstance(body["latencyMs"], int)
    assert body["latencyMs"] >= 0


def test_scores_are_deterministic_and_rank_risk(active, score_request):
    assert score(score_request).json()["score"] == score(score_request).json()["score"]

    risky = make_features(
        amount=1200000,
        amount_vs_avg_30d=8,
        spend_24h=1500000,
        hour_of_day=2,
        is_night=True,
        category="shopping_net",
    )
    risky_score = score(body_for(risky)).json()["score"]
    safe_score = score(body_for(make_features())).json()["score"]

    assert risky_score > safe_score


@pytest.mark.parametrize(
    "mutate",
    [
        lambda body: body["features"].pop("amount"),
        lambda body: body["features"].update(scenario="account_takeover"),
        lambda body: body["features"].update(hour_of_day=30),
        lambda body: body.update(transactionId="not-a-uuid"),
    ],
    ids=["missing-feature", "extra-scenario", "hour-out-of-range", "bad-transaction-id"],
)
def test_invalid_requests_return_400(active, score_request, mutate):
    mutate(score_request)

    assert_problem(score(score_request), 400)


def test_missing_token_returns_401(active, score_request):
    assert_problem(score(score_request, headers={}), 401)


def test_p99_latency_is_below_50_ms(active, score_request):
    latencies = []
    for _ in range(300):
        response = score(score_request)
        assert response.status_code == 200
        latencies.append(response.json()["latencyMs"])

    assert np.percentile(latencies, 99) < 50


def test_next_score_uses_the_newly_activated_version(active, model_text, score_request):
    assert score(score_request).json()["modelVersion"] == "v1"

    activate_stored(active, "v2", model_text)

    assert score(score_request).json()["modelVersion"] == "v2"


def test_row_and_frame_give_the_same_prediction(model_text):
    booster = lightgbm.Booster(model_str=model_text)
    for features in (make_features(), make_features(category="crypto", hour_of_day=3)):
        assert booster.predict(to_row(features))[0] == booster.predict(to_frame([features]))[0]


def test_openapi_lists_score_transaction():
    operation = app.openapi()["paths"]["/score"]["post"]

    assert operation["operationId"] == "scoreTransaction"
    assert "scoring" in operation["tags"]
