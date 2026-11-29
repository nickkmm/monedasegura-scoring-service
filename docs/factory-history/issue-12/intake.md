DECISION: ACCEPT
RISK: medium
SURFACES: none
RESCOPED: no

## Summary
- Accepted as written: a pure `train()` function in `app/training.py` that returns the model text, the best iteration and `Metrics`.
- Dependency #10 is merged: `app/features.py` (`to_frame`, `FEATURE_NAMES`, `CATEGORIES`) and `app/schemas.py` (`TrainingRow`, `Metrics`) are on `develop`.
- No contract, data-model or feature-catalog change is needed. `Metrics` already matches `scoring-api.yaml`.
- Risk is medium. The function is self-contained, but its metrics feed the quality gate in `model.md` §8, and the determinism and edge-case rules need careful handling.

## Scope
Build `app/training.py` and `tests/factories.py` exactly as the issue specifies:
- `train(rows, validation_fraction=0.2, random_seed=42) -> TrainingResult`. `TrainingResult` is a frozen dataclass with `model_text`, `metrics: Metrics` and `best_iteration`.
- `InsufficientDataError(detail)` is raised in these cases: fewer than 10 rows, a single class, fewer than 2 rows of either class, or a stratified split that leaves the training or validation part without one class.
- Stratified `train_test_split` with the given seed.
- `lightgbm.train` with the listed params. That includes `min_data_in_leaf` lowered for small training splits, `scale_pos_weight = sqrt(neg/pos)` on the training split, deterministic and row-wise settings, 500 rounds, and early stopping (30) on validation `average_precision`. `category` stays a pandas categorical.
- Validation metrics, rounded to 4 decimals: PR-AUC (average precision), ROC-AUC, and precision and recall at 0.5 with `zero_division=0`. `rows` and `positives` count all input rows. `feature_importance` is normalized gain over all 19 `FEATURE_NAMES`, summing to 1, and uniform `1/19` when the total gain is 0.
- The booster's feature names equal `FEATURE_NAMES`. The same rows and seed give a byte-identical `model_text`.
- The function is pure: no S3, no HTTP, no globals.
- `tests/factories.py` holds `make_features(**overrides)` and `make_training_rows(n=2000, fraud_rate=0.05, seed=0)`. These produce learnable synthetic fraud: a high `amount_vs_avg_30d`, `is_night` set, and online categories.
- `tests/test_training.py` covers acceptance criteria 1 to 5, runs in under 30 s, and never uses the network or the sibling repo.

Left out, as the issue says: the `/retrain` route, the S3 upload, activation, hyperparameter search, and SHAP or per-score explanations.

## Why
The request is precise, matches the contract's `Metrics` and `TrainingRow` in `app/schemas.py`, and builds on the already-merged `app/features.py`. All needed libraries (lightgbm, scikit-learn, pandas) are already pinned in `pyproject.toml`. It is one new module plus tests: a single, reviewable PR.

## Questions
