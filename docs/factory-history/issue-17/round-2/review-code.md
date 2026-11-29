VERDICT: PASS

## Summary
- Round 2 adds the safeguard asked for in feedback-1: `ModelRegistry.activate` in `app/serving.py` now also compares `booster.pandas_categorical` with `[list(CATEGORIES)]`.
- A mismatch raises the existing 422 "Model was trained on a different feature vector". The check runs before the registry swap, so the previous model keeps serving.
- `tests/test_active_model.py` adds a reversed-category model. It asserts the 422 and that v1 is still served with the same `loadedAt`.
- The matching case is covered by the existing activation tests, which all still pass (96 passed in `round-2/checks.md`).
- No contract change, and the commit is small and focused.

## Findings
None.

## Notes
- The check is combined with the feature-name check in one condition. This is fine, since both give the same "different feature vector" problem.
