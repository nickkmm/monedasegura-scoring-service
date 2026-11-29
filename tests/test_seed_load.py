"""Integration tests of app.seed.load against Postgres; they run only with TEST_DATABASE_URL."""

import os
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import psycopg
import pytest
from psycopg import sql
from seed_factories import make_sparkov

from app.seed.load import LoadResult, SchemaMissingError, load
from app.seed.transform import SeedData, colombianize

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
SCHEMA_SQL = Path(__file__).parent / "fixtures" / "seed_schema.sql"
NOW = datetime(2026, 11, 29, 15, 30, tzinfo=UTC)

pytestmark = pytest.mark.skipif(not TEST_DATABASE_URL, reason="TEST_DATABASE_URL is not set")


@pytest.fixture(scope="module")
def data():
    return colombianize(make_sparkov(20, 12), customers=5, months=6, now=NOW)


@pytest.fixture
def empty_schema():
    """A connection whose search_path is only a fresh schema, dropped afterwards."""
    schema = sql.Identifier(f"seed_test_{uuid.uuid4().hex}")
    with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
        try:
            conn.execute(sql.SQL("SET search_path TO {}").format(schema))
            yield conn
        finally:
            conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(schema))


@pytest.fixture
def conn(empty_schema):
    empty_schema.execute(SCHEMA_SQL.read_text(encoding="utf-8"))
    return empty_schema


def _counts(conn):
    customers = conn.execute("SELECT count(*) FROM customer").fetchone()[0]
    transactions = conn.execute('SELECT count(*) FROM "transaction"').fetchone()[0]
    return customers, transactions


def test_first_load_inserts_every_row(conn, data):
    result = load(conn, data)

    assert result == LoadResult(len(data.customers), 0, len(data.transactions), 0)
    assert _counts(conn) == (len(data.customers), len(data.transactions))


def test_second_load_skips_every_row(conn, data):
    load(conn, data)

    result = load(conn, data)

    assert result == LoadResult(0, len(data.customers), 0, len(data.transactions))
    assert _counts(conn) == (len(data.customers), len(data.transactions))


def test_existing_idempotency_key_with_a_new_id_is_skipped(conn, data):
    load(conn, data)
    duplicate = data.transactions.iloc[[0]].copy()
    new_id = uuid.uuid4()
    duplicate["id"] = pd.Series([new_id], dtype=object, index=duplicate.index)
    transactions = pd.concat([data.transactions, duplicate], ignore_index=True)
    extended = SeedData(data.customers, transactions)

    result = load(conn, extended)

    assert result.transactions_inserted == 0
    assert result.transactions_skipped == len(data.transactions) + 1
    assert _counts(conn) == (len(data.customers), len(data.transactions))
    found = conn.execute('SELECT count(*) FROM "transaction" WHERE id = %s', (new_id,)).fetchone()
    assert found[0] == 0


def test_missing_tables_raise_schema_missing_error(empty_schema, data):
    with pytest.raises(SchemaMissingError, match="run the decision-service migrations first"):
        load(empty_schema, data)
