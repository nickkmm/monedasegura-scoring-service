ESCALATE

## Summary
- Adds `app/routes/models.py` with `POST /retrain` (`retrainModel`) and `GET /models/{version}` (`getModel`). Both are on the token-protected router in `app/main.py`.
- Round 2 applied feedback-1 (@LauCZ41): an invalid version on `GET /models/{version}` now returns 404, not 400. That was the only contract difference in round 1, and it is now resolved.
- Round 2: `GATE: PASS` at `4b10645` (the branch HEAD), with 92 tests passing, 12 of them new. The code and security reviews are both `VERDICT: PASS` with no findings.
- No dependency, migration, env var, compose, CI or JWT/token-handling change. Nothing touches the in-memory active model.

## Why
Every acceptance criterion is met. Criterion 8 now follows feedback-1 (404 instead of 400), which matches `scoring-api.yaml`. The change stays inside intake's Scope and now agrees with the contract (`/retrain` lists 400/409/422, and `/models/{version}` lists 200/401/404). The review notes are all older than this change and don't block it. A person always merges in this project, so this is marked ESCALATE with a merge recommendation.

## Acceptance criteria
1. 201 with LIGHTGBM, featureSchemaVersion v1, artifactUri `s3://models/v1/model.txt`, camelCase metrics, and a sha256 equal to the hash of the moto object: met (`test_retrain_stores_and_reports_a_candidate`).
2. metadata.json has the full key set: met (`test_retrain_writes_full_metadata`). I checked the diff, and the handler builds exactly the spec's keys.
3. A repeat request gets a 409, the bytes are unchanged, and `train` is not called: met. A spy covers it, and in the code `store.exists` runs before `train`.
4. A `VersionExistsError` race becomes a 409: met (monkeypatched `put_model`).
5. Single-class rows get a 422 and nothing is stored: met.
6. An extra feature key, `validationFraction: 0.9` and a bad body version each get a 400: met.
7. Both routes return 401 without the token: met. Both are included on `protected`.
8. GET returns the same body as the 201, and v9 is a 404: met. Per feedback-1, invalid versions are now 404 and not 400. I read `test_get_model_errors` myself. It asserts a 404 for `bad%20version!` and for a 21-character version, and it uses a spy to show that `get_metadata` is never called.
9. `/health` is still DEGRADED with no active model: met. Neither route references the registry.
10. One INFO line on `app.routes.models`: met (caplog test).
11. The operationIds and the `models` tag: met.

## For the human
Recommendation: merge

- The contract difference from round 1 is fixed the way feedback-1 asked. `GET /models/{version}` validates the version against `VersionStr` before it calls S3, and returns the 404 problem for invalid values. This matches `scoring-api.yaml` lines 177-199.
- The spec's requirement 4 and criterion 8 still say 400. Feedback-1 overrides them, and the code review saw this and expected it.
- Optional follow-ups, none of them blocking and all older than this change:
  - `RetrainRequest.rows` has no upper bound, and training runs synchronously.
  - `ModelStore.put_model` checks and then writes without a conditional put (`IfNoneMatch="*"`), so a race on the same version could overwrite files.
  - The 404 detail echoes the raw path value. It is problem+json and is not logged.
  - AGENTS.md's code layout list doesn't mention `app/routes/models.py`.

Files to look at:
- `app/routes/models.py` (new)
- `app/main.py` (one include line)
- `tests/test_retrain.py`
