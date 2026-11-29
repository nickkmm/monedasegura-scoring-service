DECISION: ACCEPT
RISK: medium
SURFACES: none
RESCOPED: no

## Summary
- Accepted #17 as written: `POST /score` with in-memory inference and `503` when no model is loaded.
- Its dependency is in place. The model registry (`app/serving.py`) and `PUT /active-model` from #15 are merged.
- The contract (`scoring-api.yaml` `/score`, `ScoreRequest`, `ScoreResponse`) and the Pydantic schemas in `app/schemas.py` already exist, so no doc change is needed first.
- Rated medium risk: the change itself is small, but `/score` is the critical path and it reads shared registry state while activations happen.

## Scope
Build `POST /score` (operationId `scoreTransaction`, tag `scoring`) on the existing `protected` router, so it requires `X-Service-Token`:
- Read `registry.current` once at the start of the request and use only that reference for the whole request. If it is `None`, return a `503` problem+json with title "Service Unavailable" and detail "No model loaded".
- Score the single feature vector with the in-memory booster, encoding it through `to_frame` as the only definition of the feature encoding. Clip the probability to [0, 1] and round it to 4 decimals. Measure inference time with `perf_counter` and report it as integer milliseconds.
- Respond `200` with `{transactionId (echoed), score, modelVersion (the version of the model that was read), latencyMs}`.
- The route never reads the bucket or the filesystem. Invalid bodies (missing feature, extra key such as `scenario`, out-of-range values like `hour_of_day: 30`, non-UUID `transactionId`) return `400` through the existing problem handlers. A missing token returns `401`.
- Log one DEBUG line per request (transactionId, version, score, latencyMs). Never log the feature vector at INFO.
- Optimise the single-row frame build only if pandas conversion makes `predict` noticeably slower than about 5 ms, and keep the same columns, dtypes and categories as `to_frame`.
- Tests in `tests/test_score.py` cover acceptance criteria 1 to 6 from the issue: 503 without a model, the 200 shape, determinism, high-risk vs low-risk ordering, the 400/401 cases, p99 `latencyMs` under 50 over 300 requests, and the new `modelVersion` after re-activation. The test model is built from synthetic rows in the test, and tests use no network, Postgres, real S3 or sibling repo.

Left out, as the issue says: explanations or top features, batching, score caching, metrics endpoints, and rules or thresholds.

## Why
The issue is precise and fits the MVP: `/score` is the scoring-service's core contract operation. Everything it depends on already exists: `ModelRegistry.current` and `LoadedModel` in `app/serving.py`, `to_frame` in `app/features.py`, `ScoreRequest`/`ScoreResponse` in `app/schemas.py`, and the `protected` router in `app/main.py`. That makes this one small, reviewable PR.
