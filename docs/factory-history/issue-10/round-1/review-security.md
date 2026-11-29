VERDICT: PASS

## Summary
- The branch adds the shared base for later endpoints: env-backed settings, the `X-Service-Token` dependency, RFC 9457 error handlers, contract schemas and the feature-vector module.
- The token check fails closed when `SCORING_SERVICE_TOKEN` is empty or the header is missing, and compares with `hmac.compare_digest`. A probe confirmed that an unauthenticated request with an invalid body gets `401` before body validation runs, so the schema doesn't leak to callers without a token.
- Error responses carry only the title, status and pydantic messages. They don't include input values, stack traces or internal errors.
- No secrets, `.env`, `S3_*` values, datasets or model files are committed. The new dependencies are mainstream, pinned with `==`, and all needed by the MVP. `moto` is dev-only.
- Nothing blocks this round. Two points for later tasks are under Notes.

## Findings
None.

## Notes
- `app/schemas.py:8`: `VersionStr` (`^[A-Za-z0-9._-]{1,20}$`, as the spec requires) blocks `../x` but accepts `"."` and `".."` (I checked both). This is harmless today because nothing builds a path from it yet. The later `/retrain` and `/active-model` tasks that join `version` onto `MODEL_DIR` or an S3 key should reject values made only of dots, or resolve the path and check that it stays under `MODEL_DIR`. A tighter pattern such as `^[A-Za-z0-9][A-Za-z0-9._-]{0,19}$` would also work. Changing the pattern means a PR against the infra docs first.
- `app/config.py:10-15`: `scoring_service_token` and `s3_secret_key` are plain `str`, so `repr(Settings())` prints them in clear text (I checked). Nothing logs settings now. Consider `pydantic.SecretStr` for both before any task logs or prints the config.
- `app/main.py`: FastAPI's default `/docs`, `/redoc` and `/openapi.json` stay unauthenticated. This was already true before the branch and the contract is not secret, but it can be turned off in production (`docs_url=None`, `openapi_url=None`) if wanted.
- `tests/test_auth.py:687`: the test mounts `/_test/protected` on the shared `app` object. It runs only in tests and doesn't affect the shipped app.
- `app/problems.py:490`: the HTTP exception handler copies `exc.headers` into the response. Those headers come from the framework or our own code, not from the caller, so this is fine.
