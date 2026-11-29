from uuid import UUID

import pytest
from pydantic import ValidationError

from app.schemas import (
    Features,
    RetrainRequest,
    ScoreRequest,
    ScoreResponse,
    SetActiveModelRequest,
)

SHA256 = "a" * 64


def test_contract_example_parses(score_request):
    request = ScoreRequest.model_validate(score_request)

    assert request.transaction_id == UUID("7f0b6a4e-2c1d-4b7e-9a51-3f7d2a9c1e10")
    assert request.features.is_night is True
    assert request.features.category == "shopping_net"


def test_extra_feature_is_rejected(score_request):
    score_request["features"]["scenario"] = "ACCOUNT_TAKEOVER"

    with pytest.raises(ValidationError):
        ScoreRequest.model_validate(score_request)


def test_missing_feature_is_rejected(score_request):
    del score_request["features"]["amount"]

    with pytest.raises(ValidationError):
        ScoreRequest.model_validate(score_request)


@pytest.mark.parametrize(("name", "value"), [("hour_of_day", 24), ("customers_on_device", 0)])
def test_out_of_range_feature_is_rejected(score_request, name, value):
    score_request["features"][name] = value

    with pytest.raises(ValidationError):
        ScoreRequest.model_validate(score_request)


def test_score_response_uses_camel_case_keys():
    response = ScoreResponse(
        transaction_id=UUID("7f0b6a4e-2c1d-4b7e-9a51-3f7d2a9c1e10"),
        score=0.9,
        model_version="v3",
        latency_ms=4,
    )

    assert set(response.model_dump(by_alias=True)) == {
        "transactionId",
        "score",
        "modelVersion",
        "latencyMs",
    }


def test_retrain_request_rejects_path_like_version(score_request):
    rows = [{"features": score_request["features"], "label": 1}]
    RetrainRequest.model_validate({"version": "v4", "trigger": "MANUAL", "rows": rows})

    with pytest.raises(ValidationError):
        RetrainRequest.model_validate({"version": "../x", "trigger": "MANUAL", "rows": rows})


def test_set_active_model_request_rejects_path_like_version():
    body = {"artifactUri": "s3://models/v4/model.txt", "sha256": SHA256}
    SetActiveModelRequest.model_validate({"version": "v4", **body})

    with pytest.raises(ValidationError):
        SetActiveModelRequest.model_validate({"version": "../x", **body})


def test_non_hex_sha256_is_rejected():
    with pytest.raises(ValidationError):
        SetActiveModelRequest.model_validate(
            {"version": "v4", "artifactUri": "s3://models/v4/model.txt", "sha256": "z" * 64}
        )


def test_features_keys_stay_snake_case(score_request):
    features = Features(**score_request["features"])

    assert set(features.model_dump(by_alias=True)) == set(score_request["features"])
