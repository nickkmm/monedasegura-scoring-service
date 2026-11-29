ESCALATE

## Summary
- Adds `POST /score` (operationId `scoreTransaction`, tag `scoring`) on the token-protected router. It scores one feature vector with the model in memory through the faster `to_row` encoding, and returns a `503` problem when no model is loaded.
- Round 2 added the safeguard you asked for in feedback-1: `PUT /active-model` now rejects a model whose stored category order differs from `CATEGORIES`. It returns 422 "Model was trained on a different feature vector" and the previous model keeps serving.
- The round 2 gate passed (96 tests, ruff clean) and the code review is PASS with no findings. I re-ran `test_score.py`, `test_features.py` and `test_active_model.py` myself: 29 passed.
- My recommendation is to hold the merge for one check. The new 422 reason is not in the contract: `scoring-api.yaml` describes the `PUT /active-model` 422 only as "The file's SHA-256 does not match". The change to activation in `app/serving.py` is also outside the spec's original scope, although you asked for it.

## Why
All nine acceptance criteria are met, the gate passed and both reviews passed. The round 2 change does what you asked in the feedback, and the matching and mismatching cases are both tested. Two things still need a person. Feedback-1 says the 422 for "different feature vector" is already documented, but the contract only documents a SHA-256 mismatch. The project rules say a change that differs from a contract in `monedasegura-infra/docs/` is checked by a person before merging. Also, `app/serving.py` behaviour was listed as out of scope in the spec.

## Acceptance criteria
1. Empty registry gives a 503 problem+json with "Service Unavailable" / "No model loaded": met. `test_no_model_loaded_returns_503` passes, and I re-ran it.
2. With v1 active, the response is 200 with `transactionId` echoed, a score in [0,1] with at most 4 decimals, `modelVersion` v1 and an int `latencyMs` >= 0: met. `test_scores_with_the_active_model` passes. I read the route: it clips the score, then rounds it to 4 decimals.
3. The same input gives the same score, and the high-risk vector scores above the low-risk one: met. `test_scores_are_deterministic_and_rank_risk` passes.
4. Missing feature, extra `scenario`, `hour_of_day: 30` and a non-UUID id each give 400, and a missing token gives 401: met. The parametrized 400 tests and `test_missing_token_returns_401` pass.
5. p99 `latencyMs` is under 50 over 300 requests: met. `test_p99_latency_is_below_50_ms` passes. The builder measured p99 20 ms with `to_row`, against 86 ms on the `to_frame` path.
6. After activating v2, responses report `modelVersion` v2: met. `test_next_score_uses_the_newly_activated_version` passes.
7. OpenAPI lists `scoreTransaction` with tag `scoring`: met. `test_openapi_lists_score_transaction` passes.
8. No storage or file I/O in the route: met. `app/routes/score.py` imports only `app.features`, `app.problems`, `app.schemas` and `app.serving`.
9. The AGENTS.md Status line no longer says "skeleton" and mentions `POST /score`: met. I checked the diff.

## For the human
Recommendation: don't merge yet

Reasons:
- **Contract wording.** `../monedasegura-infra/docs/api/scoring-api.yaml` lists 422 for `PUT /active-model` only as "The file's SHA-256 does not match; the previous model keeps serving."
  - The safeguard adds a second reason for that 422: the model's stored category order doesn't match `CATEGORIES`.
  - The feature-name check merged in #15 already gives that undocumented 422, and this extends it.
  - The status code and the "previous model keeps serving" behaviour match the contract; only the listed reason is narrower. AGENTS.md says the docs win, so the docs should be updated first or the gap accepted.
- **Scope.** The spec put `app/serving.py` behaviour out of scope. The change there came from your own feedback-1, so this is a formality, but it is outside the original scope.
- **Decision needed.** Either open a small PR against `monedasegura-infra` that widens the `PUT /active-model` 422 description (for example "SHA-256 mismatch, or the model was trained on a different feature vector"), or confirm the current wording is fine. Either way, this PR can then be merged.
- Otherwise it's clean. There is no change to migrations, env vars, `docker-compose.yml`, JWT or the service token, and no new dependency (numpy already comes in with pandas and LightGBM).

Files to look at:
- `app/serving.py` (`_load_checked`, the `pandas_categorical` check)
- `app/routes/score.py`
- `app/features.py` (`known_category`, `to_row`)
- `tests/test_score.py`, `tests/test_active_model.py` (`test_model_with_a_different_category_order_is_rejected`), `tests/test_features.py`
- `../monedasegura-infra/docs/api/scoring-api.yaml` (`/active-model` `put`, `'422'`)
