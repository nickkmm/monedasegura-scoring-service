# POST /score with in-memory inference and 503 without a model

> Issue #17: Add POST /score with in-memory inference and 503 when no model is loaded

## Summary
- Spec for the critical-path `POST /score`: it scores one feature vector with the in-memory model and returns `503` when no model is loaded.
- Everything it needs already exists: `ModelRegistry.current` / `LoadedModel` (`app/serving.py`), `to_frame` (`app/features.py`), `ScoreRequest` / `ScoreResponse` (`app/schemas.py`), the `protected` router (`app/main.py`) and the problem handlers (`app/problems.py`).
- The work is one new route module, one `include_router` line, and `tests/test_score.py` covering the issue's six acceptance criteria.
- No contract or shared-doc change. The single-row frame optimisation is only allowed if it is measured to be needed.

## Context
- **Contract**: `<main checkout>/../monedasegura-infra/docs/api/scoring-api.yaml`, `/score` → `post`, tag `scoring`, operationId `scoreTransaction`, body `ScoreRequest`, `200` `ScoreResponse`, plus `400`, `401` and `503` (`application/problem+json`, "No model loaded; the decision-service must decide with rules only"). Tests and CI must not read this file.
- **App wiring**: `app/main.py` creates `app.state.registry = ModelRegistry()` and a `protected = APIRouter(dependencies=[Depends(require_service_token)])`. It includes `active_model.router` and then calls `app.include_router(protected)` as the last line. Routers must be added to `protected` above that line.
- **Route pattern to copy**: `app/routes/active_model.py` defines `router = APIRouter(tags=[...])`, plain `def` handlers, `operation_id=...`, `response_model=...`, and gets the registry through `registry: ModelRegistry = Depends(get_registry),  # noqa: B008 - FastAPI dependency`. It raises `ProblemError(404, "Not Found", "No model loaded")` when `registry.current is None`.
- **Registry**: `app/serving.py` has `ModelRegistry.current: LoadedModel | None`, swapped under a lock by `activate()`. `LoadedModel` is a frozen dataclass `(version, booster: lightgbm.Booster, loaded_at)`. Readers must take one reference to `current` and use only that one.
- **Encoding**: `app/features.py` `to_frame(Sequence[Features]) -> pd.DataFrame` is the only definition of column order (`FEATURE_NAMES`), dtypes (int8 booleans, float64 numerics) and the `category` categorical (`CATEGORIES`, unknown values folded to `"unknown"`).
- **Schemas**: `app/schemas.py` `ScoreRequest(transaction_id: UUID, features: Features)` and `ScoreResponse(transaction_id, score: float [0,1], model_version: str, latency_ms: int >= 0)` use camelCase aliases through `CamelModel`. `Features` has `extra="forbid"` and `hour_of_day` in 0..23, so the issue's `400` cases already fail validation.
- **Errors**: `app/problems.py` maps `RequestValidationError` to `400 Bad Request` problem+json and `ProblemError` to its status. `app/auth.py` raises `ProblemError(401, ...)` when the token is missing.
- **Test helpers to reuse**: `tests/conftest.py` has the `score_request` fixture (the contract example) and `model_store` (moto S3). `tests/factories.py` has `make_features(**overrides)` and `make_training_rows(n, fraud_rate, seed)`, which are deterministic and learnable (fraud is high `amount_vs_avg_30d`, night, online categories). `app/training.py` `train(rows, ...) -> TrainingResult(model_text, ...)` trains a booster. `tests/test_active_model.py` shows the `api` fixture pattern: reset `app.state.registry`, override `get_settings` with `Settings(scoring_service_token=TOKEN)` and `get_store`, then clean up.

