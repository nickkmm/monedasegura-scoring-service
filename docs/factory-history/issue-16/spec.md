# Load the colombianized seed into Postgres and wire `python -m app.seed`

> Issue #16: Load the colombianized seed into Postgres and wire the seed command

## Summary
- Adds `app/seed/load.py`. It loads `SeedData` into the existing `customer` and `"transaction"` tables in one database transaction, using `COPY` into temp tables and then `INSERT ... ON CONFLICT DO NOTHING`, so running it twice inserts nothing new.
- Replaces the `app/seed/__main__.py` stub with a real `main()`. It reads the env vars, then runs `ensure_dataset`, `read_sparkov`, `colombianize` and `load`, and returns exit codes 0, 2 and 3 with a one-line stderr message for the known failures.
- Adds `tests/fixtures/seed_schema.sql` and an integration test that is skipped unless `TEST_DATABASE_URL` is set. Also adds unit tests of `main()` that run everywhere with no database and no network.
- Replaces the existing "still a stub" entry-point test, and documents the seed env vars in `README.md`.
- Builds intake's scope unchanged. No tables are created or migrated, and `monedasegura-infra` is not touched.

## Context
- **Seed package (already merged, #13).** All of it lives in `app/seed/`.
  - `app/seed/download.py` has `ensure_dataset(data_dir: Path, username, key, opener=...) -> (train, test)` and `DatasetUnavailableError`. It treats an empty or `None` username or key as missing.
  - `app/seed/transform.py` has:
    - `read_sparkov(paths) -> DataFrame`.
    - `colombianize(raw, *, customers=200, months=6, random_seed=42, usd_to_cop=4000, now) -> SeedData`. `now` must be timezone-aware.
    - `SeedData(customers, transactions)`, a `NamedTuple` of two DataFrames.
    - `CUSTOMER_COLUMNS` and `TRANSACTION_COLUMNS`, the exact column orders of the frames.
- **Frame dtypes `load` must handle.**
  - `id`, `customer_id` and `device_id` are object columns holding `uuid.UUID`. `device_id` is always `None` for seed rows.
  - `created_at` and `occurred_at` hold tz-aware pandas Timestamps.
  - `amount` is `int64`, latitude and longitude are `float64`, and the other columns are strings.
- **Current entry point.**
  - `app/seed/__main__.py` is a stub that prints "seed job not implemented yet" and returns 1.
  - `docker-entrypoint.sh` maps `seed` to `exec python -m app.seed`, and the `Dockerfile` creates `/data`. Neither file needs to change.
  - `tests/test_seed_entrypoint.py::test_python_m_app_seed_is_still_a_stub` asserts the stub's behaviour and must be replaced. `test_packaging_includes_the_seed_package_and_tzdata` stays.
- **Dependencies.** `psycopg[binary]==3.3.9` and `tzdata` are already in `pyproject.toml`, and `app.seed` is already in the setuptools packages. No new dependencies are needed.
- **Schema.** The schema is in `<main checkout>/../monedasegura-infra/docs/model.md` §2.
  - `customer`: `id uuid PK`, `full_name varchar(120)`, `document_number varchar(20)`, `country char(2)` (default `CO`), `home_city varchar(80)`, `home_latitude` / `home_longitude double precision`, `created_at timestamptz`.
  - `device`: `id uuid PK`, `fingerprint varchar(64)` unique, `os varchar(20)`, `first_seen_at timestamptz`.
  - `transaction`:
    - Keys: `id uuid PK`, `customer_id` FK to `customer`, and `device_id` FK to `device`, nullable.
    - A `CHECK (device_id IS NOT NULL OR source = 'SEED_DATASET')`.
    - Other columns: `type varchar(20)`, `category varchar(30)`, `amount numeric(14,2)`, `currency char(3)` (default `COP`), `latitude` / `longitude double precision`, `counterparty varchar(120)`, `source varchar(20)`, `scenario varchar(20)`, `idempotency_key varchar(64)` unique, `occurred_at timestamptz`.
- **Compose.** The compose `seed-job` service in the infra repo passes `DATABASE_URL` as a `postgresql://` URI, plus `SEED_CUSTOMERS`, `SEED_MONTHS`, `SEED_RANDOM_SEED`, and `KAGGLE_USERNAME` / `KAGGLE_KEY` (empty when unset). It mounts `seed-cache:/data`.
- **Patterns to reuse.**
  - Module loggers via `logging.getLogger(__name__)`, as in `app/serving.py`.
  - `NamedTuple` result types, like `SeedData`.
  - `tests/seed_factories.py::make_sparkov` builds the synthetic Sparkov-shaped frame. `tests/test_seed_transform.py` shows how to call `colombianize` on it with a fixed `NOW`.
- **Checks.** Tests must not read the sibling repo, the network or Postgres, except for the integration test, which is skipped when `TEST_DATABASE_URL` is unset. `factory/checks.sh` runs ruff and pytest only. CI also runs `docker build`.

## Requirements
1. **`app/seed/load.py` public names.**
   - `class SchemaMissingError(Exception)`.
   - `class LoadResult(NamedTuple)` with the int fields `customers_inserted`, `customers_skipped`, `transactions_inserted` and `transactions_skipped`.
   - `def load(conn: psycopg.Connection, data: SeedData) -> LoadResult`.
2. **Schema check.** Before writing anything, `load` runs `SELECT to_regclass('customer'), to_regclass('"transaction"')`, which resolves through the connection's `search_path`. If either result is NULL, it raises `SchemaMissingError`. The message contains "run the decision-service migrations first" and names the missing table(s). `load` never creates or alters `customer`, `transaction` or `device`.
3. **One database transaction.** All writes happen inside a single `with conn.transaction():` block, so an error leaves no partial rows.
   - Customers go in first: `CREATE TEMP TABLE ... (LIKE customer INCLUDING DEFAULTS) ON COMMIT DROP`. Then `COPY <temp> (<CUSTOMER_COLUMNS>) FROM STDIN` through psycopg's `cursor.copy(...)` / `write_row`. Then `INSERT INTO customer (<cols>) SELECT <cols> FROM <temp> ON CONFLICT (id) DO NOTHING`.
   - Transactions follow the same steps with `LIKE "transaction" INCLUDING DEFAULTS`, the `TRANSACTION_COLUMNS` list and `ON CONFLICT (idempotency_key) DO NOTHING`.
4. **Explicit, constant SQL.**
   - Column lists are built only from `CUSTOMER_COLUMNS` / `TRANSACTION_COLUMNS` in `app/seed/transform.py`, never `SELECT *`.
   - Table names are fixed constants, and `"transaction"` is always double-quoted.
   - Identifiers are composed with `psycopg.sql.Identifier`/`sql.SQL`, or come only from those module constants. No value from the data or the environment is ever interpolated into SQL text.
5. **Python-native values.** Rows written through `COPY` hold Python-native values: `uuid.UUID`, `datetime` (tz-aware), `int`, `float`, `str`, or `None` for missing values (for example `device_id`). Numpy and pandas scalars are not passed to psycopg.
6. **Counts.** `*_inserted` is the `rowcount` of the corresponding `INSERT ... SELECT`. `*_skipped` is the number of rows in the frame minus `*_inserted`.
7. **`app/seed/__main__.py` provides `main() -> int`.** The file keeps `if __name__ == "__main__": sys.exit(main())`.
   - **Env vars.**
     - `DATABASE_URL` is required.
     - These have defaults: `SEED_CUSTOMERS` (int, 200), `SEED_MONTHS` (int, 6), `SEED_RANDOM_SEED` (int, 42), `USD_TO_COP` (int, 4000), `SEED_DATA_DIR` (path, `/data`).
     - `KAGGLE_USERNAME` and `KAGGLE_KEY` are optional.
     - An env var set to the empty string counts as unset.
   - **Validate first.** If `DATABASE_URL` is missing, or an integer var is not a valid integer, return `2` with a one-line message on stderr. This happens before any download or connection attempt.
   - **Steps, in order.**
     1. `ensure_dataset(Path(SEED_DATA_DIR), KAGGLE_USERNAME, KAGGLE_KEY)`.
     2. `read_sparkov(paths)`.
     3. `colombianize(raw, customers=..., months=..., random_seed=..., usd_to_cop=..., now=datetime.now(ZoneInfo("America/Bogota")))`.
     4. Open the connection with `psycopg.connect(DATABASE_URL)` and call `load(conn, data)`. Close the connection afterwards, using a `with` block.
   - **Logging.** Each step is logged at INFO to stderr, through `logging` with a basic config set up inside `main()`:
     - the dataset paths used;
     - the raw row count and raw fraud share (`is_fraud` mean);
     - the customer and transaction counts after colombianize, and the fraud share (share of `scenario == "DATASET_FRAUD"`);
     - the four `LoadResult` counts.
     - The values of `DATABASE_URL` and `KAGGLE_KEY` must never be logged or printed.
   - **Exit codes.**
     - `DatasetUnavailableError` returns `2`.
     - `SchemaMissingError` returns `3`.
     - Success returns `0`.
     - For 2 and 3, `main()` writes exactly one line to stderr, of the form `seed job failed: <exception message>`, with no traceback.
     - Other exceptions are not caught by `main()`.
   - **Testability.** `main()` looks up `ensure_dataset`, `read_sparkov`, `colombianize`, `load` and `psycopg.connect` through module attributes, so unit tests can `monkeypatch` them on `app.seed.__main__`.
8. **Schema fixture.** `tests/fixtures/seed_schema.sql` creates `device`, `customer` and `"transaction"` as described in model.md §2 (see Context): the types, PKs, FKs, unique `fingerprint`, unique `transaction.idempotency_key`, nullable `transaction.device_id`, the `device_id IS NOT NULL OR source = 'SEED_DATASET'` CHECK, and defaults `country 'CO'` / `currency 'COP'`.
   - Table names are unqualified, so the file runs in whatever schema `search_path` points at.
   - Only the integration test uses it.
9. **Integration test `tests/test_seed_load.py`.**
   - The module is marked `pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), ...)`.
   - It connects with `psycopg.connect(TEST_DATABASE_URL)`.
   - For each test it creates a uniquely named schema (for example `seed_test_<uuid hex>`), runs `SET search_path TO <that schema>` (that schema only), and, where needed, executes the fixture SQL.
   - Teardown always runs `DROP SCHEMA ... CASCADE`, even when the test fails.
   - The synthetic data is `colombianize(make_sparkov(...), customers=5, months=6, now=<fixed aware datetime>)` from `tests/seed_factories.py`.
   - It covers:
     - (a) The first load inserts every row: `customers_inserted == len(customers)`, `transactions_inserted == len(transactions)`, zero skipped, and `SELECT count(*)` on both tables matches.
     - (b) A second load of the same data reports 0 inserted, all rows skipped, and unchanged counts.
     - (c) A `SeedData` with one extra transaction is loaded. That transaction has a new `uuid4` id but an `idempotency_key` that is already loaded. The result is 0 transactions inserted and 1 more skipped than (b) for that frame, and no row with the new id exists.
     - (d) In an empty schema with no fixture, `load` raises `SchemaMissingError`.
10. **Unit tests of `main()`.** These go in a new `tests/test_seed_main.py`, run everywhere, and need no network or Postgres. They use `monkeypatch` for env vars and for `ensure_dataset`, `read_sparkov` (returning `make_sparkov(...)`), `colombianize` (wrapped or recorded) and `load`, plus `psycopg.connect`, which is replaced by a fake context manager. They assert:
    - It returns 2 when `DATABASE_URL` is unset or empty, and `ensure_dataset` is not called.
    - It returns 2 when `ensure_dataset` raises `DatasetUnavailableError`.
    - It returns 3 when `load` raises `SchemaMissingError`.
    - It returns 0 on success.
    - `colombianize` receives `customers`, `months`, `random_seed` and `usd_to_cop` from `SEED_CUSTOMERS`, `SEED_MONTHS`, `SEED_RANDOM_SEED` and `USD_TO_COP` when they are set, and the defaults 200, 6, 42 and 4000 when they are unset. `now` is tz-aware with key `America/Bogota`.
    - `ensure_dataset` receives `Path(SEED_DATA_DIR)` (default `Path("/data")`) and the Kaggle values.
    - The stderr output for the 2 and 3 cases is one line containing no `Traceback`. Captured output (`capsys`/`caplog`) never contains the `DATABASE_URL` or `KAGGLE_KEY` values used in the test.
11. **Replace the stub test.** Replace `test_python_m_app_seed_is_still_a_stub` in `tests/test_seed_entrypoint.py` with a subprocess test. It runs `python -m app.seed` with `DATABASE_URL` removed from the env and asserts:
    - the exit code is 2;
    - stderr is a single non-empty line mentioning `DATABASE_URL`;
    - stderr contains no `Traceback`.
12. **README.** Add a short "Seed job" section to `README.md`:
    - how to run it (`docker compose --profile seed run --rm seed-job` from `../monedasegura-infra`, or `python -m app.seed`);
    - its env vars with their defaults, including at least `SEED_DATA_DIR`, `KAGGLE_USERNAME` and `KAGGLE_KEY`, and also `DATABASE_URL`, `SEED_CUSTOMERS`, `SEED_MONTHS`, `SEED_RANDOM_SEED` and `USD_TO_COP`;
    - that the tables must already exist (decision-service migrations);
    - that a rerun is idempotent;
    - the exit codes 0, 2 and 3;
    - that the integration test runs only when `TEST_DATABASE_URL` is set.
13. **Unchanged files.** `docker-entrypoint.sh` and the `Dockerfile` keep `seed` mapping to `python -m app.seed`. No dataset, CSV, Parquet or model files are committed.

## Acceptance criteria
1. **First load (with Postgres).** With `TEST_DATABASE_URL` pointing at a reachable Postgres, `pytest tests/test_seed_load.py -v` passes. The first load returns all customers and transactions inserted and 0 skipped, and the table counts equal the frame lengths.
2. **Rerun and duplicate key (with Postgres).** In the same run, a second load returns 0 inserted with every row skipped, and the counts are unchanged. A transaction with an existing `idempotency_key` and a new id is skipped and is not in the table.
3. **Missing schema (with Postgres).** In the same run, `load` against an empty schema raises `SchemaMissingError`, and its message contains "run the decision-service migrations first".
4. **Skipped without Postgres.** Without `TEST_DATABASE_URL`, `pytest -rs` reports the tests in `tests/test_seed_load.py` as skipped, and the rest of the suite passes.
5. **`main()` exit codes.** `pytest tests/test_seed_main.py` passes and shows that `main()` returns:
   - 2 without `DATABASE_URL`, without calling `ensure_dataset`;
   - 2 on `DatasetUnavailableError`;
   - 3 on `SchemaMissingError`;
   - 0 on success.
6. **`main()` env values.** In the same tests, `colombianize` receives the env values (customers, months, seed, rate) when they are set and 200, 6, 42 and 4000 when they are not. The failure stderr is one line with no traceback, and no secret value appears in the output.
7. **Command line without `DATABASE_URL`.** With `DATABASE_URL` unset, `python -m app.seed; echo $?` prints a single `seed job failed: ...` line naming `DATABASE_URL`, with no traceback, then `2`. `tests/test_seed_entrypoint.py` checks this.
8. **Docker image.** `docker build -t monedasegura/scoring-service:ci .` succeeds. `docker run --rm monedasegura/scoring-service:ci seed` exits 2 with the same one-line message.
9. **Static checks on `app/seed/load.py`.**
   - Grep finds no `SELECT *`.
   - Every reference to the transaction table is the quoted `"transaction"`.
   - No f-string or `%` formatting puts data or env values into SQL.
10. **Schema fixture.** `tests/fixtures/seed_schema.sql` defines `device`, `customer` and `"transaction"`, with `idempotency_key` unique and `device_id` nullable.
11. **README.** `README.md` documents `SEED_DATA_DIR`, `KAGGLE_USERNAME` and `KAGGLE_KEY`, with the other seed env vars and their defaults.

## Out of scope
- Creating or migrating the real tables in this service, including a "create if missing" fallback.
- Loading `device` or `session_event` rows.
- Computing `features_json` or any feature.
- Training or activating a first model.
- Any change to `monedasegura-infra`, including adding `USD_TO_COP` or `SEED_DATA_DIR` to compose.
- Changing `download.py`'s or `transform.py`'s behaviour or signatures.
- Retries or backoff when connecting to the database.
- CLI flags or arguments for `python -m app.seed`; env vars only.
- Mapping connection or other unexpected errors to custom exit codes.
- A `pydantic-settings` class for the seed vars. Plain `os.environ` parsing in `__main__.py` is enough.
- New dependencies, and adding Postgres to CI.
- Updating existing rows on conflict. The conflict action is `DO NOTHING`, never `DO UPDATE`.

## Assumptions
- **Empty env vars count as unset.** Compose passes `KAGGLE_USERNAME: ${KAGGLE_USERNAME:-}`, so empty strings are what the job really receives.
- **A non-integer `SEED_*`/`USD_TO_COP` value exits 2 with a one-line message.** It is a configuration error, like a missing `DATABASE_URL`, and the issue's exit-code scheme puts configuration errors at 2.
- **`DATABASE_URL` is validated before `ensure_dataset`.** This fails fast, and it is what makes `docker run ... seed` exit 2 even with no dataset or Kaggle credentials.
- **The connection opens after `colombianize`.** No database connection is held open during the download and transform.
- **Unexpected errors are not caught.** psycopg connection failures, and `ValueError` from `colombianize` (too many customers), raise normally with a traceback and exit 1. The issue only defines codes 0, 2 and 3.
- **The one-line message format is `seed job failed: <message>`.** The issue requires one line but no wording.
- **Temp tables use `ON COMMIT DROP`.** They do not outlive the load transaction.
- **The integration test isolates itself with its own schema and a `search_path` set to that schema only.** `to_regclass` then resolves in that schema, so the missing-schema case is real even if `public` already has the tables.
- **The idempotency test expects 0 inserted.** For the new-id/existing-key transaction it asserts `transactions_inserted == 0` and that the new id is absent. An id conflict with a different key is not tested, because ids come from `trans_num`, so they never diverge for seed rows.
- **The README lists all seed env vars, not only the three the issue names.** A partial table would mislead, and the cost is a few lines.
- **No AGENTS.md change.** Its Commands section already documents `docker run ... seed`, and nothing in its rules changes.
