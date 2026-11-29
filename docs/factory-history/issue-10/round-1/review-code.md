VERDICT: PASS

## Summary
- Adds pinned dependencies, the `libgomp1` Dockerfile line, and the new modules `config`, `problems`, `auth`, `schemas` and `features`.
- `/health` now uses `Health` from `app/schemas.py` and the `protected` router is included last. Behaviour is unchanged.
- Auth fails closed on an empty token, a missing header or a mismatch, and uses `hmac.compare_digest` on the encoded strings.
- Schemas, the feature order, the unknown-category folding and the `to_frame` dtypes match the spec.
- Tests cover every acceptance criterion. AGENTS.md has the Code layout section. Commits are short and nothing stray was committed.

## Findings
None.

## Notes
- `tests/test_auth.py` includes a probe router into the global `app` at import time. The spec allows this, and the route is harmless in production code paths.
- `app/problems.py`: the fallback title `"Error"` for non-standard status codes is reasonable and never reached by the current tests.
