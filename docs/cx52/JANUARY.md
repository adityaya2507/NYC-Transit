# CX-52 · Offline planner baseline for 1 January 2027

App commit `6105030183e23d5f21823b6416211f981a1eb93c`, harness `ff64f55`. The subsequent #340 merge changed only tracking docs. Run the [reproduction commands](README.md#reproduction) on this branch. The same 300 seeded inputs ran three times each with the default search budget, network disabled and the original fixture hashes. The 2017 timetable and stand-in bus data make this a local planner measurement. HTTP, live providers and production workers are outside its scope.

| Cohort | Requests | Median ms | p95 ms | p99 ms | Max ms |
|---|---:|---:|---:|---:|---:|
| Warm, excluding first request only | 899 | 741.7 | 2629.8 | 3939.0 | 5352.8 |
| Standard arrive-by | 75 | 2535.5 | 4321.0 | 5352.8 | 5352.8 |

For p99, sort each cohort by `ms` and take the one-based rank `ceil(0.99 * n)`. The first address request took 3610.9 ms after a 607 ms schedule load. Peak process RSS was 166164 KiB. No planner SQL queries or journey check failures occurred. Each pass had three expected refusals (step-free 336 and 368, no walkable station 796). All 300 option digests repeated across passes. The original harness rejected 796 on all three passes. Comparing the two captures by position, all 900 fixture indices and option digests matched. Only the checker and diagnostic tooling changed.

## Search phases on the five historical slow cases

The old fixed stack depth assigned all 81 calls on this build to `_shuttle_rides`. The revised probe follows the caller of the planner's request-local `run` function. On the old checkout, run the new probe by absolute path with the old checkout as working directory and PYTHONPATH. The probe runs separately from latency measurement.

| App | Latest departure | Direct planner | Option search | Earlier with fewer rides | Total | Repeated identities |
|---|---:|---:|---:|---:|---:|---:|
| f6e69a6 | 45 | 5 | 34 | 0 | 84 | 5 |
| 6105030 | 34 | 5 | 41 | 1 | 81 | 0 |

Inputs were 292, 276, 727, 215 and 284 in that order. The current first pass's five slowest were 215, 314, 283, 284 and 505. The two app commits include multiple planner changes, so the difference cannot be attributed to CL-78 alone. RAPTOR accounted for 99.2% of total standard arrive-by elapsed time. Profile option searches before attempting further reuse. Keep the normal timeout and compare full itineraries, fares and transfer feasibility. These samples do not reproduce the reported 25-second delay.
