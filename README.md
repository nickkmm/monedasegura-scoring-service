# monedasegura-scoring-service

Fraud scoring and model training for MonedaSegura, plus the Sparkov seed job.

**Stack:** FastAPI · Python 3.12 · LightGBM · **Owners:** Nicholas, Laura (supervised by Nicolás) · **Status:** skeleton

Part of MonedaSegura (Universidad Icesi + Lovelytics). The shared specification — context, MVP plan, data model, architecture and API contracts — lives in [`monedasegura-infra`](https://github.com/nickkmm/monedasegura-infra), cloned next to this repo inside a `SecureMoney/` workspace folder. Contract: `../monedasegura-infra/docs/api/scoring-api.yaml`.

## Run

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
ruff check . && ruff format --check . && pytest
uvicorn app.main:app --reload --port 8000   # http://localhost:8000/health
docker build -t monedasegura/scoring-service:dev .
```

The whole stack (Postgres, Redis, Kafka and the three services) runs from `../monedasegura-infra` with `docker compose --profile apps up -d --build`.

## Seed job

Downloads Sparkov (once, into `SEED_DATA_DIR`), colombianizes it and loads it into the `customer` and `transaction` tables. Run it from `../monedasegura-infra` with `docker compose --profile seed run --rm seed-job`, or locally with `python -m app.seed`.

| Variable | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | required | Postgres URI (`postgresql://...`) |
| `SEED_CUSTOMERS` | `200` | customers sampled |
| `SEED_MONTHS` | `6` | months of history per customer |
| `SEED_RANDOM_SEED` | `42` | seed for every random draw |
| `USD_TO_COP` | `4000` | amount conversion rate |
| `SEED_DATA_DIR` | `/data` | where the CSVs are downloaded and reused |
| `KAGGLE_USERNAME`, `KAGGLE_KEY` | unset | Kaggle credentials, needed only when the CSVs are not in `SEED_DATA_DIR` |

Empty values count as unset. The tables must already exist (run the decision-service migrations first); the job never creates them. A rerun is idempotent: rows already loaded are skipped. Exit codes: `0` success, `2` configuration error or dataset unavailable, `3` tables missing. The Postgres integration test (`tests/test_seed_load.py`) runs only when `TEST_DATABASE_URL` is set, and is skipped otherwise.

## Contributing

Branch from `develop` (`feature/…`, `fix/…`, `docs/…`) and open a PR against `develop`; `main` only receives `develop → main` from Nicolás. CI must pass. Everything is in English; only user-facing app text is in Spanish. Agent instructions: [`AGENTS.md`](AGENTS.md).
