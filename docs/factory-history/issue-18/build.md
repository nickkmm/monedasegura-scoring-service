STATUS: READY

# Build: End-to-end lifecycle test, OpenAPI guard, /score benchmark and docs

## Summary
- New `tests/test_end_to_end.py` runs the whole lifecycle on moto: retrain, activate, score, a second version, then a wrong-hash 422 that keeps v2 serving.
- New `tests/test_openapi.py` pins the exact six contract `(method, path, operationId)` triples with no exclusions; `app/main.py` gains `operation_id="health"`.
- Round 2: the test-only auth probe route is hidden from the schema (`include_in_schema=False`) instead of being filtered in the guard; the benchmark rejects `--n < 1` and reports unreachable services.
- New `scripts/bench_score.py`, a manual stdlib-only `/score` benchmark (p50/p95/p99, exits 1 on 503 or any non-200).
- Draft PR: https://github.com/nickkmm/monedasegura-scoring-service/pull/29

## Changes
- `app/main.py`: `operation_id="health"` added to the `/health` decorator (one line, no other change).
- `tests/test_end_to_end.py`: `api` fixture copied from `tests/test_retrain.py` (fresh registry, `get_settings`/`get_store` overrides, teardown), and one test `test_train_activate_score_lifecycle` with the six steps of Requirement 2, in order, each marked by a numbered comment. Rows are `make_training_rows(2000)` dumped with `by_alias=True`; the score body is the `score_request` fixture.
- `tests/test_openapi.py`: compares a hard-coded set of six triples with the set built from every operation in `app.openapi()["paths"]` using `==`, with no exclusions.
- `tests/test_auth.py`: its `GET /_test/protected` probe route, which it mounts on the shared `app`, now has `include_in_schema=False`, so it never shows up in the OpenAPI schema (the route still works for the auth tests).
- `scripts/bench_score.py`: argparse CLI (`--url` default `http://localhost:8000`, `--token` required, `--n` default 1000). It embeds the contract `/score` example, posts it `n` times one after another with `urllib.request`, and prints p50/p95/p99 of the round trip and of `latencyMs`. On 503 it prints "No model loaded (503)..." and exits 1; on any other HTTP error it prints the status and exits 1. Has a module docstring and `main()` behind `if __name__ == "__main__":`. Stdlib only. `--n` below 1 is a usage error (exit 2); an unreachable service (`URLError`) prints `Cannot reach <url>: <reason>` and exits 1.
- `README.md`: status `MVP`; new "Configuration" table (`SCORING_SERVICE_TOKEN`, `S3_ENDPOINT`, `S3_BUCKET`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_REGION`, with the defaults from `app/config.py`); new "Benchmark" section. The Seed job table is unchanged.
- `AGENTS.md`: status line lists the six endpoints plus the seed job; the `MODEL_DIR` sentence now says model files live only in the `models` bucket (S3 API), `/score` serves from memory, and downloads go in `/data`; Code layout adds `app/main.py`, `app/routes/models.py`, `app/routes/score.py` and `scripts/bench_score.py`; the `app/config.py` bullet names the service vars and the `app/seed/__main__.py` part names the seed vars, both pointing to the README tables. The Software factory section is untouched.

## Acceptance criteria
1. [x] Offline pass: `pytest tests/test_end_to_end.py tests/test_openapi.py` -> `2 passed`. `grep -n "requests\|httpx\|monedasegura-infra\|urlopen" tests/test_end_to_end.py tests/test_openapi.py` -> no matches. Storage is the moto `model_store` fixture.
2. [x] Six steps in order in `tests/test_end_to_end.py` (comments 1 to 6): DEGRADED health + 503 problem+json score; retrain v1 201 + still DEGRADED; activate v1 200 + UP v1; score 200 with `modelVersion == "v1"`, the same `transactionId`, `0 <= score <= 1`; retrain v2 with `randomSeed: 7`, activate 200, score reports v2, `GET /models/v1` 200 with version v1; wrong hash `"0" * 64` -> 422 problem+json, `GET /active-model` v2, health `activeModel` v2.
3. [x] `python -c "from app.main import app; print(app.openapi()['paths']['/health']['get']['operationId'])"` -> `health`.
4. [x] `tests/test_openapi.py` asserts `operations == CONTRACT_OPERATIONS`, an exact set equality against the hard-coded set with no filter. It passes alone (`pytest tests/test_openapi.py` -> 1 passed) and in the full run (118 passed).
5. [x] `python scripts/bench_score.py --help` -> exit 0, the usage lists `--url URL`, `--token TOKEN`, `--n N`.
6. [x] `ruff check scripts/bench_score.py && ruff format --check scripts/bench_score.py` -> "All checks passed!", "1 file already formatted". The imports are only `argparse, json, statistics, sys, time, urllib.error, urllib.request`.
7. [x] With `SCORING_SERVICE_TOKEN=t uvicorn app.main:app --port 5150` (my job port, not 8000), `/health` -> DEGRADED and `python scripts/bench_score.py --url http://localhost:5150 --token t --n 5` printed `No model loaded (503): activate one with PUT /active-model first.` and exited 1. With a wrong token it printed `Unexpected status 401 ...` and exited 1. The server was stopped afterwards.
8. [x] `grep -n MODEL_DIR README.md AGENTS.md` -> nothing.
9. [x] `grep -c` counts are >= 1 in both README.md and AGENTS.md for all 14 variables.
10. [x] README line 5 shows `**Status:** MVP`. `## Benchmark` holds `python scripts/bench_score.py --url http://localhost:8000 --token <token> --n 1000`.
11. [x] `grep -c "^## Software factory" AGENTS.md` -> `1`. The status line names `POST /score`, `POST /retrain`, `GET /models/{version}`, `PUT/GET /active-model` and `GET /health`. Code layout lists `app/main.py`, `app/routes/models.py`, `app/routes/score.py` and `scripts/bench_score.py`.
12. [x] `git diff origin/develop --stat -- app/` -> `app/main.py | 2 +-` (the one `operation_id` line). Outside `app/`, the only change to an existing test is the `include_in_schema=False` line in `tests/test_auth.py`.

## Validation
- `bash factory/checks.sh` (from the worktree, with a fresh `.venv`): pass. ruff check and format are clean; pytest gives 118 passed, 4 skipped (the Postgres seed test is skipped without `TEST_DATABASE_URL`).
- Round 2: `bash factory/checks.sh` -> 118 passed, 4 skipped, ruff clean. `pytest tests/test_openapi.py` alone -> 1 passed. `python scripts/bench_score.py --token t --n 0` -> "error: --n must be at least 1", exit 2. Against port 5150 with no server listening -> "Cannot reach http://localhost:5150/score: ...", exit 1.
- The manual benchmark run against a live server on port 5150 (503 and 401 paths) worked as described above. The success path (a model loaded) was not run live, because that needs an S3 store. Only the percentile code is untested.

## Log
### Round 1
I implemented the spec from scratch: the `operation_id` line, the two new tests, the benchmark script, and the README and AGENTS.md updates. Then I made the OpenAPI test ignore the test-only `/_test/` probe route that `tests/test_auth.py` adds to the shared app. The four commits are pushed and draft PR #29 is open against `develop`.

### Round 2
I addressed review-code.md (VERDICT: CHANGES):
- Finding 1, the `/_test/` filter in `tests/test_openapi.py`: I added `include_in_schema=False` to the probe route in `tests/test_auth.py` and removed the filter and its comment, so the guard compares every operation against the exact set. It passes alone and in the full suite.
- Note, `--n 0` traceback: I fixed it with `parser.error` when `n < 1`.
- Note, `URLError` traceback: I fixed it by printing a short message and exiting 1. HTTP errors are still handled first, so the 503 and non-200 paths are unchanged.
- Note, the commit trailer: I didn't change it, because it is the attribution the environment requires.
