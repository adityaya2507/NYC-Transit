# Offline backend measurements

Base a3a6f61, 23 Dec 2026. No production traffic, accounts, keys or third-party requests. Use an isolated checkout with the test requirements and no database or push configuration.

## Reproduction

- Run `NYC_LOCAL_BENCH=1 TIMETABLE_DOWNLOAD=0 python manage.py test myapp.test_backend_workload` on Linux. The ordinary suite includes the query and failure checks and skips the timed run.
- Run `TIMETABLE_DOWNLOAD=0 python -m cProfile -o /tmp/routes.prof manage.py test myapp.test_routing_matrix.RoutingMatrixTests.test_every_case_gets_a_rideable_sensible_answer`. Inspect with `python -m pstats /tmp/routes.prof` and commands `sort time`, `stats 15`, `sort cumulative`, `stats 30`.
- Use a fresh process for each variant on the same machine. Report wall time and throughput alongside percentiles. Keep the opt-in workload out of pass/fail latency thresholds. Require the deterministic budgets on every change.

### Read workloads

One request per simulated user, eight active threads and an in-process queue. The fixed mix includes 40% station catalog, 10% map, 30% push key with push disabled, 10% station exits and 10% line stops. The test warms these paths, denies socket connections and checks for nonempty 200 responses. A separate test enforces zero SQL reads for this mix. Timing starts in a worker and includes URL resolution and request construction. Throughput includes queueing. Peak RSS is the process high water mark, including queued futures. This excludes middleware, TLS, network, application servers, SQL-heavy pages, live feeds and actual device delivery.

| Requests | p50 ms | p95 ms | p99 ms | Requests/s | CPU seconds | Peak KiB |
|---:|---:|---:|---:|---:|---:|---:|
|100|0.711|13.785|34.103|822|0.118|69104|
|1000|3.011|21.446|69.959|993|1.002|72560|
|10000|7.489|48.210|70.384|662|11.688|87920|

One sample per size on a shared cloud machine with other tests running. These figures cannot establish Render capacity or a concurrency guarantee. The previous loopback HTTP test exercised the shared source rate limit. Preserve that protection. For capacity planning, repeat with realistic session traces, end-to-end queue times, representative SQL data and simulated feed delays on isolated infrastructure.

### Five-borough routing

All 13 route matrix cases passed the existing rideability, time and required-mode checks, including Staten Island, both airports, weekend and overnight cases. Bundled 2017 subway fixture, bundled buses, live data off. Profiling recorded 21.243 s cumulative in plan_timed, of which 19.108 s were in 80 RAPTOR calls (12.190 s self time). These are instrumented totals, not rider latency. The default allowed predicate alone ran about seven million times. Coordinate a no-filter fast path with Claude Account 1 and compare arrival times, accessible options and alternatives on the same fixture before changing any routing code.

## Database review by URL family

Static inventory of the application URL configuration. The conditional Django admin is framework-managed and outside this inventory. Only paths named in tests have enforced budgets. Refresh, auth and error branches can add queries.

