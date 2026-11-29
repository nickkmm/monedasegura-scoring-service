"""Shared test factories: valid `Features` and deterministic labeled `TrainingRow`s."""

import numpy as np

from app.schemas import Features, TrainingRow

ONLINE_CATEGORIES = ("shopping_net", "misc_net", "grocery_net")
IN_PERSON_CATEGORIES = ("grocery_pos", "gas_transport", "food_dining", "shopping_pos", "home")


def make_features(**overrides) -> Features:
    """A legitimate daytime transaction in a known category; any field can be overridden."""
    values = {
        "amount": 85000,
        "amount_vs_avg_30d": 1.1,
        "spend_24h": 210000,
        "tx_count_5m": 0,
        "tx_count_1h": 1,
        "same_amount_counterparty_10m": 0,
        "minutes_since_prev": 240,
        "km_from_home": 3.4,
        "km_from_prev": 1.1,
        "implied_speed_kmh": 0.3,
        "hour_of_day": 14,
        "is_night": False,
        "category": "grocery_pos",
        "is_new_device": False,
        "device_age_days": 210,
        "customers_on_device": 1,
        "failed_logins_1h": 0,
        "password_changed_24h": False,
        "account_age_days": 640,
    }
    values.update(overrides)
    return Features(**values)


def make_training_rows(n: int = 2000, fraud_rate: float = 0.05, seed: int = 0) -> list[TrainingRow]:
    """`n` rows with exactly `round(n * fraud_rate)` positives, deterministic for a given seed.

    Fraud is mostly large, nightly and online; legitimate rows mostly are not, with noise on both
    sides so the task is learnable but not trivially separable.
    """
    rng = np.random.default_rng(seed)
    positives = round(n * fraud_rate)
    labels = np.zeros(n, dtype=int)
    labels[rng.choice(n, size=positives, replace=False)] = 1

    rows = []
    for label in labels:
        fraud = bool(label)
        # Each fraud signal is present most of the time on fraud rows and rarely on legitimate ones.
        looks_fraud = rng.random(3) < (0.85 if fraud else 0.08)
        ratio = rng.uniform(4.0, 12.0) if looks_fraud[0] else rng.uniform(0.3, 2.5)
        hour = int(rng.choice([0, 1, 2, 3, 4, 23])) if looks_fraud[1] else int(rng.integers(7, 22))
        categories = ONLINE_CATEGORIES if looks_fraud[2] else IN_PERSON_CATEGORIES
        amount = float(rng.uniform(20000, 300000)) * ratio
        features = make_features(
            amount=round(amount, 2),
            amount_vs_avg_30d=round(ratio, 3),
            spend_24h=round(amount + float(rng.uniform(0, 500000)), 2),
            tx_count_5m=int(rng.integers(0, 3)),
            tx_count_1h=int(rng.integers(0, 6)),
            minutes_since_prev=round(float(rng.exponential(200)), 2),
            km_from_home=round(float(rng.exponential(15 if fraud else 10)), 2),
            km_from_prev=round(float(rng.exponential(5)), 2),
            implied_speed_kmh=round(float(rng.uniform(0, 60)), 2),
            hour_of_day=hour,
            is_night=hour < 6 or hour >= 22,
            category=str(rng.choice(categories)),
            is_new_device=bool(rng.random() < (0.15 if fraud else 0.08)),
            device_age_days=round(float(rng.uniform(0, 900)), 1),
            account_age_days=round(float(rng.uniform(30, 2000)), 1),
        )
        rows.append(TrainingRow(features=features, label=int(label)))
    return rows
