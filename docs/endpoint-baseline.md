# CX-25 · Offline Django view baseline

Run on 25 December 2026 at 0eb91a2 with the isolated test module in this PR. Linux x86-64,
AMD EPYC 9V74, CPU quota 2 cores, 8 GiB memory limit, Python 3.12.14, Django 6.1.2, SQLite 3.53.1.
Use the repository test requirements and a clean local environment with no service configuration.

```bash
set -e
export TIMETABLE_DOWNLOAD=0 DATABASE_URL='' OLD_DATABASE_URL=''
for n in 1 4 8; do
  for endpoint in stations departures plan map alerts health; do
    CX25_ENDPOINT=$endpoint CX25_WORKERS=$n python manage.py test myapp.test_endpoint_baseline
  done
done
```

Each cell runs in a fresh process. Threads synchronize before one cold request each and again before
24 total warm requests. Cold means first view use after Django setup and fixture preparation.
Wall time covers request construction, URL resolution, the handler and response serialization.
Response parsing and validation run between samples. No web server, middleware, compression,
outbound network, browser, queue delay or provider latency. Request threads use separate Django
connections to the same SQLite test database. SQL counts cover the handler thread only.
Peak RSS includes setup, test fixtures and all threads. Process peaks cannot establish a memory leak.

- Departures uses station 174 with a synthetic northbound feed. Health probes the test database with
  simulated feed ages and a ready timetable. Nested feed workers still run.
- Alerts reads 50 synthetic alerts with refresh disabled. Django test mode disables the normal
  all_alerts TTL, so trip SQL counts cannot predict warm production counts.
- Plan requests 174 to 317 at 15:00 New York time on 12 July 2017 with the bundled test timetable.
  Empty options or a typical-time fallback fail the check. One fixed route cannot represent the city.
- Timing is opt-in. The ordinary tests check percentile arithmetic and failure classification.
  Failed status or invalid fixture responses count as errors. Exceptions abort the run.
  Outbound connection and DNS attempts fail the test.

## Measurements

Times are median / p95 / p99 in ms using nearest-rank tails. SQL is min–max per request.
Zero errors in 510 requests (78 cold, 432 warm). Single-run tails on a shared machine are noisy.
The cold p95 and p99 are the maximum for these small groups. Do not use these as release thresholds.

| View | Workers | Cold ms | Warm ms | SQL | Peak MiB |
|---|---:|---:|---:|---:|---:|
| stations | 1 | 6.90 / 6.90 / 6.90 | 1.39 / 2.56 / 3.48 | 0–0 | 59.8 |
| stations | 4 | 10.70 / 21.66 / 21.66 | 1.54 / 23.43 / 23.55 | 0–0 | 62.0 |
| stations | 8 | 1.42 / 6.20 / 6.20 | 1.40 / 1.95 / 18.95 | 0–0 | 62.2 |
| departures | 1 | 80.75 / 80.75 / 80.75 | 0.61 / 0.82 / 0.91 | 0–0 | 71.7 |
| departures | 4 | 94.93 / 99.66 / 99.66 | 2.94 / 5.55 / 5.94 | 0–0 | 73.0 |
| departures | 8 | 108.45 / 115.59 / 115.59 | 7.33 / 11.96 / 12.78 | 0–0 | 74.9 |
| map | 1 | 188.82 / 188.82 / 188.82 | 11.21 / 14.91 / 16.78 | 0–0 | 74.3 |
| map | 4 | 903.54 / 912.93 / 912.93 | 53.39 / 139.06 / 209.18 | 0–0 | 86.1 |
| map | 8 | 1352.80 / 1455.67 / 1455.67 | 63.32 / 258.29 / 405.35 | 0–0 | 92.3 |
| alerts | 1 | 2.69 / 2.69 / 2.69 | 1.19 / 2.81 / 3.13 | 1–1 | 58.5 |
| alerts | 4 | 3.00 / 5.01 / 5.01 | 1.17 / 11.91 / 20.63 | 1–1 | 58.7 |
| alerts | 8 | 8.54 / 21.88 / 21.88 | 9.19 / 43.14 / 48.22 | 1–1 | 59.2 |
| health | 1 | 6.71 / 6.71 / 6.71 | 2.17 / 4.03 / 4.42 | 1–1 | 79.1 |
| health | 4 | 9.09 / 9.88 / 9.88 | 4.35 / 8.05 / 8.74 | 1–1 | 79.3 |
| health | 8 | 38.55 / 45.65 / 45.65 | 24.99 / 48.05 / 49.29 | 1–1 | 80.2 |
| plan | 1 | 1905.98 / 1905.98 / 1905.98 | 610.07 / 862.45 / 864.91 | 5–5 | 108.6 |
| plan | 4 | 4021.29 / 4024.46 / 4024.46 | 2705.87 / 3486.78 / 3848.11 | 5–5 | 143.2 |
| plan | 8 | 8684.38 / 8688.88 / 8688.88 | 4352.47 / 5678.24 / 6578.85 | 5–5 | 188.6 |

## Queued change comparison

Repeat the same commands for stations and map, alternating fresh processes for 0eb91a2 and a local
merge rehearsal of #38 (8836fe0), #74 (9fe6f84), #3 (6f25121) and #140 (1d13940) on that base.
The only runtime changes are #38 and #140. All 340 additional requests passed validation.
Both changes trade retained bytes for less repeated work. The station snapshot also retains indexes
when used. Cold station builds may still overlap.

| View | Workers | Cold median ms before → after | Warm median ms before → after | Peak MiB before → after |
|---|---:|---:|---:|---:|
| stations | 1 | 3.038 → 2.981 | 0.872 → 0.066 | 59.2 → 61.2 |
| stations | 4 | 7.34 → 11.045 | 0.864 → 0.074 | 61.3 → 60.9 |
| stations | 8 | 1.16 → 13.716 | 1.012 → 0.079 | 62.1 → 62.0 |
| map | 1 | 166.104 → 139.953 | 9.491 → 0.338 | 74.0 → 73.9 |
| map | 4 | 558.83 → 174.755 | 33.499 → 18.922 | 85.7 → 75.2 |
| map | 8 | 951.499 → 202.294 | 83.799 → 62.399 | 92.0 → 80.6 |

## Priorities

1. Profile trip planning before increasing concurrency. Eight workers serving the same fixed route
   reached a warm median of 4.35 seconds on two cores, with five statements on every request.
   Check route scans separately from Django test-mode cache effects.
2. Verify #140 under contention. Cold map median fell from 951 to 202 ms at eight workers, but
   warm median was still 62 ms. Other workers decoding responses can contend for the Python
   interpreter during measurement, even though each worker stops its clock before its own decode.
3. Check simultaneous cold catalog construction on #38. Warm station requests improved across
   all worker counts, but the eight-worker cold median went from 1.16 to 13.72 ms in this sample.
   Repeat with an invocation counter before recommending more locking.

The first single-worker plan run overlapped some initial station and departure measurements.
Use repeated, isolated paired runs for decisions about small differences.
