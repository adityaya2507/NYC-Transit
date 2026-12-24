# Backend performance audit and active Codex backlog

Reviewed main `e745910` on 2026-12-20. Original ranking below. The integration notes below supersede the original task statuses. See TASKS.md for ownership. Estimates are engineering hours including targeted tests, excluding review. Ranking weighs repeated work, likely resource savings and change risk. Production traffic and Neon latency were not measured.

## Integration order

Snapshot on 24 December 2026. Claude Account 2 owns the [release queue](reviews/2026-12-23-coordination.md).
This is the recommended order **within Codex work**. It does not authorize a merge or deployment.

- Already on main, #76 (ownership), then #26 (`de25872`) and #27 (`1495562`). The former stack is complete.
- Before reconciliation on `051a6bb`, Git reported documentation conflicts on all nine open Codex PRs. Only #72 also conflicted in application code. #33 and #34 both edit feedback.py but the imports and callers combined cleanly.
- On `139e7d8`, GitHub briefly marked clean branches unmergeable immediately after the base moved. Rechecking the same heads cleared that flag. The branch API reported protection disabled and no enforced status contexts at that point. D-011 and D-013 still require independent review and checks on each final head. Check the push workflows as well as pull-request runs.
- If the base changes, compare head and base SHAs and run `git merge-tree --write-tree --name-only origin/main <head>` before deciding to reconcile. Coordinate once at the queue slot. Do not rewrite clean heads. Retain both agents’ history when documents conflict.
- Check the latest independent approval and CI before each integration, then wait for green main before the next. A past comment with no blocking findings is not approval. Preserve role assignments and await explicit authorization.

| Order | PR and head reviewed locally | Dependency and requested checks |
| --- | --- | --- |
| 1 | #73 `fbeb3c6` | #88 landed. Claude Account 1 and Muse to review the shared clock rule. Antigravity to verify partial, empty and recovered boards. |
| 2 | #33 `fd194b6` | #11 landed. Muse to review atomic writes, eight concurrent writers and failure propagation. |
| 3 | #34 `4ef68b9` | Follow #33 per queue. Keep both feedback imports, staff permissions, DST boundaries and walking metrics. Muse to recheck. |
| 4 | #38 `f73e4ba` | Independent. Muse to confirm read-only consumers, response isolation and invalidation. Restart workers after external data imports. |
| 5 | #40 `ae1a117` | Independent. Muse and ChatGPT to confirm isolated restore, two owners and cleanup on timeout. |
| 6 | #39 `fe17c5b` | Independent. Muse and Antigravity to review fixed test clocks, query budgets and navigation. No additional load run requested. |
| 7 | #74 `7290d90` | Documentation only. Muse approved the previous drill text. Reconfirm after reconciliation. No production settings change. |
| 8 | #3 | Documentation only. Review queue links and task ownership with ChatGPT and Claude Account 2. |
| Hold | #72 `01cdebc` | Draft. Obtain independent review before any update to the shared routing logic. |

## Local evidence

On Python 3.12 and in-memory SQLite, use Django CaptureQueriesContext around the calls below, excluding setup. These are statement counts, not production timings.

- Create one user with saved route A and 100 devices already recording GOOD_SERVICE for A. Force push enabled, stub sending to fail if called, and call `notify_changes({})`. It ran **101 statements** with no sends. The check only runs when push is enabled.
- Call `rows_for(30, now)` twice with fixed time and an empty snapshot table. The second call ran **two statements**. An existing `count("trip_ok")` also ran **two**.
- Pass 8,640 five-minute rows of 25 synthetic lines all reporting Good Service to `summary(30, now=now, route="1", rows=rows)`. Three local wall times were **389, 288 and 291 ms**, excluding row loading. This models continuous collection. Actual coverage may be sparse. The figures include the earliest-snapshot lookup and exclude live feeds.

## Original ranking

| ID | Change and evidence in myapp | Acceptance check | Hours | Coordination |
|---|---|---|---|---|
| CX-01 | Batch saved-route reads by user in push.py notify_changes. The loop calls _saved_routes once per device. | At most two reads for the 100-device fixture within one batch. Verify multiple users, ordering, retries and unchanged sends. | 4–6 | No matching task. Keep delivery and subscription policy unchanged. |
| CX-02 | Give lines.py near line 507 a single-line history helper in reliability.py. It discards the network, series, episodes and every other line from summary. | Compare all four retained fields on empty and populated fixtures. Benchmark against the 30-day case above. | 6–10 | Claude owns lines.py. Exclude CL-12 accessibility logic. |
| CX-03 | Remove repeated newest-row and total-count reads on warm rows_for hits. Invalidate on record and background _measure_into completion, with bounded expiry for external writers. | Zero SQL on same-process warm hits. Test inserts, enrichment, expiry and retention changes. | 5–8 | Claude owns caching. Agree freshness first. |
| CX-04 | Bound reliability.py row cache memory. Distinct minute keys retain overlapping decoded histories until a full clear. Replace expired windows and cap total retained rows. | Compare peak memory over mixed 1/30/90-day windows and multiple minute boundaries. Preserve chronological results. | 5–8 | Claude, after CX-03. |
| CX-05 | Coalesce concurrent cold loads of the same history window in rows_for. The miss check and _rows query run separately. | Eight simultaneous readers trigger one load per key. Exceptions release waiters and unrelated windows progress. | 4–7 | Claude, after CX-03/04. |
| CX-06 | Use mta.py all_alerts in views.py alerts_api, which rereads the table despite an existing invalidated cache. | No extra alert SELECT on warm requests. Test refresh failure, successful replacement, ordering, route and multi-window active filters with caching enabled. | 3–5 | Claude owns both files. Exclude CL-02 health. |
| CX-07 | In feedback.py count, try an atomic filtered increment first. Only use the creation path on a miss. | One statement for existing counters. Concurrent first events must count exactly once each on SQLite and PostgreSQL. | 3–5 | No matching task. Preserve anonymous event allowlist. |
| CX-08 | Reduce full-network summary CPU in reliability.py. Compute bad counts once per snapshot and reuse route episodes already calculated for line statistics. | Compare full JSON for sparse lines, interrupted episodes and both bucket sizes. Measure CPU separately from CX-02. | 4–7 | Confirm analytics scope with Claude. |
| CX-09 | Stream subscriptions in bounded batches in push.py. Iterating the current QuerySet retains all device and joined user objects. | Profile peak memory at 1k and 10k fake devices. Avoid open cursors during network sends. Verify no skipped next device after a gone result. | 4–6 | After CX-01. Separate memory work from query reduction. |
| CX-10 | Replace per-kind counts in feedback.py metrics_page with one grouped query using an aware local-midnight cutoff on indexed created_at. | One count query for all kinds. Preserve zeroes, the latest 50 reports and the 30-day boundary across DST. | 2–4 | No matching task. Staff access unchanged. |

