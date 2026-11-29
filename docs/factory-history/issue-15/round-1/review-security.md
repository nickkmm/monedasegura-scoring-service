VERDICT: PASS

## Summary
- Adds an in-memory `ModelRegistry` with a checked swap (fetch, SHA-256, parse, feature names, warm-up) and `PUT/GET /active-model`.
- Both new routes sit on the `protected` router, so they require `X-Service-Token` (constant-time compare, fails closed). The tests cover the 401s.
- `/health` stays unauthenticated and only exposes the served version string, as the contract says.
- Failures become `ProblemError` responses that leave the served model unchanged. No secrets, model files or datasets are committed, and there are no new dependencies.

## Findings
None.

## Notes
- `app/serving.py:57` / `app/storage.py:120`: `artifactUri` can name any bucket the store's S3 credentials can read. It is not limited to `S3_BUCKET`. Only a holder of the service token can call this, and the SHA-256, parse and feature-name checks mean only a valid LightGBM model with the expected features can be served. The spec puts this out of scope and calls it a product decision. I suggest a follow-up that rejects URIs outside the configured bucket as defense in depth.
- `app/serving.py:42` and `:49`: `artifact_uri` is a free-form string that gets logged and echoed in problem `detail`s. A caller could put CR/LF in it and forge log lines. This needs the token, so the risk is low. A follow-up could constrain `artifact_uri` with a pattern, or log it with `%r`. `version` is already limited by `VersionStr`.
- `app/serving.py:57`: `get_artifact` reads the whole object into memory with no size cap. A token holder could point it at a very large object and exhaust memory. A size limit (for example a `head_object` `ContentLength` check) is a reasonable later hardening.
- S3 errors other than a missing key or bucket surface as 500. The `StarletteHTTPException` problem handler does not catch them, so FastAPI's default handler returns a plain 500 without exposing internals. This is acceptable.
- `lightgbm.Booster(model_str=...)` parses a text format; it is not pickle, so there is no code-execution path from a model artifact.
- Concurrent PUTs are last-writer-wins, as the spec intends. The swap is a single reference assignment, so readers never see a half-built model.