| Path or group | Database behavior and next check |
|---|---|
| /, plan, profile, stations, station/id, map, stops, lines, lines/planned, lines/compare, lines/route, sw.js, manifest | Page shells, templates and local assets. Session middleware can add work for authenticated users. |
| api/stations, map, entrances, exits/id, line/route | Bundled files and CPU work. CX-11 covers repeated catalog serialization. Check shape generation separately with the map owner. |
| api/trip | Scheduled work and alert reads can reach the database. Keep ORM access outside routing rounds. |
| api/geocode, walk, reverse, nearby | Provider and local data paths. Coordinate walking counters with #11. |
| api/bus-arrivals, buses, bus/id, bus-stops, arrivals, trains, elevators | Feed/cache paths. Track upstream time separately from database latency. |
| api/health | One database probe plus parallel feed work. The database failure test checks only the probe. |
| api/reliability, lines/compare, lines/route/analytics | Warm history still selects newest row, counts snapshots and queries collection start. CX-03 to CX-05 require owner agreement on expiry, enrichment and concurrent misses. |
| api/lines/route, lines/route/live, lines/route/board | Alert refresh plus cached reads. Detail additionally computes network history for one line (CX-02/08). |
| api/planned, alerts, status | Shared refresh can bulk write alerts and record snapshots. The alerts endpoint reads directly despite a separate cache (CX-06). Test invalidation against active periods. |
| api/favorites, favorites/id | Owner lookup, ordered list, duplicate check, legacy upgrade and quota paths. No per-row reads found in list serialization. Preserve uniqueness and ownership under concurrent inserts. |
| api/push/key, push/subscriptions, push/run | Key uses no SQL. Registration checks ownership. Fan-out repeats route reads per device on main. #26 batches, #27 bounds memory at the cost of more round trips. |
| api/me | Export uses two related queries after authentication even with 20 favorites and 20 devices. Deletion cascades require separate review. |
| api/feedback, event, ops/metrics | Feedback insert, daily counter reads and updates, staff aggregation per kind. #33 and #34 remain isolated until #11 integration. |
| api/csp-report | In-process reporting. Keep payloads out of benchmark logs. |

## Operational constraints

Do not infer a need for extra workers or a larger pool from this mix. Each database-using worker thread can retain a connection, and background workers can add more. Inventory the actual connection ceiling before changing concurrency. A process-local lock cannot deduplicate refreshes across workers. Exercise duplicate refresh and provider outage scenarios before enabling additional workers. Report source age separately from download time and label missing or expired data unavailable.

This test-only change adds no endpoint, schema or hosting dependency. Review the fixture mix with the backend and security owners. Verify through CI and isolated replay. Roll back by reverting the benchmark PR. No production load test is part of verification.

## Follow-up comparison with CX-11

Sequential fresh-process replays of the same LocalWorkload test on the base and 287382c, using the same test module in both trees. Each entry shows base → candidate. Single runs are sensitive to scheduling, especially the 1,000-request median.

| Requests | p50 ms | p95 ms | p99 ms | Requests/s | CPU s | Peak KiB |
|---:|---:|---:|---:|---:|---:|---:|
|100|0.608 → 0.054|22.215 → 11.899|37.515 → 20.660|827 → 1708|0.118 → 0.059|63896 → 62696|
|1000|0.710 → 5.894|53.818 → 14.422|149.176 → 18.793|838 → 1398|1.185 → 0.713|66712 → 64744|
|10000|8.420 → 5.620|21.849 → 13.207|32.393 → 21.982|861 → 1430|11.563 → 6.962|82456 → 79848|

The catalog is overrepresented by design. The small RSS differences do not prove lower retained memory. CX-11 keeps indexes and a serialized payload in each process.

## Queue-inclusive repeats on f4e8438

Three bursts per size with eight workers. The timer starts immediately before submitting each item and ends when its view returns. It includes waiting for a worker and excludes HTTP transport. All nine bursts completed with the socket guard enabled. Across three 10,000-request bursts, p95 including queue time was 15.09–23.55 s versus 45.9–73.0 ms inside workers. Throughput was 379–600 requests/s. Shared CPU contention and the intentionally saturated queue limit extrapolation. Do not size production from these samples.

## CX-21 · Queue wait and account read budgets

For a paired comparison, run the command above in one fresh process per
revision on the same idle host. Match rows by request count and trial
number. Report each metric's median across the three trials per size.
The original `queued ms` is total submit-to-completion latency. The new
`wait ms` measures submission to worker entry on each individual request.
It includes executor dispatch. Do not subtract percentiles to estimate wait.

These are paired local runs of 16a1b0b and 91201a8, in that order. Each
cell gives the baseline and instrumented result. Wait was only measured
on the second run. The clock and sample collection add benchmark overhead.
The second run was slower. These data do not isolate instrumentation cost
from host noise, and no serving code changed.

