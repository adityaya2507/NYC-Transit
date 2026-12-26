# CX-39 · Paired endpoint triage

Run locally on Linux with Python 3.12+, the project dependencies installed
and two reviewed commits already in the local origin/main history. Only
run trusted revisions. The tool executes the selected code. Its environment
and network guard are test isolation measures, not a security sandbox.

```sh
python -m unittest discover -s docs/endpoint-triage
python docs/endpoint-triage/compare.py a2c9bd7 4199308
```

For a new integration, supply the last known good SHA followed by the
candidate SHA. No checkout change, fetch or production URL is needed.
The same driver extracts both app trees to temporary directories. Each
endpoint gets five process pairs with alternating order. Workers use a
minimal environment, disable timetable downloads and block socket connects.
A warm-up resolves the view and populates its caches. Each worker then times
100 GET view calls with a fixed RequestFactory request. Successful responses
must have the same bytes within and across runs. Different payloads require
separate review before comparing speed.

The two triples per metric are baseline and candidate, each in minimum,
median and maximum order across five runs. Latencies are microseconds,
queries are SQL calls per request on the default connection, and peak KiB
is the whole worker's high water mark including imports. The range measures
observed noise, not a statistical confidence interval.

Exit 1 requests investigation if bytes change or if every candidate result
is worse than every baseline result on a metric and both increases below
are met by the medians. Other execution errors also require checking stderr.

| Metric | Absolute floor | Relative floor |
|---|---:|---:|
| p50 | 100 µs | 25% |
| p95 | 200 µs | 35% |
| Peak RSS | 8192 KiB | 15% |
| Queries per call | 1 | 0% |

These conservative diagnostics can miss intermittent slowdowns. There is no
new CI gate. Inspect the endpoint and the changed file list before inferring
a cause. Excludes middleware, compression, transfer, concurrent load and
cold-start latency. A reviewed revert removes the diagnostic without a
deployment or database change.

## Verification on this host

The original map change (#140) went from a2c9bd7 to 4199308. Repeating the
comparison on the documentation-only change from 9d8a318 to b29f603 was
the negative control. All reads below used zero SQL queries. Values are
medians across processes. No forward comparison raised a flag.

| Comparison | Endpoint | p50 µs | p95 µs | Peak KiB |
|---|---|---:|---:|---:|
| #140 | /api/map/ | 10606 → 12.33 | 15791 → 27.81 | 69028 → 68964 |
| #140 | /api/stations/ | 2.30 → 2.26 | 3.23 → 3.37 | 56748 → 56684 |
| Docs | /api/map/ | 12.43 → 12.45 | 32.09 → 33.80 | 69088 → 69964 |
| Docs | /api/stations/ | 2.28 → 2.31 | 3.05 → 3.27 | 57840 → 57760 |

As a positive control, comparing 4199308 back to a2c9bd7 flagged only
/api/map/ p50 and p95, as expected when losing map_data.py's reuse of
serialized bytes. The five p50s spanned 12.28–12.57 µs versus
10092–12680 µs. The p95s spanned 29.75–85.36 versus 14956–20159 µs.
These numbers reproduce an earlier improvement, not a new speedup.

## CX-40 · Response sizes and bounds

Run `python docs/endpoint-triage/sizes.py` from a trusted checkout with the
app dependencies. The launcher starts a separate process with an in-memory
database, no alert records, blocked socket connections and downloads off.
The measurements below matched across two runs of 8d1d38b on dc6001e.
Gzip is a level-6 estimate without HTTP headers or random middleware
padding. Sizes can vary across zlib builds. The independent replay measured
46,591 bytes for the same raw map that compressed to 47,330 here. Numbers are response body bytes.

| View or trip | Records or options | Raw | Gzip |
|---|---:|---:|---:|
| /api/map/ | 731 stations | 409722 | 47330 |
| /api/stations/ | 493 stations | 117244 | 12817 |
| /api/trip/ 371 to 169 | 4 | 20458 | 3364 |
| /api/trip/ 174 to 317 | 3 | 14073 | 2196 |
| /api/trip/ 327 to 298 | 1 | 4771 | 1459 |

All 493 catalog station IDs returned an exits response. The largest was
2,043 bytes for station 254, with 16 exits. Synthetic cases cover 0, 16
and 17 distinct exits plus a duplicate, checking deduplication, stable
ordering and truncation. Unknown stations return 404. Missing trip input
returns 400. Unused query parameters must leave static catalog bytes
unchanged. This checks response equivalence, not intermediary cache keys.

The three journeys use the bundled timetable for Wednesday July 12, 2017,
with optional search time limits disabled. The four-option case was chosen
from the earlier offline matrix. A temporary one-option cap must keep the
original first choice. This checks the endpoint result. Earlier planner
limits can already have reduced the list, so this does not independently
exercise the final option slice.
They do not establish a worst-case byte bound across all legal inputs,
labels, languages, live alerts or schedules. No raw location or account
data is collected.

The map is the largest measured response, and compression saves about 88%.
The current map consumer expects all geometry in a single JSON response.
Keep the existing contract until the frontend owner can verify a different
loading strategy. No new pagination, request limits or runtime cache changes
are included. Coordinate any future limits with Muse and frontend owners.
The percentile helper now uses the nearest rank for the actual sample count.
It retains index 94 for 100 samples and selects index 19 for 21 samples.
