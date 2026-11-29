"""Load the colombianized seed into the existing `customer` and `transaction` tables."""

import math
from typing import NamedTuple

import pandas as pd
import psycopg
from psycopg import sql

from app.seed.transform import CUSTOMER_COLUMNS, TRANSACTION_COLUMNS, SeedData

CUSTOMER_TABLE = sql.Identifier("customer")
TRANSACTION_TABLE = sql.Identifier("transaction")  # renders as "transaction"
CUSTOMER_STAGE = sql.Identifier("seed_customer_stage")
TRANSACTION_STAGE = sql.Identifier("seed_transaction_stage")


class SchemaMissingError(Exception):
    pass


class LoadResult(NamedTuple):
    customers_inserted: int
    customers_skipped: int
    transactions_inserted: int
    transactions_skipped: int


def load(conn: psycopg.Connection, data: SeedData) -> LoadResult:
    """Insert the seed rows in one transaction; rows already present are skipped."""
    with conn.transaction():
        _check_schema(conn)
        customers_inserted = _copy_insert(
            conn, CUSTOMER_TABLE, CUSTOMER_STAGE, CUSTOMER_COLUMNS, "id", data.customers
        )
        transactions_inserted = _copy_insert(
            conn,
            TRANSACTION_TABLE,
            TRANSACTION_STAGE,
            TRANSACTION_COLUMNS,
            "idempotency_key",
            data.transactions,
        )
    return LoadResult(
        customers_inserted,
        len(data.customers) - customers_inserted,
        transactions_inserted,
        len(data.transactions) - transactions_inserted,
    )


def _check_schema(conn: psycopg.Connection) -> None:
    query = """SELECT to_regclass('customer'), to_regclass('"transaction"')"""
    row = conn.execute(query).fetchone()
    tables = ("customer", "transaction")
    missing = [name for name, found in zip(tables, row, strict=True) if found is None]
    if missing:
        raise SchemaMissingError(
            f"table(s) {', '.join(missing)} not found: run the decision-service migrations first"
        )


def _copy_insert(
    conn: psycopg.Connection,
    table: sql.Identifier,
    stage: sql.Identifier,
    columns: list[str],
    conflict: str,
    frame: pd.DataFrame,
) -> int:
    """COPY the frame into a temp table like `table`, then insert what doesn't conflict."""
    cols = sql.SQL(", ").join(sql.Identifier(c) for c in columns)
    with conn.cursor() as cur:
        cur.execute(
            sql.SQL("CREATE TEMP TABLE {} (LIKE {} INCLUDING DEFAULTS) ON COMMIT DROP").format(
                stage, table
            )
        )
        with cur.copy(sql.SQL("COPY {} ({}) FROM STDIN").format(stage, cols)) as copy:
            for row in frame[columns].itertuples(index=False, name=None):
                copy.write_row([_native(value) for value in row])
        cur.execute(
            sql.SQL("INSERT INTO {} ({}) SELECT {} FROM {} ON CONFLICT ({}) DO NOTHING").format(
                table, cols, cols, stage, sql.Identifier(conflict)
            )
        )
        return cur.rowcount


def _native(value):
    """Turn numpy/pandas scalars into Python values psycopg adapts; missing values become None."""
    if value is None or value is pd.NaT:
        return None
    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float) and math.isnan(value):
        return None
    return value