| Requests | Service p95 ms | Total p95 ms | Wait p95 ms | Requests/s | CPU s | Peak KiB |
|---:|---:|---:|---:|---:|---:|---:|
|100|2.048 → 5.414|11.300 → 19.940|18.476|7190 → 4321|0.014 → 0.024|76716 → 73720|
|1000|8.595 → 10.500|151.532 → 167.090|166.579|5970 → 5505|0.170 → 0.181|77356 → 74232|
|10000|9.743 → 11.360|1422.964 → 1641.325|1640.671|5707 → 4687|1.786 → 2.144|92972 → 92044|

At 10,000 submissions the p95 wait alone exceeded 1.6 seconds. Eight
workers handled the queue. This cannot establish a concurrent user limit
or a production response time.

The ordinary suite now exercises the signed-in GET views at 0, 1 and
100 favorites and devices per existing account with a second account
present. Only token verification is stubbed. The lookup plus favorites
GET takes two queries. The lookup plus account export takes three. The
two-query helper budget above still applies after lookup. Exact counts
catch per-row reads and unexpected writes that add queries. The response
checks also catch missing and foreign entries. These tests exclude first
sign-in, profile changes, middleware and external identity verification.
Review the budgets if a deliberate change reduces query counts.

### PostgreSQL plan check

On a disposable socket-only PostgreSQL 16.2 cluster with the migrations
applied, create 2,000 synthetic users with ten favorites and two devices
each, plus one with 100 of each. Insert rows round-robin by user for each
ordinal, then run ANALYZE. For the first and last users, measure the ORM
username equality filter and the two related querysets ordered as in
`account.export`. Run `queryset.explain(format="json", analyze=True, buffers=True)`
eleven times each. Drop the first execution and report median execution
time in milliseconds. This excludes planning, ORM work and network latency.

| Read | Typical rows | Typical ms | Large rows | Large ms |
|---|---:|---:|---:|---:|
| Username | 1 | 0.0125 | 1 | 0.0140 |
| Favorites | 10 | 0.0455 | 100 | 0.0740 |
| Devices | 2 | 0.0200 | 100 | 0.0735 |

Both profiles used the existing username and user ID indexes. Related
reads sorted only the matching rows. These warm plans give no reason to
add another index for this distribution. Reassess with larger per-user
counts or disk reads before proposing a migration.

## CX-48 · Queue memory on Python 3.12

Compare 987f4dd and b7bfd0d with the first reproduction command above.
Each burst now starts up to eight consumers. Each input enters a FIFO with
its own timestamp immediately before insertion. Wait runs from that timestamp
to worker pickup. Total includes the view call. The full burst remains eligible.
The queue and sample array still scale with the number of inputs. Only the
number of executor jobs is bounded. Consumers may process unequal shares.

To isolate bookkeeping, replace request_once with a function that increments
a per-index counter and returns zero. Warm the eight threads, then time
LocalWorkload.measure with process_time_ns. Separately trace peak Python
allocations with tracemalloc around measure. Alternate revision order between
trials. Median of three trials per cell, with each index counted once.

| Inputs | Prior peak KiB | New peak KiB | Prior CPU ms | New CPU ms |
| ---: | ---: | ---: | ---: | ---: |
| 100 | 164 | 21 | 0.70 | 0.28 |
| 1,000 | 1,614 | 86 | 5.86 | 0.67 |
| 10,000 | 16,658 | 1,246 | 129.41 | 5.63 |

In separate Linux processes using the actual offline views, the candidate
ran first. At 10,000 inputs the median process CPU over three bursts fell
from 1.166 to 0.906 seconds. Final process peak RSS fell from 97,588 to
79,980 KiB. This includes Django and earlier bursts. Median total p95 was
908.170 vs 867.075 ms. Faster submission changes the arrival pattern, so
establish a new queue baseline before comparing future view changes.
These numbers describe benchmark overhead and cannot predict server capacity.

The ordinary tests check sample order, count, worker budget, clock boundaries
and recovery after a failed request. No timing threshold, deployed change
or migration. Revert through review to restore the previous dispatch model.
