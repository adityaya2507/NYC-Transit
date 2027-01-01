# CX-52 · Offline planner latency by query type

The first pass's five slowest searches all had arrival deadlines. All 25 standard arrive-by and 25 step-free arrive-by inputs are weighted equally with each other, and the two groups account for one sixth of this sample. These workloads are diagnostic, not a model of rider demand.

See the [1 January baseline](JANUARY.md) for the current planner and corrected phase attribution. The original measurements below remain pinned to f6e69a6.

## Measurement boundary

Base f6e69a630230070d956f6f7381ed53f039fc33df, Python 3.12.14, Django 6.1.2, Linux with a two-CPU quota. The exercise uses the bundled July 2017 test timetable and stand-in bus service, with SHA-256 checks on both files. It disables live data and blocks outbound DNS and socket connections. This is a planner benchmark, excluding HTTP, authentication, serialization, real-time data and the database-backed endpoint. No production endpoints were called.

We selected 25 cases without replacement from each of 12 journey matrix groups using seed 52. Each pass used the same shuffled order and the normal search budget. The first local schedule load took 612 ms with peak RSS 105,520 KiB. The first request after loading was an address case at 1,729 ms. Neither measures full server startup. Warm excludes only that first request. Other local checks shared CPU during some samples.

The [earlier 100-case replay](https://github.com/adityaya2507/NYC-Transit/pull/3#issuecomment-8174964559) used 20 station pairs at five times, with median 464.5 ms and p95 781 ms. These additional cases include addresses, deadlines and accessibility. A change in the aggregate between those workloads is not a regression measurement. Gemini's original request list, service snapshot and timing sequence remain outstanding. The two studies cannot be pooled.

## Results

Milliseconds, median and nearest-rank p95. CPU is process time. Peak RSS is cumulative in KiB. Calls count whole RAPTOR invocations, not individual stops or rounds. Engine counters exclude the 25 planned-work cases per pass because the original instrumentation also counted some separate verification searches. Elapsed time, CPU and query counts always ended before verification. The committed script now snapshots engine counters there too. I reran cases 567, 584 and 577 and confirmed identical option digests with seven measured searches each instead of nine including verification.

All 300 option digests matched across three passes. Two step-free cases per pass returned no answer, as allowed by the checker. No checker errors or SQL queries were recorded. The largest observed latency was 2.921 s. The reported 25 s stall was not reproduced.

| cohort | n | p50_ms | p95_ms | max_ms | cpu_p50_ms | sql | refused | peak_kib | calls | raptor_s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 300 | 534.0 | 1815.9 | 2921.3 | 531.6 | 0 | 2 | 162072 | 2066 | 190.73 |
| 1 | 300 | 536.4 | 1847.1 | 2865.1 | 532.0 | 0 | 2 | 162784 | 2066 | 191.45 |
| 2 | 300 | 575.3 | 1904.9 | 2916.7 | 575.2 | 0 | 2 | 163056 | 2066 | 204.39 |
| warm | 899 | 546.3 | 1879.1 | 2921.3 | 542.9 | 0 | 6 | 163056 | 6190 | 585.36 |
| depart | 75 | 562.6 | 790.1 | 910.6 | 562.6 | 0 | 0 | 163056 | 396 | 43.17 |
| overnight | 75 | 169.6 | 911.4 | 1176.6 | 169.5 | 0 | 0 | 163056 | 405 | 22.12 |
| arrive_by | 75 | 1750.6 | 2732.9 | 2921.3 | 1750.3 | 0 | 0 | 163056 | 1209 | 127.41 |
| weekend | 75 | 126.9 | 200.4 | 295.2 | 126.8 | 0 | 0 | 163056 | 390 | 9.03 |
| step_free | 75 | 394.7 | 669.0 | 1142.0 | 394.6 | 0 | 6 | 163056 | 372 | 28.9 |
| disrupted | 75 | 523.0 | 919.2 | 1014.3 | 518.5 | 0 | 0 | 163056 | 438 | 37.64 |
| address | 75 | 1005.6 | 1377.7 | 1729.1 | 1003.5 | 0 | 0 | 163056 | 492 | 67.97 |
| airport_jfk_to | 75 | 575.7 | 908.7 | 1005.2 | 575.7 | 0 | 0 | 163056 | 402 | 35.9 |
| airport_jfk_from | 75 | 312.3 | 1206.0 | 1634.1 | 306.2 | 0 | 0 | 163056 | 459 | 40.29 |
| short_walk | 75 | 912.2 | 1458.6 | 2219.9 | 910.6 | 0 | 0 | 163056 | 489 | 67.73 |
| step_free_arrive_by | 75 | 1352.4 | 2331.2 | 2865.1 | 1349.8 | 0 | 0 | 163056 | 1146 | 106.39 |
| planned_work | 75 | 154.6 | 235.1 | 248.3 | 154.6 | 0 | 0 | 163056 | - | - |

## What the slowest cases did

A separate replay of fixture indices 292, 276, 727, 215 and 284 counted 84 RAPTOR invocations. Of those, 45 came from the latest-departure binary search, five from the subsequent base search and 34 from option searches. The five requests each repeated one invocation with the same argument identities and departure second. Identity alone does not prove that mutable state is unchanged.

Account 1 and Account 2 should evaluate retaining only the final feasible result within one request, as in the [CX-49 experiment](../cx49/README.md). At the planner's search boundary, preserve the complete result after optional passage checks. Require identical constraints, time, origins, timetable and service state. Reject reuse across requests or on changed search options. Compare full responses, including alternatives under the normal time budget, arrival, fares, elevator restrictions and fallback flags. The five repeats are an opportunity, not measured savings. No shared routing code, cache policy or #72 work is included here.

## Step-free arrival checks

On the pinned Wednesday schedule, case 730 must still offer arrival by 18:56 for an 18:57 deadline. Case 735 must offer arrival by 09:45:30 for 09:48. The replay checks every option after timing the request. A replacement route may equal or beat that arrival. The check does not require a specific line, card order or retry count.

[Paired retry experiment](https://github.com/adityaya2507/NYC-Transit/pull/3#issuecomment-8270863188) found that both trips could still meet the deadline while losing the earliest option. These checks only cover those two fixtures. Other accessibility refusals retain the usual matrix rules. Revisit the bounds if the fixtures change.

## Reproduction

Run from the repo root on Linux using the project's virtual environment. No production settings or credentials are required.

```sh
out=$(mktemp -d)
python docs/cx52/test_replay.py
env -i PATH="$PATH" PYTHONPATH="$PWD" PYTHONHASHSEED=0 DJANGO_SECRET_KEY=offline python docs/cx52/replay.py > "$out/rows.jsonl" &&
python docs/cx52/report.py < "$out/rows.jsonl"
env -i PATH="$PATH" PYTHONPATH="$PWD" PYTHONHASHSEED=0 DJANGO_SECRET_KEY=offline python docs/cx52/probe.py
```

The report rejects incomplete or mismatched pairs, changed option digests, failed journey checks and missing strata. Repeatability cannot establish that all routes are safe. The airport and cross-water findings require separate release checks. Reverting this evidence removes the tooling. No application rollback or deploy is needed.
