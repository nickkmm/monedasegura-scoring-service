ESCALATE

## Summary
- Adds `app/routes/models.py` with `POST /retrain` (`retrainModel`) and `GET /models/{version}` (`getModel`), wired onto the token-protected router in `app/main.py`.
- `/retrain` returns 409 before training, maps insufficient data to 422, stores the model and metadata through `ModelStore`, and never touches the registry.
- Round 1: `GATE: PASS` (92 tests, 12 of them new), and both the code and security reviews are `VERDICT: PASS` with no findings.
- One small difference from the contract: `GET /models/{version}` returns 400 for an invalid version string, but `scoring-api.yaml` lists only 200/401/404 for that route. The issue asked for this 400.

## Why
The change does what the spec asks and stays inside intake's Scope. It adds no dependency, migration, env var, compose or CI change. The project rule says to recommend against merging until a person has checked any difference from a contract in `monedasegura-infra/docs/`. The 400 on `GET /models/{version}` is one, so a person should confirm it.

## Acceptance criteria
1. 201 with LIGHTGBM, featureSchemaVersion v1, the artifactUri and a sha256 that matches the moto object: met. I read `test_retrain_stores_and_reports_a_candidate` myself: it hashes the stored `v1/model.txt` bytes and compares them with the response.
2. metadata.json holds trigger, schema version, featureNames, categories, seed, fraction, bestIteration and a UTC trainedAt: met (`test_retrain_writes_full_metadata`). The handler builds exactly the spec's key set (checked in the diff).
3. A repeat request gets a 409, the bytes are unchanged, and train is not called: met (a spy on `app.routes.models.train`). In the code, the exists check runs before `train`.
4. A `VersionExistsError` race becomes a 409: met (monkeypatched `put_model`).
5. Single-class rows get a 422 and nothing is stored: met.
6. An extra feature key, validationFraction 0.9 and a bad version each get a 400: met.
7. Both routes return 401 without the token: met. Both are included on `protected`.
8. GET returns the same body as the 201, and the 404 and 400 cases hold: met. The 201 is built from the same metadata dict that is stored.
9. `/health` still reports DEGRADED with no active model: met. Neither route references the registry.
10. One INFO line on `app.routes.models`: met (caplog test).
11. OpenAPI operationIds and the `models` tag: met.

## For the human
Recommendation: don't merge yet

The code is clean and every criterion is met. Before merging, a person needs to make one decision:

- **Contract difference.** For an invalid version string (for example `bad version!` or more than 20 characters), `GET /models/{version}` returns `400` problem+json. In `monedasegura-infra/docs/api/scoring-api.yaml`, `/models/{version}` lists only `200`, `401` and `404`, and its path parameter has no pattern. The issue asked for this 400, and it reuses the `VersionStr` pattern that already exists in `app/schemas.py`. Choose one:
  - accept it and add `'400': { $ref: '#/components/responses/BadRequest' }`, plus optionally the version pattern, to the contract in a `monedasegura-infra` PR;
  - or ask for the route to return 404 for invalid versions instead.
- **Not blocking, worth a follow-up.** These come from the security review and are older than this change:
  - `RetrainRequest.rows` has no upper bound, and training runs synchronously.
  - `ModelStore.put_model` checks and then writes without a conditional put (`IfNoneMatch="*"`), so two `/retrain` calls racing on the same version could overwrite each other's files.
  - AGENTS.md's code layout list doesn't mention `app/routes/models.py`.

Files to look at:
- `app/routes/models.py` (new)
- `app/main.py` (one include line)
- `tests/test_retrain.py`
- `../monedasegura-infra/docs/api/scoring-api.yaml` (lines 177-199)
