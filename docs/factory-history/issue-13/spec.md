# Sparkov download, sampling and colombianization for the seed job

> Issue #13: Add the Sparkov download, sampling and colombianization for the seed job

## Summary
- Intake accepted #13 as written. This is the first half of the seed job (`docs/data.md` §1-2): download Sparkov, take a seeded sample and colombianize it into `customer` / `transaction` DataFrames.
- `app/seed.py` becomes the package `app/seed/` with `download.py`, `geo.py`, `names.py` and `transform.py`. `python -m app.seed` still runs today's stub, which exits 1.
- Every step is pure and deterministic, drawing from one `numpy.random.default_rng(random_seed)`. Tests use a synthetic Sparkov-shaped frame and a fake opener: no network, no real dataset.
- Two security points: the Kaggle key is never logged or forwarded on a redirect, and extraction writes only the two known CSV names.
- Packaging must include the subpackage and `tzdata` so the Docker image can import `app.seed` and resolve `America/Bogota`.

## Context
- `app/seed.py` (16 lines) holds only `main()`, which prints `seed job not implemented yet (see monedasegura-infra/docs/data.md)` to stderr and returns 1, plus a `sys.exit(main())` guard.
- `docker-entrypoint.sh` runs `python -m app.seed` for the `seed` command. That keeps working as long as `app/seed/__main__.py` exists.
- `pyproject.toml` has `[tool.setuptools] packages = ["app"]`. The Dockerfile does a non-editable `pip install .`, which would leave out a new `app.seed` subpackage. Editable installs (CI and `factory/checks.sh`) would hide the problem.
- `numpy==2.5.5` and `pandas==3.1.1` are already dependencies. pandas pulls in `tzdata` only on Windows and emscripten (its metadata says `tzdata; sys_platform == "win32"`). On the Linux `python:3.12.15-slim` image, `America/Bogota` depends on system tzdata. The image sets `TZ=America/Bogota` but does not install tzdata.
- `.gitignore` already ignores `data/`, `*.csv` and `*.zip`. `.dockerignore` excludes `tests/`.
- Tests live in `tests/`, use pytest and fixtures in `tests/conftest.py`, and use fakes instead of real services (see `tests/test_storage.py` with moto).
- `AGENTS.md` has a "Code layout" section listing each `app/` module. New modules must be added there.
- Shared spec, read from the main checkout's sibling `../monedasegura-infra/docs/`:
  - `data.md` §1-2: the source, the license and the colombianization steps.
  - `model.md` §2: the `customer` columns (`id, full_name varchar(120), document_number varchar(20), country char(2), home_city varchar(80), home_latitude, home_longitude, created_at timestamptz`) and the `transaction` columns (`device_id` is null only for `SEED_DATASET`, `counterparty varchar(120)`, `idempotency_key varchar(64)`).
  - Tests and code must not read the sibling repo.

## Requirements
1. **Package.** Delete `app/seed.py` and create `app/seed/`:
   - `__init__.py`: a module docstring only, describing the seed job and pointing to `monedasegura-infra/docs/data.md`.
   - `__main__.py`: today's `main()`, unchanged (same stderr message, returns 1), under `if __name__ == "__main__": sys.exit(main())`.
   - `download.py`, `geo.py`, `names.py` and `transform.py`, as described below.
2. **Packaging.**
   - In `pyproject.toml`, set `[tool.setuptools] packages = ["app", "app.seed"]`.
   - Add `tzdata==2026.5` to `dependencies` so `zoneinfo.ZoneInfo("America/Bogota")` resolves in the slim image and on every OS.
3. **`app/seed/download.py`.** Standard library only (`urllib.request`, `zipfile`, `base64`, `shutil`, `pathlib`).
   - Constants:
     - `DATASET_URL = "https://www.kaggle.com/api/v1/datasets/download/kartik2112/fraud-detection"`
     - `CSV_NAMES = ("fraudTrain.csv", "fraudTest.csv")`
   - `class DatasetUnavailableError(Exception)`.
   - `ensure_dataset(data_dir: Path, username: str | None, key: str | None, opener=urllib.request.urlopen) -> tuple[Path, Path]`:
     - If `data_dir / "fraudTrain.csv"` and `data_dir / "fraudTest.csv"` both exist, return `(train, test)` without calling `opener`.
     - Otherwise, if `username` or `key` is empty or `None`, raise `DatasetUnavailableError`. The message must say to set `KAGGLE_USERNAME`/`KAGGLE_KEY` or to place `fraudTrain.csv` and `fraudTest.csv` in `<data_dir>`.
     - Otherwise:
       - Create `data_dir` if it is missing.
       - Build a `urllib.request.Request(DATASET_URL)` with HTTP Basic auth (`base64` of `username:key`), added with `add_unredirected_header("Authorization", ...)` so the credential is never forwarded to a redirect target.
       - Call `opener(request, timeout=60)` and stream the body with `shutil.copyfileobj` into `data_dir / "fraud-detection.zip.part"`.
       - When the copy completes, rename the `.part` file to `data_dir / "fraud-detection.zip"`.
     - Extract only the two members named exactly `fraudTrain.csv` and `fraudTest.csv`:
       - Open each with `ZipFile.open(name)` and stream it to `data_dir / name`. Never use `extractall` or a path taken from the archive.
       - If either member is missing, raise `DatasetUnavailableError` naming the missing file.
     - Delete the zip, then return the two paths.
     - If the download or extraction fails, remove any `.part` or `.zip` file this call created before re-raising.
   - The key never appears in any exception message, log line or `repr`.
