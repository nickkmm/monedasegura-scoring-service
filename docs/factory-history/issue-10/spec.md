# Shared base: settings, service-token auth, problem+json errors, contract schemas, feature vector

> Issue #10: Add settings, service-token auth, RFC 9457 errors, contract schemas and the feature vector module

## Summary
- Intake accepted issue #10 as written (risk medium, security surface). This spec turns it into checkable requirements.
- Adds `app/config.py`, `app/problems.py`, `app/auth.py`, `app/schemas.py` and `app/features.py`, plus a `protected` router in `app/main.py`. Later endpoint tasks build on all of these.
- Adds every runtime and dev dependency the MVP needs, and `libgomp1` in the Dockerfile so LightGBM imports in the image.
- Adds four new test files for the auth, error, schema and feature criteria. `/health` keeps its current behaviour.
- No real endpoints, no S3 access, no training or scoring logic, no seed job.

## Context
- `app/main.py` holds only the FastAPI `app` and `GET /health`. `/health` returns `{"status": "DEGRADED", "activeModel": null}` through an inline `Health` model whose field is literally named `activeModel`.
- `app/seed.py` is a stub. Do not touch it.
- `tests/test_health.py` asserts the `/health` body exactly, using `fastapi.testclient.TestClient`. That is the test pattern to reuse.
- `pyproject.toml` pins `fastapi==0.162.0`, `uvicorn[standard]==0.54.0` and `pydantic==2.14.1`, with dev pins `pytest==9.1.1`, `httpx2==2.16.0` and `ruff==0.17.2`. Ruff selects `E, F, I, B, UP` with line length 100. `[tool.setuptools] packages = ["app"]`.
- `Dockerfile` is based on `python:3.12.15-slim`, copies `pyproject.toml` and `app/`, then runs `pip install --no-cache-dir .`. `docker-entrypoint.sh` handles `serve` and `seed` and passes anything else through with `exec "$@"`.
- `.github/workflows/ci.yml` runs install, ruff, pytest and `docker build`. `factory/checks.sh` runs the same steps except docker, using a worktree `.venv`.
- The contract is at `<main checkout>/../monedasegura-infra/docs/api/scoring-api.yaml`, under `components.schemas`: `Features` (additionalProperties false, 19 required fields with their bounds), `ScoreRequest`, `ScoreResponse`, `TrainingRow`, `RetrainRequest`, `Metrics`, `TrainedModel`, `ActiveModel`, `Health` and `Problem`. The `PUT /active-model` body is inline (`version`, `artifactUri`, `sha256`). The `/score` request example uses `transactionId: 7f0b6a4e-2c1d-4b7e-9a51-3f7d2a9c1e10` with `is_night: true` and `category: shopping_net`. The feature catalog order is in `<main checkout>/../monedasegura-infra/docs/features.md`.
- The env var names come from `monedasegura-infra/docker-compose.yml`: `SCORING_SERVICE_TOKEN`, `S3_ENDPOINT`, `S3_BUCKET`, `S3_ACCESS_KEY` and `S3_SECRET_KEY`. `S3_REGION` is not set there, so the default applies.

