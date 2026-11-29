DECISION: ACCEPT
RISK: medium
SURFACES: security
RESCOPED: no

## Summary
- Accepted as written. This is the last step of the seed job: load the colombianized `SeedData` into Postgres and connect `python -m app.seed`.
- The dependency (#13) is merged. `ensure_dataset`, `DatasetUnavailableError`, `read_sparkov`, `colombianize` and `SeedData` are all in `app/seed/`.
- No docs need to change first. `CUSTOMER_COLUMNS` and `TRANSACTION_COLUMNS` already match the `customer` / `transaction` tables in `docs/model.md` §2.
- Risk is medium because the job writes to the shared database, but the load runs in one transaction and is idempotent. Surface is `security` because it handles `DATABASE_URL` and the Kaggle credentials and builds SQL.

## Scope
Build what issue #16 describes:
- `load(conn, data) -> LoadResult(customers_inserted, customers_skipped, transactions_inserted, transactions_skipped)`:
  - Before loading, check with `to_regclass` that both `customer` and `"transaction"` exist. If either is missing, raise `SchemaMissingError` with the message "run the decision-service migrations first".
  - In one database transaction, `COPY` each frame into a `TEMP` table (`LIKE ... INCLUDING DEFAULTS`). Then `INSERT ... SELECT` with explicit column lists equal to the `SeedData` columns, using `ON CONFLICT (id) DO NOTHING` for customers and `ON CONFLICT (idempotency_key) DO NOTHING` for transactions.
  - The inserted counts come from the INSERT row counts. Skipped = rows offered minus rows inserted.
  - `transaction` is always quoted. Table and column names are fixed constants, never user input.
- `main() -> int` in `app/seed/__main__.py`:
  - Reads the env vars listed in the issue, with these defaults: customers 200, months 6, seed 42, rate 4000, data dir `/data`. The Kaggle credentials are optional.
  - Runs `ensure_dataset`, then `read_sparkov`, then `colombianize(now=Bogota now)`, then `load`. It logs each step with row counts and the fraud share, and never logs `DATABASE_URL` or `KAGGLE_KEY`.
  - Exit codes: 0 on success. 2 when `DATABASE_URL` is missing or on `DatasetUnavailableError`. 3 on `SchemaMissingError`. In those error cases it prints one line to stderr with no traceback.
- `docker-entrypoint.sh seed` keeps working.
- Tests:
  - `tests/fixtures/seed_schema.sql` holds `device`, `customer` and `transaction` per model.md §2: unique `idempotency_key`, nullable `device_id`.
  - An integration test is skipped unless `TEST_DATABASE_URL` is set. It uses a fresh schema that is dropped afterwards and covers acceptance criteria 1–2.
  - Unit tests of `main()` with `ensure_dataset`/`load` monkeypatched cover exit codes and env parsing, including the values passed to `colombianize`.
  - The existing `test_python_m_app_seed_is_still_a_stub` in `tests/test_seed_entrypoint.py` must be replaced. Running the command with no `DATABASE_URL` should now exit 2 with the one-line message.
- `README.md` documents `SEED_DATA_DIR`, `KAGGLE_USERNAME` and `KAGGLE_KEY`.

Left out, as the issue says: creating or migrating tables, devices and session events, `features_json`, training the first model, and any change to `monedasegura-infra` (compose env vars).

## Why
The issue is specific, fits the MVP's seed job (AGENTS.md, data.md), and is one PR's worth of work. Everything it builds on is already merged: `app/seed/download.py` and `app/seed/transform.py`, plus `psycopg[binary]` and `tzdata` in `pyproject.toml`. Its column lists match `docs/model.md` §2, so no contract or data-model change is needed first.

## Questions
