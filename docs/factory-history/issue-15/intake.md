DECISION: ACCEPT
RISK: medium
SURFACES: security
RESCOPED: no

## Summary
- Accepted as written: `PUT`/`GET /active-model`, a checked and atomic in-memory model swap, and a real `/health`.
- The dependency #11 (S3 model store) is merged, and `ModelStore.get_artifact`, `ArtifactNotFoundError` and the `model_store` moto fixture are all on `develop`.
- `SetActiveModelRequest`, `ActiveModel`, `Health`, `FEATURE_NAMES`, `to_frame` and `ProblemError` already exist, so the change stays small.
- The work matches `scoring-api.yaml` and `docs/model.md` §8. No contract, model or feature-catalog change is needed.

## Scope
Build what the issue specifies:
- An in-memory model registry that starts empty. Nothing is read from the bucket at startup. It holds one immutable loaded model (version, booster, `loaded_at` in UTC). The registry lives on `app.state` and routes get it through a dependency. A lock is taken only for the swap. Readers take a single reference for the whole request.
- Activation runs these steps in order, and any failure leaves the current model untouched:
  1. Fetch the artifact. A missing object or bucket returns 404 `No model file at {uri}`. A malformed `s3://` URI returns 400.
  2. Check the SHA-256. A mismatch returns 422.
  3. Parse the file as a LightGBM model. A file that does not parse returns 422 "Invalid model file".
  4. Check that the feature names equal `FEATURE_NAMES` in order. If not, return 422.
  5. Run one warm-up predict on `default_features()`. If it raises, return 422.
  6. Swap the new model in.
- Re-activating the version already served reloads it and returns 200.
- `default_features()` goes in `app/features.py`. It uses the `features.md` defaults: `amount_vs_avg_30d` 1.0, `minutes_since_prev` 10080, `category` "unknown", `is_new_device` true, `customers_on_device` 1, zeros and false elsewhere. The features with no default use the values the issue gives: `amount` 0, `hour_of_day` 12, `is_night` false, `account_age_days` 0.
- `PUT /active-model` (`setActiveModel`) and `GET /active-model` (`getActiveModel`) go on the token-protected router as plain `def` handlers. GET returns 200 `{version, loadedAt}`, or a 404 problem "No model loaded" when nothing is loaded. Body validation errors (for example `sha256: "abc"`) return 400 through the existing handler.
- `/health` stays unauthenticated. It returns `UP` with the version when a model is loaded, and `DEGRADED` with `null` otherwise.
- Logging: one INFO line per successful activation (version, uri, duration in ms) and one WARNING per failure.
- Tests cover acceptance criteria 1 to 5. They use the moto `model_store` fixture and a tiny model trained inside the test with `lightgbm.train` on synthetic rows, with no network and no dependency on the trainer task. `tests/test_health.py` is updated.

Left out, as the issue says: `POST /score`, loading a model at startup, reading the registry from Postgres, and retrying or polling the bucket.

## Why
The request is precise and fits the MVP. It implements `/active-model` and `Health` exactly as in `monedasegura-infra/docs/api/scoring-api.yaml` and the "Serving after a restart" rule in `docs/model.md` §8. Every building block it needs is already on `develop`: `app/storage.py`, `app/schemas.py`, `app/features.py`, `app/problems.py` and `tests/conftest.py`. That makes it one small PR. I rated the risk medium rather than low because it adds shared mutable state with a lock and takes a caller-supplied URI that the service fetches. That is also why SURFACES is `security`: the routes must stay behind `X-Service-Token`. The contract lists only 404 and 422 for `PUT /active-model`. The issue's extra 400 (body validation and a malformed URI) and its broader use of 422 for an invalid model file follow the app's existing error handling, so I did not treat them as a contract change.
