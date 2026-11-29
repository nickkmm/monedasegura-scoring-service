from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd
import pytest
from seed_factories import make_sparkov

from app.seed.geo import COLOMBIAN_CITIES, haversine_km
from app.seed.transform import (
    CUSTOMER_COLUMNS,
    SPARKOV_COLUMNS,
    TRANSACTION_COLUMNS,
    colombianize,
    read_sparkov,
)

NOW = datetime(2026, 11, 29, 15, 30, tzinfo=UTC)


@pytest.fixture(scope="module")
def raw():
    return make_sparkov(20, 12)


@pytest.fixture(scope="module")
def seed(raw):
    return colombianize(raw, customers=5, months=6, now=NOW)


def _merged(raw, transactions):
    return transactions.merge(raw, left_on="idempotency_key", right_on="trans_num", how="left")


def test_samples_customers_and_their_last_months(raw, seed):
    customers, transactions = seed
    assert len(customers) == 5
    assert transactions["customer_id"].nunique() == 5
    assert transactions["customer_id"].isin(set(customers["id"])).all()

    sampled = raw[raw["trans_num"].isin(transactions["idempotency_key"])]["cc_num"].unique()
    assert len(sampled) == 5
    cutoff = raw["trans_date_trans_time"].max() - pd.DateOffset(months=6)
    expected = raw[raw["cc_num"].isin(sampled) & (raw["trans_date_trans_time"] > cutoff)]
    assert len(transactions) == len(expected)


def test_is_deterministic(raw, seed):
    again = colombianize(raw, customers=5, months=6, now=NOW)
    pd.testing.assert_frame_equal(seed.customers, again.customers)
    pd.testing.assert_frame_equal(seed.transactions, again.transactions)

    other = colombianize(raw, customers=5, months=6, random_seed=7, now=NOW)
    assert set(other.customers["id"]) != set(seed.customers["id"])


def test_does_not_modify_raw(raw):
    before = raw.copy()
    colombianize(raw, customers=5, months=6, now=NOW)
    pd.testing.assert_frame_equal(raw, before)


def test_shifts_dates_by_whole_weeks(raw, seed):
    transactions = seed.transactions
    occurred = transactions["occurred_at"]
    assert str(occurred.dt.tz) == "America/Bogota"
    assert NOW - timedelta(days=7) < occurred.max() <= NOW

    merged = _merged(raw, transactions)
    original = merged["trans_date_trans_time"]
    for part in ("day_of_week", "hour", "minute", "second"):
        assert (getattr(occurred.dt, part) == getattr(original.dt, part)).all()

    one = merged[merged["customer_id"] == transactions["customer_id"].iloc[0]]
    assert len(one) > 2
    np.testing.assert_array_equal(
        one["occurred_at"].diff().dropna().to_numpy(),
        one["trans_date_trans_time"].diff().dropna().to_numpy(),
    )


def test_amounts_labels_and_columns(raw, seed):
    customers, transactions = seed
    merged = _merged(raw, transactions)
    assert (merged["amount"] == [round(a * 4000) for a in merged["amt"]]).all()
    assert (transactions["currency"] == "COP").all()
    assert ((transactions["scenario"] == "DATASET_FRAUD") == (merged["is_fraud"] == 1)).all()
    assert set(transactions["scenario"]) == {"DATASET_FRAUD", "NORMAL"}
    assert merged["merchant"].str.startswith("fraud_").any()
    assert not transactions["counterparty"].str.startswith("fraud_").any()
    assert all(device is None for device in transactions["device_id"])
    assert (transactions["source"] == "SEED_DATASET").all()
    assert (transactions["type"] == "DEBIT").all()
    assert (transactions["idempotency_key"] == merged["trans_num"]).all()

    assert list(customers.columns) == CUSTOMER_COLUMNS
    assert list(transactions.columns) == TRANSACTION_COLUMNS
    for frame in (customers, transactions):
        assert not {"cc_num", "first", "last", "street"} & set(frame.columns)

    documents = customers["document_number"]
    assert documents.is_unique
    assert documents.str.fullmatch(r"[1-9]\d{9}").all()
    assert (customers["country"] == "CO").all()
    assert (customers["full_name"].str.len() <= 120).all()
    assert (customers["created_at"] < transactions["occurred_at"].min()).all()


def test_relocates_homes_and_merchants(raw, seed):
    customers, transactions = seed
    cities = {name: (lat, lon) for name, _, lat, lon in COLOMBIAN_CITIES}
    for row in customers.itertuples():
        city_lat, city_lon = cities[row.home_city]
        assert haversine_km(row.home_latitude, row.home_longitude, city_lat, city_lon) <= 3.0

    merged = _merged(raw, transactions).merge(
        customers, left_on="customer_id", right_on="id", suffixes=("", "_customer")
    )
    new = haversine_km(
        merged["home_latitude"], merged["home_longitude"], merged["latitude"], merged["longitude"]
    )
    old = haversine_km(merged["lat"], merged["long"], merged["merch_lat"], merged["merch_long"])
    assert (abs(new - old) <= 0.5).all()


def test_rejects_naive_now_and_too_many_customers(raw):
    with pytest.raises(ValueError):
        colombianize(raw, customers=5, now=datetime(2026, 11, 29))
    with pytest.raises(ValueError):
        colombianize(raw, customers=21, now=NOW)


def test_read_sparkov_keeps_only_the_needed_columns(raw, tmp_path):
    first, second = tmp_path / "fraudTrain.csv", tmp_path / "fraudTest.csv"
    raw.iloc[:10].to_csv(first, index=False)
    raw.iloc[10:15].to_csv(second, index=False)

    frame = read_sparkov([first, second])

    assert list(frame.columns) == SPARKOV_COLUMNS
    assert len(frame) == 15
    assert list(frame["trans_num"]) == list(raw["trans_num"].iloc[:15])
    assert pd.api.types.is_datetime64_any_dtype(frame["trans_date_trans_time"])
    assert frame["cc_num"].dtype == "int64"
