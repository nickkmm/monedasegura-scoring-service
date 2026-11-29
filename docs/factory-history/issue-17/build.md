STATUS: READY

# Build: POST /score with in-memory inference and 503 without a model

## Summary
- New `POST /score` (operationId `scoreTransaction`, tag `scoring`, behind `X-Service-Token`) scores one feature vector with the model in memory.
- Returns `503` problem+json "No model loaded" when the registry is empty. The route never touches the store or the filesystem.
- Added the optional single-row path, `to_row` in `app/features.py`, because I measured the pandas conversion at about 3.5 ms p50, with p99 spikes up to 86 ms under load. The spec makes this path conditional on a measurement like that.
- `tests/test_score.py` covers all nine criteria, and `tests/test_features.py` shows `to_row` equals `to_frame`. The AGENTS.md Status line is updated.
- Round 2 (user feedback): `PUT /active-model` now also rejects a model whose stored category order differs from `CATEGORIES`. It returns 422 and keeps the previous model serving.
- Draft PR: https://github.com/nickkmm/monedasegura-scoring-service/pull/28

## Changes
- `app/routes/score.py` (new): `router = APIRouter(tags=["scoring"])` with a plain `def score_transaction`.
  - It reads `loaded = registry.current` once and raises `ProblemError(503, "Service Unavailable", "No model loaded")` when it is `None`.
  - It times `loaded.booster.predict(to_row(req.features))[0]` with `perf_counter`, clips the result to [0, 1] and rounds it to 4 decimals. `latency_ms` is a rounded `int`.
  - It writes one `logger.debug` line (transactionId, model, score, latencyMs) and returns `ScoreResponse`, which is serialized in camelCase.
  - No `get_store` and no file I/O.
- `app/main.py`: imports `score` and adds `protected.include_router(score.router)` above the final `app.include_router(protected)`.
- `app/features.py`:
  - New `known_category(value)` helper, used by both `to_frame` and `to_row`, so the folding of unknown categories is defined once.
  - New `to_row(features) -> np.ndarray`: shape (1, 19), float64, columns in `FEATURE_NAMES` order, `category` as its index in `CATEGORIES`. This is exactly how LightGBM encodes a `to_frame` DataFrame.
- `tests/test_score.py` (new): a module-scoped model trained with `app.training.train(make_training_rows(2000, 0.05, seed=0), random_seed=42)`, activated through `PUT /active-model` on the moto `model_store`. It uses the `api` fixture pattern and covers all the acceptance criteria. It also checks that `to_row` and `to_frame` give identical predictions from the booster.
- `tests/test_features.py`: `test_to_row_equals_to_frame` checks `to_row` against `to_frame` (category as codes, float64) for a known online category, a known in-person category and an unknown one (`crypto`).
- `app/serving.py` (round 2): `_load_checked` keeps the existing feature-name check and also requires `booster.pandas_categorical == [list(CATEGORIES)]`. If either differs, the model is rejected with 422 "Model was trained on a different feature vector". This guarantees that `to_row`'s category codes mean the same categories as in the model.
- `tests/test_active_model.py` (round 2): `train_model_text` gains `reverse_categories`, and a module-scoped `reordered_model_text` fixture is added. `test_model_with_a_different_category_order_is_rejected` activates the matching model (200), then the reordered one (422 with that detail), and asserts that v1 is still served.
- `AGENTS.md`: the Status line now reads "`/health`, `PUT/GET /active-model`, `POST /score`, the LightGBM training module and the seed job exist."

