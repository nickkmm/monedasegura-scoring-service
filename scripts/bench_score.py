"""Manual latency benchmark for POST /score (not run in CI).

Sends the contract's /score request example to a running scoring-service `n` times, one after
another, and prints p50/p95/p99 of the client-measured round trip and of the response's
`latencyMs`. Exits 1 when the service has no model loaded (503) or answers anything but 200.

    python scripts/bench_score.py --url http://localhost:8000 --token <token> --n 1000

Standard library only, so it runs from any Python 3.12 without installing the service.
"""

import argparse
import json
import statistics
import sys
import time
import urllib.error
import urllib.request

# The /score request example from monedasegura-infra/docs/api/scoring-api.yaml.
SCORE_REQUEST = {
    "transactionId": "7f0b6a4e-2c1d-4b7e-9a51-3f7d2a9c1e10",
    "features": {
        "amount": 1560000,
        "amount_vs_avg_30d": 5.3,
        "spend_24h": 2100000,
        "tx_count_5m": 3,
        "tx_count_1h": 6,
        "same_amount_counterparty_10m": 0,
        "minutes_since_prev": 4,
        "km_from_home": 6.2,
        "km_from_prev": 1.1,
        "implied_speed_kmh": 16.5,
        "hour_of_day": 2,
        "is_night": True,
        "category": "shopping_net",
        "is_new_device": False,
        "device_age_days": 210,
        "customers_on_device": 1,
        "failed_logins_1h": 0,
        "password_changed_24h": False,
        "account_age_days": 640,
    },
}


def percentiles(values: list[float]) -> tuple[float, float, float]:
    if len(values) == 1:
        return values[0], values[0], values[0]
    cuts = statistics.quantiles(values, n=100, method="inclusive")
    return cuts[49], cuts[94], cuts[98]


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark POST /score of a running service.")
    parser.add_argument("--url", default="http://localhost:8000", help="service base URL")
    parser.add_argument("--token", required=True, help="X-Service-Token value")
    parser.add_argument("--n", type=int, default=1000, help="number of requests")
    args = parser.parse_args()
    if args.n < 1:
        parser.error("--n must be at least 1")

    data = json.dumps(SCORE_REQUEST).encode()
    headers = {"Content-Type": "application/json", "X-Service-Token": args.token}
    url = args.url.rstrip("/") + "/score"
    round_trips = []
    server_latencies = []
    for _ in range(args.n):
        request = urllib.request.Request(url, data=data, headers=headers, method="POST")
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(request) as response:
                body = json.loads(response.read())
        except urllib.error.HTTPError as error:
            if error.code == 503:
                print("No model loaded (503): activate one with PUT /active-model first.")
            else:
                print(f"Unexpected status {error.code} from {url}")
            return 1
        except urllib.error.URLError as error:
            print(f"Cannot reach {url}: {error.reason}")
            return 1
        round_trips.append((time.perf_counter() - t0) * 1000)
        server_latencies.append(float(body["latencyMs"]))

    for name, values in (("round trip", round_trips), ("latencyMs", server_latencies)):
        p50, p95, p99 = percentiles(values)
        print(f"{name:>10}  p50={p50:.1f} ms  p95={p95:.1f} ms  p99={p99:.1f} ms")
    return 0


if __name__ == "__main__":
    sys.exit(main())