4. **`app/seed/geo.py`.**
   - `EARTH_RADIUS_KM = 6371.0`.
   - `COLOMBIAN_CITIES`: a tuple of `(name, population, lat, lon)` tuples with exactly the 16 entries and values listed in the issue, in that order, with accented names (`"Bogotá"`, `"Medellín"`, `"Cúcuta"`, `"Ibagué"`, `"Montería"`...).
   - `haversine_km(lat1, lon1, lat2, lon2) -> float`.
   - `initial_bearing_deg(lat1, lon1, lat2, lon2) -> float`, in `[0, 360)`.
   - `destination_point(lat, lon, distance_km, bearing_deg) -> tuple[float, float]`, the great-circle destination with the longitude normalized to `[-180, 180)`.
   - All three work on a spherical earth with R = 6371 km and accept scalars or numpy arrays (vectorized with numpy).
5. **`app/seed/names.py`.**
   - `FIRST_NAMES`: a tuple of at least 40 distinct Colombian first names, mixed gender.
   - `SURNAMES`: a tuple of at least 40 distinct Colombian surnames.
   - A full name is `f"{first} {surname1} {surname2}"`, and is at most 120 characters.
6. **`app/seed/transform.py`.**
   - Constants:
     - `SPARKOV_COLUMNS`: the 11 columns `trans_date_trans_time, cc_num, merchant, category, amt, lat, long, trans_num, merch_lat, merch_long, is_fraud`.
     - `SEED_NAMESPACE`: a fixed literal `uuid.UUID(...)` constant.
     - `CUSTOMER_COLUMNS` and `TRANSACTION_COLUMNS`: the output column lists below.
     - `BOGOTA = ZoneInfo("America/Bogota")`.
   - `SeedData`: a frozen dataclass or `NamedTuple` with the fields `customers: pd.DataFrame` and `transactions: pd.DataFrame`.
   - `read_sparkov(paths: Iterable[Path]) -> pd.DataFrame`:
     - Reads each CSV with `usecols=SPARKOV_COLUMNS` and `parse_dates=["trans_date_trans_time"]`.
     - Reads `cc_num` as `int64` and `trans_num` as `str`.
     - Concatenates the files in the given order with `ignore_index=True`.
   - `colombianize(raw, *, customers=200, months=6, random_seed=42, usd_to_cop=4000, now: datetime) -> SeedData`:
     - `now` must be timezone-aware. Raise `ValueError` if it is naive.
     - It uses a single `rng = numpy.random.default_rng(random_seed)` for every random draw, in a fixed order.
     - It does not modify `raw`.
     - It follows steps 1-7 of the issue exactly:
       1. **Sample.** Draw with `rng.choice(np.sort(raw.cc_num.unique()), size=customers, replace=False)`. Keep the rows of those customers with `trans_date_trans_time > dataset_max - pd.DateOffset(months=months)`, where `dataset_max` is the maximum over all of `raw`.
       2. **Dates.** Let `now_local = now.astimezone(BOGOTA)` with the timezone dropped. Compute `shift = floor((now_local - dataset_max) / 7 days) * 7 days`. Add `shift` to every kept row, then `tz_localize(BOGOTA)` to get `occurred_at`. Bogotá has no DST, so localization is unambiguous.
       3. **Amounts.** `amount = round(amt * usd_to_cop)` as an integer, and `currency = "COP"`.
       4. **Location.**
          - For each sampled customer, draw a city from `COLOMBIAN_CITIES` with probability proportional to population.
          - Home = `destination_point(city_lat, city_lon, rng.uniform(0, 3), rng.uniform(0, 360))`.
          - For each transaction, take `haversine_km` and `initial_bearing_deg` from the original (`lat`, `long`) to (`merch_lat`, `merch_long`). Apply them from the new home with `destination_point` to get `latitude` and `longitude`.
       5. **Identity.**
          - `full_name` comes from `names.py`.
          - `document_number` is a 10-digit string not starting with `0`, unique across the output.
          - `cc_num`, `first`, `last`, `street` and every other Sparkov identity or address column are absent from the output.
       6. **Customer rows.**
          - Columns, in this order: `id, full_name, document_number, country, home_city, home_latitude, home_longitude, created_at`.
          - `id = uuid5(SEED_NAMESPACE, f"customer:{cc_num}")` as `uuid.UUID`.
          - `country = "CO"`.
          - `home_city` is the drawn city's name.
          - `created_at` = the customer's first `occurred_at` minus `rng.integers(90, 1500)` days (tz-aware).
          - One row per sampled customer, ordered by ascending `cc_num`, with the index reset.
       7. **Transaction rows.**
          - Columns, in this order: `id, customer_id, device_id, type, category, amount, currency, latitude, longitude, counterparty, source, scenario, idempotency_key, occurred_at`.
          - `id = uuid5(SEED_NAMESPACE, f"transaction:{trans_num}")`.
          - `device_id = None`, `type = "DEBIT"`, `source = "SEED_DATASET"`.
          - `counterparty` = `merchant` with a leading `fraud_` removed, whitespace stripped and truncated to 120 characters.
          - `scenario` = `"DATASET_FRAUD"` if `is_fraud == 1`, otherwise `"NORMAL"`.
          - `idempotency_key = trans_num`.
          - Sorted by `occurred_at`, ties broken by `idempotency_key`, with the index reset.
   - Raise `ValueError` if `customers` exceeds the number of distinct `cc_num` in `raw`.
