VERDICT: PASS

## Summary
- `app/training.py` adds a pure `train()`, `TrainingResult` and `InsufficientDataError`. They follow the spec: validation checks, stratified split, LightGBM params, best-iteration fallback, 4-decimal metrics and gain shares.
- Feature importance keeps the `FEATURE_NAMES` order and sums to 1. The rounding residual goes to the largest value, and the zero-gain case is uniform.
- The module has no S3, HTTP, environment or filesystem use and does not depend on `ProblemError`.
- `tests/factories.py` and `tests/test_training.py` cover every acceptance criterion (accuracy, importance, reproducibility, insufficient data, unknown category, rounding, input not mutated). The checks passed, with 49 tests in 12 s.
- AGENTS.md documents the new module and the factories. The commits are small and one-line.

## Findings
None.

## Notes
- The `InsufficientDataError` class has no docstring. This is fine given the neighbouring code's comment density.
