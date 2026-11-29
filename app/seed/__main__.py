"""Seed job entry point (`python -m app.seed`): download, colombianize and load Sparkov."""

import logging
import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg

from app.seed.download import DatasetUnavailableError, ensure_dataset
from app.seed.load import SchemaMissingError, load
from app.seed.transform import colombianize, read_sparkov

logger = logging.getLogger(__name__)

INT_DEFAULTS = {
    "SEED_CUSTOMERS": 200,
    "SEED_MONTHS": 6,
    "SEED_RANDOM_SEED": 42,
    "USD_TO_COP": 4000,
}


class ConfigError(Exception):
    pass


def _env(name: str) -> str | None:
    """An env var, with the empty string counting as unset."""
    return os.environ.get(name) or None


def _int_env(name: str) -> int:
    value = _env(name)
    if value is None:
        return INT_DEFAULTS[name]
    try:
        return int(value)
    except ValueError:
        raise ConfigError(f"{name} must be an integer") from None


def main() -> int:
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(levelname)s %(message)s")
    try:
        database_url = _env("DATABASE_URL")
        if database_url is None:
            raise ConfigError("DATABASE_URL is not set")
        ints = {name: _int_env(name) for name in INT_DEFAULTS}
    except ConfigError as exc:
        return _fail(exc)
    data_dir = Path(_env("SEED_DATA_DIR") or "/data")

    try:
        paths = ensure_dataset(data_dir, _env("KAGGLE_USERNAME"), _env("KAGGLE_KEY"))
        logger.info("Using dataset files %s", ", ".join(str(p) for p in paths))
        raw = read_sparkov(paths)
        logger.info("Read %d raw rows, fraud share %.4f", len(raw), raw["is_fraud"].mean())
        data = colombianize(
            raw,
            customers=ints["SEED_CUSTOMERS"],
            months=ints["SEED_MONTHS"],
            random_seed=ints["SEED_RANDOM_SEED"],
            usd_to_cop=ints["USD_TO_COP"],
            now=datetime.now(ZoneInfo("America/Bogota")),
        )
        fraud_share = (data.transactions["scenario"] == "DATASET_FRAUD").mean()
        logger.info(
            "Colombianized %d customers and %d transactions, fraud share %.4f",
            len(data.customers),
            len(data.transactions),
            fraud_share,
        )
        with psycopg.connect(database_url) as conn:
            result = load(conn, data)
        logger.info(
            "Customers: %d inserted, %d skipped; transactions: %d inserted, %d skipped",
            *result,
        )
    except (DatasetUnavailableError, SchemaMissingError) as exc:
        return _fail(exc)
    return 0


def _fail(exc: Exception) -> int:
    print(f"seed job failed: {exc}", file=sys.stderr)
    return 3 if isinstance(exc, SchemaMissingError) else 2


if __name__ == "__main__":
    sys.exit(main())
