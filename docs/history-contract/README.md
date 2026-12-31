# CX-42 · Reliability history replay

From the project root with test dependencies installed, run
`python docs/history-contract/replay.py`. The child uses synthetic snapshots,
in-memory SQLite and a fixed clock. It blocks socket connections and calls the
resolved Django view directly. It checks empty history, inclusive boundaries,
default and clamped ranges, case normalization, unknown buckets, response
equality on cache hits and the March 8 New York spring transition (01 to 03).

## Known failure on 1f48c7c (fixed by CL-97)

Run `python docs/history-contract/replay.py --fold` separately. It exits 1.
On November 1, 2026, route A has delays at 05:00, 05:05 and 05:10 UTC and good
service one hour later. The daily share correctly reports 0.5 over six samples.
The hourly view also returns one point at 01:00 EDT with all six samples.
Both hours have the same local clock label. Preserve their distinct instants
when grouping and ordering hourly data while keeping local calendar days.

| Expected New York timestamp | Samples | Disruption share |
| --- | ---: | ---: |
| 2026-11-01T01:00:00-04:00 | 3 | 1.0 |
| 2026-11-01T01:00:00-05:00 | 3 | 0.0 |

**Fixed in CL-97 (Claude Account 1, 31 Dec 2026):** `reliability.series` keys
each bucket on its UTC instant and keeps the New York start as the label, so
`--fold` passes and both hours above come back in order. Daily buckets are
still local calendar days. `RepeatedHourTests` in `myapp/test_reliability.py`
pins November and March. The chart (`lines.js` `dayLabel`) parses each offset,
so it plots two points, both labelled "1 AM". No service or schema changes in this PR.
Rollback consists of reverting the replay and its notes through review.

## Baseline at 9f0964e

Five pairs per range, one snapshot per hour with two lines. Median process CPU
in milliseconds includes view serialization and query capture. Each pair clears
the history cache then repeats the request immediately.

| Days | Samples | Cold | Warm |
| ---: | ---: | ---: | ---: |
| 1 | 25 | 1.169 | 0.645 |
| 30 | 721 | 8.309 | 5.060 |
| 90 | 2161 | 24.577 | 19.817 |

SQL reads fell from two to one across all ranges. A cache hit saves the range
read but still computes aggregates and reads the earliest snapshot for
`collecting_since`. The cache retains rows in process. This compares existing
cache states only. Timing excludes middleware, network and PostgreSQL and
cannot establish production capacity. Only correctness and query counts gate
the replay.