## Requirements
1. Create `app/routes/score.py` with `router = APIRouter(tags=["scoring"])` and a plain `def` handler for `POST /score` with `operation_id="scoreTransaction"`, `response_model=ScoreResponse`, body `ScoreRequest`, and the registry injected through `Depends(get_registry)` as in `active_model.py`.
2. Include it in `app/main.py` with `protected.include_router(score.router)`, above the final `app.include_router(protected)`, so it requires `X-Service-Token`.
3. The handler reads `loaded = registry.current` exactly once at the start and uses only `loaded` afterwards. If it is `None`, raise `ProblemError(503, "Service Unavailable", "No model loaded")`.
4. Inference: `t0 = time.perf_counter()`, then `p = float(loaded.booster.predict(<single-row frame>)[0])`. Clip `p` to [0, 1] and round it to 4 decimals. Then `latency_ms = round((time.perf_counter() - t0) * 1000)` as an `int`.
5. The single-row frame comes from `to_frame([req.features])`. Only if measured `predict` time is noticeably above about 5 ms per row because of the pandas conversion may the builder add a faster single-row path. That path must stay in `app/features.py`, be derived from `to_frame` (same columns, order, dtypes and categories), and have a test showing it equals `to_frame` for the same input.
6. Return `ScoreResponse(transaction_id=req.transaction_id, score=..., model_version=loaded.version, latency_ms=...)`, serialized with camelCase keys (`transactionId`, `score`, `modelVersion`, `latencyMs`) as the other routes do.
7. The route never touches the model store, the bucket or the filesystem: no `get_store` dependency and no file I/O.
8. Log exactly one `logger.debug` line per scored request with transactionId, model version, score and latencyMs, using a module `logging.getLogger(__name__)`. Never log the feature vector at INFO or above.
9. Add `tests/test_score.py` covering the acceptance criteria below. Build the test model in the test from synthetic rows (`make_training_rows` with `app.training.train`, or a small `lightgbm.train` as in `test_active_model.py`, with a fixed seed and module scope). Activate it through `PUT /active-model` with the `model_store` moto fixture, or through `ModelRegistry.activate` directly. Use the `api`-style fixture pattern (fresh registry and settings override, cleaned up afterwards). No network, Postgres, real S3 or sibling-repo reads.
10. Update the AGENTS.md "Status" line in `## What this repo is` so it no longer calls the service a skeleton that only has `/health` and the seed entry point. It should list what exists now (`/health`, `PUT/GET /active-model`, `POST /score`, the training module and the seed job). Keep it to one line.

## Acceptance criteria
1. With an empty registry, `POST /score` with the `score_request` fixture and a valid token returns `503`, content type `application/problem+json`, `title == "Service Unavailable"` and `detail == "No model loaded"`. Verify: `pytest tests/test_score.py`.
2. With a model active as version `v1`, the same request returns `200` with `transactionId == "7f0b6a4e-2c1d-4b7e-9a51-3f7d2a9c1e10"`, `0 <= score <= 1`, `round(score, 4) == score`, `modelVersion == "v1"`, and `latencyMs` an `int` that is `>= 0`. Verify: `pytest tests/test_score.py`.
3. Scoring the same body twice gives identical `score` values. A high-risk vector (`make_features(amount_vs_avg_30d=8, hour_of_day=2, is_night=True, category="shopping_net", ...)`) scores strictly higher than a low-risk one (`make_features()`) with the test model. Verify: `pytest tests/test_score.py`.
4. Each of these returns `400` problem+json with a model active: a missing feature (one key removed from `features`), an extra `scenario` key in `features`, `hour_of_day: 30`, and `transactionId: "not-a-uuid"`. A request without `X-Service-Token` returns `401` problem+json. Verify: `pytest tests/test_score.py`.
5. 300 sequential `POST /score` requests through `TestClient` with a model active give a 99th percentile of `latencyMs` below 50. Verify: `pytest tests/test_score.py`.
6. After activating a second version `v2` (a different stored model, or the same text under a new version), the next `POST /score` reports `modelVersion == "v2"`. Verify: `pytest tests/test_score.py`.
7. `/openapi.json` lists `POST /score` with `operationId` `scoreTransaction` and tag `scoring`. Verify: a test asserting `app.openapi()["paths"]["/score"]["post"]["operationId"] == "scoreTransaction"` and that `"scoring"` is in its `tags`.
8. `app/routes/score.py` does not import `app.storage` or call `open(`. Verify: `grep -nE "app.storage|get_store|open\(" app/routes/score.py` returns nothing.
9. The AGENTS.md Status line no longer says "skeleton" and mentions `POST /score`. Verify: `grep -n "Status:" AGENTS.md`.

## Out of scope
- Explanations or top features per score, batching multiple transactions, caching scores, metrics or Prometheus endpoints, thresholds, rules or decisions (the decision-service owns those).
- `POST /retrain` and any change to `app/training.py`, `app/serving.py` or `app/storage.py` behaviour.
- Changing the contract, `Features`, `ScoreRequest`/`ScoreResponse`, or any file in `../monedasegura-infra`.
- Loading a model at startup or from the bucket in `/score`, and any fallback when no model is loaded other than the `503`.
- Adding `scenario` or `source` anywhere in the feature path.
- Editing `factory/checks.sh` or `factory/config.json`.

## Assumptions
- The 503 body uses `ProblemError` with `type: about:blank`, as all other problems do. It is the existing RFC 9457 helper and the contract only references `Problem`.
- No `Retry-After` header on the 503: the issue and the contract don't ask for one.
- The p99 test asserts on the reported `latencyMs`, not on wall-clock time per HTTP request, because that is what the issue's criterion measures.
- The faster single-row frame is not required up front. The issue makes it conditional, and `to_frame` on one row is expected to be fast enough for the 50 ms target.
- The AGENTS.md Status line update is included because the "skeleton" description is now wrong. It is a one-line doc fix, not a product decision.
