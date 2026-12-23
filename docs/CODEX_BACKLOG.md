# Backend performance audit and active Codex backlog

Reviewed main `e745910` on 2026-12-20. Original ranking below. Current work is tracked in PRs #26 and #27 (push), #33 and #34 (after #11, now integrated on their branches), #38 (stations), #39 (offline measurements) and #40 (recovery). See TASKS.md for CX-14–23. Estimates are engineering hours including targeted tests, excluding review. Ranking weighs repeated work, likely resource savings and change risk. Production traffic and Neon latency were not measured.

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

The saved f4e8438 run has 500 consecutive case IDs and one result digest per case. It used 16 fixture locations, shuffled ordered pairs with seed 1701, July 2017 service days 12, 15 and 16, varying time, live data off and step-free requested every fifth case with no simulated outages. Optional search had no wall-time cutoff. 496 cases returned options, 889 options total. Nearest-rank process CPU p50/p95/p99 was 240/936/1099 ms. Of 2,988 RAPTOR invocations, 2,403 had no boarding predicate. The four empty cases need separate classification. These data predate #51 and cannot establish equivalence on the newer engine.
