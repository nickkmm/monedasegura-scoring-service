DECISION: ACCEPT
RISK: medium
SURFACES: security
RESCOPED: no

## Summary
- Accepted as written: this is the shared base (config, service-token auth, problem+json errors, contract schemas, feature vector module, dependencies) that every later endpoint task builds on.
- The spec is detailed and matches `scoring-api.yaml` (field names, bounds, sha256 pattern) and the env var names in `monedasegura-infra/docker-compose.yml`.
- No contract or data-model change is needed; the stricter `version` pattern is server-side input validation within the contract.
- Risk is medium because it adds authentication (fail-closed token check) and shared code that every later task depends on.

## Scope
Build exactly what issue #10 specifies, in one PR:
- Runtime dependencies (`pydantic-settings`, `lightgbm`, `numpy`, `pandas`, `scikit-learn`, `boto3`, `psycopg[binary]`) and dev dependency `moto[s3]`, pinned to exact versions that install on Python 3.12, keeping the existing pins. The Dockerfile installs `libgomp1` before `pip install` so LightGBM imports in the image.
- `Settings` read from `SCORING_SERVICE_TOKEN`, `S3_ENDPOINT`, `S3_BUCKET` (default `models`), `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_REGION` (default `us-east-1`), through a cached `get_settings()` that tests can override.
- RFC 9457 problem responses (`application/problem+json`, `type: about:blank`, `detail` omitted when absent): `ProblemError` maps to its own problem, request validation errors become `400 Bad Request` with a short readable detail (never `422`), and HTTP exceptions keep their status, so an unknown path returns a problem `404`.
- `X-Service-Token` check with a constant-time comparison. A missing header, a wrong value, or an empty configured token returns `401` problem+json (fail closed). A `protected` router carries this check for later routes. `/health` stays unauthenticated and behaves as it does today.
- Pydantic models for every schema in the contract. `Features` uses snake_case, forbids extra keys, and has the 19 required fields with the contract's bounds. Every other model uses camelCase JSON. `version` fields must match `^[A-Za-z0-9._-]{1,20}$`, and a bad value is a `400`. `Health` moves into the schemas module and keeps the `activeModel` key.
- A feature module with `FEATURE_SCHEMA_VERSION = "v1"`, the 19 names in catalog order, the boolean and categorical lists, the 14 sorted Sparkov categories plus `"unknown"`, and `to_frame()`. `to_frame()` produces the exact model input (ordered columns, `int8` booleans, a fixed categorical for `category` with unseen values mapped to `"unknown"`, `float64` numbers) and is shared by training and scoring. `scenario` and `source` never appear.
- Tests for acceptance criteria 2 to 5, using test-only routes. The tests must not read the sibling repo or need the network, Postgres or S3. `tests/test_health.py` keeps passing, and ruff, pytest and docker build stay green.

Out of scope, as the issue says: real endpoints (`/score`, `/retrain`, `/active-model`), S3 access, training, scoring logic and the seed job.

## Why
The repo is still a skeleton. `app/main.py` holds only `/health` with an inline `Health` model, and `pyproject.toml` lists only FastAPI, uvicorn and pydantic, so this foundation has to exist before any endpoint task. The fields, bounds and patterns in the issue match `docs/api/scoring-api.yaml` (for example `implied_speed_kmh` 0..2000, `hour_of_day` 0..23, `customers_on_device` >= 1, sha256 `^[0-9a-f]{64}$`), and the env var names match `docker-compose.yml`. The work is mostly declarative and well specified, so it can be reviewed as one PR.

## Questions
