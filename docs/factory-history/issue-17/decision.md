ESCALATE

## Summary
- Adds `POST /score` (operationId `scoreTransaction`, tag `scoring`) on the token-protected router. It scores one feature vector with the model in memory and returns a `503` problem when no model is loaded.
- Adds `to_row` in `app/features.py`, a faster single-row encoding. The builder measured the pandas `to_frame` path at p99 86 ms in the p99 test, and the spec allows this path only after a measurement like that. A test checks that `to_row` matches `to_frame`, and another checks that both give the same prediction.
- Round 1 gate passed (95 tests, ruff clean) and the code review returned PASS with no findings. I re-ran `tests/test_score.py` and `tests/test_features.py` myself: 20 passed.
- No contract, migration, env var, compose, JWT or dependency change. Escalated only because a person always merges in this project.

## Why
All nine acceptance criteria are met, the gate and the review passed, and the change stays inside intake's Scope. The route matches `scoring-api.yaml` `/score`: same path, tag, operationId, request and response shapes, and 400/401/503 problems. None of the project's "check before merge" triggers applies: the route only mounts on the existing `protected` router and does not change the scoring token handling.

## Acceptance criteria
1. Empty registry gives 503 problem+json "Service Unavailable" / "No model loaded": met. `test_no_model_loaded_returns_503` passes, and I re-ran it.
2. With v1 active: 200, `transactionId` echoed, score in [0,1] with at most 4 decimals, `modelVersion` v1, int `latencyMs` >= 0: met. `test_scores_with_the_active_model` passes. The route clips and then rounds to 4 decimals.
3. Same input gives the same score, and the high-risk vector scores above the low-risk one: met. `test_scores_are_deterministic_and_rank_risk` passes.
4. Missing feature, extra `scenario`, `hour_of_day: 30` and a non-UUID id each give 400; a missing token gives 401: met. The parametrized 400 tests and `test_missing_token_returns_401` pass.
5. p99 `latencyMs` under 50 over 300 requests: met. `test_p99_latency_is_below_50_ms` passes. The builder measured p99 of 20 ms with `to_row`.
6. After activating v2, responses report `modelVersion` v2: met. `test_next_score_uses_the_newly_activated_version` passes.
7. OpenAPI lists `scoreTransaction` with tag `scoring`: met. `test_openapi_lists_score_transaction` passes.
8. No storage or file I/O in the route: met. I ran the grep on `app/routes/score.py`; it found nothing (exit 1).
9. The AGENTS.md Status line no longer says "skeleton" and mentions `POST /score`: met. I checked line 8.

## For the human
Recommendation: merge

Reasons:
- Every criterion is met. The gate and the review passed, I re-ran the score and feature tests (20 passed), and the route matches the contract.
- None of the project's merge-blocking triggers applies. There is no change to the contract, data model, feature catalog, migrations, env vars, `docker-compose.yml`, JWT or token handling, and no new dependency (numpy already comes in through pandas and LightGBM).

One thing to confirm:
- `/score` uses the new `to_row` (numpy, with `category` encoded as its index in `CATEGORIES`) instead of the issue's literal `to_frame([req.features])`. The spec allows this only after a measurement, and the builder reported one (p99 86 ms on the `to_frame` path). The risk: if a model were ever trained with a different category order, LightGBM's own pandas category check would be skipped and scores would be silently wrong. Every model from `app/training.py` uses `to_frame`, so this holds today. Confirm you are fine with that coupling.

Files to look at:
- `app/routes/score.py`
- `app/features.py` (`known_category`, `to_row`)
- `tests/test_score.py`
- `tests/test_features.py`
