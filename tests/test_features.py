from app.features import CATEGORIES, FEATURE_NAMES, to_frame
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
