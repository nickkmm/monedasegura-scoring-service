ESCALATE

## Summary
- Adds `PUT`/`GET /active-model` with a checked, atomic in-memory model swap (`app/serving.py`, `app/routes/active_model.py`), and makes `/health` report the version being served.
- All 9 acceptance criteria are met. Round 1 gate is `GATE: PASS` (49 tests). Code and security reviews are both `VERDICT: PASS` with no findings.
- I re-ran `tests/test_active_model.py`, `tests/test_features.py` and `tests/test_health.py` myself: 15 passed.
- One contract gap: `PUT /active-model` can return 400, but `scoring-api.yaml` only lists 200/401/404/422 for it. It also uses 422 for more failures than the contract describes.
- Recommendation: don't merge yet. A person should confirm the contract question, which is a small fix either way.

## Why
The code is clean and stays inside intake's Scope. It touches no payments, deploy/CI config, migrations, env vars or dependencies, and it doesn't change how the token is checked. But AGENTS.md says "implement the contract exactly: ... status codes", and this project's rule is to hold any change that differs from a contract in `monedasegura-infra/docs/` until a person has checked it. `PUT /active-model` now returns 400 for a malformed `artifactUri` and for body validation errors. The contract does not list 400 for this operation, though it does for `/score` and `/retrain`. The 422 response is documented only as "SHA-256 does not match", while the code also uses it for an invalid model file, the wrong feature vector and a failed warm-up. Intake decided this was not a contract change, but under the project rule that call belongs to a person.

## Acceptance criteria
1. Empty registry gives `GET /active-model` 404 problem+json "No model loaded", and `/health` gives DEGRADED/null: met. Covered by `test_empty_registry_has_no_active_model` and `test_health_reports_degraded_without_a_model`. I re-ran both and they pass.
2. `put_model("v1")` then PUT returns 200 with v1 and an ISO `loadedAt`. GET then returns the same value, and `/health` reports UP/v1: met (`test_activate_a_stored_model`).
3. Wrong hash gives 422, missing key 404, a non-model file 422, and renamed features 422. `v1` and its `loadedAt` are unchanged after each: met (`test_failed_activations_keep_the_served_model`). I checked the assertions at lines 142, 145 and 155 of `tests/test_active_model.py`, and the order of the six steps in `app/serving.py` matches the spec.
4. Switching v1 to v2, rolling back to v1 and re-activating v1 each return 200 and are reported correctly: met (`test_switch_versions_and_roll_back`).
5. Bad sha256 gives 400, a malformed URI 400, no token 401, the served model is unchanged, and `/health` returns 200 without a token: met (`test_bad_requests_keep_the_served_model`).
6. One INFO log record on success and one WARNING on failure, from `app.serving`: met (`test_activation_is_logged`).
7. `default_features()` returns the catalog defaults: met. I compared the diff of `app/features.py` against requirement 1 and the test passes.
8. AGENTS.md Code layout lists the new entries: met (see the diff of `AGENTS.md`).
9. The OpenAPI operationIds are `getActiveModel` and `setActiveModel`: met (`test_openapi_operation_ids`, and the output recorded in build.md).

## For the human
Recommendation: don't merge yet

The code is ready. The only open question is the contract, and you need to decide one of these:
- **Accept the extra statuses.** Open a small PR against `monedasegura-infra/docs/api/scoring-api.yaml` that adds `'400': { $ref: '#/components/responses/BadRequest' }` to `PUT /active-model`, and widens the `422` description to "invalid model file, SHA-256 mismatch, wrong feature vector or failed warm-up". Then merge this PR. I recommend this option, because the decision-service treats any non-200 as "keep the previous model" anyway.
- **Or keep the contract as it is.** Send feedback so that a malformed `artifactUri` maps to 404 or 422 instead of 400. A 400 for body validation errors would still remain, since it is app-wide.

Optional hardening the security review suggested, as follow-up issues rather than blockers:
- limit `artifactUri` to `S3_BUCKET`. This is a product/contract decision, so the spec left it out of scope;
- give `artifactUri` a pattern, or log it with `%r`, so CR/LF can't forge log lines;
- cap the artifact size before reading it into memory.

Files to look at:
- `app/serving.py`: the activation steps and how failures map to status codes
- `app/routes/active_model.py`
- `app/main.py`: registry creation and the `/health` change
- `tests/test_active_model.py`
- `../monedasegura-infra/docs/api/scoring-api.yaml`, lines 120-175 (`/active-model`)
