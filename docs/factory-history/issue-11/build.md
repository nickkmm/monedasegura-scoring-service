STATUS: READY

# Build: S3 model store for immutable model files and metadata

## Summary
- New `app/storage.py`: `ModelStore` writes immutable `{version}/model.txt` + `{version}/metadata.json` in the `models` bucket and refuses to overwrite an existing version.
- `get_artifact` (bucket taken from the `s3://` URI) and `get_metadata` read files back. A `StorageError` hierarchy maps "missing" codes to typed errors.
- Lazy, `lru_cache`d `get_store()` dependency. No routes, and `app/main.py` is unchanged.
- Reusable moto `model_store` fixture in `tests/conftest.py`, plus 15 tests in `tests/test_storage.py`.
- Draft PR #22 is open against `develop`.

## Changes
- `app/storage.py` (new):
  - The `StorageError`, `VersionExistsError`, `ArtifactNotFoundError` and `ModelNotFoundError` exceptions, and the frozen `StoredModel(artifact_uri, sha256)` record.
  - `ModelStore` with `from_settings` (path addressing, connect 5 s, read 30 s, `max_attempts=2`), `exists`, `put_model`, `get_artifact` and `get_metadata`.
  - The cached `get_store()`.
- `tests/conftest.py`: the `model_store` fixture. It sets dummy AWS env vars, runs inside `mock_aws()`, creates the `models` bucket and yields `ModelStore(client, "models")`.
- `tests/test_storage.py` (new): tests for criteria 2 to 7.
- `AGENTS.md`: a "Code layout" bullet for `app/storage.py`.

## Acceptance criteria
1. [x] `model_store` fixture uses `moto.mock_aws` and creates the `models` bucket: see `tests/conftest.py`. Every storage test in `tests/test_storage.py` takes `model_store`.
2. [x] `test_put_model_writes_model_and_metadata` passes:
   - the result is `StoredModel("s3://models/v1/model.txt", sha256("tree..."))`;
   - `model.txt` has content type `text/plain`, and `metadata.json` has `application/json`;
   - the decoded metadata is the original keys plus `artifactUri` and `sha256`.
   
   `test_put_model_does_not_mutate_metadata` also passes.
3. [x] `test_existing_version_is_never_overwritten` passes: the second `put_model("v1", ...)` raises `VersionExistsError`, which is a `StorageError`, and the artifact is still `b"tree..."`.
4. [x] Two tests pass:
   - `test_exists_before_and_after_upload`: `exists("v1")` is False, then True.
   - `test_metadata_alone_marks_the_version_as_existing`: with only `v2/metadata.json` present, `exists("v2")` is True, `put_model` raises `VersionExistsError` and no `v2/model.txt` is written.
5. [x] Three tests pass:
   - `test_get_artifact_returns_exact_utf8_bytes`: non-ASCII text comes back as the exact UTF-8 bytes.
   - `test_get_artifact_missing_object_or_bucket`: a missing key or bucket raises `ArtifactNotFoundError`.
   - `test_get_artifact_rejects_invalid_uris`: `http://x`, `s3://`, `s3://models` and `s3://models/` raise `ValueError`.
6. [x] `test_get_metadata` and `test_get_metadata_missing_version` (`ModelNotFoundError`) pass.
7. [x] Two tests pass:
   - `test_get_store_is_cached_and_lazy`: sets the S3 env vars and clears both caches before and after. `botocore`'s `Endpoint.make_request` is patched to fail, so any network call would fail the test. The test checks that it gets the same instance twice, the bucket from the env and the endpoint.
   - `test_from_settings_configures_the_client`: `addressing_style == "path"`, `connect_timeout == 5`, `read_timeout == 30`, `retries["total_max_attempts"] == 3`, region `us-east-1`, and the bucket is `settings.s3_bucket`. botocore normalizes `max_attempts=2` to `total_max_attempts=3`.
8. [x] `AGENTS.md` "Code layout" lists `app/storage.py`.

## Validation
- `cd <worktree> && bash <main>/factory/checks.sh`: pass. It runs pip install, `ruff check .` and `ruff format --check .` (both clean), then pytest (39 passed).

## Log
### Round 1
- Implemented the spec from scratch. Round-1 setup came from `checks.sh`, which creates `.venv` and installs `.[dev]`.
- First check run: `test_from_settings_configures_the_client` failed, because botocore stores `max_attempts` as `total_max_attempts` (`max_attempts + 1`). I changed the assertion to `total_max_attempts == 3`. The production config passes `max_attempts=2` as the spec says.
- A background check run overlapped with the gate hook's own run and pip hit a Windows file lock. The next sequential run passed.
- Made two commits (code plus tests, then AGENTS.md), pushed, and opened draft PR #22.
