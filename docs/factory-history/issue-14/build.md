STATUS: READY

# Build: POST /retrain and GET /models/{version}

## Summary
- New router `app/routes/models.py` (tag `models`) with `POST /retrain` (`retrainModel`) and `GET /models/{version}` (`getModel`), both behind `X-Service-Token`.
- `/retrain` returns 409 before training if the version exists, 422 on insufficient or single-class data and 400 on an invalid body. It stores the model and metadata through `ModelStore` and never touches the registry.
- `GET /models/{version}` returns the stored metadata as `TrainedModel`. A missing version is a 404 and a version that breaks the pattern is a 400.
- `tests/test_retrain.py` has 12 tests on moto S3 that cover every acceptance criterion. Draft PR #26 is open.

## Changes
- `app/routes/models.py` (new): both handlers. `retrain_model` runs the exists check, `train()` (with `InsufficientDataError` mapped to 422 "Unprocessable Content"), builds the metadata dict with exactly the spec's keys, then calls `put_model` (with `VersionExistsError` mapped to 409). It returns `TrainedModel.model_validate(metadata + artifactUri + sha256)` and logs one INFO line: version, trigger, rows, positives, prAuc, duration_ms. `get_model` takes `version: VersionStr` and maps `ModelNotFoundError` to 404.
- `app/main.py`: imports `models` and includes `models.router` on `protected` next to `active_model.router`.
- `tests/test_retrain.py` (new): an `api` fixture copied from `test_active_model.py` (with registry reset and overrides for settings and store), the `assert_problem` helper, and one or more tests per criterion.

## Acceptance criteria
1. [x] 201 with LIGHTGBM, featureSchemaVersion v1, version v1, artifactUri `s3://models/v1/model.txt`, camelCase metrics with rows 500 and positives 25, and sha256 equal to the hash of the moto object: `test_retrain_stores_and_reports_a_candidate` passes.
2. [x] metadata.json has trigger, featureSchemaVersion, featureNames, categories, randomSeed 42, validationFraction 0.2, an int bestIteration and a UTC ISO trainedAt (offset 0): `test_retrain_writes_full_metadata` passes.
3. [x] A repeated request gets a 409 with detail "Model version v1 already exists", the model bytes are unchanged, and a monkeypatched `app.routes.models.train` is never called: `test_existing_version_is_a_conflict_without_training` passes.
4. [x] With `put_model` monkeypatched to raise `VersionExistsError`, the result is a 409 problem: `test_version_created_during_training_is_a_conflict` passes.
5. [x] All-zero labels get a 422 with a non-empty detail, and `exists("v1")` is False: `test_single_class_rows_are_unprocessable` passes.
6. [x] An extra feature key, `validationFraction: 0.9` and `"bad version!"` each get a 400 problem: `test_invalid_requests_are_bad_requests` passes.
7. [x] Without the token, both routes return a 401 problem: `test_routes_require_the_service_token` passes.
8. [x] `GET /models/v1` equals the 201 body. `/models/v9` is a 404 with detail "Model version v9 not found". `/models/bad%20version!` and a 21-char version are 400: `test_get_model_returns_the_stored_metadata` and `test_get_model_errors` pass.
9. [x] `/health` is `{"status": "DEGRADED", "activeModel": None}` after a retrain: `test_retrain_never_activates_the_model` passes.
10. [x] There is exactly one INFO record on `app.routes.models`, and it contains v1 and MANUAL: `test_retrain_logs_one_info_line` passes.
11. [x] The OpenAPI operationIds are `retrainModel` and `getModel`, both tagged `models`: `test_openapi_operation_ids` passes.

## Validation
- `bash <main checkout>/factory/checks.sh` from the worktree: passed. pip install, `ruff check .` ("All checks passed!"), `ruff format --check .` and pytest (92 passed, 12 of them in `tests/test_retrain.py`).
- `ruff format app/routes/models.py tests/test_retrain.py` was run only on the new file, after the first check run flagged one decorator's wrapping.

## Log
### Round 1
- Set up the gate's `.venv` in the worktree (checks.sh creates it and installs `.[dev]`).
- Implemented the router and its wiring as the spec describes, plus the tests. The test imports use `from factories import ...` to match `tests/test_training.py`.
- The first check run failed `ruff format --check` on one decorator in `app/routes/models.py`. I formatted that new file and the rerun passed.
- Committed in 2 commits (routes, tests), pushed `factory/003-add-post-retrain-and` and opened draft PR #26 against develop.
- AGENTS.md's "Code layout" list does not mention `app/routes/models.py`. The spec puts AGENTS.md out of scope, so I left it unchanged.
