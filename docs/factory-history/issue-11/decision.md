ESCALATE

## Summary
- Adds `app/storage.py`: `ModelStore`, which writes immutable `{version}/model.txt` and `{version}/metadata.json` to the `models` bucket and reads them back, plus the `StorageError` exceptions and a cached `get_store()` dependency.
- Adds a reusable moto `model_store` fixture in `tests/conftest.py` and 15 tests in `tests/test_storage.py`. There is also one new bullet in AGENTS.md.
- Round 1: `GATE: PASS` (ruff clean, 39 tests passed), and the code review is `VERDICT: PASS` with no findings.
- No routes, no new dependencies, no env vars, no migrations, no docker-compose or CI changes. The layout matches `monedasegura-infra/docs/model.md`.
- Escalated only because a person always merges in this project. Recommendation: merge.

## Why
Every spec acceptance criterion is met, with a named test for each. I re-ran `tests/test_storage.py` in the worktree myself: 15 passed. The change touches only the four files the scope names. It matches the shared docs: the `models` bucket, `s3://models/vN/model.txt` URIs, immutable versions, and `vN/metadata.json` alongside the model. It hits none of the project's "check before merging" triggers.

## Acceptance criteria
1. `model_store` fixture uses `moto.mock_aws` and creates `models`: met. I read the fixture in `tests/conftest.py`, and every storage test takes it.
2. `put_model("v1", ...)` returns the URI and SHA-256, both objects exist with the right content types, and the metadata has `artifactUri` and `sha256`: met (`test_put_model_writes_model_and_metadata`).
3. A second `put_model("v1")` raises `VersionExistsError` (a `StorageError`) and leaves the bytes unchanged: met (`test_existing_version_is_never_overwritten`).
4. `exists` is False before the upload and True after it, and metadata alone marks the version as existing: met (two tests). The second test also checks that no `v2/model.txt` gets written.
5. `get_artifact` returns exact UTF-8 bytes, a missing object or bucket raises `ArtifactNotFoundError`, and invalid URIs raise `ValueError`: met (three tests). I spot-checked `_parse_s3_uri` in the diff.
6. `get_metadata` returns the stored dict, and `"nope"` raises `ModelNotFoundError`: met (two tests).
7. `get_store()` is cached and makes no network call, and `from_settings` sets path style with 5 s / 30 s timeouts: met (two tests). botocore stores `max_attempts=2` as `total_max_attempts=3`, and the test asserts that. The production code passes `max_attempts=2` as the issue specifies.
8. AGENTS.md "Code layout" lists `app/storage.py`: met. I read the diff.

## For the human
Recommendation: merge

- No decision is needed from you. This PR has none of the project's "check before merging" triggers: no contract, data-model or feature changes; no migration, env var or `docker-compose.yml` changes; nothing touches JWT, permissions, the scoring token or the simulator access rule.
- One thing to know, not a blocker: a version is protected from overwrites only by an `exists()` check before the upload. Two writers racing on the same version could both get past it. The spec puts race protection out of scope, and the decision-service picks the versions. If you want that protection, `/retrain` should add it later.
- Files to look at: `app/storage.py`, `tests/conftest.py` (the `model_store` fixture later tasks will reuse), `tests/test_storage.py`.
