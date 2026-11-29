import numpy as np
import pytest

from app.features import CATEGORIES, FEATURE_NAMES, default_features, to_frame, to_row
from app.schemas import Features


def test_feature_names_match_the_catalog():
    assert len(FEATURE_NAMES) == 19
    assert FEATURE_NAMES == (
        "amount",
        "amount_vs_avg_30d",
        "spend_24h",
        "tx_count_5m",
        "tx_count_1h",
        "same_amount_counterparty_10m",
        "minutes_since_prev",
        "km_from_home",
        "km_from_prev",
        "implied_speed_kmh",
        "hour_of_day",
        "is_night",
        "category",
        "is_new_device",
        "device_age_days",
        "customers_on_device",
        "failed_logins_1h",
        "password_changed_24h",
        "account_age_days",
    )


def test_labels_are_not_features():
    assert "scenario" not in FEATURE_NAMES
    assert "source" not in FEATURE_NAMES


def test_to_frame_builds_one_model_row(score_request):
    frame = to_frame([Features(**score_request["features"])])

    assert frame.shape == (1, 19)
    assert list(frame.columns) == list(FEATURE_NAMES)
    assert frame["is_night"].dtype == "int8"
    assert frame["is_night"].iloc[0] == 1
    assert frame["is_new_device"].iloc[0] == 0
    assert list(frame["category"].cat.categories) == list(CATEGORIES)
    assert frame["category"].iloc[0] == "shopping_net"
    assert frame["amount"].dtype == "float64"
    assert frame["hour_of_day"].dtype == "float64"


def test_unknown_category_becomes_unknown(score_request):
    features = Features(**{**score_request["features"], "category": "crypto"})

    frame = to_frame([features])

    assert frame["category"].iloc[0] == "unknown"
    assert not frame["category"].isna().any()


def test_default_features_use_the_catalog_defaults():
    features = default_features()

    assert features.model_dump() == {
        "amount": 0,
        "amount_vs_avg_30d": 1.0,
        "spend_24h": 0,
        "tx_count_5m": 0,
        "tx_count_1h": 0,
        "same_amount_counterparty_10m": 0,
        "minutes_since_prev": 10080,
        "km_from_home": 0,
        "km_from_prev": 0,
        "implied_speed_kmh": 0,
        "hour_of_day": 12,
        "is_night": False,
        "category": "unknown",
        "is_new_device": True,
        "device_age_days": 0,
        "customers_on_device": 1,
        "failed_logins_1h": 0,
        "password_changed_24h": False,
        "account_age_days": 0,
    }
    assert list(to_frame([features]).columns) == list(FEATURE_NAMES)


@pytest.mark.parametrize("category", ["shopping_net", "grocery_pos", "crypto"])
def test_to_row_equals_to_frame(score_request, category):
    features = Features(**{**score_request["features"], "category": category})

    frame = to_frame([features])
    frame["category"] = frame["category"].cat.codes
    row = to_row(features)

    assert row.dtype == np.float64
    assert row.shape == (1, len(FEATURE_NAMES))
    np.testing.assert_array_equal(row, frame.to_numpy(dtype=np.float64))