## Acceptance criteria
1. [x] Empty registry returns 503 problem+json, title "Service Unavailable", detail "No model loaded": `test_no_model_loaded_returns_503` passes.
2. [x] With v1 active, the response has 200, the right transactionId, a score in [0, 1] with at most 4 decimals, modelVersion v1 and an int latencyMs >= 0: `test_scores_with_the_active_model` passes. A manual run returned `{'transactionId': '7f0b6a4e-...', 'score': 0.5721, 'modelVersion': 'v1', 'latencyMs': 3}`.
3. [x] Scores are deterministic, and the high-risk vector scores above `make_features()`: `test_scores_are_deterministic_and_rank_risk` passes.
4. [x] Four cases return 400 problem+json (missing feature, extra `scenario`, `hour_of_day: 30`, `transactionId: "not-a-uuid"`), and a missing token returns 401: `test_invalid_requests_return_400[...]` (4 cases) and `test_missing_token_returns_401` pass.
5. [x] Over 300 sequential requests, p99 latencyMs is below 50: `test_p99_latency_is_below_50_ms` passes.
   - Before `to_row`, using the `to_frame` DataFrame path, this test failed once with p99 = 86.1 ms.
   - After `to_row`: a manual 300-request run gave p50 4 ms and p99 20 ms on this loaded machine. In-process, `to_row` + `predict` takes about 0.1 ms p50.
6. [x] After activating v2, the next score reports modelVersion v2: `test_next_score_uses_the_newly_activated_version` passes.
7. [x] OpenAPI lists operationId `scoreTransaction` with tag `scoring`: `test_openapi_lists_score_transaction` passes.
8. [x] `grep -nE "app.storage|get_store|open\(" app/routes/score.py` prints nothing (exit 1).
9. [x] `grep -n "Status:" AGENTS.md` prints line 8, which mentions `POST /score` and no longer says "skeleton".

## Validation
- Round 2: `bash factory/checks.sh` exit 0 (ruff clean, 96 passed).
  - With the guard in `app/serving.py` stashed, `pytest tests/test_active_model.py` fails the new test. So the test really exercises the guard and is not caught by the warm-up prediction.
- `bash factory/checks.sh` (pip install, `ruff check .`, `ruff format --check .`, `pytest`) from the worktree.
  - The first run with the `to_frame` path failed: 1 test (p99 86 ms), 90 passed.
  - After `to_row`, two consecutive runs passed with exit 0 (95 passed each time).
- Ad hoc timing scripts, run in the worktree `.venv`, for `to_frame`, DataFrame predict, `to_row` and array predict. They confirmed that the array prediction equals the DataFrame prediction (0.02357079 for both).

## Log
### Round 1
- Implemented the spec from scratch: route, wiring, tests and the AGENTS.md Status line.
- The first gate run failed the p99 test (86 ms) on a contended machine.
  - Measured the parts: `to_frame` p50 2.2 ms, p99 7.6 ms; DataFrame `predict` p50 1.4 ms; array `predict` p50 0.05 ms.
  - The pandas conversion dominated and the request cost was about 6 ms, above the spec's ~5 ms threshold. So I added `to_row` in `app/features.py`, derived from `to_frame`'s rules through a shared `known_category`, with an equivalence test against `to_frame` and a prediction-equality test.
- Checks then passed twice in a row. Opened draft PR #28.
- Note for reviewers: `to_row` relies on the model being trained from `to_frame` with the fixed `CATEGORIES`. That holds for every model `app/training.py` produces, and activation already rejects a model trained on a different feature vector.

### Round 2
- `feedback-1.md` ("agrega el seguro por favor"): add an activation safeguard so a model's stored category order must match what `to_row`/`to_frame` use.
  - Done in `app/serving.py` `_load_checked`: `booster.pandas_categorical` must equal `[list(CATEGORIES)]`, alongside the existing feature-name check. Otherwise it is 422 "Model was trained on a different feature vector" and the previous model keeps serving.
  - No contract change: this is the existing documented 422 case.
  - Tests cover both cases: the matching model activates (200), and a model trained with the categories in reverse order is rejected (422) while v1 stays served. The new test fails when the guard is removed.
- `round-1/review-code.md` was PASS with no findings. `decision.md` raised the same coupling concern that this round resolves.
- `factory/checks.sh` passed (96 tests). Commit 1fbd2c2 is pushed, and the PR #28 body is updated to mention the safeguard.
