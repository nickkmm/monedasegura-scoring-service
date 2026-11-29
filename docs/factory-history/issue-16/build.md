STATUS: READY

# Build: Load the colombianized seed into Postgres and wire `python -m app.seed`

## Summary
- New `app/seed/load.py`: `load(conn, data)` checks the schema, then in one transaction COPYs each frame into a temp table and runs `INSERT ... ON CONFLICT DO NOTHING`, so a rerun inserts nothing new.
- `python -m app.seed` now runs download, read, colombianize and load from env vars. It exits 0, 2 or 3 with a one-line `seed job failed: ...` message.
- New tests: unit tests of `main()` with fakes, and a Postgres integration test that is skipped without `TEST_DATABASE_URL`. The stub test is replaced by a subprocess test that checks exit code 2.
- README has a new "Seed job" section, and the stale AGENTS.md code-layout line is updated.
- **Not verified locally:** the Postgres integration test (criteria 1 to 3) and the Docker image (criterion 8). This machine has no Postgres and no Docker, and starting a downloaded Postgres was denied by the permission system.

## Changes
- `app/seed/load.py` (new): `SchemaMissingError`, `LoadResult` and `load`.
  - `load` runs the `to_regclass` check, then the customer and transaction COPY + INSERT, all inside one `with conn.transaction():`.
  - Table names are `sql.Identifier` constants, so `transaction` always renders as `"transaction"`. Column lists come from `CUSTOMER_COLUMNS` / `TRANSACTION_COLUMNS`.
  - Temp tables are `LIKE ... INCLUDING DEFAULTS` with `ON COMMIT DROP`.
  - `_native` turns numpy/pandas scalars into Python `int`/`float`/`str`/`datetime`, and NaN/NaT into `None`.
  - Counts come from `cur.rowcount`.
- `app/seed/__main__.py`: `main()` replaces the stub.
  - Env parsing treats empty values as unset. A missing `DATABASE_URL` or a bad integer returns 2 before anything else runs.
  - Each step is logged at INFO to stderr through `logging.basicConfig`. Neither secret is ever logged.
  - `DatasetUnavailableError` returns 2 and `SchemaMissingError` returns 3. The connection is opened in a `with psycopg.connect(...)` block after colombianize.
- `tests/fixtures/seed_schema.sql` (new): `device`, `customer` and `"transaction"` as in model.md §2, with unqualified names.
- `tests/test_seed_load.py` (new): the integration tests (a) to (d). Each test gets its own `seed_test_<hex>` schema and `search_path`, and the schema is dropped in a `finally`. The module is skipped unless `TEST_DATABASE_URL` is set.
- `tests/test_seed_main.py` (new): unit tests of `main()`, using a fake `ensure_dataset`/`read_sparkov`/`colombianize`/`load` and a fake `psycopg.connect` context manager.
- `tests/test_seed_entrypoint.py`: the stub test is replaced by a subprocess test (`DATABASE_URL` removed from the env, exit 2, one line, no traceback).
- `README.md`: "Seed job" section.
- `AGENTS.md`: the `app/seed/` code-layout line no longer says `__main__.py` is a stub, and it mentions `load.py`. The spec said AGENTS.md needed no change, but that line would have been false after this PR.

## Acceptance criteria
1. [ ] First load (with Postgres). **Not run:** no Postgres here. The test is written (`test_first_load_inserts_every_row`). Only the parts that need no database were checked: the rendered SQL, shown with `as_string(None)`, and the native row types (UUID, str, float, int, datetime, None).
2. [ ] Rerun and duplicate key (with Postgres). **Not run**, for the same reason. The tests are `test_second_load_skips_every_row` and `test_existing_idempotency_key_with_a_new_id_is_skipped`.
3. [ ] Missing schema (with Postgres). **Not run**, for the same reason. The test is `test_missing_tables_raise_schema_missing_error`.
4. [x] Skipped without Postgres: `pytest -rs` gives 88 passed, 4 skipped, and every skip is `tests\test_seed_load.py: TEST_DATABASE_URL is not set`.
5. [x] `main()` exit codes: `pytest tests/test_seed_main.py` passes.
   - 2 when `DATABASE_URL` is unset or empty, and `ensure_dataset` is not called.
   - 2 on `DatasetUnavailableError`.
   - 3 on `SchemaMissingError`, and the connection is closed.
   - 0 on success.
   - Also 2 for a non-integer `SEED_MONTHS`.
6. [x] `main()` env values: the tests assert the defaults (200, 6, 42, 4000), `Path("/data")`, the env overrides (5, 3, 7, 3900, `/tmp/sparkov`), and `now.tzinfo.key == "America/Bogota"`. They also check that the failure stderr is one line with no traceback, and that capsys and caplog never contain the `DATABASE_URL` value, its password or `KAGGLE_KEY`.
7. [x] Command line: `env -u DATABASE_URL python -m app.seed; echo $?` printed `seed job failed: DATABASE_URL is not set` and then `exit=2`. `tests/test_seed_entrypoint.py` checks this.
8. [ ] Docker image. **Not run:** Docker is not installed here, so CI's `docker build` covers it. `docker-entrypoint.sh` and the `Dockerfile` are unchanged, and `seed` still runs `python -m app.seed`, which exits 2 before touching the network when `DATABASE_URL` is unset.
9. [x] Static checks on `load.py`:
   - `grep 'SELECT \*'` finds nothing.
   - The only SQL references to the table are `sql.Identifier("transaction")`, which renders as `"transaction"`, and the literal `to_regclass('"transaction"')`.
   - The only f-string in the file is the `SchemaMissingError` message, which is not SQL.
10. [x] Schema fixture: `tests/fixtures/seed_schema.sql` defines `device`, `customer` and `"transaction"`, with `idempotency_key ... UNIQUE`, a nullable `device_id` and the CHECK.
11. [x] README: the table lists `DATABASE_URL`, `SEED_CUSTOMERS`, `SEED_MONTHS`, `SEED_RANDOM_SEED`, `USD_TO_COP`, `SEED_DATA_DIR`, `KAGGLE_USERNAME` and `KAGGLE_KEY` with their defaults. It also covers the run commands, the need for migrations, idempotency, the exit codes and `TEST_DATABASE_URL`.

## Validation
- `bash factory/checks.sh` (ruff check, ruff format --check, pytest): passed, 88 passed and 4 skipped.
- `pytest -q -rs tests/test_seed_load.py tests/test_seed_main.py tests/test_seed_entrypoint.py`: 10 passed, 4 skipped.
- `env -u DATABASE_URL python -m app.seed`: printed one line and exited 2.
- Postgres integration run and `docker build`: not run (see criteria 1 to 3 and 8). To run the integration tests: `TEST_DATABASE_URL=postgresql://... pytest tests/test_seed_load.py -v`.

## Log
### Round 1
- Implemented the spec from scratch in three commits (load, main, docs), pushed the branch and opened draft PR #27 (https://github.com/nickkmm/monedasegura-scoring-service/pull/27).
- The `to_regclass` check runs inside `conn.transaction()`. With the default non-autocommit connection that `main()` opens, this makes the block a real BEGIN/COMMIT instead of a savepoint inside an implicit transaction.
- Tried to run the integration tests against a throwaway local Postgres (EDB Windows binaries in the scratchpad). The permission system denied starting it, so I removed the download and left criteria 1 to 3 unverified.
