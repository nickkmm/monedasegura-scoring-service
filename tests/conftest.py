import boto3
import pytest
from moto import mock_aws

from app.storage import ModelStore


@pytest.fixture
def score_request():
    """The /score request example from monedasegura-infra/docs/api/scoring-api.yaml."""
    return {
        "transactionId": "7f0b6a4e-2c1d-4b7e-9a51-3f7d2a9c1e10",
        "features": {
            "amount": 1560000,
            "amount_vs_avg_30d": 5.3,
            "spend_24h": 2100000,
            "tx_count_5m": 3,
            "tx_count_1h": 6,
            "same_amount_counterparty_10m": 0,
            "minutes_since_prev": 4,
            "km_from_home": 6.2,
            "km_from_prev": 1.1,
            "implied_speed_kmh": 16.5,
            "hour_of_day": 2,
            "is_night": True,
            "category": "shopping_net",
            "is_new_device": False,
            "device_age_days": 210,
            "customers_on_device": 1,
            "failed_logins_1h": 0,
            "password_changed_24h": False,
            "account_age_days": 640,
        },
    }


@pytest.fixture
def model_store(monkeypatch):
    """A ModelStore on an in-memory moto S3 with an empty `models` bucket."""
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket="models")
        yield ModelStore(client, "models")
