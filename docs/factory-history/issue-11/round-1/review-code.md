VERDICT: PASS

## Summary
- Adds `app/storage.py` with `ModelStore`, `StoredModel`, the `StorageError` hierarchy and a cached `get_store()`, as the spec lists them.
- `put_model` checks `exists` first, uploads `model.txt` and then `metadata.json`, and doesn't mutate the caller's dict. Missing-key handling and URI parsing follow the spec.
- `model_store` moto fixture added to `tests/conftest.py`. `tests/test_storage.py` covers every acceptance criterion.
- The AGENTS.md "Code layout" bullet is added. No routes, settings or dependency changes.

## Findings
None.

## Notes
- The exception classes have no docstrings. This is fine given the neighbouring code's density.