## Requirements
1. **Dependencies.** In `pyproject.toml`, add runtime pins (`==`, exact versions that install on Python 3.12) for `pydantic-settings`, `lightgbm`, `numpy`, `pandas`, `scikit-learn`, `boto3` and `psycopg[binary]` (psycopg 3). Add the dev pin `moto[s3]`. Keep every existing pin unchanged.
2. **Dockerfile.** Before `pip install`, add `RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*`. Nothing else in the Dockerfile changes.
3. **`app/config.py`**
   - Add `class Settings(pydantic_settings.BaseSettings)` with these fields:
     - `scoring_service_token: str = ""`
     - `s3_endpoint: str | None = None`
     - `s3_bucket: str = "models"`
     - `s3_access_key: str | None = None`
     - `s3_secret_key: str | None = None`
     - `s3_region: str = "us-east-1"`
   - The fields are read from the matching upper-case env vars (`SCORING_SERVICE_TOKEN`, `S3_ENDPOINT`, `S3_BUCKET`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_REGION`).
   - Add `get_settings() -> Settings`, decorated with `functools.lru_cache`.
4. **`app/problems.py`**
   - Add `class ProblemError(Exception)` with attributes `status: int`, `title: str` and `detail: str | None`. It is constructed as `ProblemError(status, title, detail=None)`.
   - Add `problem_response(status, title, detail=None) -> JSONResponse`.
     - Its media type is `application/problem+json`.
     - Its body is `{"type": "about:blank", "title": ..., "status": ..., "detail": ...}`, with the `detail` key omitted when it is None.
   - Add `install_handlers(app)`, which registers three handlers:
     - `ProblemError` returns its own problem.
     - `fastapi.exceptions.RequestValidationError` returns `400` with title `"Bad Request"`. `detail` is a short readable summary of the first errors, given as dotted field path plus message (for example `features.hour_of_day: Input should be less than or equal to 23`).
     - `starlette.exceptions.HTTPException` returns a problem with the same status. The title is the standard HTTP phrase for that status, and `detail` is the exception's detail when it differs from the phrase.
   - `app/main.py` calls `install_handlers(app)`.
5. **`app/auth.py`**
   - Add `require_service_token(x_service_token: str | None = Header(default=None), settings: Settings = Depends(get_settings))`.
   - It raises `ProblemError(401, "Unauthorized", "Missing or invalid X-Service-Token")` in three cases: the configured token is empty, the header is missing, or `hmac.compare_digest` (on the encoded strings) returns False. The empty-token case fails closed even when the header is also empty.
6. **`app/main.py`**
   - Define a module-level `protected = APIRouter(dependencies=[Depends(require_service_token)])`. It is included in `app` (`app.include_router(protected)`) so later tasks only add routes to it.
   - `/health` stays on `app` with no auth. It still returns `{"status": "DEGRADED", "activeModel": null}` and now uses `Health` from `app/schemas.py`.
7. **`app/schemas.py`**: Pydantic v2 models that match the contract.
   - **`Features`**
     - It uses `model_config = ConfigDict(extra="forbid")`, has snake_case keys and no alias generator.
     - It declares the 19 fields in catalog order, all required with no defaults. Integer fields are `int`, number fields are `float`, booleans are `bool`, and `category` is `str`.
     - The bounds are: `>= 0` on every numeric field except the next three; `implied_speed_kmh` in 0..2000; `hour_of_day` in 0..23; `customers_on_device >= 1`.
   - **Every other model** uses `ConfigDict(alias_generator=to_camel, populate_by_name=True)` (from `pydantic.alias_generators`), so its JSON keys are camelCase:
     - `ScoreRequest {transaction_id: UUID, features: Features}`
     - `ScoreResponse {transaction_id: UUID, score: float 0..1, model_version: str, latency_ms: int >= 0}`
     - `TrainingRow {features: Features, label: Literal[0, 1]}`
     - `RetrainRequest {version: VersionStr, trigger: Literal["SCHEDULED", "MANUAL"], rows: list[TrainingRow] (min_length 1), validation_fraction: float 0.1..0.5 = 0.2, random_seed: int = 42}`
     - `Metrics {pr_auc: float 0..1, roc_auc: float 0..1 | None = None, precision: float 0..1, recall: float 0..1, rows: int >= 0, positives: int >= 0, feature_importance: dict[str, float]}`
     - `TrainedModel {version: str, algorithm: Literal["LIGHTGBM"], artifact_uri: str, sha256: Sha256Str, feature_schema_version: str, metrics: Metrics, trained_at: datetime}`
     - `SetActiveModelRequest {version: VersionStr, artifact_uri: str, sha256: Sha256Str}`
     - `ActiveModel {version: str, loaded_at: datetime}`
     - `Health {status: Literal["UP", "DEGRADED"], active_model: str | None}`, whose JSON key is `activeModel`.
   - **Shared types.** `VersionStr` and `Sha256Str` are module-level `Annotated[str, StringConstraints(pattern=...)]` types, so a later path parameter can reuse `VersionStr`.
     - `VersionStr` uses the pattern `^[A-Za-z0-9._-]{1,20}$`.
     - `Sha256Str` uses the pattern `^[0-9a-f]{64}$`.
   - Remove the inline `Health` from `app/main.py`.
8. **`app/features.py`**
   - Define these constants:
     - `FEATURE_SCHEMA_VERSION = "v1"`.
     - `FEATURE_NAMES: tuple[str, ...]` with the 19 names in this order: amount, amount_vs_avg_30d, spend_24h, tx_count_5m, tx_count_1h, same_amount_counterparty_10m, minutes_since_prev, km_from_home, km_from_prev, implied_speed_kmh, hour_of_day, is_night, category, is_new_device, device_age_days, customers_on_device, failed_logins_1h, password_changed_24h, account_age_days.
     - `BOOLEAN_FEATURES = ("is_night", "is_new_device", "password_changed_24h")`.
     - `CATEGORICAL_FEATURES = ("category",)`.
     - `CATEGORIES` with entertainment, food_dining, gas_transport, grocery_net, grocery_pos, health_fitness, home, kids_pets, misc_net, misc_pos, personal_care, shopping_net, shopping_pos, travel, then `"unknown"` last.
   - Add `to_frame(features: Sequence[Features]) -> pandas.DataFrame`. It returns one row per input with these columns:
     - The columns are exactly `list(FEATURE_NAMES)`, in that order.
     - Boolean features are `int8` with values 0 or 1.
     - `category` is `pd.Categorical(values, categories=CATEGORIES)`. Any value not in `CATEGORIES` is mapped to `"unknown"` before the categorical is built, so no NaN is produced.
     - Every other column is `float64`.
   - The strings `scenario` and `source` do not appear in this module.
9. **Tests.** The tests use `TestClient`. They do not read the sibling repo and need no network, Postgres or S3. The contract's `/score` example is copied into the tests as a literal dict.
   - `tests/test_auth.py`
     - It mounts a test-only route on a router that has the same `require_service_token` dependency (or on `protected`, before the router is included).
     - It overrides `get_settings` through `app.dependency_overrides` and restores it afterwards.
   - `tests/test_problems.py`, `tests/test_schemas.py` and `tests/test_features.py` cover acceptance criteria 3 to 5.
   - `tests/test_health.py` stays unchanged and keeps passing.
10. **Docs.** In `AGENTS.md`, add a short "Code layout" subsection under "Rules for this repo". It lists the five new modules, one line each, and says that every new route except `/health` goes on the `protected` router in `app/main.py` and raises errors through `ProblemError`.

## Acceptance criteria
1. Dependencies install and import.
   - Run `pip install -e ".[dev]"`, then `python -c "import lightgbm, pandas, numpy, sklearn, boto3, psycopg, pydantic_settings, moto"`. It exits 0.
   - `pyproject.toml` shows every new dependency pinned with `==`, and the old pins are unchanged.
2. The image builds and LightGBM imports in it.
   - `docker build -t monedasegura/scoring-service:ci .` succeeds.
   - `docker run --rm --entrypoint python monedasegura/scoring-service:ci -c "import lightgbm"` exits 0.
   - `Dockerfile` contains the `libgomp1` install line before `pip install`.
3. `pytest tests/test_auth.py` passes and covers the following:
   - A test route behind `require_service_token` returns `401` in three cases: no header; a wrong header; configured token `""` (even with header `X-Service-Token: ""`).
   - Each `401` has a `content-type` starting with `application/problem+json`, and a body with `status == 401`, `title == "Unauthorized"` and `type == "about:blank"`.
   - The route returns `200` with the right token.
   - `GET /health` returns `200` with no header.
4. `pytest tests/test_problems.py` passes and covers the following:
   - A POST with an invalid body to a test route that takes a Pydantic body returns `400` (not `422`) as problem+json, with `title == "Bad Request"` and a non-empty string `detail`.
   - `GET /does-not-exist` returns `404` as problem+json with `status == 404`.
   - `problem_response(500, "X")` has no `detail` key.
5. `pytest tests/test_schemas.py` passes and covers the following:
   - The contract's `/score` example request parses with `ScoreRequest.model_validate`.
   - Each of these makes it raise `ValidationError`: an extra key in `features`; a missing feature; `hour_of_day = 24`; `customers_on_device = 0`.
   - `ScoreResponse(transaction_id=..., score=0.9, model_version="v3", latency_ms=4).model_dump(by_alias=True)` has exactly the keys `transactionId, score, modelVersion, latencyMs`.
   - `"../x"` is rejected as a `version` by both `RetrainRequest` and `SetActiveModelRequest`.
   - A non-hex `sha256` is rejected.
6. `pytest tests/test_features.py` passes and covers the following:
   - `len(FEATURE_NAMES) == 19` and `FEATURE_NAMES` equals the tuple in Requirement 8.
   - `to_frame([Features(**example)])` has shape `(1, 19)`, columns `list(FEATURE_NAMES)`, `is_night` dtype `int8` with value 1, and `category` categories equal to `list(CATEGORIES)`.
   - A feature with `category="crypto"` becomes `"unknown"`.
   - Neither `"scenario"` nor `"source"` is in `FEATURE_NAMES`.
7. `/health` is unchanged.
   - `pytest tests/test_health.py` passes unchanged.
   - `grep -n "class Health" app/main.py` returns nothing, and `grep -n "class Health" app/schemas.py` matches.
8. `AGENTS.md` contains the new "Code layout" subsection naming `app/config.py`, `app/problems.py`, `app/auth.py`, `app/schemas.py`, `app/features.py` and the `protected` router.

## Out of scope
- `/score`, `/retrain`, `/active-model`, `/models/{version}`, and any change to `/health` behaviour. The active-model task changes `/health`.
- S3 access or boto3 client code, model loading, training, scoring logic, metrics computation, and the seed job (`app/seed.py`).
- Tests that read `../monedasegura-infra` or load the OpenAPI file at runtime.
- Changes to `docker-entrypoint.sh`, `.github/workflows/*`, `factory/checks.sh` or `factory/config.json`, and any edits to the sibling repos.
- Applying feature defaults in this service. The decision-service applies them, so every `Features` field stays required.
- Extra settings fields (`MODEL_DIR`, database URL and so on) beyond the six listed. A later task adds what it needs.
- Committing datasets, CSVs, Parquet or model files.

## Assumptions
- **`Metrics` bounds.** `Metrics` fields carry the contract's 0..1 and `>= 0` bounds, and `roc_auc` defaults to None. Reason: the issue lists only the types, the contract is authoritative, and `rocAuc` is not in its `required` list.
- **`Health` as an aliased model.** `Health` uses the camelCase alias config with `active_model`, and the field stays required but nullable. Reason: the issue says so, and `test_health.py` expects the `activeModel` key always present.
- **HTTP error titles.** The `StarletteHTTPException` problem uses the standard HTTP phrase as `title`. Reason: the issue does not name titles, and RFC 9457 recommends the phrase for `about:blank`.
- **Validation `detail` format.** The `400` detail drops the leading `body`/`query` location and joins up to three errors with `"; "`. Reason: "short readable summary" is unspecified, and this keeps it short.
- **Shared annotated types.** `VersionStr` and `Sha256Str` are reusable annotated types. Reason: the issue says the later path parameter needs the same version rule.
- **The `version` pattern.** It applies only to `RetrainRequest` and `SetActiveModelRequest` inputs, not to `version` in the `TrainedModel` and `ActiveModel` responses. Reason: the issue scopes it to input fields.
- **Doc update.** The AGENTS.md "Code layout" note is added. Reason: later tasks need to find the `protected` router and problem helpers, and that is the doc update this change calls for.
