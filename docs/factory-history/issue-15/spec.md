# PUT/GET /active-model with a checked, atomic model swap and a real /health

> Issue #15: Add PUT/GET /active-model with checked, atomic model swap and a real /health

## Summary
- Adds an in-memory `ModelRegistry` (`app/serving.py`). It starts empty and swaps in a model only after a six-step check: fetch, SHA-256, parse, feature names, warm-up, then the swap.
- Adds `PUT /active-model` and `GET /active-model` (`app/routes/active_model.py`) behind `X-Service-Token`, and makes `/health` report the version being served.
- Adds `default_features()` to `app/features.py`, built from the `features.md` defaults.
- Intake accepted the issue as written. Everything it needs already exists on `develop` (`ModelStore`, schemas, `to_frame`, `ProblemError`, the moto fixture).

## Context
- **Contract.** `<main checkout>/../monedasegura-infra/docs/api/scoring-api.yaml` defines `/active-model`:
  - `GET` is `getActiveModel` and returns 200 `ActiveModel`, 401, or a 404 problem.
  - `PUT` is `setActiveModel` and returns 200 `ActiveModel`, 401, 404 or 422. Its body is `{version, artifactUri, sha256}`.
  - `/health` returns `Health {status: UP|DEGRADED, activeModel}`.
  - `docs/model.md` §8 "Serving after a restart" says the service keeps the model in memory only, starts with none, and `/score` never touches the bucket.
- **`app/main.py`.**
  - It creates `app`, installs the problem handlers and defines `protected = APIRouter(dependencies=[Depends(require_service_token)])`.
  - It ends with `app.include_router(protected)`. Routes must be attached to `protected` above that line.
  - `/health` is currently hard-coded to `Health(status="DEGRADED", active_model=None)`.
- **`app/schemas.py`.** It already has `SetActiveModelRequest` (`version: VersionStr`, `artifact_uri: str`, `sha256: Sha256Str` with pattern `^[0-9a-f]{64}$`), `ActiveModel` (`version`, `loaded_at`) and `Health`. They are camelCase via `CamelModel`.
- **`app/features.py`.** It already has `FEATURE_NAMES` (19 names, in order), `to_frame(Sequence[Features]) -> pd.DataFrame` (booleans as int8, `category` as a pandas Categorical over `CATEGORIES`), and `CATEGORIES`, which includes `"unknown"`.
- **`app/storage.py`.**
  - `ModelStore.get_artifact(uri) -> bytes` raises `ValueError` for a malformed URI (from `_parse_s3_uri`) and `ArtifactNotFoundError` for a missing key or bucket. Other `ClientError`s propagate.
  - `ModelStore.put_model(version, model_text, metadata) -> StoredModel(artifact_uri, sha256)`.
  - `get_store()` is the cached dependency.
- **`app/problems.py`.** `ProblemError(status, title, detail)` becomes `application/problem+json`. A `RequestValidationError` becomes a 400 "Bad Request".
- **`app/auth.py`.** `require_service_token` returns 401 when the header is missing or wrong, and fails closed when no token is configured.
- **Tests.**
  - `tests/conftest.py` has the `model_store` fixture: a moto S3 with an empty `models` bucket that yields `ModelStore(client, "models")`.
  - `tests/test_auth.py` shows the override pattern `app.dependency_overrides[get_settings] = lambda: Settings(scoring_service_token=...)`.
  - `tests/test_health.py` asserts the DEGRADED/null body.
  - Tests use a module-level `TestClient(app)` without entering the lifespan.
- **`AGENTS.md`.** Its "Code layout" section lists every `app/` module and must stay current.

## Requirements
1. **`app/features.py`: `default_features() -> Features`.**
   - Use the `features.md` defaults: `amount_vs_avg_30d=1.0`, `spend_24h=0`, `tx_count_5m=0`, `tx_count_1h=0`, `same_amount_counterparty_10m=0`, `minutes_since_prev=10080`, `km_from_home=0`, `km_from_prev=0`, `implied_speed_kmh=0`, `category="unknown"`, `is_new_device=True`, `device_age_days=0`, `customers_on_device=1`, `failed_logins_1h=0`, `password_changed_24h=False`.
   - For the features with no default, use `amount=0`, `hour_of_day=12`, `is_night=False` and `account_age_days=0`.
2. **`app/serving.py`: `LoadedModel`.** A `@dataclass(frozen=True)` with fields `version: str`, `booster: lightgbm.Booster` and `loaded_at: datetime`.
3. **`app/serving.py`: `ModelRegistry`.**
   - It has a `current: LoadedModel | None` attribute (initially `None`) and a `threading.Lock` that is taken only around the assignment of `current`.
   - Readers take one reference (`registry.current`) and use only that reference for the rest of the request.
