# S3 model store for immutable model files and metadata

> Issue #11: Add the S3 model store for immutable model files and metadata

## Summary
- Add `app/storage.py` with a `ModelStore` that writes and reads `{version}/model.txt` and `{version}/metadata.json` in the `models` bucket. A version that already exists is never overwritten.
- Add a `StorageError` hierarchy and a lazy, process-wide `get_store()` FastAPI dependency that later endpoint tasks can override in tests.
- Add a reusable `model_store` pytest fixture (moto `mock_aws` with a `models` bucket), plus `tests/test_storage.py`.
- No routes, no contract or settings changes. The S3 settings and the `boto3`/`moto[s3]` pins were already merged in #10.

## Context
- `app/config.py`: `Settings` already has `s3_endpoint` (default `None`), `s3_bucket` (default `"models"`), `s3_access_key`, `s3_secret_key` and `s3_region` (default `"us-east-1"`), plus the cached `get_settings()`.
- `pyproject.toml`: `boto3==1.44.13` is a runtime dependency and `moto[s3]==5.2.6` is a dev dependency. No dependency changes are needed.
- `app/auth.py` shows the repo's dependency style: `Depends(get_settings)` with `# noqa: B008`. Its tests (`tests/test_auth.py`) override dependencies through `app.dependency_overrides`.
- `tests/conftest.py` currently holds only the `score_request` fixture. The new `model_store` fixture goes next to it.
- `AGENTS.md` has a "Code layout" section that lists each `app/` module. The new module must be added there.
- Shared docs (`../monedasegura-infra/docs/model.md`, lines 10, 256-257 and 386): files live in the `models` bucket and are immutable, the URIs look like `s3://models/v3/model.txt`, `artifact_sha256` is a 64-hex SHA-256 of the model file, and `v{n}/model.txt` plus `v{n}/metadata.json` are uploaded by training. This spec matches them. Tests must not read the sibling repo.
- Ruff: line length 100, rules `E, F, I, B, UP`.

## Requirements
1. Create `app/storage.py` with a module docstring in English.
2. Exceptions in `app/storage.py`:
   - `StorageError(Exception)` is the base class.
   - `VersionExistsError`, `ArtifactNotFoundError` and `ModelNotFoundError` all derive from `StorageError`.
3. `StoredModel` is an immutable record (frozen dataclass or `NamedTuple`) with the fields `artifact_uri: str` and `sha256: str`.
4. `class ModelStore`:
   - `__init__(self, client, bucket: str)` stores a boto3 S3 client and the bucket name.
   - `@classmethod from_settings(cls, settings: Settings)` builds `boto3.client("s3", endpoint_url=settings.s3_endpoint, aws_access_key_id=settings.s3_access_key, aws_secret_access_key=settings.s3_secret_key, region_name=settings.s3_region, config=botocore.config.Config(s3={"addressing_style": "path"}, connect_timeout=5, read_timeout=30, retries={"max_attempts": 2}))` and uses `settings.s3_bucket` as the bucket.
5. Keys are `{version}/model.txt` and `{version}/metadata.json`. The artifact URI is `s3://{bucket}/{version}/model.txt`.
6. `exists(version) -> bool`:
   - calls `head_object` on the model key and then on the metadata key;
   - returns `True` if either exists;
   - a `ClientError` with a 404 / `NoSuchKey` / `NotFound` code means that key is absent;
   - any other `ClientError` propagates unchanged.
7. `put_model(version, model_text: str, metadata: dict) -> StoredModel`:
   - raises `VersionExistsError` if `exists(version)`, and uploads nothing in that case;
   - computes `sha256 = hashlib.sha256(model_text.encode("utf-8")).hexdigest()`;
   - uploads `model.txt` first, with `ContentType="text/plain"` and the UTF-8 bytes;
   - then uploads `metadata.json` with `ContentType="application/json"`. Its body is `json.dumps({**metadata, "artifactUri": uri, "sha256": sha256}, sort_keys=True).encode("utf-8")`;
   - returns `StoredModel(uri, sha256)`;
   - does not mutate the caller's `metadata` dict.
8. `get_artifact(artifact_uri: str) -> bytes`:
   - parses `s3://<bucket>/<key>`, and the bucket comes from the URI, not from `self.bucket`;
   - raises `ValueError` for any other scheme, or when the bucket or key is empty (for example `"http://x"`, `"s3://"`, `"s3://models"`, `"s3://models/"`);
   - returns the object's exact bytes;
   - raises `ArtifactNotFoundError` when the object or bucket is missing (`NoSuchKey`, `NoSuchBucket`, 404);
   - lets any other `ClientError` propagate.
9. `get_metadata(version) -> dict`:
   - reads and JSON-decodes `{version}/metadata.json` in `self.bucket`;
   - raises `ModelNotFoundError` when the object is missing;
   - lets any other `ClientError` propagate.
