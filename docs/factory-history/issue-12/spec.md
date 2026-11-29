# Pure LightGBM training function with contract metrics

> Issue #12: Add LightGBM training with PR-AUC, precision, recall and feature importance

## Summary
- Add `app/training.py` with a pure `train()` that fits a LightGBM binary classifier on `TrainingRow`s and returns the model text, the best iteration and a contract `Metrics`.
- It is reproducible (fixed seed, deterministic LightGBM) and measured with PR-AUC, ROC-AUC, precision and recall, never accuracy.
- Too little data raises `InsufficientDataError`. A later task maps it to `422` in `/retrain`.
- Add shared test factories in `tests/factories.py` and the tests in `tests/test_training.py`. Document the new module in AGENTS.md.
- Scope is exactly as intake accepted it. The route, S3 upload and activation stay out.

## Context
- `app/schemas.py` already defines `Features`, `TrainingRow` (`features`, `label: Literal[0, 1]`) and `Metrics` (`pr_auc`, `roc_auc: float | None`, `precision`, `recall`, `rows`, `positives`, `feature_importance: dict[str, float]`). Their camelCase aliases come from `CamelModel` with `populate_by_name=True`, so they can be built with snake_case keyword arguments. `Metrics` matches `components.schemas.Metrics` in `<main checkout>/../monedasegura-infra/docs/api/scoring-api.yaml`, where `featureImportance` is the "gain share of each feature; values sum to 1".
- `app/features.py` exports `FEATURE_NAMES` (19 names, in model order), `CATEGORIES` (15 Sparkov categories including `"unknown"`) and `to_frame(features)`. `to_frame` returns a DataFrame with float64 numeric columns, int8 booleans and a pandas `Categorical` `category` column with fixed categories. Values outside `CATEGORIES` are folded into `"unknown"`.
- `app/problems.py` has `ProblemError`. The training module must not depend on it: `InsufficientDataError` is a plain domain exception that the future `/retrain` endpoint translates.
- `tests/conftest.py` holds the existing fixtures, including a `score_request` example whose feature values are a good base for `make_features` defaults. There is no `tests/factories.py` yet.
- `pyproject.toml` already pins `lightgbm==4.7.0`, `scikit-learn==1.9.1`, `pandas==3.1.1` and `numpy==2.5.5`. No dependency change is needed.
- AGENTS.md has an "important paths" list (lines ~50-55) that describes each `app/` module. The new module must be added there.
- `model.md` §8 (shared docs) consumes these metrics in the quality gate: PR-AUC and recall are compared against the active model.

## Requirements
1. Create `app/training.py` with a module docstring in English. It exports:
   - `class InsufficientDataError(Exception)`, built as `InsufficientDataError(detail: str)`. It exposes `.detail` and passes `detail` to `Exception.__init__`.
   - `@dataclass(frozen=True) class TrainingResult` with fields `model_text: str`, `metrics: Metrics` and `best_iteration: int`.
   - `def train(rows: Sequence[TrainingRow], validation_fraction: float = 0.2, random_seed: int = 42) -> TrainingResult`.
2. Input: `X = to_frame([r.features for r in rows])` and `y = [r.label for r in rows]`.
3. Before any training, raise `InsufficientDataError` with a descriptive English `detail` when there are fewer than 10 rows, when there is only one class, or when either class has fewer than 2 rows.
4. Split with `sklearn.model_selection.train_test_split(X, y, test_size=validation_fraction, stratify=y, random_state=random_seed)`. If the training or validation part lacks either class, raise `InsufficientDataError`. If `train_test_split` itself raises `ValueError` because a stratified split is impossible, raise `InsufficientDataError` too.
5. Train with `lightgbm.train`, using:
   - params `objective="binary"`, `metric="average_precision"`, `learning_rate=0.05`, `num_leaves=31`, `feature_fraction=0.9`, `bagging_fraction=0.8`, `bagging_freq=1`, `seed=random_seed`, `deterministic=True`, `force_row_wise=True` and `verbose=-1`;
   - `min_data_in_leaf = min(20, max(1, len(train) // 20))`;
   - `scale_pos_weight = sqrt(negatives / positives)`, counted on the training split;
   - `num_boost_round=500`, the validation split as `valid_sets`, and `callbacks=[lightgbm.early_stopping(30, verbose=False)]`.

   `category` is passed as a categorical feature: either `categorical_feature=["category"]` or the pandas categorical dtype that `to_frame` already sets.
6. `best_iteration = booster.best_iteration`, or `booster.current_iteration()` when that is `0` or less. `model_text = booster.model_to_string(num_iteration=best_iteration)`. `booster.feature_name()` must equal `list(FEATURE_NAMES)`.
7. Compute these metrics on the validation split from the predictions at `best_iteration`. Round every float to 4 decimals.
   - `pr_auc = average_precision_score`
   - `roc_auc = roc_auc_score`
   - `precision` and `recall` at threshold `>= 0.5`, with `zero_division=0`
   - `rows = len(rows)`, counting all input rows
   - `positives = sum(y)`, counting all input rows
