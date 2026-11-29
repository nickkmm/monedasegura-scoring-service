# POST /retrain and GET /models/{version}

> Issue #14: Add POST /retrain and GET /models/{version}

## Summary
- Adds one router, `app/routes/models.py`, with `POST /retrain` (train a candidate model and store it) and `GET /models/{version}` (read its stored metadata). Both routes sit behind `X-Service-Token`.
- The router only wires together parts already on `develop`: `train()` from `app/training.py`, `ModelStore` from `app/storage.py`, the schemas in `app/schemas.py` and the problem handlers in `app/problems.py`.
- An existing version is a 409 before any training. Too little or single-class data is a 422. An invalid body or version string is a 400. Training never touches the in-memory registry.
- New tests in `tests/test_retrain.py` cover issue criteria 1 to 7 on moto S3. They need no network, Postgres or sibling repo.

## Context
- **App and auth.** `app/main.py` builds `app`, installs the problem handlers and creates `protected = APIRouter(dependencies=[Depends(require_service_token)])`. It includes `active_model.router` and adds `protected` to the app on its last line. The new router must be included on `protected` above that line. `app/routes/__init__.py` already exists and is empty.
- **Route pattern to copy.** `app/routes/active_model.py`: a module-level `router = APIRouter(tags=[...])`, plain `def` handlers, dependencies `Depends(get_store)` with `# noqa: B008 - FastAPI dependency`, `response_model=` and `operation_id=` on the decorator, and errors raised as `ProblemError(status, title, detail)`.
- **Errors.** `app/problems.py`: `ProblemError` becomes `application/problem+json` with `type`, `title`, `status` and `detail`. `RequestValidationError` (body or path) becomes a 400 "Bad Request". This covers extra feature keys (`Features` has `extra="forbid"`), `validationFraction` outside 0.1 to 0.5 (`RetrainRequest`), and a bad `version`.
- **Schemas.** `app/schemas.py`: `RetrainRequest` (`version: VersionStr`, `trigger`, `rows` with at least 1 item, `validation_fraction`, `random_seed`), `TrainedModel` (`version`, `algorithm`, `artifact_uri`, `sha256`, `feature_schema_version`, `metrics`, `trained_at`), `Metrics`, and `VersionStr` (pattern `^[A-Za-z0-9._-]{1,20}$`). `CamelModel` emits camelCase aliases and ignores extra keys, so it can validate the stored metadata dict directly.
- **Training.** `app/training.py`: `train(rows, validation_fraction, random_seed) -> TrainingResult(model_text, metrics, best_iteration)`. It raises `InsufficientDataError(detail)` with a `.detail` attribute.
- **Storage.** `app/storage.py`: `ModelStore.exists(version)`. `put_model(version, model_text, metadata) -> StoredModel(artifact_uri, sha256)` writes `{version}/model.txt` and `{version}/metadata.json`, adds `artifactUri` and `sha256` to the metadata, and raises `VersionExistsError`. `get_metadata(version)` raises `ModelNotFoundError`. `get_store()` is the dependency the tests override.
- **Feature constants.** `app/features.py`: `FEATURE_SCHEMA_VERSION` (`"v1"`), `FEATURE_NAMES` and `CATEGORIES`.
- **Logging.** `app/serving.py` uses `logger = logging.getLogger(__name__)` with %-style INFO messages.
- **Test pattern.** `tests/test_active_model.py` has an `api` fixture that resets `app.state.registry`, overrides `get_settings` with `Settings(scoring_service_token=TOKEN)` and `get_store` with `model_store`, and cleans up afterwards. It also has an `assert_problem` helper and an OpenAPI operationId test. `tests/conftest.py::model_store` gives a moto S3 store with an empty `models` bucket. `tests/factories.py::make_training_rows` and `make_features` build rows.
- **Contract.** `<main checkout>/../monedasegura-infra/docs/api/scoring-api.yaml`, sections `/retrain` (201/400/401/409/422) and `/models/{version}` (200/401/404), tag `models`. Read it while building, but tests must not read it.

## Requirements
1. Create `app/routes/models.py` with `router = APIRouter(tags=["models"])`. In `app/main.py`, include it on `protected` next to `active_model.router`, above `app.include_router(protected)`.
2. `POST /retrain`: `status_code=201`, `response_model=TrainedModel`, `operation_id="retrainModel"`, a plain `def` with body `RetrainRequest` and the store from `Depends(get_store)`. It does these steps in order:
   1. If `store.exists(body.version)`, raise `ProblemError(409, "Conflict", f"Model version {version} already exists")` before calling `train`.
   2. Call `train(body.rows, body.validation_fraction, body.random_seed)`. Map `InsufficientDataError` to `ProblemError(422, "Unprocessable Content", exc.detail)`.
   3. Build the metadata dict with exactly these keys: `version`, `algorithm: "LIGHTGBM"`, `trigger`, `featureSchemaVersion: FEATURE_SCHEMA_VERSION`, `featureNames: list(FEATURE_NAMES)`, `categories: {"category": list(CATEGORIES)}`, `metrics: result.metrics.model_dump(by_alias=True)`, `trainedAt: datetime.now(UTC).isoformat()`, `randomSeed`, `validationFraction`, `bestIteration`.
   4. Call `store.put_model(version, result.model_text, metadata)`. Map a `VersionExistsError` raised here to the same 409 as step 1.
   5. Return a `TrainedModel` built from the metadata plus the returned `artifact_uri` and `sha256`, so that its body matches what `GET /models/{version}` later returns.
