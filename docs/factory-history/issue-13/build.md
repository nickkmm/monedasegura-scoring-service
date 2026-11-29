STATUS: READY

# Build: Sparkov download, sampling and colombianization for the seed job

## Summary
- `app/seed.py` is now the package `app/seed/`. `python -m app.seed` still runs the stub and exits 1.
- `download.py` reuses or downloads the Sparkov CSVs. The Basic auth header is unredirected, the download goes to `.part` and is renamed when complete, only the two known members are extracted, and partial files are cleaned up on failure.
- `geo.py`, `names.py` and `transform.py` take a seeded, deterministic sample and colombianize it into `customer`/`transaction` frames.
- `pyproject.toml` packages `app.seed` and pins `tzdata==2026.5`. 60 tests pass with no network or dataset. Draft PR #25.
- One deviation: spec AC6 asks that `header_items()` not include Authorization, but CPython's `header_items()` also returns unredirected headers. The test asserts the intent instead (see AC6).

## Changes
- `app/seed.py`: deleted, moved to `app/seed/__main__.py` (same `main()` stub). `app/seed/__init__.py` holds only the docstring.
- `app/seed/download.py`: `DATASET_URL`, `CSV_NAMES`, `DatasetUnavailableError` and `ensure_dataset(data_dir, username, key, opener=urlopen)`. It calls `opener(request, timeout=60)`, streams the body with `shutil.copyfileobj`, extracts with `ZipFile.open(name)` (no `extractall`), deletes the zip, and removes `.part`/`.zip` on any failure. Error messages never contain the key.
- `app/seed/geo.py`: `EARTH_RADIUS_KM`, the 16 `COLOMBIAN_CITIES` and the vectorized `haversine_km`, `initial_bearing_deg` (in [0, 360)) and `destination_point` (lon in [-180, 180)).
- `app/seed/names.py`: 48 first names (mixed gender), 48 surnames and `full_name()`, capped at 120 characters.
- `app/seed/transform.py`: `SPARKOV_COLUMNS`, `SEED_NAMESPACE`, `CUSTOMER_COLUMNS`, `TRANSACTION_COLUMNS`, `BOGOTA`, `SeedData` (NamedTuple), `read_sparkov` and `colombianize`, following steps 1-7. The single rng draws in this order: sample, city, offset distance, offset bearing, first name, surname1, surname2, document, account age.
- `pyproject.toml`: `packages = ["app", "app.seed"]`, plus `tzdata==2026.5`.
- `tests/seed_factories.py`: `make_sparkov(n_customers, months, seed)`, a deterministic Sparkov-shaped frame that includes `first`/`last`/`street`, `fraud_` merchants, fraud rows, and rows in the final week for every customer.
- `tests/test_seed_transform.py`, `tests/test_seed_geo.py`, `tests/test_seed_download.py`, `tests/test_seed_entrypoint.py`: tests for the acceptance criteria.
- `AGENTS.md`: a "Code layout" entry for `app/seed/` and its modules.

## Acceptance criteria
1. [x] Sampling: `test_samples_customers_and_their_last_months` checks 5 customers, 5 distinct `customer_id`, every `customer_id` in `customers.id`, and a row count equal to the raw rows of the sampled `cc_num` after `dataset_max - DateOffset(months=6)`. Passes.
2. [x] Determinism: `test_is_deterministic` runs `assert_frame_equal` on both frames, and seed 7 gives a different set of ids than seed 42. `test_does_not_modify_raw` checks `raw` is unchanged. Passes.
3. [x] Dates: `test_shifts_dates_by_whole_weeks` checks the tz is `America/Bogota`, the max is in `(now-7d, now]`, day_of_week/hour/minute/second are equal row by row, and the consecutive diffs of one customer equal the original diffs. Passes.
4. [x] Amounts, labels and columns: `test_amounts_labels_and_columns` checks `amount == round(amt*4000)`, COP, scenario vs `is_fraud`, no `fraud_` prefix (the input has some), device_id all `None`, SEED_DATASET, DEBIT, `idempotency_key == trans_num`, exact column lists, no cc_num/first/last/street, unique 10-digit documents not starting with 0, and CO. Passes.
5. [x] Geography: `test_relocates_homes_and_merchants` checks each home is within 3 km of its city and the distance delta is at most 0.5 km. `tests/test_seed_geo.py` checks Bogotá-Medellín is between 230 and 250 km and the destination/haversine/bearing round trip is within 1e-6 (including a case across the antimeridian), plus vectorized use. Passes.
6. [x] Download: `tests/test_seed_download.py` covers these cases, and all pass:
   - existing CSVs are returned and the raising opener is never called
   - no credentials gives a message with KAGGLE_USERNAME, KAGGLE_KEY and both CSV names
   - the fake zip leaves exactly the two CSVs with the right contents and no zip/part; the URL is `DATASET_URL`, timeout is 60, and `get_header("Authorization")` is `Basic base64(user:key)`
   - `../evil.csv` is not written
   - a missing `fraudTest.csv` raises, the key is not in the str/repr, and the dir is left empty

   **Deviation:** `request.header_items()` in CPython returns `{**unredirected_hdrs, **headers}`, so the Authorization header always appears there and the literal check cannot pass. The test asserts the intent instead: `"Authorization" not in request.headers`, and `HTTPRedirectHandler().redirect_request(...)` produces a request without Authorization.
7. [x] `read_sparkov`: `test_read_sparkov_keeps_only_the_needed_columns` writes two CSVs with extra columns. Result: only `SPARKOV_COLUMNS`, 15 rows in file order, datetime `trans_date_trans_time`, int64 `cc_num`. Passes.
8. [x] Entry point and packaging:
   - `test_python_m_app_seed_is_still_a_stub`: runs it with subprocess and `sys.executable`; exit 1 and the stderr message. Passes.
   - `test_packaging_includes_the_seed_package_and_tzdata` (tomllib). Passes.
   - Docker: **not run locally**, because `docker` is not installed on this machine. As a substitute, `pip wheel --no-deps .` (non-editable, like the Dockerfile) produced a wheel containing `app/seed/{__init__,__main__,download,geo,names,transform}.py` with `Requires-Dist: tzdata==2026.5`. The Dockerfile is unchanged, and CI runs `docker build`.
9. [x] `app/seed.py` is gone (`git show --stat` shows the rename to `app/seed/__main__.py`), and `AGENTS.md` "Code layout" lists `app/seed/` and its modules.

## Validation
- `bash C:/Users/segur/Desktop/monedasegura-scoring-service/factory/checks.sh` (pip install -e, `ruff check .`, `ruff format --check .`, pytest): passed, 60 tests.
- `ruff format` was run only on the new files (`app/seed`, `tests/seed_factories.py`, `tests/test_seed_*.py`).
- `pip wheel --no-deps .` and a check of the wheel contents: passed.
- `docker build` / `docker run`: not run, because docker is unavailable locally (CI covers it).

## Log
### Round 1
- Implemented the spec from scratch in three commits (package and packaging, seed modules and tests, AGENTS.md), pushed `factory/002-add-the-sparkov-download`, and opened draft PR #25 against `develop`.
- Found that the spec's `header_items()` assertion contradicts CPython behaviour. Kept `add_unredirected_header` as required, and tested that the header is not forwarded on a redirect.
- The local Python is 3.14 (the project targets 3.12). Nothing in the code depends on the version.
