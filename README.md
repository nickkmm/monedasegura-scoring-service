# monedasegura-scoring-service

Fraud scoring and model training for MonedaSegura, plus the Sparkov seed job.

**Stack:** FastAPI · Python 3.12 · LightGBM · **Owners:** Nicholas, Laura (supervised by Nicolás) · **Status:** MVP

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

## Configuration

The service reads these variables (`app/config.py`). Model files live only in the `models` bucket, reached through the S3 API; `/score` serves the active model from memory.

| Variable | Default | Meaning |
|---|---|---|
| `SCORING_SERVICE_TOKEN` | empty | expected `X-Service-Token`; while empty every protected request is rejected |
| `S3_ENDPOINT` | unset | S3 API endpoint of the object store (unset uses the AWS default) |
| `S3_BUCKET` | `models` | bucket holding `{version}/model.txt` and `{version}/metadata.json` |
| `S3_ACCESS_KEY` | unset | object store access key (unset falls back to the boto3 credential chain) |
| `S3_SECRET_KEY` | unset | object store secret key (unset falls back to the boto3 credential chain) |
| `S3_REGION` | `us-east-1` | object store region |

## Benchmark

`scripts/bench_score.py` measures `/score` latency against a running service. Start the service, activate a model (`POST /retrain`, then `PUT /active-model`), then run:

```bash
python scripts/bench_score.py --url http://localhost:8000 --token <token> --n 1000
```

It sends the contract's `/score` example `n` times, one after another, and prints p50, p95 and p99 of the client-measured round trip and of the response's `latencyMs`, in ms. It exits `1` when the service answers `503` (no model loaded) or any other non-200 status. It uses only the standard library, is run by hand and is not run in CI.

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
