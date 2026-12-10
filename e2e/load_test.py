"""A small, safe load test of OUR server only (never the MTA, OpenStreetMap or other third parties).

    python e2e/load_test.py http://127.0.0.1:8000 [--levels 1,5,10,20] [--n 40]

Each endpoint is hit n times at each concurrency level; p50/p95/max latency and errors are printed
as a table (and --json writes them). Endpoints that would make our server call a third party
(search, walking routes, live arrivals) are left out on purpose. It refuses any host other than
localhost unless --allow-remote is given, and even then caps concurrency at 5.
"""
import argparse
import json
import statistics
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

ENDPOINTS = [
    ("health check (Render)", "/api/push/key/"),
    ("home page", "/"),
    ("planner page", "/plan/"),
    ("map data", "/api/map/"),
    ("stations", "/api/stations/"),
    ("trip Times Sq -> Atlantic Av", "/api/trip/?from=317&to=338"),
    ("trip address -> address", "/api/trip/?lat=40.7580&lon=-73.9855&to_lat=40.6845&to_lon=-73.9769"),
]


_visitor = iter(range(10**9))


def one(url, local=True):
    t0 = time.perf_counter()
    try:
        headers = {"User-Agent": "nyc-transit-load-test"}
        if local:  # locally (no proxy) each request is a different visitor, so the per-IP rate limit isn't what's measured
            n = next(_visitor)
            headers["X-Forwarded-For"] = f"10.{n // 65536 % 256}.{n // 256 % 256}.{n % 256}"
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=60) as r:
            r.read()
            ok = r.status < 500
    except urllib.error.HTTPError as e:
        ok = e.code < 500 and e.code != 429
    except Exception:  # noqa: BLE001
        ok = False
    return (time.perf_counter() - t0) * 1000, ok


def pct(values, p):
    values = sorted(values)
    return values[min(len(values) - 1, int(round(p / 100 * (len(values) - 1))))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("--levels", default="1,5,10,20")
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--json")
    ap.add_argument("--allow-remote", action="store_true")
    args = ap.parse_args()
    host = urlparse(args.base).hostname
    levels = [int(x) for x in args.levels.split(",")]
    local = host in ("127.0.0.1", "localhost")
    if not local:
        if not args.allow_remote:
            sys.exit("Refusing: only our own local server is load-tested (use --allow-remote for our own deployment).")
        levels = [min(level, 5) for level in levels]
    rows = []
    for name, path in ENDPOINTS:
        one(args.base + path, local)  # warm-up (caches, lazy loads)
        for level in levels:
            t0 = time.perf_counter()
            with ThreadPoolExecutor(max_workers=level) as pool:
                results = list(pool.map(lambda _: one(args.base + path, local), range(args.n)))
            wall = time.perf_counter() - t0
            ms = [r[0] for r in results]
            rows.append({"endpoint": name, "concurrency": level, "n": args.n, "p50_ms": round(statistics.median(ms)),
                         "p95_ms": round(pct(ms, 95)), "max_ms": round(max(ms)), "errors": sum(1 for r in results if not r[1]),
                         "req_per_s": round(args.n / wall, 1)})
            r = rows[-1]
            print(f"{name:32} c={level:<3} p50 {r['p50_ms']:>6} ms  p95 {r['p95_ms']:>6} ms  max {r['max_ms']:>6} ms  "
                  f"{r['req_per_s']:>6}/s  errors {r['errors']}")
    if args.json:
        with open(args.json, "w") as f:
            json.dump(rows, f, indent=1)


if __name__ == "__main__":
    main()
