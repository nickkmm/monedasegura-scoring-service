DECISION: ACCEPT
RISK: medium
SURFACES: none
RESCOPED: no

## Summary
- Accepted as written: one `app/storage.py` module (`ModelStore`) that reads and writes immutable model files and metadata in the `models` bucket.
- Matches the shared docs: `model.md` says files are immutable and stored as `v{n}/model.txt` plus `v{n}/metadata.json`, and `scoring-api.yaml` uses `s3://models/v4/model.txt` URIs and 64-hex SHA-256 values.
- The groundwork is already merged: #10 added the `s3_*` settings in `app/config.py`, and `boto3` and `moto[s3]` are pinned in `pyproject.toml`.
- No routes, no contract changes. Tests use `moto`, so they need no network or real S3.

## Scope
Build `app/storage.py` exactly as the issue specifies:
- `ModelStore(client, bucket)` and `ModelStore.from_settings(settings)`. This builds a boto3 S3 client from `s3_endpoint`, the access and secret keys, and `s3_region`, using path-style addressing, connect timeout 5 s, read timeout 30 s and `max_attempts` 2.
- Keys `{version}/model.txt` and `{version}/metadata.json`. URIs `s3://{bucket}/{version}/model.txt`.
- `exists(version)`: true if either key exists. A 404 means false; any other error propagates.
- `put_model(version, model_text, metadata) -> StoredModel(artifact_uri, sha256)`:
  - raises `VersionExistsError` if the version exists;
  - hashes the UTF-8 text with SHA-256;
  - uploads `model.txt` (`text/plain`) first, then `metadata.json` (`application/json`, UTF-8, sorted keys). The metadata is the given dict plus `artifactUri` and `sha256`.
- `get_artifact(artifact_uri) -> bytes`: takes the bucket from the URI. A missing object raises `ArtifactNotFoundError`; a malformed or non-`s3://` URI raises `ValueError`.
- `get_metadata(version) -> dict`: raises `ModelNotFoundError` when the version is missing.
- `StorageError` is the base class, with `VersionExistsError`, `ArtifactNotFoundError` and `ModelNotFoundError` under it.
- `get_store()` is a FastAPI dependency that lazily returns one process-wide `ModelStore.from_settings(get_settings())`, so tests can override it.
- Tests: a reusable `model_store` fixture in `tests/conftest.py` (a `moto.mock_aws` session with a `models` bucket), and `tests/test_storage.py` covering acceptance criteria 2 to 5.

Left out, as the issue says: routes and the mapping from these errors to problem details, training, loading models into memory, deleting or listing versions, and bucket creation.

## Why
The request is precise, small (one module and its tests) and consistent with `docs/model.md` and `docs/api/scoring-api.yaml` in `monedasegura-infra`, so it needs no doc changes first. Its dependency #10 is merged: `app/config.py` has the S3 settings and `pyproject.toml` already pins `boto3` and `moto[s3]`. Risk is medium rather than low because training, activation and `GET /models/{version}` will all build on this shared code, and the never-overwrite rule must hold.
