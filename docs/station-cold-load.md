# CX-27 · Station catalog cold starts

Follow-up to the [endpoint baseline](endpoint-baseline.md). The old single-entry LRU
could run its loader concurrently. Python 3.12 cached properties could also encode
the same first response more than once. On 25 Dec 2026 we compared f6fadf5 (A) with
CX-27 (B) on one local Python 3.12.14 worker process per run, in A/B/B/A order.

| Median per burst | A first | B first | B second | A second |
|---|---:|---:|---:|---:|
| 8 threads, parses / encodings | 4 / 4 | 1 / 1 | 1 / 1 | 5 / 5 |
| 8 threads, slowest response ms | 11.12 | 3.10 | 1.98 | 15.00 |
| 8 threads, process CPU ms | 13.69 | 3.71 | 2.52 | 18.80 |
| 1 thread, response ms | 1.92 | 1.66 | 1.58 | 2.88 |
| Warm view call µs | 3.19 | 3.13 | 3.27 | 3.73 |

All 42 instrumented eight-thread bursts on B loaded and encoded once. A ranged
from one to eight. Every run returned the same SHA-256 prefix 80dcc9df1a8a.
These small samples on a shared host measure Django view calls, excluding server
queues, middleware and network. Use operation counts and byte equality for CI.
The warm numbers overlap. No warm speed improvement is claimed.

## Reproduce

Save the following as a local file and run it via standard input to
`TIMETABLE_DOWNLOAD=0 DATABASE_URL='' OLD_DATABASE_URL='' python manage.py shell`
on each checkout. The count and timing passes are separate to avoid timing mocks.
The CPU interval covers dispatch and waiting. Each thread times its view call
after the barrier. No database, provider or production data is needed.

```python
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from statistics import median
from threading import Barrier
from time import perf_counter_ns, process_time_ns
from unittest.mock import patch

from django.test import RequestFactory
from myapp import stations

request = RequestFactory().get("/api/stations/")


def get():
    return stations.stations_api(request).content


def call(_):
    barrier.wait(timeout=5)
    start = perf_counter_ns()
    data = get()
    return (perf_counter_ns() - start) / 1e6, data


for workers in (1, 8):
    barrier = Barrier(workers)
    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(call, range(workers)))
        for mode in ("count", "time"):
            samples = []
            for _ in range(21):
                stations.catalog.cache_clear()
                if mode == "count":
                    with patch.object(stations, "_Snapshot", wraps=stations._Snapshot) as load, \
                            patch.object(stations, "JsonResponse", wraps=stations.JsonResponse) as encode:
                        rows = list(pool.map(call, range(workers)))
                        samples.append((load.call_count, encode.call_count))
                else:
                    start = process_time_ns()
                    rows = list(pool.map(call, range(workers)))
                    samples.append((max(t for t, _ in rows), (process_time_ns() - start) / 1e6))
                assert all(data == rows[0][1] for _, data in rows)
            print(workers, mode, list(map(median, zip(*samples))), sha256(rows[0][1]).hexdigest()[:12])

for fn in (stations.catalog, get):
    times = []
    for _ in range(9):
        start = perf_counter_ns()
        for _ in range(20000):
            fn()
        times.append((perf_counter_ns() - start) / 20000 / 1000)
    print(fn.__name__, median(times))
```

## Operational checks

Cold readers wait for local file parsing or serialization. Failures release the lock
and later calls retry. Warm readers skip the lock. Invalidation waits for a load
and drops the shared reference. Requests already holding the previous snapshot
can finish. The lock is per process. It does not coordinate other workers, and
the small name and ID indexes can still initialize concurrently.

After an authorized release, compare one normal station response with the bundled
catalog, check error rates and cold latency, and verify a catalog refresh in staging.
If failures or delays increase, revert the CX-27 change through normal review.
No database migration, new service or configuration change is involved.
