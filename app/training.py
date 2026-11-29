"""Pure LightGBM training on labeled rows, measured with the contract `Metrics` (never accuracy)."""

import math
from collections.abc import Sequence
from dataclasses import dataclass

import lightgbm
import numpy as np
from sklearn.metrics import average_precision_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split

from app.features import FEATURE_NAMES, to_frame
from app.schemas import Metrics, TrainingRow

MIN_ROWS = 10
MIN_ROWS_PER_CLASS = 2
THRESHOLD = 0.5


class InsufficientDataError(Exception):
    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


@dataclass(frozen=True)
class TrainingResult:
    model_text: str
    metrics: Metrics
    best_iteration: int


def train(
    rows: Sequence[TrainingRow], validation_fraction: float = 0.2, random_seed: int = 42
) -> TrainingResult:
    X = to_frame([r.features for r in rows])
    y = [r.label for r in rows]

    positives = sum(y)
    negatives = len(y) - positives
    if len(y) < MIN_ROWS:
        raise InsufficientDataError(f"Training needs at least {MIN_ROWS} rows, got {len(y)}.")
    if positives == 0 or negatives == 0:
        raise InsufficientDataError("Training needs both classes, but every row has one label.")
    if min(positives, negatives) < MIN_ROWS_PER_CLASS:
        raise InsufficientDataError(
            f"Training needs at least {MIN_ROWS_PER_CLASS} rows of each class, "
            f"got {positives} positives and {negatives} negatives."
        )

    try:
        X_train, X_valid, y_train, y_valid = train_test_split(
            X, y, test_size=validation_fraction, stratify=y, random_state=random_seed
        )
    except ValueError as error:
        raise InsufficientDataError(
            f"A stratified validation split is impossible: {error}"
        ) from error
    y_train = np.asarray(y_train)
    y_valid = np.asarray(y_valid)
    if len(set(y_train)) < 2 or len(set(y_valid)) < 2:
        raise InsufficientDataError("The training or validation split lacks one of the classes.")

    train_positives = int(y_train.sum())
    params = {
        "objective": "binary",
        "metric": "average_precision",
        "learning_rate": 0.05,
        "num_leaves": 31,
        "min_data_in_leaf": min(20, max(1, len(y_train) // 20)),
        "feature_fraction": 0.9,
        "bagging_fraction": 0.8,
        "bagging_freq": 1,
        "scale_pos_weight": math.sqrt((len(y_train) - train_positives) / train_positives),
        "seed": random_seed,
        "deterministic": True,
        "force_row_wise": True,
        "verbose": -1,
    }
    train_set = lightgbm.Dataset(X_train, label=y_train, categorical_feature=["category"])
    valid_set = lightgbm.Dataset(X_valid, label=y_valid, reference=train_set)
    booster = lightgbm.train(
        params,
        train_set,
        num_boost_round=500,
        valid_sets=[valid_set],
        callbacks=[lightgbm.early_stopping(30, verbose=False)],
    )

    best_iteration = booster.best_iteration
    if best_iteration <= 0:
        best_iteration = booster.current_iteration()

    scores = booster.predict(X_valid, num_iteration=best_iteration)
    predicted = (scores >= THRESHOLD).astype(int)
    metrics = Metrics(
        pr_auc=round(float(average_precision_score(y_valid, scores)), 4),
        roc_auc=round(float(roc_auc_score(y_valid, scores)), 4),
        precision=round(float(precision_score(y_valid, predicted, zero_division=0)), 4),
        recall=round(float(recall_score(y_valid, predicted, zero_division=0)), 4),
        rows=len(y),
        positives=positives,
        feature_importance=_gain_shares(booster, best_iteration),
    )
    return TrainingResult(
        model_text=booster.model_to_string(num_iteration=best_iteration),
        metrics=metrics,
        best_iteration=best_iteration,
    )


def _gain_shares(booster: lightgbm.Booster, iteration: int) -> dict[str, float]:
    """Gain share of each feature, rounded to 4 decimals; the rounding residual goes to the top."""
    gains = booster.feature_importance(importance_type="gain", iteration=iteration)
    by_name = dict(zip(booster.feature_name(), (float(g) for g in gains), strict=True))
    total = sum(by_name.values())
    if total <= 0:
        return {name: 1 / len(FEATURE_NAMES) for name in FEATURE_NAMES}

    shares = {name: round(by_name[name] / total, 4) for name in FEATURE_NAMES}
    largest = max(shares, key=shares.__getitem__)
    shares[largest] += 1 - sum(shares.values())
    return shares
