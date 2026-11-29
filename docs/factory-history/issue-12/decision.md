ESCALATE

## Summary
- Issue #12 adds `app/training.py`. Its `train()` is a pure, deterministic LightGBM function that returns `TrainingResult(model_text, metrics, best_iteration)` with the contract's `Metrics`.
- It also adds shared test factories (`tests/factories.py`), 10 training tests, and two bullets in AGENTS.md.
- Round 1 checks show `GATE: PASS` (49 tests, ruff clean), and the code review is `VERDICT: PASS` with no findings.
- No contract, schema, migration, environment variable, compose, CI, dependency or auth change. The change stays inside intake's Scope.
- ESCALATE is the rule in this project because a person always merges. Recommendation: merge.

## Why
All 8 spec acceptance criteria are met. I re-ran `tests/test_training.py` myself (10 passed in 4.97 s) and confirmed that `app/training.py` has no boto3, httpx, requests or os.environ use. The diff touches only `app/training.py`, `tests/factories.py`, `tests/test_training.py` and `AGENTS.md`. None of the project's "check before merging" triggers apply.

## Acceptance criteria
1. Training on 2000 rows gives pr_auc > 0.8, rows == 2000, the right positives count, 19 importance keys summing to 1, Booster feature names equal to FEATURE_NAMES, and best_iteration >= 1: **met**. Covered by `test_train_learns_the_fraud_pattern`, `test_feature_importance_covers_every_feature_and_sums_to_one` and `test_model_text_loads_with_the_feature_names`. All passed in my re-run, and build.md reports pr_auc=0.9257.
2. Seed 42 is reproducible and seed 7 gives a different model: **met**. `test_train_is_reproducible_for_a_seed` passed in my re-run.
3. 5 rows, all-negative rows and 1 positive in 100 rows each raise `InsufficientDataError`: **met**. The parametrized test passed. The code checks for fewer than 10 rows, a single class, and fewer than 2 rows of a class, and maps an impossible split to the same error.
4. An unknown category (`crypto_exchange`) trains and predicts in [0, 1]: **met**. `test_train_folds_unknown_categories` passed.
5. Metrics are rounded to 4 decimals and importances are in [0, 1]: **met**. `test_metrics_are_rounded_to_four_decimals` passed.
6. Runtime under 30 s: **met**. My run took 4.97 s and the full suite took 12.44 s in the gate.
7. `grep -n "app/training.py" AGENTS.md` matches: **met**. The new bullet is in the diff.
8. No boto3, httpx, requests or os.environ in `app/training.py`: **met**. I ran the grep and it exited 1 (no match).

## For the human
Recommendation: merge

Reasons:
- The change is one new pure module plus tests. Every spec criterion is met, I confirmed the tests pass myself, the gate passed, and the review found nothing.
- It does not change `scoring-api.yaml`, `features.md`, `model.md`, migrations, environment variables, `docker-compose.yml`, JWT handling, the scoring token or any dependency.

Before merging, please check two things:
- The training params and the `min_data_in_leaf = min(20, max(1, n_train // 20))` rule in `app/training.py`. These metrics feed the retraining quality gate in `monedasegura-infra/docs/model.md` §8, so confirm the spec's reading of "lowered when small" is what you intended.
- The rounding residual in feature importance is added to the largest share (`_gain_shares`). As a result, that one value may not be exactly 4 decimals. This is by design so the values sum to 1, but it is worth knowing.

Files to look at:
- `app/training.py`
- `tests/factories.py`
- `tests/test_training.py`
- `AGENTS.md` (2 new bullets)
