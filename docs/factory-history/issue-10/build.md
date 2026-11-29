STATUS: READY

# Build: Shared base: settings, service-token auth, problem+json errors, contract schemas, feature vector

## Summary
- Adds `app/config.py`, `app/problems.py`, `app/auth.py`, `app/schemas.py` and `app/features.py`, plus the `protected` router in `app/main.py`.
- All errors are now RFC 9457 problem+json. Validation errors return `400`, and `X-Service-Token` fails closed when no token is configured.
- Pins the MVP runtime and dev dependencies and installs `libgomp1` in the Dockerfile.
- Four new test files (24 tests in total, all passing). `/health` behaviour and `tests/test_health.py` are unchanged.
- Not checked locally: the Docker image build (AC 2), because Docker isn't installed on this machine. CI's `docker build` step on PR #21 has to confirm it.

## Changes
- `pyproject.toml`: adds the runtime pins `pydantic-settings==2.16.3`, `lightgbm==4.7.0`, `numpy==2.5.5`, `pandas==3.1.1`, `scikit-learn==1.9.1`, `boto3==1.44.13` and `psycopg[binary]==3.3.9`, and the dev pin `moto[s3]==5.2.6`. The existing pins are unchanged.
- `Dockerfile`: adds the `libgomp1` apt install line right before `RUN pip install --no-cache-dir .`. Nothing else changes.
- `app/config.py`: adds `Settings(BaseSettings)` with the six fields and defaults from the spec, and `get_settings()` with `lru_cache`.
- `app/problems.py`: adds `ProblemError`, `problem_response()` (media type `application/problem+json`, `detail` left out when None) and `install_handlers()`, which registers three handlers:
  - `ProblemError` returns its own problem.
  - `RequestValidationError` returns `400 Bad Request`. Its detail lists up to 3 errors as `dotted.path: msg`, joined by `; `, without the `body`/`query`/... prefix.
  - Starlette `HTTPException` returns the same status, with the standard phrase as title and the exception's detail only when it differs from the phrase. It keeps the exception's headers.
- `app/auth.py`: adds `require_service_token`, which compares the encoded strings with `hmac.compare_digest`. It raises `ProblemError(401, "Unauthorized", "Missing or invalid X-Service-Token")` when the token is not configured, the header is missing or the token doesn't match.
- `app/schemas.py`: adds the contract models.
  - `Features` uses `extra="forbid"` and declares the 19 required fields in catalog order, with their bounds.
  - All other models share a `CamelModel` base (`to_camel` alias generator, `populate_by_name`).
  - `VersionStr` and `Sha256Str` are annotated types defined at module level.
- `app/features.py`: adds `FEATURE_SCHEMA_VERSION`, `FEATURE_NAMES`, `BOOLEAN_FEATURES`, `CATEGORICAL_FEATURES` and `CATEGORIES`, plus `to_frame()`. It builds `int8` booleans, a categorical `category` (unknown values become `"unknown"`) and `float64` for everything else.
- `app/main.py`: calls `install_handlers(app)` and defines the `protected` router. `app.include_router(protected)` is the last line, with a comment that new routes go above it (because `include_router` copies the routes). `/health` now uses `schemas.Health`, and the inline `Health` class is removed.
- `tests/conftest.py`: adds the `score_request` fixture, a literal copy of the contract's `/score` example.
- `tests/test_auth.py`, `tests/test_problems.py`, `tests/test_schemas.py`, `tests/test_features.py`: new tests for acceptance criteria 3 to 6.
- `AGENTS.md`: adds the "Code layout" subsection under "Rules for this repo".

## Acceptance criteria
1. [x] Dependencies install and import:
   - `.venv/Scripts/python -m pip install -q -e ".[dev]"` exited 0.
   - `python -c "import lightgbm, pandas, numpy, sklearn, boto3, psycopg, pydantic_settings, moto; print('ok')"` printed `ok` and exited 0.
   - `git diff origin/develop -- pyproject.toml` shows only added `==` pins.
2. [ ] The image builds and LightGBM imports in it. **Only partly verified.**
   - `Dockerfile` has the `libgomp1` line right before `pip install` (see `git diff origin/develop -- Dockerfile`).
   - `docker build` and `docker run` could not be run: there is no `docker` on this machine (`docker: command not found`). CI's `docker build` step on PR #21 has to confirm it.
3. [x] `pytest tests/test_auth.py`: 5 passed.
   - These cases return 401 with `application/problem+json`, `status` 401, title `Unauthorized` and type `about:blank`: no header, a wrong header, and a configured token `""` (with header `""` and with no header).
   - The right token returns 200.
   - `/health` with no header returns 200.
   - `get_settings` is overridden through `app.dependency_overrides` in a fixture that removes the override afterwards.
4. [x] `pytest tests/test_problems.py`: 4 passed.
   - An invalid body returns 400 problem+json with title `Bad Request` and detail starting `hour_of_day: `.
   - `GET /does-not-exist` returns 404 problem+json.
   - `ProblemError` returns its own problem.
   - `problem_response(500, "X")` has no `detail` key.
5. [x] `pytest tests/test_schemas.py`: 10 passed.
   - The contract example parses.
   - An extra key, a missing feature, `hour_of_day=24` and `customers_on_device=0` each raise `ValidationError`.
   - The `ScoreResponse` keys are exactly `transactionId, score, modelVersion, latencyMs`.
   - `"../x"` is rejected by both `RetrainRequest` and `SetActiveModelRequest`.
   - A non-hex sha256 is rejected.
6. [x] `pytest tests/test_features.py`: 4 passed.
   - There are 19 names, equal to the Requirement 8 tuple.
   - The frame has shape `(1, 19)` and the right column order.
   - `is_night` is `int8` with value 1, and the categories equal `list(CATEGORIES)`.
   - `crypto` becomes `unknown`.
   - `scenario` and `source` are not in the names.
7. [x] `/health` is unchanged:
   - `tests/test_health.py` is unchanged (`git diff --quiet origin/develop -- tests/test_health.py`) and passes.
   - `grep -n "class Health" app/main.py` returns nothing (exit 1).
   - `grep -n "class Health" app/schemas.py` matches line 100.
8. [x] The `AGENTS.md` "Code layout" subsection names the five modules and the `protected` router, and says to raise errors through `ProblemError`.

## Validation
- `bash <main checkout>/factory/checks.sh` (from the worktree): passed. Install OK, `ruff check .` OK, `ruff format --check .` OK, `pytest` 24 passed.
- The import check from AC 1: passed.
- `docker build`: not run, because Docker isn't available on this machine.
- `app/seed.py`, `docker-entrypoint.sh`, `factory/` and `.github/` are unchanged from `origin/develop`.

## Log
### Round 1
- Implemented the spec from scratch in three commits: dependencies and Dockerfile; the shared modules and tests; the AGENTS.md doc.
- Chose versions with `pip index versions` (latest available) and checked that they install on Python 3.12.10.
- Kept `# noqa: B008` on `Depends(get_settings)`, because ruff flags it without the noqa.
- Opened draft PR #21 (https://github.com/nickkmm/monedasegura-scoring-service/pull/21) against `develop`.