4. **`ModelRegistry.activate(version, artifact_uri, sha256, store) -> LoadedModel`.** It runs these steps in order. Any failure raises `ProblemError` and leaves `current` unchanged:
   1. Call `store.get_artifact(artifact_uri)`.
      - `ArtifactNotFoundError` -> `ProblemError(404, "Not Found", f"No model file at {artifact_uri}")`.
      - `ValueError` (malformed URI) -> `ProblemError(400, "Bad Request", <message>)`.
   2. If `hashlib.sha256(data).hexdigest() != sha256`, raise `ProblemError(422, "Unprocessable Content", f"SHA-256 mismatch for {artifact_uri}")`.
   3. Build `lightgbm.Booster(model_str=data.decode("utf-8"))`. Any exception, including `UnicodeDecodeError`, -> `ProblemError(422, "Unprocessable Content", "Invalid model file")`.
   4. If `booster.feature_name() != list(FEATURE_NAMES)`, raise `ProblemError(422, "Unprocessable Content", "Model was trained on a different feature vector")`.
   5. Run `booster.predict(to_frame([default_features()]))` once. Any exception -> a 422 `ProblemError` with a warm-up detail.
   6. Under the lock, set `current = LoadedModel(version, booster, datetime.now(UTC))` and return it.

   Activating the version already served goes through every step again, replaces `current` with a new `loaded_at`, and returns it.
5. **Logging.** `activate` logs through `logging.getLogger(__name__)`:
   - one INFO line on success, with the version, the URI and the duration in ms;
   - one WARNING line on each failure, with the version, the URI and the reason.
6. **Registry on the app.**
   - Store a single process-wide registry on `app.state.registry`. Assign it when `app` is created in `app/main.py`, not in a lifespan handler, so module-level `TestClient(app)` instances see it.
   - Add a dependency `get_registry(request: Request) -> ModelRegistry` that returns `request.app.state.registry`.
   - Nothing reads the bucket at startup.
7. **`app/routes/active_model.py`** (with `app/routes/__init__.py`).
   - Define an `APIRouter`. `app/main.py` attaches it to `protected` above the `app.include_router(protected)` line, so both routes require `X-Service-Token`.
   - Both handlers are plain `def`.
   - `PUT /active-model`, `operation_id="setActiveModel"`:
     - body `SetActiveModelRequest`;
     - gets the store with `Depends(get_store)` and the registry with `Depends(get_registry)`;
     - returns 200 `ActiveModel(version, loaded_at)` with `response_model=ActiveModel` (camelCase `loadedAt`).
   - `GET /active-model`, `operation_id="getActiveModel"`: returns 200 `ActiveModel` for `registry.current`, or `ProblemError(404, "Not Found", "No model loaded")` when it is `None`.
8. **`GET /health`.**
   - It stays unauthenticated and reads the registry through `get_registry`.
   - With a model loaded it returns `{"status": "UP", "activeModel": "<version>"}`. Otherwise it returns `{"status": "DEGRADED", "activeModel": null}`.
   - Update the stale comment in `health()`.
9. **`tests/test_active_model.py`.** It covers acceptance criteria 1 to 6.
   - Use the `model_store` fixture, override `get_store` and `get_settings` through `app.dependency_overrides`, and send a valid token.
   - Give each test a fresh `ModelRegistry` on `app.state.registry`. Restore the overrides and an empty registry afterwards, so `tests/test_health.py` and the other tests are unaffected whatever order they run in.
   - Build the valid model inside the test:
     - call `lightgbm.train` (fixed seed, a few rounds, small `num_leaves`) on `to_frame` of a few hundred synthetic `Features` rows with a binary label;
     - get the text with `booster.model_to_string()` and upload it with `ModelStore.put_model`.
   - Build the wrong-feature-names model the same way on a frame whose columns are renamed.
   - No test may use the network, Postgres, the sibling repo or a committed model file.
10. **`tests/test_health.py`.** It still asserts DEGRADED/null with an empty registry, and adds an assertion that `/health` returns 200 without a token after a model is loaded. That assertion may live in `tests/test_active_model.py` instead.
11. **`tests/test_features.py`.** Add a test that `default_features()` returns the values in requirement 1, and that `to_frame([default_features()])` has the columns `FEATURE_NAMES`.
12. **`AGENTS.md` "Code layout".**
    - Add `app/serving.py` (`LoadedModel`, `ModelRegistry.activate` and its checks, `get_registry`) and `app/routes/active_model.py`.
    - Mention `default_features()` in the `app/features.py` line.
    - Update the line saying new routes go on `protected` so it explains that route modules under `app/routes/` are attached to `protected` in `app/main.py`.

