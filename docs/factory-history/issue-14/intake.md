DECISION: ACCEPT
RISK: medium
SURFACES: security
RESCOPED: no

## Summary
- Accepted as written: `POST /retrain` trains and stores a candidate model, and `GET /models/{version}` returns its stored metadata.
- Both dependencies are already on `develop`: `train()` / `InsufficientDataError` in `app/training.py` (#11), and `ModelStore` with `exists`, `put_model`, `get_metadata` and its errors in `app/storage.py` (#12).
- Both routes match `/retrain` and `/models/{version}` in `scoring-api.yaml`, and the request and response schemas are already in `app/schemas.py`.
- Risk is medium because the routes write immutable objects to the model bucket. Surfaces are security because a caller-supplied version string becomes part of the S3 object key.

## Scope
Build what the issue specifies:
- A new `models` router, included in the `protected` router so both routes require `X-Service-Token` (401 without it).
- `POST /retrain` (`retrainModel`), a sync `def` that takes a `RetrainRequest` and works in this order:
  - If the version already exists, return 409 ("Model version {version} already exists") before any training.
  - Train. `InsufficientDataError` becomes a 422 with its detail.
  - Build the metadata dict listed in the issue (camelCase metrics, ISO 8601 UTC `trainedAt`, seed, validation fraction, best iteration, feature names, categories, schema version).
  - Store it with `put_model`. A `VersionExistsError` raised at this step (a race with another request) is also a 409.
  - Return 201 with a `TrainedModel` that uses the `artifactUri` and `sha256` from the store.
  - Log one INFO line with version, trigger, rows, positives, prAuc and duration in ms.
- `GET /models/{version}` (`getModel`): maps the stored metadata to `TrainedModel` and returns 200 with the same body as the 201. A missing version is a 404 ("Model version {version} not found"). A version that fails the `VersionStr` pattern is a 400 and never reaches S3.
- Request validation errors (an extra feature key, `validationFraction` outside 0.1 to 0.5) are 400 problem+json through the existing handlers. All errors go through `app/problems.py`.
- Neither route touches the in-memory registry, so `/health` still reports no active model after training.
- Tests for acceptance criteria 1 to 7 use `moto`, the `model_store` fixture and `make_training_rows`. They need no network, Postgres or sibling repo.

Note: `app/routes/__init__.py` already exists, so nothing needs creating there.

Out of scope, as the issue says: activating or loading models, the quality gate, async/background training, and listing or deleting versions.

## Why
The contract (`docs/api/scoring-api.yaml`, `/retrain` and `/models/{version}`) already defines these routes, their schemas and their status codes, so no shared doc needs to change first. Every building block the issue relies on exists on `develop` (`app/training.py`, `app/storage.py`, `app/features.py`, `tests/factories.py`, `tests/conftest.py::model_store`). That leaves one router module plus tests, which fits one PR.

## Questions
