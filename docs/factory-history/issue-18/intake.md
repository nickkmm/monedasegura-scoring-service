DECISION: ACCEPT
RISK: low
SURFACES: none
RESCOPED: no

## Summary
- Accepted as written. The task adds tests, a manual benchmark script and doc updates. Service behaviour does not change.
- Both dependencies are already in `develop`: `/retrain` (#14) and `/score` (#17).
- The only code change is one missing `operation_id="health"` on `GET /health`.
- Risk is low because nothing here touches data, auth logic or request handling.

## Scope
Build what the issue specifies:
- **End-to-end test** (`tests/test_end_to_end.py`). It uses a moto bucket and overrides settings to supply the token, and runs these steps in order:
  1. `/health` is DEGRADED and `/score` returns 503.
  2. `POST /retrain` v1 with `make_training_rows(2000)` returns 201, and `/health` is still DEGRADED.
  3. `PUT /active-model` with the returned `artifactUri` and `sha256` returns 200, and `/health` is UP with v1.
  4. `/score` returns 200 with `modelVersion: v1`.
  5. Retrain v2 with seed 7 and activate it. Scores report v2, and `GET /models/v1` still returns 200.
  6. `PUT /active-model` for v1 with a wrong hash returns 422, and `GET /active-model` still reports v2.
- **OpenAPI guard** (`tests/test_openapi.py`). `app.openapi()` must contain exactly these six operations with the contract's operationIds: `scoreTransaction`, `retrainModel`, `getActiveModel`, `setActiveModel`, `getModel`, `health`. The expected values are hard-coded in the test, because tests must not read the sibling repo. Add `operation_id="health"` to `GET /health`, the only route without one.
- **Benchmark** (`scripts/bench_score.py`). It takes `--url`, `--token` and `--n` (default 1000), uses only the stdlib `urllib`, and sends the contract's example request to `/score` one at a time. It prints p50, p95 and p99 for the round trip and for `latencyMs`, and exits 1 on a 503. `--help` must work, and the script must pass ruff lint and format. It is not run in CI.
- **README.md**: change the status to "MVP". Add a table of every env var listed in the issue (all of them exist in `app/config.py` and `app/seed/__main__.py`), and explain how to run the benchmark.
- **AGENTS.md**:
  - The status line lists the implemented endpoints.
  - Replace the `MODEL_DIR` sentence with: model files live only in the `models` bucket (S3 API), and `/score` serves from memory.
  - Add the module layout.
  - Leave the existing "Software factory" section as it is. Do not add or duplicate it.
- **Left out**: new endpoints or any other behaviour change, load testing in CI, measuring on the VM, and changes to other repos.

## Why
The routes in `app/routes/` already set five of the six contract operationIds. Only `/health` in `app/main.py` is missing one. `tests/conftest.py` and `tests/factories.py` already provide the moto bucket and `make_training_rows`, so the end-to-end test only needs to combine existing pieces. The wrong-hash 422 and "previous model keeps serving" behaviour matches `setActiveModel` in `scoring-api.yaml`.
