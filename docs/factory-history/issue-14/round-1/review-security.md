VERDICT: PASS

## Summary
- This round adds `app/routes/models.py` with `POST /retrain` and `GET /models/{version}`, and wires it into `app/main.py`.
- Both routes sit on the `protected` router, so they pass through `require_service_token` (a constant-time compare that fails closed when no token is configured). Tests cover the 401 cases.
- `version` is limited to `^[A-Za-z0-9._-]{1,20}$` in the body and the path, so the S3 key can't be injected and a bad path value never reaches S3. `trigger` is a `Literal`, and extra feature keys such as `scenario` are rejected.
- Neither route touches the registry, so `/retrain` cannot activate a model. Errors are problem+json with fixed, non-sensitive detail strings.
- No secrets, no new dependencies, and no personal data in logs or responses.

## Findings
None.

## Notes
- `app/schemas.py` `RetrainRequest.rows` has no upper bound, and training runs synchronously in the request thread. A caller holding the token could send a very large body and tie up a worker. The schema is older than this change and the route is internal and token-gated, so this doesn't block. A `max_length` on `rows`, or a body-size limit at the proxy, is worth adding later.
- `ModelStore.put_model` (`app/storage.py:98`) checks and writes in separate steps, without a conditional put (`IfNoneMatch="*"`). Two `/retrain` calls racing on the same version could therefore overwrite each other's model files. This is also older than this change. The router maps `VersionExistsError` to 409, which is the most it can do from this layer.
- The INFO log line holds only the version, the trigger, counts, prAuc and the duration. There are no row contents or tokens in it.
- `tests/test_retrain.py` uses a dummy `"test-token"` constant. No real credentials, `.env`, `DEPLOY_*` or `S3_*` values are committed.
