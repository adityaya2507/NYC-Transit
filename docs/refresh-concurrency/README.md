# CX-17 refresh and history replay

Run with the repository's Python test dependencies from any directory.
For a separate implementation checkout, point the script at its root.

```sh
python docs/refresh-concurrency/replay.py
python docs/refresh-concurrency/replay.py --require-dedup --repo /path/to/candidate
```

The default run reports duplicates. Strict mode also exits 1 for duplicate
work. Both modes fail on broken controls, exceptions or timeouts. The child
gets a minimal environment, blocks sockets and DNS, uses a disposable SQLite
file and mocks the provider and push boundary. No production configuration,
data or running web server is needed.

## How to interpret the output

- Two threads pause on the clock read just before the cooldown claim in
  `views.refresh_if_stale` on 94931aa. This is the first clock call on a cold
  start and the second after expiry. The barrier times out after one second
  so a serialized claim can proceed. Expect one sync, history call and push
  check per pair. A call to check for notifications does not establish delivery.
- An independent control holds the provider until a second request returns.
  A lock held across provider I/O will time out. A failed sync must suppress
  downstream work, cool down and allow a successful retry at the boundary.
- Two real database connections call `reliability.record` at the same time.
  A barrier after the latest-row read lets both see the empty history before
  insertion. Count committed rows, then repeat sequentially at the same
  instant. This deliberately tests the writer separately from request gating.
  A change limited to request gating may still leave this case red.

These are forced schedules, not estimates of production incidence. A refactor
that changes clock reads or database access may move the synchronization
points. Inspect those before interpreting a passing run. Cross-process writes,
PostgreSQL locking, actual push delivery and shutdown of deployed workers
are outside this replay. See the [worker comparison](../push-retry/README.md)
for the separate delivery experiment.
