# End-to-end lifecycle test, OpenAPI guard, /score benchmark and docs

> Issue #18: Add an end-to-end train-activate-score test, a latency check and update the docs

## Summary
- Add one test that runs the whole lifecycle the decision-service drives: retrain, activate, score, health, a second version, and a rejected activation. It runs against the existing moto bucket.
- Add a test that pins the six contract operations and their operationIds, and add the one missing `operation_id="health"` in `app/main.py`.
- Add a manual stdlib-only benchmark, `scripts/bench_score.py`, that reports p50/p95/p99 for `/score`. It is not run in CI.
- Update `README.md` (status "MVP", an env var table, how to run the benchmark) and `AGENTS.md` (status, no `MODEL_DIR`, complete module layout).
- No endpoint or behaviour changes.

## Context
- **App wiring**: `app/main.py` creates `app` and `app.state.registry = ModelRegistry()`, defines `GET /health` (it currently has no `operation_id`), and includes the `protected` router (token required) with `app/routes/active_model.py` (`setActiveModel`, `getActiveModel`), `app/routes/models.py` (`retrainModel`, `getModel`) and `app/routes/score.py` (`scoreTransaction`).
- **Settings and store**: `app/config.py` `Settings` has `scoring_service_token`, `s3_endpoint`, `s3_bucket` (default `models`), `s3_access_key`, `s3_secret_key` and `s3_region` (default `us-east-1`), cached by `get_settings()`. `app/storage.py` `get_store()` is cached as well. The seed env vars (`DATABASE_URL`, `SEED_CUSTOMERS`, `SEED_MONTHS`, `SEED_RANDOM_SEED`, `USD_TO_COP`, `SEED_DATA_DIR`, `KAGGLE_USERNAME`, `KAGGLE_KEY`) are read in `app/seed/__main__.py` and already documented in the README's "Seed job" table.
- **Existing test pattern to reuse**: `tests/test_retrain.py` and `tests/test_active_model.py` define an `api` fixture. It resets `app.state.registry`, overrides `get_settings` with `Settings(scoring_service_token=TOKEN)` and `get_store` with the `model_store` fixture from `tests/conftest.py` (a moto `models` bucket), then removes the overrides on teardown. `tests/conftest.py` also has the `score_request` fixture (the contract's `/score` example). `tests/factories.py` has `make_training_rows(n, fraud_rate, seed)`. The tests import it as `from factories import make_training_rows`.
- **Behaviour under test** (already implemented): `/retrain` stores `{version}/model.txt` and `{version}/metadata.json` and never activates. `ModelRegistry.activate()` in `app/serving.py` rejects a SHA-256 mismatch with 422 and keeps the current model. `/score` returns 503 with no model loaded. `/health` returns `{"status": "DEGRADED", "activeModel": null}` or `{"status": "UP", "activeModel": "<v>"}`.
- **Contract** (`<main checkout>/../monedasegura-infra/docs/api/scoring-api.yaml`): its operationIds are `scoreTransaction`, `retrainModel`, `getActiveModel`, `setActiveModel`, `getModel` and `health`. `RetrainRequest` has `version`, `trigger` (`SCHEDULED`/`MANUAL`), `rows` and `randomSeed` (default 42). Tests must not read this file.
- **Docs**: `README.md` line 5 says `**Status:** skeleton`. `AGENTS.md` line 8 is the status line, and line 45 mentions `MODEL_DIR`. AGENTS.md already has a `### Code layout` list, but the list is missing `app/main.py`, `app/routes/models.py` and `app/routes/score.py`. AGENTS.md already has a "Software factory" section.
- **Lint**: `ruff check .` and `ruff format --check .` (in `pyproject.toml`, line length 100, rules E/F/I/B/UP) cover a new `scripts/` directory automatically. No `scripts/` directory exists yet.

## Requirements
1. `app/main.py`: add `operation_id="health"` to the `@app.get("/health", ...)` decorator. Make no other change to any route.
2. Create `tests/test_end_to_end.py` with one test function that runs the steps below in order. It uses the same `api`-style fixture as `tests/test_retrain.py`: a fresh `ModelRegistry`, a `get_settings` override with a test token, a `get_store` override with the `model_store` fixture, and teardown that removes the overrides and resets the registry. The rows come from `make_training_rows(2000)`, dumped with `model_dump(by_alias=True)`. The score body is the `score_request` fixture.
   1. `GET /health` (no token) returns `{"status": "DEGRADED", "activeModel": None}`. `POST /score` returns 503 with `application/problem+json`.
   2. `POST /retrain` with `version: "v1"` and `trigger: "MANUAL"` returns 201. `GET /health` is still DEGRADED.
   3. `PUT /active-model` with `v1` and the `artifactUri` and `sha256` from step 2's response returns 200 with `version: "v1"`. `GET /health` returns `{"status": "UP", "activeModel": "v1"}`.
   4. `POST /score` returns 200, with `modelVersion == "v1"`, `transactionId` equal to the request's, and `0 <= score <= 1`.
   5. `POST /retrain` with `version: "v2"` and `randomSeed: 7` returns 201. Activating it with its returned `artifactUri`/`sha256` returns 200. `POST /score` then reports `modelVersion == "v2"`. `GET /models/v1` returns 200 with `version == "v1"`.
   6. `PUT /active-model` with `v1`, v1's `artifactUri` and a wrong hash (for example `"0" * 64`) returns 422 problem+json. Afterwards `GET /active-model` returns `version == "v2"` and `/health` reports `activeModel: "v2"`.
3. Create `tests/test_openapi.py`. It asserts that the set of `(METHOD, path, operationId)` triples in `app.openapi()["paths"]` is exactly `{("POST","/score","scoreTransaction"), ("POST","/retrain","retrainModel"), ("GET","/active-model","getActiveModel"), ("PUT","/active-model","setActiveModel"), ("GET","/models/{version}","getModel"), ("GET","/health","health")}`. The expected set is hard-coded in the test.
4. Create `scripts/bench_score.py`, a stdlib-only argparse CLI:
   - It takes `--url` (the service base URL, default `http://localhost:8000`; the script posts to `<url>/score`), `--token` (the `X-Service-Token` value, required) and `--n` (int, default 1000).
   - It embeds the contract's `/score` request example as a constant (the same body as the `score_request` fixture in `tests/conftest.py`) and sends it `n` times, sequentially, with `urllib.request`.
   - It prints p50, p95 and p99 of the client-measured round trip in ms and of the response's `latencyMs`.
   - If the service answers 503, it prints a message saying no model is loaded and exits 1. Any other non-200 answer also exits 1 with the status code printed.
   - It has a module docstring and a `main()` behind `if __name__ == "__main__":`. It imports nothing from `app/` and nothing outside the stdlib.
5. `README.md`:
   - Change the status to `MVP`.
   - Add a service configuration table with `SCORING_SERVICE_TOKEN`, `S3_ENDPOINT`, `S3_BUCKET`, `S3_ACCESS_KEY`, `S3_SECRET_KEY` and `S3_REGION`, giving each one's default from `app/config.py` and its meaning. The existing Seed job table keeps `DATABASE_URL`, `SEED_CUSTOMERS`, `SEED_MONTHS`, `SEED_RANDOM_SEED`, `USD_TO_COP`, `SEED_DATA_DIR`, `KAGGLE_USERNAME` and `KAGGLE_KEY`. Every variable in the issue's list must appear in the README.
   - Add a short "Benchmark" section: start the service, activate a model, then run `python scripts/bench_score.py --url http://localhost:8000 --token <token> --n 1000`. Say what it prints, that it exits 1 on 503, and that it is manual and not run in CI.
6. `AGENTS.md`:
   - Replace the status line (line 8) with one that lists the implemented endpoints: `POST /score`, `POST /retrain`, `GET /models/{version}`, `PUT/GET /active-model`, `GET /health`, plus the seed job.
   - Replace `Model files live in \`MODEL_DIR\`` with: model files live only in the `models` bucket (S3 API); `/score` serves from memory. Keep "downloads in `/data`".
   - Complete the existing `### Code layout` list so it covers `app/main.py`, `app/config.py`, `auth.py`, `problems.py`, `schemas.py`, `features.py`, `storage.py`, `training.py`, `serving.py`, every module in `app/routes/` (add `models.py` and `score.py`) and `app/seed/`, plus `scripts/bench_score.py`.
   - Name every env var from the issue's list. The `app/config.py` bullet names the service vars, the `app/seed/__main__.py` part names the seed vars, and both point to the README tables for defaults.
   - Do not add, move or duplicate the "Software factory" section.
7. Every test stays offline: moto only, no network, no Postgres, no sibling-repo reads.

## Acceptance criteria
1. `pytest tests/test_end_to_end.py tests/test_openapi.py` passes with no network access. Verify with `grep -n "requests\|httpx\|monedasegura-infra\|urlopen" tests/test_end_to_end.py tests/test_openapi.py`: the only match allowed is `TestClient`, which runs in-process.
2. `tests/test_end_to_end.py` contains the six steps of Requirement 2 in order: health and score before any retrain, a DEGRADED health check after retrain, UP `v1` after activation, a score with `v1`, then `v2` with `randomSeed` 7 plus `GET /models/v1`, then the wrong-hash 422 with `v2` still active. Check by reading the file.
3. `python -c "from app.main import app; print(app.openapi()['paths']['/health']['get']['operationId'])"` prints `health`.
4. `tests/test_openapi.py` fails if any operationId is renamed or any operation is added or removed. Check by reading the file: it compares a hard-coded exact set, not a subset.
5. `python scripts/bench_score.py --help` exits 0 and lists `--url`, `--token` and `--n`.
6. `ruff check scripts/bench_score.py && ruff format --check scripts/bench_score.py` passes. `grep -nE "^(import|from) " scripts/bench_score.py` shows only stdlib modules.
7. Against a running service with no model loaded (`SCORING_SERVICE_TOKEN=t uvicorn app.main:app --port 8000`), `python scripts/bench_score.py --token t --n 5` exits 1 and says no model is loaded.
8. `grep -n MODEL_DIR README.md AGENTS.md` prints nothing.
9. Every one of `SCORING_SERVICE_TOKEN S3_ENDPOINT S3_BUCKET S3_ACCESS_KEY S3_SECRET_KEY S3_REGION DATABASE_URL SEED_CUSTOMERS SEED_MONTHS SEED_RANDOM_SEED USD_TO_COP SEED_DATA_DIR KAGGLE_USERNAME KAGGLE_KEY` is found by `grep -c` in both `README.md` and `AGENTS.md`.
10. `README.md` shows `**Status:** MVP` and has a benchmark section with the `scripts/bench_score.py` command.
11. `AGENTS.md` has exactly one `## Software factory` heading (`grep -c "^## Software factory" AGENTS.md` prints `1`). Its status line names the six endpoints, and its Code layout lists `app/routes/models.py`, `app/routes/score.py`, `app/main.py` and `scripts/bench_score.py`.
12. `git diff origin/develop --stat` shows no changes under `app/` other than the one-line `operation_id` addition in `app/main.py`.

## Out of scope
- New endpoints, new settings, or any behaviour change to retrain, activate, score, health or storage. The only exception is the `operation_id="health"` addition.
- Running the benchmark in CI, adding it to `factory/checks.sh` or `.github/workflows/ci.yml`, or adding a pytest that starts a server for it.
- Load testing, concurrency or threads in the benchmark, and third-party HTTP clients (`requests`, `httpx`).
- Measuring on the deployed VM.
- Changes to `monedasegura-infra` or any other repo. Tests reading the sibling repo's YAML.
- Refactoring the existing `api` fixtures in other test files into `conftest.py`.
- Adding a "Software factory" section to AGENTS.md, or editing the existing one.
- Editing `factory/checks.sh` or `factory/config.json` (protected).

## Assumptions
- "v2 (seed 7)" means the `/retrain` request's `randomSeed: 7` with the same 2000 rows. Reason: `randomSeed` is the contract field that controls training reproducibility.
- `--url` is the service base URL, defaulting to `http://localhost:8000`, and the script appends `/score`. Reason: this matches the README's `uvicorn` port.
- `--token` is a required flag, not read from the environment. Reason: the issue names `--token` as the input, and the smallest change is the flag alone.
- Non-200 answers other than 503 also make the benchmark exit 1. Reason: percentiles over failed requests are meaningless.
- The benchmark embeds its own copy of the contract example. Reason: `tests/` is excluded from the Docker image and is not importable as a package, and scripts must not read the sibling repo.
- The service env vars go in a new README table next to the existing Seed job table, not one merged table. Reason: it keeps the existing seed docs intact.
- AGENTS.md names every env var, with defaults left to the README. Reason: acceptance criterion 3 of the issue asks that both files list them.
- No dedicated test for `bench_score.py`. Reason: the issue says it is not run in CI, and `--help` plus lint are its checks.
