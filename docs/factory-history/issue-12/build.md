STATUS: READY

# Build: Pure LightGBM training function with contract metrics

## Summary
- New `app/training.py`: a pure, deterministic `train()` that fits LightGBM and returns `TrainingResult(model_text, metrics, best_iteration)` with contract `Metrics`.
- Metrics are PR-AUC, ROC-AUC, and precision and recall at 0.5, rounded to 4 decimals, plus a gain-share feature importance that sums to 1.
- When there is too little data, it raises `InsufficientDataError(detail)`, a plain exception that is not tied to HTTP.
- New shared factories in `tests/factories.py` and 10 tests in `tests/test_training.py`. AGENTS.md documents both.
- Draft PR #24. Round 1 built everything from scratch.

## Changes
- `app/training.py`: `InsufficientDataError`, the frozen `TrainingResult` dataclass and `train()`.
  - It checks the data before training: at least 10 rows, both classes, and at least 2 rows of each class.
  - It does a stratified `train_test_split`. A sklearn `ValueError`, or a split that is missing a class, becomes `InsufficientDataError`.
  - It calls `lightgbm.train` with the spec's params, `min_data_in_leaf=min(20, max(1, n_train//20))`, `scale_pos_weight=sqrt(neg/pos)` from the training split, 500 rounds, early stopping after 30 rounds, and `category` as a categorical feature.
  - `best_iteration` falls back to `current_iteration()` when LightGBM reports 0 or less.
  - Validation metrics are computed at `best_iteration`. Feature importance is the gain share per feature: the rounding residual goes to the largest value, and the values are uniform 1/19 when the total gain is 0.
- `tests/factories.py`: `make_features(**overrides)` builds a legitimate daytime `grocery_pos` transaction. `make_training_rows(n, fraud_rate, seed)` is seeded with `default_rng` and has exactly `round(n*fraud_rate)` positives. Most fraud rows have a high `amount_vs_avg_30d`, a night hour and an online category; legitimate rows have the same signals about 8% of the time.
- `tests/test_training.py`: 10 tests that share module-scoped fixtures for the 2000 rows and their training. The factories are imported as `from factories import ...`: `tests/` has no `__init__.py`, so pytest's default import mode puts `tests/` on `sys.path`.
- `AGENTS.md`: Code layout bullets for `app/training.py` and `tests/factories.py`.

## Acceptance criteria
1. [x] 2000-row training: `test_train_learns_the_fraud_pattern`, `test_feature_importance_covers_every_feature_and_sums_to_one` and `test_model_text_loads_with_the_feature_names` pass. A direct run gave pr_auc=0.9257, roc_auc=0.9911, precision=1.0, recall=0.75, rows=2000, positives=100 and best_iteration=15. The importance keys equal FEATURE_NAMES, the values sum to 1 within 1e-6, and `Booster(model_str=...).feature_name() == list(FEATURE_NAMES)`.
2. [x] Reproducibility: `test_train_is_reproducible_for_a_seed` passes. With seed 42, `model_text` and `metrics` are equal on both runs, and seed 7 gives a different `model_text`.
3. [x] Insufficient data: the parametrized `test_train_rejects_insufficient_data` (5 rows, 100 all-negative rows, 100 rows with 1 positive) passes. It also checks that `.detail` is set and equals `str(error)`.
4. [x] Unknown category: `test_train_folds_unknown_categories` trains on rows where every fifth row has `category="crypto_exchange"`. A prediction on a `crypto_exchange` row is in [0, 1].
5. [x] Rounding: `test_metrics_are_rounded_to_four_decimals` checks that `round(v, 4) == v` for pr_auc, roc_auc, precision and recall, and that every importance value is in [0, 1].
6. [x] Runtime: `pytest tests/test_training.py --durations=0` reported `10 passed in 4.35s`. The slowest test took 0.32s.
7. [x] `grep -n "app/training.py" AGENTS.md` matches line 56, the new bullet.
8. [x] `grep -rn "boto3\|httpx\|requests\|os.environ" app/training.py` returns nothing (exit 1).

`test_train_does_not_mutate_its_input` also checks that `train()` leaves its input rows unchanged.

## Validation
- `bash factory/checks.sh` from the worktree: exit 0. pip install, `ruff check .` and `ruff format --check .` are clean, and pytest reports 49 passed.
- `pytest tests/test_training.py --durations=0`: 10 passed in 4.35s.
- `ruff check` and `ruff format` were run on the new files only.

## Log
### Round 1
- Created the venv and installed `.[dev]`.
- Implemented `app/training.py`, `tests/factories.py`, `tests/test_training.py` and the AGENTS.md bullets.
- The first factory draft gave PR-AUC 1.0, so the data could be separated perfectly. I added noise: secondary features now have the same distribution for both classes, and the three main signals are on for 85% of fraud rows and 8% of legitimate ones. This gives PR-AUC between 0.86 and 0.96 on seeds 0 to 3, and 0.9257 on seed 0, the one the test uses.
- Committed three commits, pushed and opened draft PR #24.