10. `get_store() -> ModelStore` in `app/storage.py`:
    - lazily creates one process-wide `ModelStore.from_settings(get_settings())` on first call and returns the same instance afterwards (for example with `functools.lru_cache`, the pattern `get_settings()` uses);
    - creates no client at import time.
11. Add `ModelStore`, `StoredModel`, the exceptions and `get_store` to nothing else: no routes, and no changes to `app/main.py`.
12. `tests/conftest.py` gets a `model_store` fixture:
    - inside `moto.mock_aws()`, with dummy credentials set via `monkeypatch` env vars (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_DEFAULT_REGION=us-east-1`), it creates a boto3 S3 client in `us-east-1`;
    - it creates the bucket `models` and yields `ModelStore(client, "models")`;
    - it needs no network and no real S3.
13. Add `tests/test_storage.py`, which uses the `model_store` fixture and covers the acceptance criteria below.
14. Update `AGENTS.md` "Code layout" with one bullet for `app/storage.py`. It describes `ModelStore` (immutable `{version}/model.txt` and `metadata.json` in the `models` bucket), the `StorageError` exceptions, and `get_store()` as the dependency endpoints use with `Depends(get_store)`.
15. Everything in English. `ruff check .` and `ruff format --check .` pass.

## Acceptance criteria
1. `tests/conftest.py` defines a `model_store` fixture that uses `moto.mock_aws` and creates a `models` bucket. Verify by reading the file and checking that `tests/test_storage.py` uses the fixture.
2. Calling `put_model("v1", "tree...", {"featureNames": [...]})` returns `StoredModel` with `artifact_uri == "s3://models/v1/model.txt"` and `sha256 == hashlib.sha256(b"tree...").hexdigest()`. Both `v1/model.txt` and `v1/metadata.json` exist in the bucket, `model.txt` has content type `text/plain`, and the decoded metadata contains the original keys plus `artifactUri` and `sha256` with those values. Verify with a test in `tests/test_storage.py`.
3. A second `put_model("v1", "other", {...})` raises `VersionExistsError`, which is an instance of `StorageError`. Afterwards `get_artifact("s3://models/v1/model.txt")` still returns `b"tree..."`. Verify with a test.
4. `exists("v1")` is `False` before the upload and `True` after it. If only `v2/metadata.json` exists (put directly with the client), `exists("v2")` is `True` and `put_model("v2", ...)` raises `VersionExistsError`. Verify with a test.
5. `get_artifact` returns the exact uploaded bytes, including non-ASCII text encoded as UTF-8. `get_artifact("s3://models/missing/model.txt")` raises `ArtifactNotFoundError`, and `get_artifact("http://x")` raises `ValueError`. Verify with tests.
6. `get_metadata("v1")` returns the stored dict, and `get_metadata("nope")` raises `ModelNotFoundError`. Verify with tests.
7. `get_store()` returns the same instance on two calls and makes no network call. Verify with a test that sets the S3 env vars or overrides settings, and clears the cache before and after. `ModelStore.from_settings(Settings(s3_endpoint="http://localhost:8333", ...))` produces a store whose client has `client.meta.config.s3["addressing_style"] == "path"`, `connect_timeout == 5` and `read_timeout == 30`, and whose bucket is `settings.s3_bucket`. Verify with a test.
8. `AGENTS.md` "Code layout" lists `app/storage.py`. Verify by reading the file.

## Out of scope
- Any route, including `GET /models/{version}`, and any mapping of storage errors to problem details (endpoint tasks do that).
- Training, loading models into memory, checking the SHA-256 on load, deleting or listing versions.
- Creating the bucket in production code (`seaweedfs-init` in infra does it). Only the test fixture creates a bucket.
- Changes to `app/config.py`, `pyproject.toml`, the Dockerfile, CI, or the shared docs in `monedasegura-infra`.
- Retries, conditional writes (`IfNoneMatch`), locking, or any other race protection beyond the `exists` check the issue specifies.

## Assumptions
- `exists` checks the model key first and then the metadata key. The order doesn't change the result, and checking the model key first saves a call in the common case.
- `NoSuchKey`, `NotFound`, `404` and (for `get_artifact`) `NoSuchBucket` all count as "missing". moto and SeaweedFS report absence with different codes.
- `get_metadata` is keyed by version in the store's own bucket, while `get_artifact` uses the bucket in the URI. The issue specifies exactly this.
- The metadata JSON uses compact `json.dumps` defaults with `sort_keys=True` and no indent. The issue asks only for sorted keys and UTF-8.
- `get_store()` is cached with `functools.lru_cache`, matching `get_settings()`. Tests can reset it with `get_store.cache_clear()` or override it through `app.dependency_overrides`.
- The version string is used as given, with no validation of the `v{n}` format. Version naming is the caller's job (`/retrain`), and the issue doesn't ask for validation here.
