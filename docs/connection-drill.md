# CX-15 · Connection lifetime on eight workers

Keep request connection reuse. Close connections explicitly at the end of a dedicated
snapshot thread. The synchronous path in `record(background=False)` shares its caller's
connection, so it must remain outside that cleanup wrapper. Claude owns the runtime change.

## Measurements

Django on d575a29 with PostgreSQL 16.2 over a private Unix socket. Three runs per
mode, eight workers starting together. Times include thread setup and final cleanup.
These are microbenchmarks without network latency, poolers or provider idle timeouts.

| Mode | Distinct request backend PIDs | Attached connections at barrier | Median wall ms |
| --- | ---: | ---: | ---: |
| 25 reads per worker, close after each | 200 | 0 | 253.6 |
| Existing 600 s reuse, health checks enabled | 8 | 8 | 50.0 |
| Same, disconnect each client after read 12 | 16 | 8 | 67.2 |
| One failed snapshot per worker, current cleanup | — | 8 | 11.8 |
| Same with explicit close at thread boundary | — | 0 | 10.8 |

Each simulated disconnect recovered on the next request boundary. This covers closed
clients only. It does not establish recovery during a server outage or interrupted write.
Eight attached sessions are useful for reusable workers. A one-shot thread has no next
request. The snapshot case runs a real read and raises inside the mocked measurement
before any write. It counts attached Django handles before worker exit. Garbage collection
may eventually reclaim them, so these observations cannot establish a permanent leak.

## Reproduce offline

Use an isolated test cluster on /tmp/cxpg with the default PostgreSQL port and a local
test role named agent. No migrations or application data needed. Run the following
Python in `DATABASE_URL='postgresql://agent@/postgres?host=/tmp/cxpg' OLD_DATABASE_URL='' python manage.py shell`
via stdin. The socket check precedes the first query. Repeat three times.

```python
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch
from django.db import connection, close_old_connections
from myapp import reliability as r
from time import perf_counter

assert connection.vendor == "postgresql"
assert connection.get_connection_params()["host"] == "/tmp/cxpg"
assert connection.settings_dict["CONN_MAX_AGE"] == 600
assert connection.settings_dict["CONN_HEALTH_CHECKS"]
def pid():
    with connection.cursor() as cur:
        cur.execute("SELECT pg_backend_pid()")
        return cur.fetchone()[0]

def read(*args, **kwargs):
    pid()
    raise LookupError("simulated snapshot failure")

def worker(mode):
    gate.wait(timeout=10)
    try:
        if mode.startswith("job"):
            r._measure_into(1)
            if mode == "job-finally":
                connection.close()
            gate.wait(timeout=10)
            return set(), int(connection.connection is not None)
        ids = set()
        for i in range(25):
            close_old_connections()
            ids.add(pid())
            if i == 11 and mode == "disconnect":
                connection.connection.close()
            if mode == "close":
                connection.close()
        gate.wait(timeout=10)
        return ids, int(connection.connection is not None)
    finally:
        connection.close()

with patch.object(r, "measure", side_effect=read), patch.object(r.log, "exception") as log:
    for mode in ("reuse", "close", "disconnect", "job", "job-finally"):
        gate = Barrier(8)
        start = perf_counter()
        with ThreadPoolExecutor(8) as pool:
            rows = list(pool.map(worker, [mode]*8))
        count = len(set.union(*(row[0] for row in rows)))
        held = sum(row[1] for row in rows)
        expected = {"reuse": (8, 8), "close": (200, 0), "disconnect": (16, 8),
                    "job": (0, 8), "job-finally": (0, 0)}
        assert (count, held) == expected[mode], (mode, count, held)
        print(mode, count, held, round(1000*(perf_counter()-start), 1))
    assert log.call_count == 16

```