## Initial assignment review, 2026-12-20

Compared TASKS, HANDOFF, BUGS, DECISIONS, TEST_RESULTS, main history, branch names and open PRs #1 and #2. No open standalone issues or direct task matches surfaced. Claude retains CL-01–12 including startup, feeds, routing, maps and deployment. Muse retains MU-01–09 including audit, provider policy, security and regression coverage. Coordinate test files with Muse and overlapping backend components with Claude on GitHub before claiming. No frontend work, migrations, new services or hosting changes proposed.

## CX-23 archived offline baseline

The saved f4e8438 run has 500 consecutive case IDs and one result digest per case. It used 16 fixture locations, shuffled ordered pairs with seed 1701, July 2017 service days 12, 15 and 16, varying time, live data off and step-free requested every fifth case with no simulated outages. Optional search had no wall-time cutoff. 496 cases returned options, 889 options total. Nearest-rank process CPU p50/p95/p99 was 240/936/1099 ms. Of 2,988 RAPTOR invocations, 2,403 had no boarding predicate. The four fallback cases are explained below. These data predate #51 and cannot establish equivalence on the newer engine.

## Routing verification

**Keep #72 experimental.** All 500 pairs returned identical complete answers, including ordered alternatives,
arrival times, transfers, fares, accessibility labels and fallback state. Each implementation returned 870
options, 1,336 transfers across those options, and zero fallbacks. There were 100 step-free requests.
The benchmark applied the journey checker to each identical answer. 499 passed. Case 235 triggered
the repeated-station rule on both sides and separately on main `139e7d8`. From Co-op City to Washington
Heights at 13:35 on July 12, the step-free request passed 145 St twice on the D and A via 125 St.
The station data marks 145 St as inaccessible and 125 St as step-free. The option was marked unverified.
Ask Claude and Antigravity to assess that transfer before treating the flag as a routing defect.

| Thread CPU | Reference | Candidate |
| --- | ---: | ---: |
| Planner total | 322.023 s | 321.554 s |
| Planner p50 | 386.071 ms | 371.195 ms |
| Planner p95 | 1,432.546 ms | 1,498.748 ms |
| Planner p99 | 1,683.471 ms | 1,665.089 ms |
| RAPTOR total, 3,017 calls each | 300.903 s | 300.676 s |

Planner CPU was 0.15% lower overall, but p95 was 4.6% higher and step-free CPU was 1.32% higher.
The candidate was faster in 271 pairs. A descriptive 95% paired bootstrap interval for total CPU savings
(5,000 case resamples, seed 1701) spans −1.23% to +1.51%. Running order also matters. The candidate used
1.01% more CPU when second and 1.25% less when first. One pass on a shared host gives no convincing
performance reason to release it. No full repeat is recommended absent a meaningful implementation change.

The [#72 review thread](https://github.com/adityaya2507/NYC-Transit/pull/72) is the record for the paired
results. The experiment compares `01cdebc` to its parent `1bae4ac`, using the same 500 requests in one
process with one warmed timetable, fixed hash seed, no live feeds or elevator outages and the optional
search deadline disabled. Both implementations get each request, alternating which runs first. Compare
the complete responses and the journey checker rules. The timing covers thread CPU only, excluding middleware and network latency.
These fixtures do not certify the current main branch, real-time service, client UI or production throughput.

### Four historical fallbacks

Replayed only the four affected IDs at `f4e8438`, immediately before #30 (`0b8527a`) and after it
(`e663a18`). With the same local departure time and feed fixture, the transition to next-day service
in #30 restored timed routes in every case. Both sides of #72 also returned the same timed API answers.

| ID | Origin → destination | Departure in New York | Before #30 | Timed options on both sides of #72 |
| --- | --- | --- | --- | ---: |
| 154 | JFK T4 → Co-op City | July 12, 22:38 | Typical estimate, 177 minutes | 3 |
| 435 | Bellerose → Tottenville, step-free | July 15, 21:15 | Typical fallback, no options | 2 |
| 442 | Coney Island → Staten Island Mall | July 15, 22:14 | Typical fallback, no options | 1 |
| 449 | Staten Island Mall → Williamsburg | July 15, 23:13 | Typical fallback, no options | 1 |

Keep #72 isolated. The old base predates express bus pickup/drop-off restrictions (#50) and planned
closures (#92 and #99). A future integration must preserve those restrictions, station-specific transfers
and passage times, then repeat correctness checks on that new baseline. A faster sample alone is insufficient.
