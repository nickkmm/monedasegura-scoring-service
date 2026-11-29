ESCALATE

## Summary
- Builds the first half of the seed job (#13). `app/seed.py` becomes the `app/seed/` package, with the Kaggle download, the Colombian cities and names, and `colombianize`. `python -m app.seed` is still the stub that exits 1.
- The gate passed (60 tests, ruff clean). The code and security reviews both say PASS with no findings.
- All 9 spec criteria are met. There is one justified deviation: CPython's `header_items()` always lists unredirected headers, so the test checks that a redirect drops Authorization instead.
- The change adds a dependency (`tzdata==2026.5`), so a person must check it before merge.
- Docker build/run was not run locally because Docker isn't installed on this machine. CI has to cover it.

## Why
The work matches intake's Scope and the spec. I re-ran the transform and download tests (13 passed) and the `python -m app.seed` stub (it exits 1 with the message). The only thing that blocks a plain approval is the rule on new dependencies: `pyproject.toml` adds `tzdata==2026.5` so `America/Bogota` resolves in the slim image. It also changes the packaging list (`packages = ["app", "app.seed"]`), so the Docker image needs to be confirmed in CI.

## Acceptance criteria
1. Sampling (5 customers, last 6 months, every customer_id in customers.id, exact row count): met. `test_samples_customers_and_their_last_months` covers it, and I re-ran it and it passed.
2. Determinism (assert_frame_equal; seed 7 differs from seed 42): met. `test_is_deterministic` covers it.
3. Dates (max in (now-7d, now], Bogotá tz, weekday/time and gaps preserved): met. `test_shifts_dates_by_whole_weeks` covers it, and the code shifts by whole weeks with `//`.
4. Amounts, labels, columns, no identity columns, documents, CO: met. `test_amounts_labels_and_columns` covers it, and the column constants match the issue's order.
5. Geography (home within 3 km, distance kept within 0.5 km, geo helpers): met. `test_relocates_homes_and_merchants` and `tests/test_seed_geo.py` cover it.
6. Download (reuse without the opener, error message without credentials, fake zip, URL, Basic auth, zip-slip, missing member without the key in the error): met with one deviation. The literal `header_items()` check can't pass in CPython. The test asserts instead that Authorization isn't in `request.headers` and is dropped by `HTTPRedirectHandler.redirect_request`, which is what the spec intends. I re-ran the tests and they passed.
7. `read_sparkov` keeps only SPARKOV_COLUMNS from both files: met. A test covers it.
8. Entry point and packaging: partly verified. The subprocess stub test and the tomllib packaging test pass, and I ran the stub myself (exit 1). `docker build` and `docker run` were not run locally (no Docker). A non-editable `pip wheel` contained `app/seed/*` and required tzdata. CI must confirm the image.
9. `app/seed.py` removed and AGENTS.md updated: met (shown in the diff).

## For the human
Recommendation: merge, once CI is green and you accept the new dependency.

Before you merge:
- **New dependency.** Confirm you want `tzdata==2026.5` in `pyproject.toml` `dependencies`. It is needed because pandas pulls in tzdata only on Windows, and the `python:3.12-slim` image doesn't install system tzdata, so `ZoneInfo("America/Bogota")` could fail in the image. The other option is to install tzdata at the OS level in the Dockerfile.
- **Packaging and Docker.** `[tool.setuptools] packages` now includes `app.seed`. Check that the CI `docker build` passes. If you can, also run `docker run --rm --entrypoint python monedasegura/scoring-service:ci -c "import app.seed.transform, app.seed.download"` (should exit 0) and `docker run --rm monedasegura/scoring-service:ci seed` (should exit 1 with the stub message). Neither was run locally.
- **Review notes, not blockers.** If extraction fails halfway, a partial `fraudTrain.csv` can be left behind. The next run downloads again, so this is harmless. Zip members have no size cap, which is low risk with a fixed Kaggle URL. Customer ids are uuid5 of the synthetic `cc_num`, which is fine for Sparkov but shouldn't be reused for real card numbers. When the load task wires `main()`, make sure `KAGGLE_KEY` is never logged.

Files to look at:
- `pyproject.toml`
- `app/seed/download.py`
- `app/seed/transform.py`
- `tests/test_seed_download.py` (the `header_items` deviation)