7. **Tests.**
   - `tests/seed_factories.py`: a deterministic builder, for example `make_sparkov(n_customers=20, months=12, seed=0) -> pd.DataFrame`. It returns a Sparkov-shaped frame with the 11 `SPARKOV_COLUMNS` plus `first`, `last` and `street`.
     - Use US-like coordinates and merchants within about 100 km of home.
     - Prefix some merchants with `fraud_`, and include some `is_fraud == 1` rows.
     - Give every customer transactions in the last week of the data, so the sampled maximum equals `dataset_max`.
   - `tests/test_seed_transform.py` covers acceptance criteria 1-5.
   - `tests/test_seed_geo.py` covers the geo helpers.
   - `tests/test_seed_download.py` covers criterion 6, using `tmp_path` and a fake opener returning an `io.BytesIO` zip built in memory.
   - No test touches the network, the real dataset, Postgres, S3 or the sibling repo.
8. **Docs.** In `AGENTS.md` "Code layout", add one entry for `app/seed/`:
   - `download.py`: `ensure_dataset`, `DatasetUnavailableError`
   - `geo.py`: cities and spherical helpers
   - `names.py`: fictitious names
   - `transform.py`: `read_sparkov`, `colombianize`, `SeedData`, `SEED_NAMESPACE`
   - `__main__.py`: still a stub until the load task

## Acceptance criteria
1. Sampling. In `tests/test_seed_transform.py`, run `colombianize(make_sparkov(20, 12), customers=5, months=6, now=<fixed tz-aware datetime>)`. Check that:
   - `len(customers) == 5`
   - `transactions.customer_id.nunique() == 5`
   - every `customer_id` is in `customers.id`
   - the number of transaction rows equals the number of raw rows of the 5 sampled `cc_num` with `trans_date_trans_time > dataset_max - DateOffset(months=6)`
   - `pytest tests/test_seed_transform.py` passes.
2. Determinism. Two calls with the same input and seed give equal frames under `pd.testing.assert_frame_equal`, for customers and for transactions. A call with `random_seed=7` gives a different set of `customers.id` than `random_seed=42`. Verified by a test.
3. Dates. Verified by a test:
   - `max(occurred_at)` is in `(now - 7 days, now]`.
   - Every `occurred_at` is tz-aware in `America/Bogota`.
   - For every row, `occurred_at` weekday, hour, minute and second equal those of the original `trans_date_trans_time`.
   - For one customer, the differences between consecutive `occurred_at` equal the differences between the original times.
4. Amounts, labels and columns. Verified by a test:
   - `amount == round(amt * 4000)` row by row, and `currency == "COP"`.
   - `scenario` is `DATASET_FRAUD` exactly where `is_fraud == 1`, and `NORMAL` elsewhere.
   - No `counterparty` starts with `fraud_`.
   - `device_id` is all `None`, `source` is all `SEED_DATASET`, `type` is all `DEBIT`, and `idempotency_key` equals the original `trans_num`.
   - `list(customers.columns)` and `list(transactions.columns)` equal the two lists in Requirement 6, in order.
   - No column in either frame is named `cc_num`, `first`, `last` or `street`.
   - `document_number` values are unique, 10 digits long and never start with `0`.
   - `country == "CO"`.
