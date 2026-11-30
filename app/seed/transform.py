"""Sample Sparkov and colombianize it into the `customer` and `transaction` tables (data.md §2)."""

import uuid
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from typing import NamedTuple
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from app.seed.geo import COLOMBIAN_CITIES, destination_point, haversine_km, initial_bearing_deg
from app.seed.names import FIRST_NAMES, SURNAMES, full_name

SPARKOV_COLUMNS = [
    "trans_date_trans_time",
    "cc_num",
    "merchant",
    "category",
    "amt",
    "lat",
    "long",
    "trans_num",
    "merch_lat",
    "merch_long",
    "is_fraud",
]
SEED_NAMESPACE = uuid.UUID("6f3c2a1e-8b4d-5e7f-9a0b-1c2d3e4f5a6b")
CUSTOMER_COLUMNS = [
    "id",
    "full_name",
    "document_number",
    "country",
    "home_city",
    "home_latitude",
    "home_longitude",
    "created_at",
]
TRANSACTION_COLUMNS = [
    "id",
    "customer_id",
    "device_id",
    "type",
    "category",
    "amount",
    "currency",
    "latitude",
    "longitude",
    "counterparty",
    "source",
    "scenario",
    "idempotency_key",
    "occurred_at",
]
BOGOTA = ZoneInfo("America/Bogota")
_WEEK = pd.Timedelta(days=7)


class SeedData(NamedTuple):
    customers: pd.DataFrame
    transactions: pd.DataFrame


def read_sparkov(paths: Iterable[Path]) -> pd.DataFrame:
    """Read only SPARKOV_COLUMNS from each CSV and concatenate them in the given order."""
    frames = [
        pd.read_csv(
            path,
            usecols=SPARKOV_COLUMNS,
            parse_dates=["trans_date_trans_time"],
            dtype={"cc_num": "int64", "trans_num": str},
        )[SPARKOV_COLUMNS]
        for path in paths
    ]
    return pd.concat(frames, ignore_index=True)


def colombianize(
    raw: pd.DataFrame,
    *,
    customers: int = 200,
    months: int = 6,
    random_seed: int = 42,
    usd_to_cop: int = 4000,
    now: datetime,
) -> SeedData:
    """Sample `customers` customers and their last `months` months and colombianize them."""
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    dataset_max = raw["trans_date_trans_time"].max()
    cutoff = dataset_max - pd.DateOffset(months=months)
    in_window = raw["trans_date_trans_time"] > cutoff
    # Only cards with activity in the window: one without rows would have no first_seen.
    cc_nums = np.sort(raw.loc[in_window, "cc_num"].unique())
    if customers > len(cc_nums):
        raise ValueError(
            f"customers={customers} exceeds the {len(cc_nums)} distinct cc_num "
            f"active in the last {months} months"
        )
    rng = np.random.default_rng(random_seed)

    # 1. Sample customers and their last `months` months.
    sampled = np.sort(rng.choice(cc_nums, size=customers, replace=False))
    rows = raw[raw["cc_num"].isin(sampled) & in_window]

    # 2. Shift by whole weeks so the latest row falls in the 7 days before `now`.
    now_local = pd.Timestamp(now.astimezone(BOGOTA)).tz_localize(None)
    shift = ((now_local - dataset_max) // _WEEK) * _WEEK
    occurred_at = (rows["trans_date_trans_time"] + shift).dt.tz_localize(BOGOTA)

    # 4-5. Per-customer draws: city, home offset, name, document and account age.
    population = np.array([city[1] for city in COLOMBIAN_CITIES], dtype=float)
    city_index = rng.choice(len(COLOMBIAN_CITIES), size=customers, p=population / population.sum())
    offset_km = rng.uniform(0, 3, size=customers)
    offset_bearing = rng.uniform(0, 360, size=customers)
    first = rng.integers(len(FIRST_NAMES), size=customers)
    surname1 = rng.integers(len(SURNAMES), size=customers)
    surname2 = rng.integers(len(SURNAMES), size=customers)
    documents = rng.choice(9 * 10**9, size=customers, replace=False) + 10**9
    age_days = rng.integers(90, 1500, size=customers)

    cities = [COLOMBIAN_CITIES[i] for i in city_index]
    home_lat, home_lon = destination_point(
        np.array([city[2] for city in cities]),
        np.array([city[3] for city in cities]),
        offset_km,
        offset_bearing,
    )
    customer_ids = [uuid.uuid5(SEED_NAMESPACE, f"customer:{cc_num}") for cc_num in sampled]
    first_seen = occurred_at.groupby(rows["cc_num"]).min().reindex(sampled)
    customer_rows = pd.DataFrame(
        {
            "id": pd.Series(customer_ids, dtype=object),
            "full_name": [
                full_name(FIRST_NAMES[f], SURNAMES[s1], SURNAMES[s2])
                for f, s1, s2 in zip(first, surname1, surname2, strict=True)
            ],
            "document_number": [str(d) for d in documents],
            "country": "CO",
            "home_city": [city[0] for city in cities],
            "home_latitude": home_lat,
            "home_longitude": home_lon,
            "created_at": first_seen.array - pd.to_timedelta(age_days, unit="D").array,
        },
        columns=CUSTOMER_COLUMNS,
    )

    # 4. Keep each transaction's distance and bearing from home, applied from the new home.
    position = pd.Series(np.arange(customers), index=sampled)[rows["cc_num"]].to_numpy()
    distance = haversine_km(rows["lat"], rows["long"], rows["merch_lat"], rows["merch_long"])
    bearing = initial_bearing_deg(rows["lat"], rows["long"], rows["merch_lat"], rows["merch_long"])
    latitude, longitude = destination_point(
        home_lat[position], home_lon[position], distance.to_numpy(), bearing.to_numpy()
    )

    # 3, 7. Amounts, labels and the transaction rows.
    transactions = pd.DataFrame(
        {
            "id": pd.Series(
                [uuid.uuid5(SEED_NAMESPACE, f"transaction:{t}") for t in rows["trans_num"]],
                dtype=object,
            ),
            "customer_id": pd.Series([customer_ids[p] for p in position], dtype=object),
            "device_id": pd.Series([None] * len(rows), dtype=object),
            "type": "DEBIT",
            "category": rows["category"].to_numpy(),
            "amount": np.rint(rows["amt"].to_numpy() * usd_to_cop).astype("int64"),
            "currency": "COP",
            "latitude": latitude,
            "longitude": longitude,
            "counterparty": rows["merchant"]
            .str.removeprefix("fraud_")
            .str.strip()
            .str[:120]
            .to_numpy(),
            "source": "SEED_DATASET",
            "scenario": np.where(rows["is_fraud"].to_numpy() == 1, "DATASET_FRAUD", "NORMAL"),
            "idempotency_key": rows["trans_num"].to_numpy(),
            "occurred_at": occurred_at.array,
        },
        columns=TRANSACTION_COLUMNS,
    )
    transactions = transactions.sort_values(
        ["occurred_at", "idempotency_key"], kind="stable", ignore_index=True
    )
    return SeedData(customer_rows, transactions)
