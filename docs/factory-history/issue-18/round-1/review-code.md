VERDICT: CHANGES

## Summary
- Adds the end-to-end lifecycle test (retrain, activate, score, v2, wrong-hash 422), the exact OpenAPI operation guard and the `operation_id="health"` line, as the spec asks.
- Adds the stdlib-only `scripts/bench_score.py` with the spec's flags, percentiles and 503/non-200 exit 1.
- README and AGENTS.md are updated: status MVP, the service configuration table, the Benchmark section, no `MODEL_DIR`, and the complete code layout.
- One blocker: the OpenAPI guard skips `/_test/` paths, which the spec does not allow, so the exact-set check is special-cased to pass.
- Checks passed on this commit (118 passed, 4 skipped); the app diff is only the one `operation_id` line.

## Findings
1. `tests/test_openapi.py:22` The `if not path.startswith("/_test/")` filter special-cases the exact-set guard. The spec requires the set to equal the six contract triples with no exclusion, so an added operation under `/_test/` would pass silently. Fix it at the source: in `tests/test_auth.py:14` add `include_in_schema=False` to `@probe_router.get("/_test/protected")`, then remove the filter and the comment above it so the comprehension is a plain `operation` loop and `assert operations == CONTRACT_OPERATIONS` stays as it is. Re-run `pytest tests/test_openapi.py` and the full suite to confirm it passes both alone and in a full run.

## Notes
- `scripts/bench_score.py` (`--n 0`): with no requests, `percentiles([])` raises `statistics.StatisticsError` and prints a traceback. A `parser.error` for `n < 1` would make the CLI cleaner. Optional.
- `scripts/bench_score.py` (`urlopen`): a connection refused or other `URLError` is not caught and also prints a traceback. The spec does not require handling it; a short message and exit 1 would be friendlier. Optional.
- The commits carry a `Co-Authored-By` trailer from the builder; that is outside this review and was not checked.