5. Geography. Verified by a test:
   - Each customer's `home_city` is a name in `COLOMBIAN_CITIES`.
   - `haversine_km(home, city) <= 3.0`.
   - For each transaction, `haversine_km(home, (latitude, longitude))` is within 0.5 km of `haversine_km((lat, long), (merch_lat, merch_long))` on the raw row.
   - `tests/test_seed_geo.py` checks that Bogotá-Medellín `haversine_km` is between 230 and 250 km, and that `destination_point` followed by `haversine_km` and `initial_bearing_deg` returns the input distance and bearing within 1e-6.
6. Download. In `tests/test_seed_download.py`:
   - With both CSVs already in `tmp_path`, `ensure_dataset` returns them, and an opener that raises if called is never called.
   - With an empty dir and `username=None, key=None`, it raises `DatasetUnavailableError`, and the message contains `KAGGLE_USERNAME`, `KAGGLE_KEY` and both CSV names.
   - With a fake opener serving an in-memory zip containing both CSVs:
     - the dir afterwards holds exactly `fraudTrain.csv` and `fraudTest.csv`, with the zip's contents, and no `.zip` or `.part` file
     - the request URL is `DATASET_URL`
     - `request.get_header("Authorization")` is `Basic <base64(user:key)>`
     - `request.header_items()` does not include it, because it is unredirected.
   - A zip with an extra member `../evil.csv` writes nothing outside `tmp_path`.
   - A zip missing `fraudTest.csv` raises `DatasetUnavailableError`, and the exception text does not contain the key.
7. `read_sparkov` on two small CSVs written to `tmp_path`, with extra columns such as `first`, returns only `SPARKOV_COLUMNS`, the rows of both files and a datetime `trans_date_trans_time`. Verified by a test.
8. Entry point and packaging:
   - `python -m app.seed` prints the not-implemented message to stderr and exits with status 1. Verified by a test that runs it with `subprocess` and `sys.executable`.
   - A test reads `pyproject.toml` with `tomllib` and asserts that `"app.seed"` is in `tool.setuptools.packages` and that `tzdata==2026.5` is in `project.dependencies`.
   - `docker build -t monedasegura/scoring-service:ci .` succeeds.
   - `docker run --rm --entrypoint python monedasegura/scoring-service:ci -c "import app.seed.transform, app.seed.download"` exits 0.
   - `docker run --rm monedasegura/scoring-service:ci seed` exits 1 with the stub message.
9. `app/seed.py` no longer exists. `AGENTS.md` "Code layout" lists `app/seed/` and its modules.

## Out of scope
- Writing to Postgres, the real `main()` entry point (reading `KAGGLE_USERNAME`/`KAGGLE_KEY`/data dir from the environment and calling these functions), and any new `Settings` fields.
- Devices, session events, computing features, training and the simulator.
- Using `scenario` or `source` as anything other than output columns.
- Kaggle client libraries or any other new third-party dependency besides `tzdata`. No retries, progress bars, checksums or resumable downloads.
- Committing any CSV, zip or dataset sample. Test data is generated in code or written to `tmp_path`.
- Changes to `monedasegura-infra`, `docker-entrypoint.sh` or the Dockerfile. The Dockerfile already installs from `pyproject.toml`.
- Changes to `factory/checks.sh` or `factory/config.json` (protected).

## Assumptions
- **`main()` lives in `app/seed/__main__.py`, and `__init__.py` is docstring-only.** This is the smallest layout that keeps `python -m app.seed` working, and the load task will replace it.
- **`tzdata==2026.5` is added explicitly.** pandas only requires it on Windows, the slim image's system tzdata is not guaranteed, and 2026.5 is the version already installed locally.
- **The packages list is explicit (`["app", "app.seed"]`) rather than package discovery.** This keeps the existing style in `pyproject.toml`.
- **The Authorization header uses `add_unredirected_header`.** Kaggle redirects downloads to a storage host, and the key must not follow the redirect.
- **The opener is called as `opener(request, timeout=60)`.** Without a timeout, a stalled download would hang the seed job forever. Fakes accept the keyword.
- **`now` must be tz-aware and is converted to Bogotá local time before the week shift.** Sparkov times are naive local times, and the issue compares them with `now_local`.
- **Customers are ordered by `cc_num`, and transactions by `occurred_at` and then `idempotency_key`.** The issue only requires sorting by `occurred_at`, and the tie-break makes `assert_frame_equal` deterministic.
- **`id` and `customer_id` are `uuid.UUID` objects, and `amount` is an integer.** These map directly to the `uuid` and `numeric(14,2)` columns for the load task.
- **A zip missing an expected CSV raises `DatasetUnavailableError`.** It reuses the one error type the issue defines.