## Acceptance criteria
1. With an empty registry, `GET /active-model` with a valid token returns 404 with `content-type: application/problem+json` and `detail` "No model loaded", and `GET /health` returns `{"status":"DEGRADED","activeModel":null}`. Verify with `pytest tests/test_active_model.py tests/test_health.py`.
2. After `put_model("v1", ...)`, `PUT /active-model` with the returned `artifactUri` and `sha256` returns 200 with `version == "v1"` and an ISO-8601 `loadedAt`. Then `GET /active-model` returns `v1` with the same `loadedAt`, and `/health` returns `{"status":"UP","activeModel":"v1"}`. Verify with `pytest tests/test_active_model.py`.
3. With `v1` active, each of these fails, and afterwards `GET /active-model` returns `v1` with the same `loadedAt` as before:
   - the correct URI with a different valid 64-hex hash -> 422 problem+json with a SHA-256 mismatch detail;
   - `s3://models/missing/model.txt` -> 404 problem+json;
   - an object that is not a LightGBM model, with the hash of its bytes -> 422;
   - a model trained on renamed feature columns, with the correct hash -> 422 "Model was trained on a different feature vector".

   Verify with `pytest tests/test_active_model.py`.
4. With `v1` active, activating a stored `v2` makes `GET /active-model` and `/health` report `v2`. Activating `v1` again then returns 200, and `v1` is reported again. Activating the version already served returns 200. Verify with `pytest tests/test_active_model.py`.
5. Each of these fails without changing the served model, and `GET /health` without a token returns 200 both before and after activation. Verify with `pytest tests/test_active_model.py`.
   - `PUT /active-model` with `sha256: "abc"` -> 400 problem+json;
   - an `artifactUri` that is not `s3://bucket/key` (for example `"models/v1/model.txt"`) -> 400;
   - `PUT` and `GET /active-model` without `X-Service-Token` -> 401.
6. A successful activation emits one INFO record from `app.serving` that contains the version. A failed one emits one WARNING record. Verify with a `caplog` test in `tests/test_active_model.py`.
7. `default_features()` returns the values in requirement 1. Verify with `pytest tests/test_features.py`.
8. `grep -n "serving.py\|routes/active_model.py\|default_features" AGENTS.md` shows the new Code layout entries.
9. In the generated OpenAPI (`app.openapi()`), `/active-model` has `get` with operationId `getActiveModel` and `put` with operationId `setActiveModel`. Verify in a test or with `python -c "from app.main import app; print(app.openapi()['paths']['/active-model'])"`.

## Out of scope
- `POST /score` and the 503 for "no model loaded" there. That is the next task.
- Loading a model at startup, reading the active version from Postgres, and retrying or polling the bucket.
- Training code or a trainer module (`/retrain`). The test model is built inline in the tests.
- Changing `ModelStore` or `app/storage.py`, the schemas in `app/schemas.py`, or the contract and docs in `monedasegura-infra`.
- Restricting `artifactUri` to the configured bucket, caching downloaded artifacts, or writing model files to `MODEL_DIR`.
- Committing any model file, CSV or Parquet.
- Editing `factory/checks.sh` or `factory/config.json`.

## Assumptions
- **Registry creation.** The registry is created when `app` is created (`app.state.registry = ModelRegistry()`), not in a lifespan handler. The existing tests use `TestClient(app)` without a `with` block, so a lifespan would never run. The effect is still "created at startup, empty".
- **Route module wiring.** The route module defines its own `APIRouter`, and `app/main.py` includes it into `protected`. Importing `protected` from `app/main.py` into the route module would create a circular import.
- **Malformed URI title.** A malformed URI maps to `400 "Bad Request"`, reusing the `ValueError` that `_parse_s3_uri` already raises. The issue asks for 400 and gives no title.
- **Other S3 errors.** S3 errors other than a missing key or bucket (for example access denied, or the endpoint being down) are not mapped and surface as 500. The issue lists no status for them, and they are operational failures, not bad input.
- **Warm-up failure.** The warm-up failure uses the title "Unprocessable Content" with a detail such as "Model failed the warm-up prediction". The issue gives the status (422) but no text.
- **No bucket check.** The URI is not checked against `S3_BUCKET`. The issue and the contract don't ask for it, and the store's credentials only reach its own object store. The security reviewer may want this check, and adding it would be a product or contract decision.
- **Lock scope.** Two concurrent PUTs are not serialized beyond the swap. The last one to finish wins. The issue explicitly takes the lock only for the swap.
