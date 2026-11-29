ESCALATE

## Summary
- Issue #10 is built as specified: settings, the `X-Service-Token` check (fails closed), RFC 9457 errors with `400` for invalid bodies, contract schemas, `features.to_frame()`, and the MVP dependency pins.
- Round 1 gate passed (ruff, 24 tests). Both reviews say PASS, and CI on PR #21 is green, including `docker build`.
- The change stays inside intake's Scope. I spot-checked it: 24 tests pass again in the worktree, `class Health` is gone from `app/main.py`, and the `Features` bounds match `scoring-api.yaml`.
- It escalates because the change touches the scoring service token, adds 8 dependencies and edits the Dockerfile. It also adds a `version` pattern that the contract doesn't have.

## Why
The checks pass, the scope is respected, and the code matches the spec. But this change adds the scoring-token auth, new dependencies and a Dockerfile change, and each of those needs a person to check it before merging under this project's rules. One part of acceptance criterion 2 was never run: `docker run ... python -c "import lightgbm"` in the built image. CI only runs `docker build`.

## Acceptance criteria
1. Dependencies install and import: met. build.md shows `pip install -e ".[dev]"` and the import line exiting 0. The diff of `pyproject.toml` only adds `==` pins and keeps the old ones.
2. Image builds and LightGBM imports in it: partly met. The `libgomp1` line comes before `pip install`, and CI's `docker build` passed on PR #21. Nobody has run `docker run --rm --entrypoint python <image> -c "import lightgbm"`.
3. `tests/test_auth.py`: met. These cases give a 401 problem: no header, wrong header, an empty configured token (with and without the header). The right token gives 200, and `/health` needs no token. The tests pass.
4. `tests/test_problems.py`: met. An invalid body gives a 400 problem, not 422. An unknown path gives a 404 problem. A missing detail is left out of the body.
5. `tests/test_schemas.py`: met. The contract example parses. An extra key, a missing key, `hour_of_day=24` and `customers_on_device=0` are rejected. `ScoreResponse` uses camelCase keys. `../x` and a non-hex sha256 are rejected.
6. `tests/test_features.py`: met. There are 19 names in catalog order, `to_frame` gives shape (1, 19) with an `int8` `is_night`, and `crypto` becomes `unknown`. Neither `scenario` nor `source` is a feature.
7. `/health` unchanged: met. `tests/test_health.py` is untouched and passes, and `class Health` exists only in `app/schemas.py`. I checked this myself.
8. AGENTS.md "Code layout": met. It is in the diff.

## For the human
Recommendation: don't merge yet

I recommend merging once you have done these checks:

1. **Scoring service token** (`app/auth.py`, `app/config.py`, `app/main.py`).
   - Confirm the fail-closed behaviour is what you want: with `SCORING_SERVICE_TOKEN` unset, every protected route returns 401.
   - Confirm the constant-time comparison is enough.
   - Confirm every future route belongs on the `protected` router.
   - The security review suggests `SecretStr` for `scoring_service_token` and `s3_secret_key`. Today `repr(Settings())` prints both in clear text, although nothing logs them yet.
2. **New dependencies** (`pyproject.toml`). Approve the eight new pins:
   - runtime: `pydantic-settings==2.16.3`, `lightgbm==4.7.0`, `numpy==2.5.5`, `pandas==3.1.1`, `scikit-learn==1.9.1`, `boto3==1.44.13`, `psycopg[binary]==3.3.9`
   - dev: `moto[s3]==5.2.6`
3. **Dockerfile** (`Dockerfile`). Build the image and run this, because nobody has yet:
   `docker run --rm --entrypoint python monedasegura/scoring-service:ci -c "import lightgbm"`
   It is the unverified part of acceptance criterion 2.
4. **Difference from the contract** (`app/schemas.py:10`). `VersionStr` (`^[A-Za-z0-9._-]{1,20}$`) applies to `RetrainRequest.version` and `SetActiveModelRequest.version`. The issue asked for it, but `monedasegura-infra/docs/api/scoring-api.yaml` declares `version` as a plain string with no pattern. Decide whether to add the pattern to the contract first, since the docs win when they disagree. If you do, consider rejecting values made only of dots: the security review found that `.` and `..` pass the current pattern.
