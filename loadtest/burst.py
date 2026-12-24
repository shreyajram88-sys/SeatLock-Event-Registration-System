"""Register many users for one event at the same moment.

Usage: python loadtest/burst.py SEED_FILE [--host URL]
SEED_FILE is the output of `manage.py seed_loadtest --users N`.
"""

import argparse
import json
import pathlib
import statistics
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("seed", type=pathlib.Path)
    parser.add_argument("--host", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    seed = json.loads(args.seed.read_text())
    url = f"{args.host}/api/events/{seed['event']}/register"
    barrier = threading.Barrier(len(seed["tokens"]))

    def register(token):
        request = urllib.request.Request(
            url, method="POST", headers={"Authorization": f"Bearer {token}"}
        )
        barrier.wait()
        started = time.perf_counter()
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                outcome = json.load(response)["status"]
        except urllib.error.HTTPError as error:
            outcome = f"HTTP {error.code}"
        except OSError as error:
            outcome = f"no response ({type(error).__name__})"
        return outcome, (time.perf_counter() - started) * 1000

    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=len(seed["tokens"])) as pool:
        results = list(pool.map(register, seed["tokens"]))
    seconds = time.perf_counter() - started

    with urllib.request.urlopen(f"{args.host}/api/events/{seed['event']}", timeout=60) as response:
        event = json.load(response)
    cuts = statistics.quantiles([ms for _, ms in results], n=100)
    print(f"requests: {len(results)} in {seconds:.1f}s")
    print(f"outcomes: {dict(Counter(outcome for outcome, _ in results))}")
    print(f"latency ms: p50={cuts[49]:.0f} p95={cuts[94]:.0f} p99={cuts[98]:.0f}")
    print(f"seats: capacity={event['capacity']} remaining={event['remaining_seats']}")


if __name__ == "__main__":
    main()
