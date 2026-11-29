import lightgbm
import pytest
from factories import make_features, make_training_rows

from app.features import FEATURE_NAMES, to_frame
from app.schemas import TrainingRow
from app.training import InsufficientDataError, TrainingResult, train


@pytest.fixture(scope="module")
def rows():
    return make_training_rows(2000)


@pytest.fixture(scope="module")
def result(rows):
    return train(rows, random_seed=42)


def test_train_learns_the_fraud_pattern(rows, result):
    assert isinstance(result, TrainingResult)
    assert result.metrics.pr_auc > 0.8
    assert result.metrics.rows == 2000
    assert result.metrics.positives == sum(row.label for row in rows)
    assert result.best_iteration >= 1


def test_feature_importance_covers_every_feature_and_sums_to_one(result):
    importance = result.metrics.feature_importance

    assert set(importance) == set(FEATURE_NAMES)
    assert list(importance) == list(FEATURE_NAMES)
    assert abs(sum(importance.values()) - 1) <= 1e-6
    assert all(0 <= value <= 1 for value in importance.values())


def test_model_text_loads_with_the_feature_names(result):
    booster = lightgbm.Booster(model_str=result.model_text)

    assert booster.feature_name() == list(FEATURE_NAMES)


def test_metrics_are_rounded_to_four_decimals(result):
    metrics = result.metrics

    for value in (metrics.pr_auc, metrics.roc_auc, metrics.precision, metrics.recall):
        assert round(value, 4) == value
    assert all(0 <= value <= 1 for value in metrics.feature_importance.values())


def test_train_is_reproducible_for_a_seed(rows, result):
    again = train(rows, random_seed=42)
    other_seed = train(rows, random_seed=7)

    assert again.model_text == result.model_text
    assert again.metrics == result.metrics
    assert other_seed.model_text != result.model_text


def test_train_does_not_mutate_its_input():
    rows = make_training_rows(200, fraud_rate=0.1, seed=3)
    before = [row.model_dump() for row in rows]

    train(rows)

    assert [row.model_dump() for row in rows] == before


@pytest.mark.parametrize(
    "labels",
    [
        pytest.param([0, 1, 0, 1, 0], id="5 rows"),
        pytest.param([0] * 100, id="100 all-negative rows"),
        pytest.param([1] + [0] * 99, id="100 rows with 1 positive"),
    ],
)
def test_train_rejects_insufficient_data(labels):
    rows = [TrainingRow(features=make_features(), label=label) for label in labels]

    with pytest.raises(InsufficientDataError) as error:
        train(rows)

    assert error.value.detail
    assert str(error.value) == error.value.detail


def test_train_folds_unknown_categories():
    rows = make_training_rows(400, fraud_rate=0.1, seed=1)
    rows = [
        TrainingRow(
            features=row.features.model_copy(update={"category": "crypto_exchange"}),
            label=row.label,
        )
        if i % 5 == 0
        else row
        for i, row in enumerate(rows)
    ]

    result = train(rows)

    booster = lightgbm.Booster(model_str=result.model_text)
    [score] = booster.predict(to_frame([make_features(category="crypto_exchange")]))
    assert 0 <= score <= 1