3. After a successful store, `POST /retrain` logs exactly one INFO line through `logging.getLogger(__name__)` (logger `app.routes.models`). The line contains the version, trigger, rows, positives, prAuc and the duration in ms of the whole handler.
4. `GET /models/{version}`: `response_model=TrainedModel`, `operation_id="getModel"`, a plain `def`. The `version` path parameter is typed `VersionStr`, so a string that doesn't match the pattern is a 400 problem and never reaches S3. It returns `TrainedModel.model_validate(store.get_metadata(version))` with 200. A `ModelNotFoundError` is `ProblemError(404, "Not Found", f"Model version {version} not found")`.
5. Neither route reads or writes `app.state.registry` or `get_registry`.
6. All responses use the contract's camelCase keys, and every error is `application/problem+json` through `app/problems.py`. Add no new exception handlers.
7. Add `tests/test_retrain.py` covering every acceptance criterion below. It uses `model_store` (moto), overrides `get_store` and `get_settings` the way the `api` fixture in `tests/test_active_model.py` does, and builds rows with `tests/factories.py`. It needs no network, Postgres or sibling repo.

## Acceptance criteria
1. `POST /retrain` with the token and `{"version": "v1", "trigger": "MANUAL", "rows": make_training_rows(500)}` (rows dumped with `by_alias=True`) returns 201 with `algorithm == "LIGHTGBM"`, `featureSchemaVersion == "v1"`, `version == "v1"`, `artifactUri == "s3://models/v1/model.txt"` and camelCase `metrics` (`prAuc`, `rows == 500`, `positives == 25`). `sha256` equals `hashlib.sha256` of the bytes of the `models/v1/model.txt` object read from moto. Verify with `pytest tests/test_retrain.py`.
2. After criterion 1, `models/v1/metadata.json` in moto contains `trigger == "MANUAL"`, `featureSchemaVersion`, `featureNames` equal to `list(FEATURE_NAMES)`, `categories == {"category": list(CATEGORIES)}`, `randomSeed == 42`, `validationFraction == 0.2`, an integer `bestIteration`, and an ISO 8601 UTC `trainedAt`. Verify with a test in `tests/test_retrain.py`.
3. Repeating the request from criterion 1 returns a 409 problem+json whose detail is `"Model version v1 already exists"`, and the bytes of `models/v1/model.txt` are unchanged. A test that patches `app.routes.models.train` (or uses a spy) shows that `train` is not called on the 409 path. Verify with `pytest tests/test_retrain.py`.
4. If `store.exists` returns False but `put_model` raises `VersionExistsError` (simulated with a fake or monkeypatch), the result is a 409 problem+json. Verify with `pytest tests/test_retrain.py`.
5. A request whose rows all have `label: 0` returns a 422 problem+json with a non-empty `detail`, and `model_store.exists(version)` is False afterwards. Verify with `pytest tests/test_retrain.py`.
6. A row whose `features` has an extra key returns a 400 problem+json. So do `validationFraction: 0.9` and a `version` that breaks the pattern (for example `"bad version!"`). Verify with `pytest tests/test_retrain.py`.
7. Without `X-Service-Token`, `POST /retrain` and `GET /models/v1` both return a 401 problem+json. Verify with `pytest tests/test_retrain.py`.
8. After criterion 1, `GET /models/v1` returns 200 with a JSON body equal to the 201 body. `GET /models/v9` returns a 404 problem+json with detail `"Model version v9 not found"`. `GET /models/bad%20version!` (or a 21-character version) returns 400. Verify with `pytest tests/test_retrain.py`.
9. After a successful `/retrain`, `GET /health` returns `{"status": "DEGRADED", "activeModel": None}`. Verify with `pytest tests/test_retrain.py`.
10. A successful `/retrain` emits exactly one INFO record on logger `app.routes.models`, and its message contains `v1` and `MANUAL`. Verify with `caplog` in `tests/test_retrain.py`.
11. `app.openapi()["paths"]` has `/retrain` with `post.operationId == "retrainModel"` and `/models/{version}` with `get.operationId == "getModel"`, both tagged `models`. Verify with `pytest tests/test_retrain.py`.

## Out of scope
- Activating, loading or swapping models, and any change to `app/serving.py` or `/active-model`. This includes renaming the existing `active_model` tag `"model"` to the contract's `"models"`.
- The quality gate (it lives in the decision-service), async or background training, job queues, and listing or deleting versions.
- Changing `app/training.py`, `app/storage.py` or `app/schemas.py` behaviour. If a helper is missing, the router does the work itself.
- `POST /score`.
- Any edit to `monedasegura-infra`, `factory/checks.sh` or `factory/config.json`.
- Changes to `pyproject.toml` packaging, the Dockerfile, README or AGENTS.md. No doc lists these routes, so none needs an update.

## Assumptions
- The 422 title is `"Unprocessable Content"`, the RFC 9110 phrase that `HTTPStatus(422).phrase` gives on Python 3.12. This keeps it consistent with `_status_phrase`.
- The 201 response is built from the same metadata dict that is stored, so the 201 and a later GET are byte-for-byte equal. Building it from separate values could make `trainedAt` render differently.
- An invalid `version` path parameter is a 400 through FastAPI path validation (`VersionStr`), not a hand-written check. The issue asks for 400, and it reuses the existing validation handler.
- The logged duration covers the whole handler (the exists check, training and upload), because it is the latency the caller sees.
- `pyproject.toml` lists `packages = ["app", "app.seed"]` without `app.routes`. The container runs from `/app`, where the source tree is importable, and `active_model` already ships this way, so this job leaves packaging alone.
