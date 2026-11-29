"""A deterministic, Sparkov-shaped synthetic frame for the seed tests (never the real dataset)."""

import numpy as np
import pandas as pd

from app.seed.geo import destination_point

END = pd.Timestamp("2020-12-31 23:00:00")
CATEGORIES = ("grocery_pos", "gas_transport", "shopping_net", "food_dining", "travel")


def make_sparkov(n_customers: int = 20, months: int = 12, seed: int = 0) -> pd.DataFrame:
    """Each customer has ~6 rows a month over `months` months, plus rows in the final week."""
    rng = np.random.default_rng(seed)
    start = END - pd.DateOffset(months=months)
    span_s = int((END - start).total_seconds())
    rows = []
    for c in range(n_customers):
        cc_num = 4000_0000_0000_0000 + c * 7919
        home_lat = rng.uniform(30, 45)
        home_long = rng.uniform(-120, -75)
        n = 6 * months
        offsets = np.sort(
            np.concatenate(
                [
                    rng.integers(0, span_s - 7 * 86400, size=n),
                    rng.integers(span_s - 7 * 86400, span_s, size=2),
                ]
            )
        )
        for i, offset in enumerate(offsets):
            merch_lat, merch_long = destination_point(
                home_lat, home_long, rng.uniform(0, 100), rng.uniform(0, 360)
            )
            is_fraud = int(rng.random() < 0.1)
            merchant = f"Merchant {c}-{i % 9} LLC"
            if i % 3 == 0:
                merchant = f"fraud_{merchant}"
            rows.append(
                {
                    "trans_date_trans_time": start + pd.Timedelta(seconds=int(offset)),
                    "cc_num": cc_num,
                    "merchant": merchant,
                    "category": CATEGORIES[i % len(CATEGORIES)],
                    "amt": round(float(rng.uniform(1, 500)), 2),
                    "first": f"First{c}",
                    "last": f"Last{c}",
                    "street": f"{c} Main St",
                    "lat": home_lat,
                    "long": home_long,
                    "trans_num": f"{c:04d}{i:04d}" + "ab" * 12,
                    "merch_lat": float(merch_lat),
                    "merch_long": float(merch_long),
                    "is_fraud": is_fraud,
                }
            )
    frame = pd.DataFrame(rows)
    frame["cc_num"] = frame["cc_num"].astype("int64")
    return frame