8. `feature_importance` is a dict with exactly the 19 `FEATURE_NAMES` keys, in that order:
   - Each value is the gain importance (`booster.feature_importance(importance_type="gain", iteration=best_iteration)`) divided by the total gain, rounded to 4 decimals.
   - The rounding residual (`1 - sum`) is added to the largest value, so the values sum to 1 within 1e-6.
   - Every value stays in [0, 1].
   - When the total gain is 0, every value is `1/19`. These uniform values are not rounded (or are adjusted the same way), so they still sum to 1 within 1e-6.
9. The function is pure and deterministic. It uses no S3, HTTP, filesystem, environment or module-level mutable state, and does not mutate its input. The same rows and seed produce a byte-identical `model_text` and equal `Metrics`.
10. Create `tests/factories.py`:
    - `make_features(**overrides) -> Features` returns valid, plausible defaults (a legitimate daytime transaction in a known category), with any field overridable.
    - `make_training_rows(n=2000, fraud_rate=0.05, seed=0) -> list[TrainingRow]` uses a seeded `numpy.random.default_rng(seed)`, so the output is deterministic. It contains exactly `round(n * fraud_rate)` positives, or at least the documented count. Fraud rows have a high `amount_vs_avg_30d`, `is_night=True` and online categories (`shopping_net`, `misc_net`, `grocery_net`). Legitimate rows mostly do not, with some noise so the task is not trivially separable.
11. Create `tests/test_training.py`, covering every acceptance criterion below. It uses only `tests/factories.py` and the `app` package: no network, no sibling repo, no S3 or Postgres.
12. Update AGENTS.md's important-paths list with one bullet for `app/training.py`: `train()`, `TrainingResult` and `InsufficientDataError`, the pure LightGBM training that returns contract `Metrics`. Add a mention of `tests/factories.py` (`make_features` and `make_training_rows`, the shared test factories).
13. Code and comments are in English and pass `ruff check` and `ruff format --check` with the repo config.

## Acceptance criteria
1. `pytest tests/test_training.py` has a test where `train(make_training_rows(2000))` gives:
   - `metrics.pr_auc > 0.8`
   - `metrics.rows == 2000`
   - `metrics.positives` equal to the number of `label == 1` rows generated
   - `set(metrics.feature_importance) == set(FEATURE_NAMES)` and `abs(sum(values) - 1) <= 1e-6`
   - `lightgbm.Booster(model_str=result.model_text).feature_name() == list(FEATURE_NAMES)`
   - `result.best_iteration >= 1`
2. A test runs `train` twice on the same rows with `random_seed=42` and asserts that `model_text` and `metrics` are equal. A third run with `random_seed=7` gives a different `model_text`.
3. Tests assert that `pytest.raises(InsufficientDataError)` triggers for each of these:
   - 5 rows
   - 100 all-negative rows
   - 100 rows with exactly 1 positive
4. A test trains on rows where some features have `category="crypto_exchange"` (not in `CATEGORIES`). It raises nothing, and `Booster(model_str=...).predict(to_frame([...]))` on such a row returns a probability in [0, 1].
5. A test asserts that the `Metrics` values are rounded to 4 decimals, for example `round(m.pr_auc, 4) == m.pr_auc` (likewise for `roc_auc`, `precision` and `recall`), and that every importance value is in [0, 1].
6. `pytest tests/test_training.py --durations=0` reports a total runtime under 30 s on a typical machine. Reuse a module-scoped fixture for the 2000-row training where possible.
7. `grep -n "app/training.py" AGENTS.md` matches the new bullet.
8. `grep -rn "boto3\|httpx\|requests\|os.environ" app/training.py` returns nothing.

## Out of scope
- The `/retrain` route, mapping `InsufficientDataError` to `422`, and any change to `app/main.py`.
- Uploading to S3, `ModelStore` usage, metadata files, SHA-256 hashing and activation (`PUT /active-model`).
- Hyperparameter search, cross-validation, threshold tuning, calibration, SHAP or per-score explanations.
- Changing `app/features.py`, `app/schemas.py`, the feature vector or the contract, and editing the sibling `monedasegura-infra` repo.
- New dependencies or version bumps in `pyproject.toml`.
- Moving the existing `conftest.py` fixtures into `tests/factories.py`.
- Committing any dataset or model file.

## Assumptions
- `metric="average_precision"` is set in the params so that early stopping monitors it, as the issue requires. Reason: LightGBM's early stopping uses the params metric.
- `min_data_in_leaf` is `min(20, max(1, len(train)//20))`. Reason: this reads "20, lowered when the training split is small" literally.
- Precision and recall use `score >= 0.5`. Reason: "threshold 0.5" is the standard sklearn-style cut, and the contract does not say otherwise.
- `best_iteration` falls back to `current_iteration()` when LightGBM reports 0. Reason: this guarantees a valid positive iteration count in `model_text`.
- The rounding residual for `feature_importance` goes to the largest value. Reason: this keeps every value in [0, 1] and makes the sum exactly 1 after rounding.
- An impossible stratified split (sklearn `ValueError`) is reported as `InsufficientDataError`. Reason: it is a "not enough data" case and should surface as `422` later, not `500`.
- `InsufficientDataError` does not subclass `ProblemError`. Reason: the issue says the endpoint maps it, which keeps `train()` free of HTTP concerns.
