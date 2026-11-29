ESCALATE

## Summary
- Adds an end-to-end lifecycle test (retrain, activate, score, v2, wrong-hash 422), an exact OpenAPI operation guard, a manual stdlib-only `/score` benchmark, and README/AGENTS.md updates.
- The only app change is one line, `operation_id="health"` on `GET /health` in `app/main.py`.
- Round 1 review asked for one fix: the OpenAPI guard filtered out `/_test/` paths. Round 2 fixed it at the source, so the guard now compares the exact set. Round 2 gate PASS (118 passed, 4 skipped) and review PASS.
- None of the escalation triggers apply: no auth, migration, env var, compose, CI or dependency change, and nothing differs from the contract.
- Escalated only because a person always merges in this project. Recommendation: merge.

## Why
Every spec criterion is met and the evidence holds up. I spot-checked the six contract operationIds against `scoring-api.yaml`, the absence of `MODEL_DIR`, the env var counts in both docs, the README defaults against `app/config.py`, the stdlib-only imports and `bench_score.py --help`. The diff stays inside intake's Scope. The docs only describe env vars that already exist; none are added or changed.

## Acceptance criteria
1. End-to-end and OpenAPI tests pass offline: met. Both pass in the round-2 checks.log, and the tests use only TestClient and the moto `model_store` fixture.
2. Six lifecycle steps in order: met. I read `tests/test_end_to_end.py`; steps 1 to 6 match Requirement 2, including `randomSeed: 7`, `GET /models/v1`, and `"0" * 64` giving 422 with v2 still active.
3. `/health` operationId is `health`: met. See the one-line diff in `app/main.py`.
4. The OpenAPI guard is an exact set: met. `assert operations == CONTRACT_OPERATIONS` has no filter, and the test probe route is now `include_in_schema=False`. The six triples match the contract's operationIds (I checked them).
5. `bench_score.py --help` lists `--url`, `--token` and `--n`: met. I ran it myself.
6. The benchmark is lint-clean and stdlib-only: met. ruff is clean in the gate, and the imports are argparse, json, statistics, sys, time and urllib.
7. The benchmark exits 1 with no model loaded: met per build.md. It was tested live on port 5150 instead of 8000, which doesn't matter. The success path (percentiles over real responses) was not run live.
8. No `MODEL_DIR` in README.md or AGENTS.md: met. My grep finds nothing.
9. All 14 env vars are in both files: met. My grep counts are at least 1 for every variable in both files.
10. README shows Status MVP and a Benchmark section: met. I read the diff.
11. AGENTS.md has a single Software factory section, an updated status line and a complete layout: met. I read the diff.
12. The only `app/` change is the `operation_id` line: met. The diff stat shows `app/main.py | 2 +-`.

## For the human
Recommendation: merge

Reasons: all acceptance criteria are met, the gate and review passed in round 2, and the scope is tests, a manual script and docs. None of this project's hold conditions apply: the PR doesn't touch JWT or auth logic, migrations, env vars, `docker-compose.yml`, or the contract.

Optional checks before merging:
- `scripts/bench_score.py`: the success path that prints percentiles was never run against a live service with a model loaded. Consider one manual run with an active model.
- `README.md`: the new Configuration table's wording for `S3_ENDPOINT`, `S3_ACCESS_KEY` and `S3_SECRET_KEY`. The defaults match `app/config.py`.
- `tests/test_end_to_end.py` and `tests/test_openapi.py`: a quick read.
- `tests/test_auth.py`: the one-line `include_in_schema=False` change on the test-only probe route.
