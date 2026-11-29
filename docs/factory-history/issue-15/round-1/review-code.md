VERDICT: PASS

## Summary
- Adds `ModelRegistry.activate` in `app/serving.py`. It runs the fetch, SHA-256, parse, feature-name, warm-up and locked-swap steps in the order the spec gives, and any failure raises `ProblemError` and leaves `current` unchanged.
- Adds `PUT` and `GET /active-model` in `app/routes/active_model.py`, attached to `protected` with the right operation ids. `/health` now reads the registry and stays unauthenticated.
- Adds `default_features()`, with the values from requirement 1.
- Tests cover acceptance criteria 1 to 9. They build the model inline, use the moto fixture, and reset the overrides and the registry afterwards. `checks.md` shows 49 passed.
- `AGENTS.md` Code layout is updated for the new modules and the route-wiring rule.

## Findings
None.

## Notes
- The registry is created at module level in `app/main.py`, as the spec's assumption says.
- If a PUT hits the warning log path, `error.detail` is logged, which matches the spec.
