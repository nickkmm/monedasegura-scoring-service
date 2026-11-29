"""Feature vector v1 (monedasegura-infra/docs/features.md) as a model-ready DataFrame."""

from collections.abc import Sequence

import numpy as np
import pandas as pd

from app.schemas import Features

FEATURE_SCHEMA_VERSION = "v1"

FEATURE_NAMES: tuple[str, ...] = (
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

BOOLEAN_FEATURES = ("is_night", "is_new_device", "password_changed_24h")
CATEGORICAL_FEATURES = ("category",)

# Sparkov categories; anything else is folded into "unknown" so the model never sees NaN.
CATEGORIES = (
    "entertainment",
    "food_dining",
    "gas_transport",
    "grocery_net",
    "grocery_pos",
    "health_fitness",
    "home",
    "kids_pets",
    "misc_net",
    "misc_pos",
    "personal_care",
    "shopping_net",
    "shopping_pos",
    "travel",
    "unknown",
)


def default_features() -> Features:
    """The features.md defaults; features without one use a neutral value."""
    return Features(
        amount=0,
        amount_vs_avg_30d=1.0,
        spend_24h=0,
        tx_count_5m=0,
        tx_count_1h=0,
        same_amount_counterparty_10m=0,
        minutes_since_prev=10080,
        km_from_home=0,
        km_from_prev=0,
        implied_speed_kmh=0,
        hour_of_day=12,
        is_night=False,
        category="unknown",
        is_new_device=True,
        device_age_days=0,
        customers_on_device=1,
        failed_logins_1h=0,
        password_changed_24h=False,
        account_age_days=0,
    )


def known_category(value: str) -> str:
    return value if value in CATEGORIES else "unknown"


def to_frame(features: Sequence[Features]) -> pd.DataFrame:
    rows = [item.model_dump() for item in features]
    columns: dict[str, object] = {}
    for name in FEATURE_NAMES:
        values = [row[name] for row in rows]
        if name in BOOLEAN_FEATURES:
            columns[name] = pd.Series(values, dtype="int8")
        elif name in CATEGORICAL_FEATURES:
            columns[name] = pd.Categorical(
                [known_category(value) for value in values], categories=CATEGORIES
            )
        else:
            columns[name] = pd.Series(values, dtype="float64")
    return pd.DataFrame(columns, columns=list(FEATURE_NAMES))


def to_row(features: Features) -> np.ndarray:
    """One `to_frame` row as LightGBM encodes it: float64, `category` as its code in CATEGORIES.

    /score uses it because building a one-row DataFrame costs more than the prediction itself.
    """
    row = features.model_dump()
    values = [
        CATEGORIES.index(known_category(row[name])) if name in CATEGORICAL_FEATURES else row[name]
        for name in FEATURE_NAMES
    ]
    return np.array([values], dtype=np.float64)
