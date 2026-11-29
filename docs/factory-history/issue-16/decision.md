ESCALATE

## Summary
- PR #27 adds `app/seed/load.py` and a real `python -m app.seed`. The load copies each frame into a temp table, then runs `INSERT ... ON CONFLICT DO NOTHING`, all in one database transaction. `main()` returns 0, 2 or 3 depending on the outcome.
- The gate passed: 88 passed, 4 skipped. Both reviews (code, security) say PASS and found nothing. I re-ran the seed tests in the worktree: 10 passed and the 4 Postgres tests were skipped.
- The Postgres part was never run. The integration tests behind criteria 1 to 3 were skipped, and the Docker check (criterion 8) didn't run either, because the build machine had no Postgres and no Docker.
- The change adds a new env var, `SEED_DATA_DIR`, that the infra compose file doesn't set. The seed job also writes to the shared database. Both need a person to check them.

## Why
The code matches the spec and `docs/model.md` §2. The reviews are clean. But the core promise has no evidence yet: rows land in Postgres, and a rerun inserts nothing. Several spec acceptance criteria are open, so this can't be approved. This project's rules also ask for a person to check any new environment variable before merging.

## Acceptance criteria
1. First load inserts every row (Postgres): not met. `test_first_load_inserts_every_row` is written but skipped, and build.md says it was not run.
2. Rerun inserts 0, and a duplicate `idempotency_key` with a new id is skipped (Postgres): not met. `test_second_load_skips_every_row` and `test_existing_idempotency_key_with_a_new_id_is_skipped` are written but skipped.
3. Missing schema raises `SchemaMissingError` (Postgres): not met. `test_missing_tables_raise_schema_missing_error` is written but skipped.
4. Skipped without Postgres, and the rest of the suite passes: met. checks.md shows 88 passed and 4 skipped. My own run shows the 4 skips are all `TEST_DATABASE_URL is not set`.
5. `main()` exit codes: met. My run of `tests/test_seed_main.py` passed, and the code returns 2 before calling `ensure_dataset`.
6. `main()` env values and no secrets in output: met. Shown by the passing unit tests.
7. Command line without `DATABASE_URL` exits 2 with one line: met. `tests/test_seed_entrypoint.py` passed in my run.
8. `docker build` and `docker run ... seed` exit 2: not verified. Docker was not available; CI's `docker build` is the only check. `docker-entrypoint.sh` and the `Dockerfile` are unchanged.
9. Static SQL checks on `load.py`: met. I read the diff. There is no `SELECT *`, the table is `sql.Identifier("transaction")`, and SQL is built only from constants.
10. Schema fixture: met. `tests/fixtures/seed_schema.sql` matches model.md §2: `idempotency_key` is unique, `device_id` is nullable, and the CHECK is there.
11. README documents the seed env vars: met. The diff adds a "Seed job" section.

## For the human
Recommendation: don't merge yet

Before merging, check these:
1. **Run the integration tests against a throwaway Postgres.** Run `TEST_DATABASE_URL=postgresql://... pytest tests/test_seed_load.py -v` and confirm all 4 tests pass. This covers criteria 1 to 3: the COPY works with real tz-aware datetimes and UUIDs, `LIKE "transaction" INCLUDING DEFAULTS` works, and a rerun inserts 0.
2. **Check Docker.** Confirm CI's `docker build` is green on PR #27. Optionally run `docker run --rm <image> seed` with no `DATABASE_URL` and check it exits 2 with one line.
3. **Decide on `SEED_DATA_DIR`.** This new env var (default `/data`) isn't in `monedasegura-infra/docker-compose.yml`. The default matches the `seed-cache:/data` mount, so compose works without it. Decide whether you want a follow-up infra PR to add it, as the spec's out-of-scope note expects. `USD_TO_COP` is already in compose.
4. **Know what it writes.** The job writes to the shared database's `customer` and `"transaction"` tables, using `DO NOTHING` on conflict and never `DO UPDATE`. A rerun relies on the `trans_num`-based ids and keys staying stable.

Files to look at:
- `app/seed/load.py`
- `app/seed/__main__.py`
- `tests/test_seed_load.py`
- `tests/fixtures/seed_schema.sql`
- `README.md` (Seed job section)
- `AGENTS.md`: one code-layout line changed, outside the spec's "no AGENTS.md change" note, to keep it accurate.
