STATUS: READY

# Build: PUT/GET /active-model with a checked, atomic model swap and a real /health

## Summary
- Adds an in-memory `ModelRegistry` (`app/serving.py`) that starts empty and only swaps in a model after fetch, SHA-256, parse, feature-name and warm-up checks.
- Adds `PUT /active-model` / `GET /active-model` behind `X-Service-Token`; `/health` now reports `UP` plus the served version, or `DEGRADED`/null.
- Adds `default_features()` (features.md defaults) for the warm-up prediction.
- Tests cover every acceptance criterion with moto S3 and a LightGBM model trained inline; draft PR #23.

## Changes
- `app/features.py`: `default_features()` with the requirement-1 values.
- `app/serving.py` (new): `LoadedModel` frozen dataclass; `ModelRegistry` with `current` and a `threading.Lock` held only around the assignment; `activate()` runs the six steps in order and maps failures to `ProblemError` (404 missing file, 400 malformed URI, 422 hash mismatch / invalid model file incl. non-UTF-8 / wrong feature vector / warm-up failure). Logs one INFO line on success (version, URI, ms) and one WARNING per failure (version, URI, reason). `get_registry(request)` returns `request.app.state.registry`.
- `app/routes/__init__.py`, `app/routes/active_model.py` (new): `APIRouter` with plain-`def` `PUT /active-model` (`setActiveModel`, body `SetActiveModelRequest`, `Depends(get_store)`, `Depends(get_registry)`) and `GET /active-model` (`getActiveModel`, 404 "No model loaded" when empty).
- `app/main.py`: `app.state.registry = ModelRegistry()` at app creation; `protected.include_router(active_model.router)` above `app.include_router(protected)`; `/health` reads the registry (comment updated). `Depends` defaults use the repo's existing `# noqa: B008 - FastAPI dependency` idiom.
- `tests/test_active_model.py` (new): AC 1-6 and 9; fresh registry and overrides per test, restored afterwards.
- `tests/test_health.py`: keeps the DEGRADED/null test; adds UP + 200 without a token with a loaded model (restores an empty registry).
- `tests/test_features.py`: `default_features()` values and `to_frame` columns.
- `AGENTS.md` Code layout: `app/serving.py`, `app/routes/active_model.py`, `default_features()`, and the route-module wiring line.

## Acceptance criteria
1. [x] Empty registry: `GET /active-model` 404 problem+json "No model loaded"; `/health` DEGRADED/null: `test_empty_registry_has_no_active_model`, `test_health_reports_degraded_without_a_model` pass.
2. [x] `put_model("v1")` then PUT returns 200 v1 with ISO-8601 `loadedAt`; GET returns same `loadedAt`; `/health` UP/v1: `test_activate_a_stored_model` passes.
3. [x] With v1 active, wrong hash -> 422 "SHA-256 mismatch...", missing key -> 404, non-model object -> 422 "Invalid model file", renamed-columns model -> 422 "Model was trained on a different feature vector"; v1 and its `loadedAt` unchanged after each: `test_failed_activations_keep_the_served_model` passes (plus `test_non_utf8_artifact_is_an_invalid_model`).
4. [x] v1 -> v2 -> v1 -> v1 again, each 200 and reported by GET and `/health`: `test_switch_versions_and_roll_back` passes.
5. [x] `sha256: "abc"` -> 400, `artifactUri: "models/v1/model.txt"` -> 400, PUT/GET without token -> 401, served model unchanged, `/health` 200 without token before and after: `test_bad_requests_keep_the_served_model` passes.
6. [x] One INFO record from `app.serving` containing the version on success; exactly one WARNING on failure: `test_activation_is_logged` passes.
7. [x] `default_features()` values: `test_default_features_use_the_catalog_defaults` passes.
8. [x] `grep -n "serving.py\|routes/active_model.py\|default_features" AGENTS.md` shows lines 54, 56, 57.
9. [x] `python -c "from app.main import app; ..."` printed `{'put': 'setActiveModel', 'get': 'getActiveModel'}`; also `test_openapi_operation_ids` passes.

## Validation
- `bash <main checkout>/factory/checks.sh` from the worktree: ruff check passed, ruff format --check passed (58 files), pytest 49 passed.
- `pytest tests/test_active_model.py tests/test_health.py tests/test_features.py`: 15 passed; reordered `pytest tests/test_health.py tests/test_auth.py tests/test_active_model.py`: 15 passed (no state leaks between modules).

## Log
### Round 1
Implemented spec.md from scratch: created the worktree `.venv` and installed `.[dev]`, added `default_features()`, `app/serving.py`, `app/routes/active_model.py`, wired them in `app/main.py`, wrote the tests and updated AGENTS.md. Fixed ruff B008 with the existing `noqa` idiom from `app/auth.py` and one format nit. Three commits pushed to `factory/003-add-put-get-active`; opened draft PR https://github.com/nickkmm/monedasegura-scoring-service/pull/23 against `develop`.
