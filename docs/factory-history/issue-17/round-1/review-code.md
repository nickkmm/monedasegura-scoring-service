VERDICT: PASS

## Summary
- `POST /score` is added in `app/routes/score.py` and wired into the `protected` router, so it requires `X-Service-Token`. It reads `registry.current` once and returns a 503 problem when no model is loaded. It has no storage or file I/O.
- The spec allowed a single-row path only if measured to be needed. The builder reports a measured p99 of 86 ms on the `to_frame` path and added `to_row` in `app/features.py`, sharing a `known_category` helper with `to_frame`.
- `tests/test_score.py` covers all 9 acceptance criteria. `tests/test_features.py` checks `to_row` against `to_frame`, and a prediction-equality test is also included.
- The AGENTS.md Status line is updated. `checks.md` shows 95 tests passed; I did not re-run them.

## Findings
None.

## Notes
- `to_row` relies on the model's stored category order matching `CATEGORIES`. Every model from `app/training.py` satisfies this, and the equality tests would catch drift.
- `latencyMs` times only the prediction, not request parsing. This matches the spec.
