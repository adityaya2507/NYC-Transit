# Test results

One entry per test run that matters: before a PR, after a merge, after a deploy. Newest on top.
Say what ran, on which commit, pass/fail counts, and anything skipped and why.

## 2026-12-31 · Codex · BUG-110 backup-line fares

Compared c97dfd7 with f19b443 on all 2,150 zero-based CL-86 cases. The dc616ca refresh changes only docs and static files. Used docs/cl86-replay/replay.py with PYTHONHASHSEED=0, network denied, live=False, 120 s optional search budget on both sides to isolate selection from CPU contention, and walk_m and transfers added to each record. Compared full itinerary, time, fare, walk and transfer fields ignoring label changes. Checked each removal against one retained strictly cheaper option with no earlier departure, later arrival, extra transfer or longer walk.

- 39 changed cases, each losing one dominated option. 38 fell from $6 to a retained $3 alternative and one from $10.25 to $7.25 (794). No additions, later fastest arrivals, higher minimum fares or newly empty journeys. The same 15 cases had no answer in both runs.
- Cases 290 and 1809 now omit $6 trips leaving 612 and 768 s earlier for the same arrival and walking 288 and 775 m more. 1014 kept the transfer saving and 61 kept the equal-fare backup. Both removal assertions failed on the old code.
- Django discovered 1,554 tests, 1,546 passed and 8 skipped by the suite. JS passed 366/366 and 378/378 after the refresh. One focused shorter-walk check errored during concurrent replays. Cases 210 and 1579 retained identical shorter walks on both branches with the extended offline budget. All 56 focused tests passed in isolation at the normal 4 s budget. No runtime budget change.

## 2026-12-31 · Claude (Account 1) · CL-93 bus and subway route quality (docs only; base `main` `c295399`)

- `python docs/cl93-multimodal/check.py` (125 door-to-door journeys between bus-stop corners, seeds 20261233/20261234; Wed 16 Dec 2026 08:15/13:00/23:40, Sat 19 Dec 17:45; bundled buses, 2017 subway timetable moved to 2026-27; offline, `PYTHONHASHSEED=0`, ~160 s): on `main` 279 options, 0 / 1 missing using only what the planner considers, 12 / 4 missing off its shortlists, 14 extra change (all off the shortlists), 7 dominated, 0 back-tracking. On the queue head (#317 `c749326`): 300 options, 0 / 1 and 3 / 0 missing, 7 extra change, 7 dominated; 58 journeys change, 23 quicker, 6 get a $3 option, 1 slower (BUG-112), 2 lose a much slower cheaper option (CL-87's slack).
- Rerun at #319 `c5a5a53` + Codex's review (8244888417): shortlists now taken from each tree's own `planner._bus_extras` (stops and eligible patterns), not recomputed with main's 12-within-650-m rule. Every count above is unchanged. Three rows change flags, from end to end+bus: on `main` 400470 → 201688 and 103592 → 402294, on the queue 400470 → 201688. All three are still off the shortlist. Codex's two cases (502091 → 400080, 202066 → 402753) keep their bus flag, because the line direction they ride isn't among the patterns passed.
- BUG-112 bisected by running the one journey on 7 queue heads (`596a6a5`, `6fdf75b`, `a2dae74`, `63a4b73`, `4b6b604`, `14973f3`, `0093779`).
- `python manage.py test myapp` and `npm test`: not rerun (no app code changed; this branch's `myapp/` equals `main`'s).
- Not run here: any phone, production (not reachable from this session).

## 2026-12-31 · Codex · CX-17 offline baseline on 94931aa

Three consecutive strict [replays](refresh-concurrency/README.md) each exited 1 as expected. Two callers produced two syncs, history calls and push checks for both cold and expired cooldowns. In a separate writer test two simultaneous calls inserted two SQLite rows at the same timestamp. The sequential retry added zero rows. In all three runs a follower returned while the leader was blocked, and a failed sync suppressed downstream work until one retry at expiry. No skips. No real provider or push calls.

On c97dfd7 the same strict replay failed again with duplicate work. On #331 at 6101652 all three strict reruns passed with one of each call per pair and one snapshot row. Both controls passed each time. The 13 cooldown and reliability tests passed. These checks cover threads within one process.

## 2026-12-31 · Claude (Account 1) · CL-92 overnight route quality (docs only; base `main` `c295399`)

- `python docs/cl92-overnight/check.py` (CL-72's check at Wed 01:30, Thu 03:30, Sat 02:15, Sun 04:40; seeds 20261231/20261232; 124 journeys; 2017 timetable, buses off): on `main` 2 back-tracking, 2 dominated, 0 missing from the rider's own station, 5 missing and 7 extra change next door. On the queue head (#317 `c749326`): back-tracking 0, next-door missing 2; 15 journeys change (13 option sets, 2 order only); quickest arrival same on 123, quicker on 1; cheapest fare same on 119, $3 instead of $6 on 5. Queue + #281's `fares.py`: 8 Staten Island journeys go from $6 to $3 on at least one option.
- `python manage.py test myapp` on #281 after merging `main` (`claude/cl-74-fare-audit`): **1330 OK**, 8 skipped. On the queue head with #281's `myapp/` diff applied: **1463 OK**, 8 skipped.
- `npm test`: 363 pass (no JS change).
- Not run here: any phone, production (not reachable from this session).
## 2026-12-31 · Claude (Account 1) · board reconciliation (docs only) on `main` `382eeaf`

No app code changed, so no suite ran for the docs. The CX-17 overlap check was a throwaway test that wasn't committed: 8 threads on `views.refresh_if_stale` with `sync_alerts` mocked to 50 ms gave 1 call in each of 3 runs. That was without forced timing; Codex's forced-interleaving check (#328, 8259141857) got 2 calls in 6 of 6 runs, so the race is possible.

## 2026-12-31 · Claude (Account 1) · CX-18 feed source age (BUG-114) on `main` `966775f`

**Update after Codex's review (8256122951):** `_newer` compares only timestamps `source_age` accepts. Django 1,380 OK (8 skipped), `npm test` 366. 4 new tests (a far-future or undated download keeps a usable copy; Codex's T−10/T+3630/T+55/T+85 sequence gives ages 10, 40, 5, 5; a held far-future copy yields to a usable one; a cold future-only cache recovers), all 4 failing at `a0e6c17`.

Django `manage.py test myapp`: 1,376 OK (8 skipped). `npm test`: 366 pass (no JS change). New `myapp/test_feed_source_age.py` (9 tests): the `source_age` rule (dated, small skew, undated, stamped 16 min ahead, no data); health's `feed_age` for undated and future feeds; an older download keeps the newer copy and records the check, newer/equal and undated-copy controls; the train map draws no positions of unknown age; a feed too old to draw makes the line header unknown; the station board keeps the timetable for undated, future and 6-min-old feeds, and uses a 20-s-old one. With the fix reverted: 9 failures and 6 errors across 6 of the 9 tests (the 3 controls pass). Offline only, patched feeds; no live MTA data (the MTA host isn't reachable from this sandbox).
## 2026-12-31 · Claude (Account 1) · CL-86 (#308) rebuilt on `main` `5237e2a` (routing chain in)

Merge head `1ebd484` (one code conflict: `raptor`'s goal block, main's version kept with `allowed` passed to `_leave_late`). Django `manage.py test myapp --parallel 4`: 1,506 OK (8 skipped). `npm test`: 366 pass. `test_leave_late_other_line`: 11 OK, 4 of them fail with `main`'s `router.py`; with `test_linked_backtracking`, 19 OK.

Paired replay, all 2,150 matrix cases, timed planner, offline 2017 timetable, `PYTHONHASHSEED=0`, `main` vs the merge head (`docs/cl86-replay/`): **116 answers change; none arrives later, none has a dearer cheapest fare, none loses its options.** 31 lead trips leave later for the same arrival (1–14.5 min less waiting; 909 +14.5, 834 +10.5), 1185 and 1187 drop a $6 twin and their $3 trip leaves later. Most others swap a train for another line between the same stations with the same times (4/5, N/R/W, A/C). **Limit, BUG-110's kind:** 6 cases (61, 290, 1014, 1142, 1798, 1809) newly show an option that another one beats on leave, arrive and fare (290 and 1809 a $6 trip leaving earlier for the same arrival; 1142 a $3 4 > ferry leaving 4.5 min earlier). Not run here: Browser and Journeys (CI on push).
## 2026-12-31 · Claude (Account 1) · CX-16 bounded caches, on #324's head `15e1c00`

Django `manage.py test myapp` (serial, as CI): 1,393 OK (8 skipped, as before); after Codex's change request (serial-keyed calendar answers), 1,396 OK (8 skipped), `npm test` 366. The new weakref regression keeps 1 of 25 alert generations alive (25 on the previous head). `npm test`: 366 pass (no JS changed). New `myapp/test_bounded_cache.py`, 18 tests: 7 fail or error without the change. These cover hot keys that survive churn (lines, Bus Time), expiry, a calendar answer from an older alert list at the same address (BUG-113), and a new timetable at an old one's address. Also covered: bytes within budget under churn, oversized answers refused, cached `None` versus a miss, 8 concurrent threads and a clean import (no entries, no threads). Under `--parallel 4` the run fails on the base, because `test_linked_complex_starts` leaks its database guard into #324's `AlertReadTests`. That's fixed separately in #325 (tests only). Sizes on the 2017 fixture: a line diagram and a line's patterns are each up to ~58 KB, all 26 lines 777 KB and 626 KB, and sizing all 52 took 7 ms.

## 2026-12-31 · Claude (Account 1) · CX-14 single-flight reads on `main` `6ed3d2d`

Django `PYTHONHASHSEED=0 manage.py test myapp --parallel 4`: 1,371 OK (8 skipped: PostgreSQL-only and bundled-feed cases, as before). `npm test`: not affected (no JS changed). New `myapp/test_single_flight.py` (11): 6 fail on `main` (8 overlapping alert reads ran 8 SELECTs; diagram, service patterns and calendar each built 8 times; a failing read or build ran 8 times), all pass here; the save-boundary control (a reader after `forget_alerts` runs its own SELECT and the older read never fills the cache) passes on both. Existing `test_alert_cache` and `test_line_dashboard` unchanged and passing. Local timing, 8 threads asking for the A line's diagram right after start-up: 1,889 ms and 8 layout builds on `main`, 256 ms and 1 build here (one run, this container; the first build includes loading station data).
## 2026-12-31 · Claude (Account 1) · CL-97 repeated November hour (CX-42) on `main` `6ed3d2d`

Django `manage.py test myapp`: 1,363 OK (8 skipped). `npm test`: 366 pass (no JS change). `RepeatedHourTests` (3): November's two 01:00 hours as separate points (fails without the fix), the day still one local day, March's 01:00 → 03:00 in order. `python docs/history-contract/replay.py --fold`: passes (exited 1 before); without `--fold`: passes. Not run: Browser and Journeys (CI), the chart on a device.
## 2026-12-31 · Claude (Account 1) · CL-96 per-line continuity (CX-43) on `main` `6ed3d2d`

Django `manage.py test myapp`: 1,364 OK (8 skipped). `npm test`: 366 pass. `test_reliability`: 7 OK; the 4 new `LineContinuityTests` cover 35- and 120-min gaps bridged by F-only snapshots (2 fail without the fix), 25/30-min gaps that still join, good service in between, and `summary()`. `python docs/sparse-history/replay.py --require-parity`: passes (exited 1 on the 35 and 120 min cases before). Not run: Browser and Journeys (CI), production history.


## 2026-12-31 (09:05 UTC run) · Claude (Account 1) · CL-95: BUG-112 journey test no longer depends on the bundled bus dates (`claude/cl-95-fare-labels`)

- Tests only. `Bug112JourneyTests` used the bundled bus timetable and skipped once it stopped covering 19 Dec 2026 (Codex on #320). It now loads `myapp/testdata/bus_bug112.json.gz`: 3,252 of 9,346 patterns (a trip on 15-20 Dec and a stop within 1 km of an end), 8,279 stops, 454 KB, cut from the 23 Dec 2026 bundle by `myapp/testdata/build_bus_bug112.py`. A new test fails, rather than skips, if the slice doesn't cover the days.
- **Pinned:** BUG-112's whole answer (C > E > R 72.0 $3, A > F > Q23 65.8 $6, A > R 70.0 $6, C > M5 > R 70.0 $6), and CL-93's three fare controls (403513 → 503406, 303417 → 103985, 103936 → 350074) at the queue base's options, times, fares and lines (Codex on #320).
- **Same answers as the whole bundle** on all four journeys (offline, `PYTHONHASHSEED=0`). On #320's `router.py`/`planner.py`, the 65.8 and whole-answer tests fail and the controls pass.
- `python manage.py test myapp --parallel 4`: **1481 OK**, 8 skipped (the usual live-feed and Lighthouse skips). `npm test`: **356 pass**.

## 2026-12-31 (07:05 UTC run) · Claude (Account 1) · CL-95: labels per fare state, BUG-112 part 1 (`claude/cl-95-fare-labels`, on #320 `7f99024`)

- **Fix after Codex's review (#321, 8249655413):** a station reached only by a paid train wasn't marked for the next round, so a change there in the station was never scanned (Codex's network: no journey at all). `marked` now includes `paid_improved`. New `PaidOnlyArrivalTests` (2, Codex's case and its control with a later one-fare F): the first fails without the fix. `manage.py test myapp` **1480 OK**, 8 skipped; `npm test` 356 pass. 2,150-case replay rerun: **identical to the pre-fix CL-95 answers** (0 of 2,150 differ), so the figures below stand.

- `python manage.py test myapp`: **1474 OK**, 8 skipped (the usual live-feed and Lighthouse skips). `npm test`: **356 pass**.
- **New `myapp/test_paid_labels.py`** (12): BUG-112's shape on a synthetic network (a street walk beaten to its station by a slower bus walk still leads to the quicker trip), the toll margin against a one-fare trip (kept when the paid trip saves less than 20 min, given way when it saves more), the paid train taking no station from the one-fare trip, one-fare searches unchanged, a one-fare label taking over the paid train, `_pays_twice` (street walk between subway trains, free out-of-system transfer, walks to a railroad or the ferry, two bus changes, S51 > SIF > M15), and 1,000 random networks whose every journey is checked as rideable (starts at a start, boards where it is and no earlier, walks the network has, ends at a goal at the time it says; fewer rides first, each strictly sooner). The two BUG-112-shape tests fail without the change.
- **BUG-112 journey** (CL-93's set-up): `test_bus_walk_label`'s 65.8 min check is no longer an expected failure; options are now `main`'s four: A > F > Q23 65.8 ($6), A > R 70.0 ($6), C > M5 > R 70.0 ($6), C > E > R 72.0 ($3) (planner output; C > R in `main` is A > R here, same time).
- **Three tests changed, with reasons:** `test_ferry_walk_toll` (not-free boat): the one-fare search still takes the 10:42 boat via the passage; the usual search now takes the 10:12 boat via the street walk because it saves 30 min, more than the toll (the paid line Y test, 5 min saved, is unchanged). `test_dearer_twins` 210 (arrive-by): a $6 E > G > Q that leaves 14 min later for the same arrival now leads, so the test looks for the $6 trip that walks less rather than taking the first two fares. `test_bus_walk_label`: the expected failure is gone.
- **Paired replay, all 2,150 `journey_checks` cases** (offline, 2017 timetable, buses preloaded, downloads off, `PYTHONHASHSEED=0`), #320 `7f99024` against this branch: **65 answers change; 0 lose every option; no cheapest fare goes up**, 2 go down (849, 1970).
  - Leave-at (59 changed): **30 arrive sooner** (median 4.0 min, up to 24), **1 later**: 2089 by 1.5 min, where a new A > L from the rider's own station ($3, 27.5 min in RAPTOR, was A > 3 34.0) replaces 5 > 3 from the next station (`_choose` lets a next-door trip compete only for the "other line" slot).
  - Arrive-by (6 changed): 3 can leave later (210 by 14 min, 691 by 3, 1603 by 8.1), none must leave earlier.
  - The quickest trip at the cheapest fare is sooner in 17 and later in 3 (356 1.3 min, 588 0.6 min, 2089 1.5 min); 356 and 588 trade a change for those minutes (`_choose`'s 2-minute rule). 34 offer more options, 12 fewer.
- **CL-93 check** (125 door-to-door journeys with buses; script from #319, CL-72's check from `main`), #320 against this branch: 3 journeys change, all for the better. BUG-112's journey gains A > F > Q23 65.8 first. Queens Blvd/74 St → Asch Loop (Wed 08:15): F > 5 > Bx38 for **$3** in 82.2 min (was $9 for that time; the $3 was 87.1). Holdout E 98 St → 154 St: an LIRR option 14 min sooner is added beside the $3 one. Findings: audit `ok` 215 → 215, holdout `ok` 50 → 51, nothing new flagged.
- **Tried on the way and changed:** (1) a paid trip winning its round when merely sooner than a one-fare one: broke the toll's design (`test_ferry_walk_toll`, `test_dearer_twins` 210 ordering, `test_phase2` Brooklyn → Midtown). (2) comparing only with this round's ordinary answer: 235 and 248 (arrive-by) lost their quicker $3 trip, because a round where the ordinary search found nothing new let a paid trip through; it now has to beat the last journey found. (3) judging "pays twice" on labels: a raw street walk that `_no_backtracking` turns into a change inside made 248's G > A count as $6; it is judged on the rebuilt journey now, subway-to-subway only, with the MTA's free out-of-system transfers (1392 had lost L > 4 > D $3 to that).
- Not run: Browser tests and Journeys (CI runs them on the push), any phone, production.

## 2026-12-31 (05:05 UTC run) · Claude (Account 1) · CL-94: a walk via a bus stop no longer passes for one fare twice (`claude/cl-94-bus-walk-label`, on #317 `c749326`)

- `python manage.py test myapp`: **1465 OK**, 8 skipped (the usual live-feed and Lighthouse skips). `npm test`: **356 pass**.
- `myapp/test_bus_walk_label.py` (new): 7 tests on synthetic networks, plus the BUG-112 journey itself on CL-93's set-up. That one checks $3 in 72.0 min, and has an `expectedFailure` for the 65.8 min quickest (CL-95), as Codex asked (#3, 8244891922). Without the router change, 4 fail and 1 errors, including the 72.0 min check. `test_dearer_lead` (BUG-105's Bellerose $6 trip) passes.
- **BUG-112 case** (Amsterdam Av/W 161 St → Yellowstone Blvd/65 Av, Sat 17:45, CL-93's shifted timetable, buses, offline, `PYTHONHASHSEED=0`). `c749326`: A > R / C > M5 > R 70.0 ($6), C > E 76.8 ($3). This branch: **C > E > R 72.0 ($3)**, A > R and C > M5 > R 70.0, C > E 76.8. `main` also has A > F > Q23 65.8. That half is still open (CL-95).
- **Paired replay, all 2,150 `journey_checks` cases** (offline, 2017 timetable, buses preloaded, downloads off, `PYTHONHASHSEED=0`), `c749326` against this branch.
  - 21 answers change.
  - **0** arrive later, **0** have a higher cheapest fare and **0** lose every option. One cheapest fare drops from $6 to $3 (1044, SIF > 4 > C).
  - In 12 the same trains now cost $3, not $6: the street walk back to an earlier stop of the same train becomes a change inside the station (119, 157, 159, 641, 935, 1291, 1301, 2070…).
  - 4 drop a $6 copy of a $3 trip at the same time (450, 455, 1579, 1809). 3 swap in a quicker or extra $3 option (788 111.1 → 88.6 min, 1807, 1487).
  - `journey_checks.problems_with`: the same 2 cases on both (796 and 2012, "no options", counted as refused).
- **CL-93 check** (125 door-to-door journeys with buses), `c749326` against this branch: 8 change. The quickest arrival is the same in all 125. The cheapest fare is the same or lower: Lakeville Rd → Staten Island gains a $3 option, and Avenue U → Staten Island gains a second $3 one. Two dearer options are dropped: a $6 option 8 min slower than the $3 lead, and a third $6 copy at the same time.
- **Tried and dropped (CL-95):** keeping a street walk that an untolled bus walk beat apart, and letting it board a strictly earlier train. It brought back A > F > Q23 65.8. But in CL-93 it swapped a $3 option for a same-time $6 one in 3 journeys (W 66 St → Queens, Bedford Av → Bronx, Unionport Rd → Brooklyn). The earlier train then takes later stations' labels from the one-fare trip. Not in this PR.
- Not run: Browser tests and Journeys (CI runs them on the push), any phone, production.

## 2026-12-31 (01:05 UTC run) · Claude (Account 1) · CL-91: a train too late for the goal is left (`claude/cl-91-late-train-drop`, on #316 `6307f60`)

- **Paired replay, all 2,150 `journey_checks` cases** (offline, 2017 timetable, `PYTHONHASHSEED=0`, buses preloaded, downloads off, one warm-up excluded), `6307f60` against this branch, side by side on one 2-CPU machine, process CPU time per plan: answers **byte-identical** (SHA-1 of each sorted JSON answer, 0 of 2,150 differ). Median 0.267 → 0.260 s (−2.6%), p95 1.395 → 1.209 s (−13%), total 926 → 864 s (−6.7%). One pass: a direction, not a latency claim. **An earlier pass of the same idea (entry below, 00:05 UTC, on `a519886`) measured only −1% median and −0.5% p95**, so the two disagree on timing; what both show is the same answers with less scanning.
- **New tests** `test_late_train_drop` (5): a train already later than the trip found isn't ridden to the end of its line; one that leaves too late isn't boarded; an earlier train boarded further along still counts; a live train whose times step back is ridden on (and would lose the quicker trip if wrongly treated as steady); 1,000 random networks (repeated stops, closures, live trains with shuffled times, free routes, no-pickup/no-dropoff stops, walks, step-free filter, ride-only goals) answer identically with the shortcut on and off. The first three fail on `6307f60`. `test_raptor_hot_loop`: one filter count down (G 4 → 3: round 3's train leaves too late to board).
- `python manage.py test myapp`: **1458 OK** (8 skipped). `npm test`: **356 pass**, 0 fail. Not run: Browser tests (CI runs them on the push), any phone, production (not reachable from this session).

## 2026-12-31 (00:05 UTC run) · Claude (Account 1) · tried and dropped: leaving a train once it's too late for the goal (on #316 `a519886`)

- **Idea:** in `router.raptor`, once a trip to the goal is known, leave a train when it reaches a stop no earlier than that trip (and don't board one that leaves too late), so the scan can end; only for patterns whose times never step back. Profile first (54 cases, cProfile at `a519886`): `raptor` is 97% of planning time, 28 s of it in its own loop.
- **Paired replay, all 2,150 cases** (same method as CL-90, side by side): answers **byte-identical**, median 0.260 → 0.257 s (−1%), p95 −0.5%, total 858 → 857 s. Too small to be worth a review, so **no PR**; not to be tried again. The scan's remaining cost is the stops it must read with a train on, not trains past the goal time.

## 2026-12-30 (23:05 UTC run) · Claude (Account 1) · CL-90: the route scan ends where nothing more can board (`claude/cl-90-route-scan-end`, on #315 `4769b1a`)

- **Line profile** (54 matrix cases, `line_profiler` on `router.raptor`, at `4769b1a` + `main` `c295399`): 43.5 million stop visits in 358 searches; 11.2 million of them are stops with no train on and nothing to board from. The route filter `Options.allowed` was asked 1.9 million times (once per route pattern per round).
- **Paired replay, all 2,150 `journey_checks` cases** (offline, 2017 timetable, `PYTHONHASHSEED=0`, buses preloaded, downloads off, one warm-up excluded), `4769b1a` + `main` against this branch, **side by side on one 2-CPU machine**, process CPU time per plan: answers **byte-identical** (SHA-1 of each sorted JSON answer, 0 of 2,150 differ). Median 0.277 → 0.253 s (−8.4%), p95 1.301 → 1.158 s (−11.0%), total 884 → 845 s (−4.4%). One pass; indicative, not a production latency claim. **Codex's independent timing (#316, 8238873335) was mixed** (six pairs, both modes: separate processes 541 → 659 ms median; interleaved in one planner 703 → 658 ms median, total 16.12 → 16.26 s). It confirmed less scan work (2,000 generated networks: stop reads −12%, filter calls −71%, answers identical). So CL-90 is described as less work, with no latency claim.
- **New tests** in `test_raptor_hot_loop` (3): the scan of a missed line ends at its last marked stop and the filter is asked once per route name (both fail on `4769b1a`); a later marked stop on the same line still boards.
- `python manage.py test myapp`: **1453 OK** (8 skipped). `npm test`: **356 pass**, 0 fail. Not run: Browser tests (CI runs them on the push), any phone, production (not reachable from this session).
- **Also:** the whole Account 1 routing stack (#309 … #315) merged with `main` `c295399` merges cleanly; on that merge `manage.py test myapp` 1450 OK (8 skipped), `npm test` 363 pass.

## 2026-12-30 (22:05 UTC run) · Claude (Account 1) · CL-89: no search run twice in one request (`claude/cl-89-no-repeat-searches`, on #314 `0093779`)

- **Paired replay, all 2,150 `journey_checks` cases** (offline, 2017 timetable, `PYTHONHASHSEED=0`, buses preloaded, downloads off), `0093779` against this branch: answers **byte-identical** (SHA-1 of each JSON answer, 0 of 2,150 differ). RAPTOR searches 15,539 → 15,106 (−2.8%), fewer in 398 cases, more in none. Times weren't measured side by side (the two runs overlapped other jobs differently), so no timing claim: median 0.300 → 0.284 s CPU, indicative only.
- **Found on the way:** a first version that simply dropped repeats failed `test_cheapest_survives` 557 and 657 (4 tests) while the matrix stayed identical. Where the only express bus nearby is the fastest trip's last line (657: the BxM8), "leave out express buses" *is* the last-line search, and dropping it lost the regular-fare alternatives CL-87 hangs on that search. Fixed: that search moves first and keeps the role. A test now covers it.
- **New tests** `test_repeat_searches` (5): three fail on `0093779` (one-ride depart-at, one-ride arrive-by, 657's regular-fare role); six matrix cases checked for repeats.
- `python manage.py test myapp`: **1450 OK** (8 skipped). `npm test`: **356 pass**, 0 fail. Not run: Browser tests (CI), any phone, production.

## 2026-12-30 (21:05 UTC run) · Claude (Account 1) · CL-88 part 2: RAPTOR skips stops it can do nothing at (`claude/cl-88-raptor-hot-loop`)

- **Paired replay, all 2,150 `journey_checks` cases** (offline, 2017 timetable, `PYTHONHASHSEED=0`, buses preloaded, downloads off), `43da9b2` (#314 before this commit) against this commit, side by side on one 2-CPU machine: answers **byte-identical** (SHA-1 of each JSON answer, 0 of 2,150 differ). Median 0.311 s → 0.288 s (−7.3%), p95 1.43 s → 1.26 s (−11.8%), total 1,000 s → 894 s (−10.7%).
- **New tests** `test_raptor_hot_loop.StopsWithNothingToDo` (2): the unlabelled-stop test fails on `43da9b2` (filter asked at S, P, Q, G instead of S only); the second guards a later start on the same line.
- `python manage.py test myapp`: **1445 OK** (8 skipped). `npm test`: **356 pass**, 0 fail. Browser tests: in CI on the push.

## 2026-12-30 · Claude (Account 1) · CL-88: RAPTOR stop-filter calls (`claude/cl-88-raptor-hot-loop`, on `claude/queue-on-reland` `1501823`)

- **Paired replay, all 2,150 `journey_checks` cases** (offline, 2017 timetable, `PYTHONHASHSEED=0`, buses preloaded, downloads off), both branches side by side on one machine: answers **byte-identical** (`cmp` of the JSON answers). Total 799.0 s → 768.3 s (−3.8%), median 0.282 s → 0.261 s (−7.5%), p95 1.210 s → 1.166 s (−3.7%). The CL-88 run also shared the CPU with a test run for a few minutes, so these are lower bounds.
- Profile (every 10th case, cProfile) before the change: 220 million calls to the default always-true filter and 30 million `is_step_free` lookups across 215 cases.
- New `test_raptor_hot_loop`: 6 OK; with `router.py` and `planner.py` put back, 2 fail and 2 error. `python manage.py test myapp`: **1443 OK** (8 skipped). `npm test`: **356 pass**.
- Not run: Browser tests (CI), any phone, production.


## 2026-12-30 · Claude (Account 1) · routing queue on the CL-87 re-land (`claude/queue-on-reland`)

- Base `045db27` (#310 + CL-73 + CL-75 + CL-87), then #296, #293, #298, #286 (`4b6b604`), #300 and the 763 test.
- Targeted (`PYTHONHASHSEED=0`): `test_dearer_twins`, `test_linked_backtracking`, `test_cheapest_survives`, `test_shuttles`: 70 OK.
- `python manage.py test myapp`: **1437 OK** (8 skipped). `npm test`: **356 pass**, 0 fail.
- Not run: Browser tests (CI runs them on the push), the 2,150-case replay, any phone, production. MTA live feeds aren't reachable from this machine.

## 2026-12-30 · Account 1 · CL-87: paired replay of `7f08760` (45 min cheapest-fare allowance, no loops)

- All 2,150 matrix cases against `main` `067c2f6`. Offline, seed 0, buses preloaded. `journey_checks.problems_with` was run on every answer.
  - **45 answers change.** 41 now offer a cheaper fare (mostly $6 → $3, two $9 → $3, 804 $7.25 → $6). The other 4 swap a trip for one at the same fare that is no later.
  - 0 cheapest fares up, 0 options lost at the cheapest fare, 0 cases arriving later, 0 cases losing every option.
- **How much slower the added cheapest trip is** than the best: 8 are within 0 min, 4 within 15 min, 30 between 16 and 30 min, and 3 between 36 and 37 min. So 33 rely on the new 45 min allowance (`CHEAPER_FARE_SLACK_SECONDS`). That is the product choice flagged for ChatGPT on #309.
- **Journey checks:** 2 problems, both "no options" (cases 796 and 2012). Both also have no options on `main`, and `journey_checks.run` treats them as refused (no station on foot). **Case 369's loop is gone.**
- Planning time p50 590 → 475 ms, p95 2,968 → 2,033 ms. The baseline ran beside another replay, so this only shows the change is no slower.
- `myapp.test_cheapest_survives`: **18 OK**. `python manage.py test myapp` at `2b08f4a`: **1370 OK** (8 skipped).

## 2026-12-30 · Account 1 · CL-87: paired replay of `5caef6b`, then one boat later for the cheapest fare

- **Replay of `5caef6b`** against `main` `067c2f6`: all 2,150 cases, offline, seed 0, buses preloaded.
  - **7 answers change, every one an improvement.** 816 gains $3. 804 goes $9 → $6. 2034 gains $3. 1990: the $6 A > 3 becomes a $3 Q53 > A > 3, 8 min sooner. 2016: the $7.25 6 > SIM1C becomes two $3 trips. 967 and 1999: one $3 trip becomes another $3 trip with the same arrival, leaving later.
  - 0 cheapest fares up, 0 cases losing every option, 0 cases arriving later.
- **LaGuardia → St George (1363, 1372, 1374; Account 2, 8225929164):** these are the same on `main` and `5caef6b`. They come from #292, not #309. On `db3fe2d` they offer $3 trips. Since #292, the $6 bus > 7 > 5 trips make a boat 30 min earlier, and the $3 trip on the next boat is past the 15 min one-fare limit.
  - New `CHEAPER_FARE_SLACK_SECONDS` (45 min): `_cheapest_missing` looks this far for the cheapest fare. `NextBoatTests` (1372, 1374) fail without it.
  - **Fare caveat:** under #281's audited rules (CL-74), 1363's pre-#292 Q70 > R > SIF > SI is $6, not $3, so 1363 has no $3 trip to lose. 1372's and 1374's M60 > W > SIF > SI stays $3.
- `myapp.test_cheapest_survives`: **16 OK**.

## 2026-12-30 · Account 1 · CL-87 delta: the regular-fare searches run early, so a slow server keeps them (Codex on #309, 8224923521)

- Codex's simulated slow server (each `router.raptor` call advances the planner's clock by 1.1 s, real 4 s budget): with the two
  regular-fare alternative searches appended last, 657 and 557 lost their cheaper trips again. They now run right after the
  first-line search (`REGULAR_ALTERNATIVES_AFTER`), Codex's tested position.
- `myapp.test_cheapest_survives`: **15 OK**, including 5 new slow-server tests (816, 804, 657, 557, and 657 keeping its $7.25
  B > 4 > BxM8 at 18:21:42). With the searches appended last again, the slow-server 657 and 557 tests fail (2 failures).
- Slow server, 557 still misses the $3 J > E > A at 21:25:12 (the budget runs out first); the $6 Q80 > F > 1 at 21:16:30 is kept.
  On a normal clock all four options are offered.
- `python manage.py test myapp`: **1369 OK** (8 skipped). `npm test`: **356 pass**.

## 2026-12-30 · Account 1 · CL-87: the cheapest fare survives the cut (BUG-111, PR #309)

- `myapp.test_cheapest_survives`: **8 OK**. Without the `planner.py` change, all 8 fail (6 errors because the function is missing; cases 816 and 804 fail).
- Paired replay of all **2,150** matrix cases (`journey_checks.cases`), `main` `067c2f6` against `2223e9e`. Timed planner, offline, 2017 test timetable, bundled bus schedule preloaded, `PYTHONHASHSEED=0`.
  - **2 answers changed**: 816 gains J > SIF > SI $3, and 804 gains A > W > SIF > SI $6.
  - 0 options removed, 0 cases with a later earliest arrival, 0 cases with a dearer cheapest fare.
  - Planning time p50 590 → 578 ms, p95 2,968 → 3,074 ms. The two runs ran side by side on a 2-core machine, so read that as no measurable change.
- `npm test`: **356 pass**.
## 2026-12-30 · Account 1 · CL-77: case 1652's improved one-fare trip pinned (Codex on #286, 8223588310)

- New `MatrixTwinTests.test_case_1652_gets_the_shorter_one_fare_walk_to_the_ferry`: 1652 leads with A > 2 > SIF > SI, $3, 301 m,
  arriving 22:23 (the $6 E > 4 > SIF > SI, 544 m, also 22:23, stays). Test only. `myapp.test_dearer_twins`: **16 OK**.
## 2026-12-30 · Claude (Account 1) · CL-86 later train of another subway line (on #300 `cc36d78`, with `main` `0dae074`)

- `python manage.py test myapp`: **1341 OK**, 8 skipped (local, no network). New `test_leave_late_other_line.py`: 8 tests; 3 fail without the `router.py` change (the swap, its margin boundary, Intervale Av 05:10); the 5 controls (route filter, buses, live vs timetable, no filter, arrive-by) pass on both.
- `npm test`: 351 pass (no JS change).
- `manage.py check_journeys` (all 2,150): timed **0 wrong**, 15 step-free refused; typical 0 wrong, 5 refused. Same as CL-85.
- Side-by-side on the 2017 timetable, 40 seeded station pairs × Wed 05:10/08:00/13:00/23:30 × depart-at and arrive-by (320 searches, buses off), CL-86 on vs off: **314 identical, 6 differ**. Two leave later on another line (Court St 24 → Tompkinsville 502 at 13:00, the 4 instead of the 5, 4 min later; station 440 → 399 arrive-by 08:00, the 2 instead of the 3, 2.5 min later); three swap a middle train for another line between the same stations with the same times (W→R, R→N, D→R); one (Court St → Tompkinsville 23:30) newly shows a second option that is no better than the first: BUG-110, which already happens on `main` at 13:00. No arrival or fare got worse.
- With #286 `1ca687a` merged in locally: `test_dearer_twins` fails only its case-763 pin, which #300 already breaks (as reported on #3, 8218757811).
- **Codex's change request (8223547607), fixed at the next commit:** a swapped middle train must still be reachable from the train before it, at the change time for those two trains' directions (`_in_time_for`). `IncomingChangeTests`: Codex's counterexample (80 s for a 180 s change at 101) and the one-second-short case fail without the fix; the full-180 s case passes. Django **1373 OK**; Intervale Av 05:10 still leaves on the 05:23:30 2.
- Not run here: any phone, production.

## 2026-12-30 · Claude (Account 1) · CL-85 linked-station back-tracking (base `main` `e8d8bf4`)

- `python manage.py test myapp`: **1299 OK**, 8 skipped (local, no network). New `test_linked_backtracking.py`: 8 tests; 5 fail on `main` (4 failures, 1 error), the 3 controls (street walk, missed train, step-free) pass on both.
- `npm test`: 262 pass (no JS change).
- CL-72's check (`docs/cl72-route-quality/check.py` from #278) with its times swapped for **Wed 01:30, Wed 03:30, Sun 02:45, Wed 05:10** (seeds 20261285/20261286, 100 audit + 25 held-out journeys, 2017 timetable, buses off): back-tracking options **3 → 0**; missing 4, extra change 8, dominated 1 unchanged (every missing and extra-change row is a next-door start or end, QA3-11; the dominated one is Nevins St → 149 St-Hostos, a slower 2 beside the 4). 6 of 124 journeys change: 5 better (two $6 options become $3 or go, three changes move to the first shared station), 1 leaves earlier (below).
- CL-72's own daytime sample (Wed 08:15/13:00/23:40, Sat 17:45): 1 of 125 journeys changes, WTC → 33 St's slow third option takes the B instead of the M for the same ride. Same times, fares and walks.
- With #292 (incl. #285) and #295 merged in locally: no conflict in `router.py`; `test_linked_backtracking` + `test_journey_matrix` 34 OK.
- `manage.py check_journeys` (all 2,150): timed **0 wrong**, 15 step-free refused; typical 0 wrong, 5 refused. Same as `main`. CI at `d7c68ca`: Tests, Journeys and Browser green.
- Not run here: any phone, production.
## 2026-12-30 · Account 1 · CL-75 delta: the same boat keeps the one-fare way (Codex on #292, 8208147217, case 1058)

- New `SameSailingTests` (the one-fare label boards when both catch the same boat; the walk still boards an earlier one) and the rider test for
  case 1058 (370 Whitlock Av → 513, Sat 21:39, 6 and 4 suspended). Both new same-boat tests fail at `5fe04f4` ($6 via 138 St) and pass here ($3 via the R).
- `python manage.py test myapp`: **1311 OK** (8 skipped). `npm test`: **262 pass**. `check_journeys --timed --every 5`: **430, 0 wrong**.
- Matrix before/after (seed 0, "before" = ferry not free): 680 Staten Island cases, first arrival **earlier in 31**, later in 0, 0 newly wrong;
  **same arrival but dearer: 0**. Cheapest fare lost: 3, all LaGuardia → Staten Island by a Queens bus, 30 min sooner and $6 by transfers (BUG-105);
  with #281's fares one of them is $6 on both sides. 147 other cases: 0 changed.

## 2026-12-30 · Account 1 · CL-75 revision for Codex's review on #292 (a train in first but ready later cost the boat)

- New `ArrivesFirstReadyLaterTests` (Codex's fixture, both `street_walks` modes): the paid 1 in at 10:29:00 (ready 10:32:00) and at 10:29:30 (equal)
  no longer push the trip to the 11:00 boat. **4 of the 8 subtests fail on `c6f16fc`** and pass now; the 10:30:30 and ready-first cases pass on both.
- `python manage.py test myapp`: **1308 OK** (8 skipped). `npm test`: **262 pass**.
- `check_journeys --timed --every 5` (`PYTHONHASHSEED=0`): **430 journeys, 0 wrong**, 0 step-free refused.
- 318 Staten Island trips (to and from 160 random stations in the other four boroughs, the four CL-72 times, 2017 timetable, buses off):
  every option identical to `c6f16fc`. The fix only changes ties and near-ties at Whitehall, which this sample doesn't hit.

## 2026-12-30 · Account 1 · CL-75 / BUG-99 (walk to the Staten Island Ferry untolled), on #285 `5aebe11` (main `e8d8bf4` + BUG-104)

- `python manage.py test myapp`: **1304 OK** (8 skipped, as on `main`). New `test_ferry_walk_toll.py`: 11 tests. Without the router change, the two
  synthetic "catches the earlier boat" tests and the three rider trips (Bronx Park East → Stapleton, Parsons Blvd → Jefferson Av,
  21 St-Queensbridge → Huguenot) fail; the toll guards (a paid line at the same stop, a boat that charges a fare, a one-fare search) pass either way.
- `npm test`: **262 pass**, 0 fail.
- `check_journeys --timed --every 5` (seed 0): **430 journeys, 0 wrong**, 0 step-free refused.
- Before/after on the 2,150-journey matrix (offline, seed 0; "before" = same code with the ferry not marked free): **680 Staten Island cases**:
  first arrival earlier in **32** (up to 30 min, one boat), later in 0, no answer lost, 0 newly wrong. **147 other cases** (every 10th): 0 changed.
- Of the 680, 2 (LaGuardia → Staten Island, a Queens bus first) now show only a $6 trip 30 min sooner, where a $3 M60 trip 30 min later
  had been shown. That $6 comes from transfers, not a walk out of the system, so the one-fare rule doesn't keep the $3 one: BUG-105's rule, not changed here.
- Not run: Browser tests (CI runs them), the typical-times planner (doesn't use `router.raptor`; CL-72 found no toll problem there), any phone, production.

## 2026-12-30 (08:05 UTC) · Claude (Account 1) · CL-82 revision for Codex (8214404378)

- New `test_a_street_reentry_never_gives_way_to_a_dearer_trip` (depart and arrive-by): fails without the fix.
- `python manage.py test myapp`: **1312 run, OK** (8 skipped).
- `compare_leads.py`, all 2,150 matrix cases: the same 11 leads change, output byte-identical to the first run.

## 2026-12-30 (07:05 UTC) · Claude (Account 1) · CL-82 dearer lead (base #289 `b276b9d`)

- `python manage.py test myapp`: **1311 run, OK** (8 skipped).
- New `test_dearer_lead.py`: 9 tests. The 2 matrix tests (4 Av → Bellerose, Canarsie → 190 St) fail without the
  `planner.py` change; the 7 unit tests need `_cheaper_lead`.
- `npm test`: **262 pass** (no front-end change).
- `check_journeys --every 5`: timed 430, 0 wrong; typical 430, 0 wrong.
- `docs/cl82-dearer-lead/compare_leads.py`, all 2,150 matrix cases: lead changed in 11 (all SIR/ferry $6 → $3).
- Not run: Browser tests (CI), any phone, production.
## 2026-12-30 · Claude (Account 1) · CL-79 lead rule (ChatGPT/Codex 8218886225) on `main` `15aada2`

Django `manage.py test myapp`: 1,331 OK (8 skipped). `test_next_door_start`: 26 OK; the 5 new tests (`OwnStationLeadTests` 299/300 s boundary, equal arrival, fare guard; `DeKalbToJacksonTests`) fail without the change. With #286 merged locally, #286's DeKalb pin passes; its case 1652 pin still changes (A > 2 from Canal St, $3, 69.5 min, beats both old twins at 77.5): to be updated here once #286 is on `main`.

## 2026-12-30 · Claude (Account 1) · CL-84 shuttle rounds on `main` `e8d8bf4`

Django `manage.py test myapp`: 1,295 OK (8 skipped). `npm test`: 262 pass. New `LongShuttleTripTests` (4): the 6-ride and past-five-rides tests fail without the fix. CL-83's check (#297) on this branch: shuttle variant "through closure" 4 -> 0 journeys; closed variant unchanged in code path (its few row differences are BUG-104's run-to-run tie-breaks, fixed by #285). Not run: Browser tests (CI), check_journeys (CI Journeys workflow), live data, phones.
## 2026-12-29 · CX-53 · f6e69a6

On 31 December the offline repeat.py checks passed again on d645885 (240 tests, zero skips, 15.222 s). The PostgreSQL measurements below remain the original f6e69a6 results.

All 240 cache and worker checks passed. The same PostgreSQL session recovered after 20 slow reads and 20 deliberate cancellations. [Reproduce locally](cx53/README.md). No production traffic or full application suite in this focused replay.

## 2026-12-29 · Account 1 · CL-77 / BUG-100 (base `main` `f6e69a6`; after Codex's review 8195113214)

Offline, 2017 test timetable, `PYTHONHASHSEED=0`, sockets blocked for the scripts.
- `python manage.py test myapp`: 1239 OK (8 skipped). New `test_dearer_twins.py`: 15 tests; the journey tests fail on
  `main` (case 280, the BUG-100 examples), and the 763/1519 and one-option tests fail on the first head `7600609`.
- `npm test`: 239 pass.
- `check_journeys`: timed 2,150, 0 wrong, 13 step-free refused; typical 2,150, 0 wrong, 3 refused. Same as `main`.
- `twins_classify.py` (#283) on its 46 cases: 43 pairs → 25; the 17 trade-offs identical; 763, 1339, 1439, 1519 kept.
- `docs/cl77-dearer-twins/count_drops.py`: 27 of 2,150 journeys lose one option each, each with one kept option no
  worse in every way.
- Rebaselined after #285 on `1ca687a` (offline, seed 0): 27 journeys, 28 options dropped (1247 drops both $6
  versions); each still with one kept option no worse in every way. `test_dearer_twins`: 15 OK.

## 2026-12-30 · Claude (Account 1) · CL-83 route quality during planned work on #294's base (`e8d8bf4` + docs)

`docs/cl83-planned-closures/check.py`: CL-72's 125 seeded journeys, each with a seeded suspension of 2-5 stations on its quickest trip's line (22 lines), planned twice (no shuttle, shuttle buses); 2017 timetable, buses off, offline, ~3.5 min. Closed: 206 options, 0 through the closure while the 4-ride search finds another way (32 only-way), 0 no trip, own-station missing 1 (BUG-99, fixed on #292). Shuttle: 212 options, 4 through the closure where the shuttle way needs 6 rides (BUG-108), 0 shuttle-slower. Missing/extra change/dominated rates as CL-72. Not run: Django and npm suites (docs only, no app code; CI runs them), Browser tests, buses, live data, phones.

## 2026-12-30 · Claude (Account 1) · CL-80 arrive-by and step-free route quality on `e8d8bf4` and the integration queue

`docs/cl80-arrive-by-step-free/check.py`: CL-72's 125 seeded journeys plus 25 after-midnight ones, 2017 timetable, buses off, offline, ~4.5 min a run. Arrive-by (150 journeys), step-free (125) and step-free with one elevator out (110 with a station to block). Run on `main` `e8d8bf4` and on a local merge of the queue (#266, #285, #288, #290, #289, #286, #292, #293). **0 late arrive-by options, 0 step-free options through a station that isn't step-free, 0 through the outage station**, 0 quicker step-free trips missed from the rider's own station. Arrive-by: from the rider's own station 5 + 1 journeys miss a fewer-change trip and 13 + 1 + 3 options are dominated (queue), filed as BUG-107. Reference self-check: forward scan equals CL-72's on 30 journeys; 96/96 reverse departures verified forward (on time, and not on time 2 min later). Django and npm suites: see the PR. Not run: Browser tests (docs only), live data, phones.

## 2026-12-29 · Claude (Account 1) · CL-72 route quality on `f6e69a6`

`docs/cl72-route-quality/check.py`: 125 seeded journeys (100 audit + 25 held-out), 198 options shown, 2017 timetable, buses off, 50 s. Audit: 140 options without a finding, 2 dominated, 18 extra changes and 8 of 9 missing trips all via a station next door, 1 missing trip from the rider's own station (BUG-99), 1 long walk. Held-out: 35 without a finding, 1 dominated, 3 extra changes and 2 missing, all next door. Docs-only branch: `manage.py test myapp` 1224 OK (8 skipped); `npm test` 239/239.

## 2026-12-30 · Muse · Search stack #228 + #250 + QA3-19 integrated (local, pre-review; refreshed 2026-12-31 onto main `552e83e`, code unchanged)

- Repository code ran only in Bubblewrap isolation (disposable copy, private home, cleared environment
  with dummy credentials, temporary SQLite, `--unshare-all`: network unreachable and DNS failing when
  probed, providers mocked at `geocode.search`/fetch seams, real bundled station catalogue). No Django
  in this environment, so Python tests ran against a harness-only minimal Django stub -- **CI on the
  exact head is the real Django gate**. Socket/DNS attempts during the test run: 0.
- Joint search fixtures (Codex request, #228 8223555812): `test_geocode_providers` (29) +
  `test_geocode_search_fixes` (20) + `test_geocode_address_guard` (6, new) = **55 passed, 0 failed**.
  JS: `place-search.test.mjs` 9 passed; `place-search-keyboard.test.mjs` and
  `place-search-outage.test.mjs` could not run locally (`linkedom` not installed, no network install) --
  CI gate. `place-search.js` is byte-identical to #228 `f72c9c6` (degraded no-auto-pick unchanged).
- Matched 34-case mocked probe, same inputs on #250 `866ba33`, QA3-19 as proposed, and the integrated
  tree: house-address false positives 12/12 -> 0/12 -> 0/12 (down = 503, empty = 200, quick and full);
  "Union Sq 14 St" first answer 14 St -> 14 St-Union Sq; numbered stations (14 St-Union Sq,
  161 St-Yankee Stadium, 23 St) still answer with providers down; "1501 Broadway" found in 1 lookup
  (was 2, including a spurious "15-01 Broadway"); "3710"/"37 10 Ditmars Blvd" found via the hyphen retry
  in quick **and** full search (QA3-19 as proposed returned 200 [] in full -- Codex 8223548960, fixed
  here); a malformed-payload (`TypeError`) hyphen retry returns 200 [] instead of raising.
- Not run: full Django suite, Browser tests, live providers, production. Nothing merged or deployed.

## 2026-12-29 · Account 1 · CL-76 / BUG-104 (deterministic RAPTOR ties), on `main` `f6e69a6`

- `python manage.py test myapp`: **1226 OK** (8 skipped, as on `main`). `npm test`: **239 pass**.
- New `myapp/test_raptor_tie_order.py` (2 tests, each runs a 4-route network in 12 fresh interpreters, one per hash seed):
  both **fail without the fix** (2 answers each); without only the walk-order line, the walk test fails.
- Journey-matrix fingerprints (first 252 of 2,150 cases, timed planner, offline, 2017 test timetable): on the safety
  candidate `e0cc6f4` without the fix, seeds 0 and 1 answer **2 cases differently** (3 and 65). With the fix on `main`,
  **0 differ**. Case 1247 under 8 seeds: 2 distinct answers before, 1 after.
- Speed: 120 matrix cases, seed 0, one run each, same machine: 41.3 s with the fix, 40.6 s without (within noise).
- Not run here: the full 2,150-case `check_journeys` (CI's Journeys job runs it on the PR).
## 2026-12-29 · Claude (Account 1) · CL-71 linked-complex starts (base `release/safety-candidate` `e0cc6f4`)

- `python manage.py test myapp`: **1290 OK**, 8 skipped (local, no network). New `test_linked_complex_starts.py`: 10 tests; 7
  fail on the base (3 errors, 4 failures; the zero-stop and step-free guards pass on both).
- `check_journeys --every 5`: timed 430 journeys, 0 wrong; typical 430, 0 wrong.
- #282's `docs/cl71-linked-complexes/check.py`, 121 seeded pairs, 2017 test timetable, Wed 10:00: over 2 min later than
  through the passage **19 → 4** with its flat 3-min passage, **19 → 0** with the planner's own passage times (`tr._graph`); 0 zero-stop rides.
- Not run: Browser tests (CI runs them), any phone, production.
## 2026-12-30 · Claude (Account 1) · CL-79 next-door start (base `main` `e8d8bf4`)

- `python manage.py test myapp`: **1,312 run, OK** at the review fix (1,310 before), 8 skipped (local, no network, serial: `--parallel 4` hid a failure behind a pickling error). New `test_next_door_start.py`: 19 tests; **on `main` 3 planner tests fail and all 13 rule tests error** (no `_next_door_choice`); the other 3 are guards that hold on both. #241's `test_qa3_next_door_station.py` (Account 3): 2 fail on `main`, 2 pass here. `test_shuttles`: one assertion updated (a quicker $3 trip from 42 St-Bryant Pk now leads; the $6 trip is still offered).
- `npm test`: **262 pass**, 0 fail.
- `check_journeys --timed --every 5`: **430 journeys, 0 wrong**, 0 step-free refusals.
- CL-72's route-quality check (#278's `check.py`, 2017 timetable, seeded), `main` → this branch: audit missing quicker trips **9 → 6**, held-out **2 → 1**; dominated 2 → 2 and 1 → 1; extra-change findings 18 and 3, unchanged (the trips from the rider's own station are kept on purpose). Changed: Penn → Parkside Av (Q from Herald Sq, 30 vs 46 min), DeKalb Av → Jackson Av (2 from Nevins St, one ride), WTC → 33 St (6 from Brooklyn Bridge, one ride, $3), 96 St (Q) → Grand Central (6 from 96 St, one ride, $3). Gun Hill Rd gains a tied 2 > 7 (BUG-104 order). Time over 125 journeys (planner plus the check's own search): 42 → 44 s.
- **With the queue** (#285, #288, #290, #289, #286 merged locally on `e8d8bf4`, then this): code merges cleanly, docs conflicts only; 1,354 tests, **2 expected failures in #286's `test_dearer_twins`**, both pins of the old answer: DeKalb Av → Jackson Av now leads with the 2 from Nevins St (one ride, same arrival) instead of Q > 2, and case 1652's first two fares are $3, $3 (the R from Canal St, one ride fewer) with the $6 short walk still offered. Whichever lands second updates them.
- **Review fix (Codex on #293, 8209324101):** `_nearby_starts` only starts a street walk from a station the rider is already at (no walk to it), never from a complex member #288 adds through the passage. 2 new tests (1 fails without the fix). Codex's case with #288 applied (466 → 43, Wed 08:00, 350 m limit): leads with 7 → Q in 33 min, as each PR alone, instead of the wrong 3-min street walk.
## 2026-12-30 · Claude (Account 1) · CL-81 arrive-by leave-late (base #290 `f33832b`)

- Revision after Codex's review (8213196324): `leave_by` keeps the trip as it was unless its first train leaves later. `python manage.py test myapp`: **1310 OK** (8 skipped); the new regression (A once at 10:00, B at 10:20/10:30/10:40, 10:50 deadline) fails without it. `npm test`: 262 pass.

- `python manage.py test myapp`: **1309 OK**, 8 skipped (no network). New `test_arrive_by_leave_late.py`: 12 tests; 9 fail on the base without the change (7 errors: the new functions; 2 failures: Penn -> Parkside Q at 17:05:36, Gun Hill Rd -> Queensboro Plaza with no 2-ride option). The same-first-line dominance and step-free tests pass on both (guards).
- `npm test`: 262 pass (no front-end change).
- CL-80's check (#294) on this head against the base, arrive-by, from the rider's own station: missing fewer-change trips 9 -> 6 audit (the rest are Staten Island Ferry cases, BUG-99/#292, and 39 Av -> Allerton Av, now offered 2 rides 5 min earlier than the latest), 1 -> 0 held-out; 0 late. "Dominated" 12 -> 14: more options shown; all are a different first line kept as the backup, or the same last train. Step-free and outage results unchanged (0 not step-free, 0 through the outage).
- Cost, 150 arrive-by journeys, unlimited budget: 2,009 -> 2,032 RAPTOR searches (+1.1%), CPU 123.8 -> 124.4 s.
- Not run: Browser tests (CI), live data, phones.

## 2026-12-29 · Claude (Account 1) · CL-78 arrive-by search reuse (base `release/safety-candidate` `e0cc6f4`)

- `python manage.py test myapp`: **1286 OK**, 8 skipped (local, no network). New `test_arrive_by_reuse.py`: 6 tests; 5 fail on the base without the change (4 errors, 1 failure with 12 sub-test failures). The sixth (no reuse across requests) is a guard that passes either way.
- `npm test`: 262 pass, 0 fail.
- `check_journeys --every 5`: timed 430 journeys, 0 wrong; typical times 430, 0 wrong.
- Matrix probe (every 2nd arrive-by case of the journey matrix, 155 requests, offline, `PYTHONHASHSEED=0`, no search budget): **all 155 answers byte-identical** to the base; RAPTOR calls 2,477 → 2,095 (−15%); total planner time 173.0 s → 130.3 s (−25%, local CPU, shared machine). Median ms: arrive_by 1,703 → 1,081, step-free arrive-by 1,321 → 931, arrive_by_more 365 → 362, weekend 374 → 351.
## 2026-12-29 (19:05 UTC) · Claude (Account 1) · CL-73 second pass (base `release/safety-candidate` `e0cc6f4`)

- `python manage.py test myapp`: **1291 run, OK** (8 skipped). The Bellerose failure below is fixed.
- New `OneFareBackupLineTests`: 2 tests, both fail without the `_choose` slot change.
- `npm test`: **262 pass**.
- `compare.py` (110 journeys, 4 variants): table in `docs/cl73-bus-stops/AFTER.md`. Earliest $3 trip later or lost: 0 in every variant.
- Not run: Browser tests (CI), any phone, production.

## 2026-12-29 · Claude (Account 1) · CL-73 route-aware bus stops (base `release/safety-candidate` `e0cc6f4`)

- New `test_route_aware_bus_stops.py`: 9 tests, all 9 fail on the base (7 errors: no `_end_stops`; 2 trip failures).
- `docs/cl73-bus-stops/compare.py`, 110 seeded journeys: 14 earlier by over 1 min, 0 later, 0 lost their only option;
  median / p90 s per plan 0.57 / 0.88 before, 0.55 / 0.95 after.
- `python manage.py test myapp`: 1289 run, **1 failure**: `test_nav.BusTripTests.test_bus_legs_look_like_subway_legs`. Clark St → Bellerose at 17:00: the Q110 (a stop of it is now within 900 m of Bellerose) opens a 5-ride trip, A → Z → Q110 one stop → E two stops → Q43, 5 min sooner (18:26) for $6, which leads; the $3 A → Z → Q43 at 18:31 is no longer shown. That is why the PR is a draft.

## 2026-12-29 · Claude (Account 1) · CL-70 JFK access (base #270 `b2ec622`)

- `python manage.py test myapp`: **1262 OK**, 8 skipped (local, no network). New `test_jfk_access.py`: 16 tests; 14 of them fail on the base without the change (7 failures, 7 errors).
- `npm test`: **243 pass** (new `airtrain-only.test.mjs`: 2, a front-end contract for an option with no ride leg).
- JFK journeys in the matrix (all 80 `airport_jfk_to`/`airport_jfk_from` cases, both planners, through `_airtrain_note` as `/api/trip/` does): every case has an option, **0 street walks longer than 400 m to or from the terminal area** (2 timed cases on the first draft, at points east of the old box edge, are why the box now ends at -73.770), and 0 `journey_checks.problems_with` findings.
- `check_journeys --every 10`: see the CL-70 PR for the final numbers (the first draft gave 215 timed and 215 typical, 0 wrong).
- Offline replay, 2017 test timetable, Wed 12 Jul 2017 10:00, T1/T4/T5/T7/T8 ↔ Penn (318) both ways: before, T4/T5 → Penn walked 13-19 min to "Eastern Rd/Building 77" for the Q6, and Penn → T4 ended with an 8-min walk from the Q3's Terminal 8 stop. After, every option starts or ends with the AirTrain step (15 min planned, not timed) or, at T8 only, the Q3 at its own stop. T4 → Penn: LIRR via Jamaica 37 min, E via Sutphin 55 min.
- Not run: Browser tests (CI runs them), any phone, production.
## 2026-12-29 · Claude (Account 1) · CL-74 fare audit (base `main` `f6e69a6`)

- `python manage.py test myapp`: **1229 OK**, 8 skipped (local, no network).
- New `test_fare_audit.py`: 67 table rows (57 OMNY, 10 own-ticket) plus 2 BUG-102 tests. Each row cites its official rule (`docs/fare-rules.md`). Without the `fares.py` change, 4 rows and both tests fail: the SIR at St George → ferry → the 4 at Bowling Green, the 1 at South Ferry, the 2 at Wall St, and from Tompkinsville.
- `test_si_ferry_fare.test_a_fare_paid_on_the_sir_itself…`: the expectation changes from $6 to $3. It had pinned the old behaviour as "left as it was", not as a rule. Tariff Section VI gives $3.
- `check_journeys --every 10`: timed 215, 0 wrong; typical 215, 0 wrong.
- Replay, 2017 test timetable, Wed 10:00: New Dorp → Midtown East on SIR + ferry + 4 is now $3, was $6. The S76 option was already $3.
- Not run: Browser tests (CI runs them).

## 2026-12-28 · CX-51 · 3d85fd9 against 51b14fd

Both new regression tests errored before the fix and passed after it. All 9 tests in test_feed_start_failure, test_arrival_refresh and test_arrival_freshness passed. During a blocked mock download 32 reads across 8 workers returned the old snapshot before release. Only one download ran. npm test passed 235/235.

Django myapp suite on SQLite with network connections blocked ran 1,192 tests in 266.49 s, 8 skipped by suite guards (including PostgreSQL-only checks), no reported failures. The existing phase2 FeedCacheTests empty-byte fixture logged six worker exceptions despite passing its call-count assertion, also reproduced on unmodified 51b14fd. Outside the handed-off files.

Offline comparison with DNS and socket connects blocked (zero attempts). For 100 distinct feed keys, seed a snapshot at t=100, force Thread.start to raise RuntimeError at t=131, then allow one normal retry at t=132 with mocked fetch and parse. Before the fix, zero recovered and 100 reservations remained. Afterward all 100 recovered with one fetch each and no reservations left. Local retry p50/p95 was 0.16/0.48 ms including thread scheduling, excluding network and parsing. No successful baseline latency exists.

## 2026-12-27 · CX-Compare on 9bc05aa

228 JavaScript tests and 86 focused Django tests passed (bus feeder choice, feed, nav, comparison). Chromium mobile emulation passed two mocked flows, timed and typical, selecting the second option and returning to all routes. Full browser and Django suites are pending CI. Local Python dependencies used available compatible versions. No real phone or live bus verification.
## 2027-01-01 · Codex · CX-52 step-free arrival checks

15/15 harness tests passed. Ran the two affected cases for three passes at each retry limit on the e9af96b app with the July 2017 fixture, live data off and network blocked. At three retries all six outputs matched the #341 option digests. At two retries only 730 failed in each pass. At one retry both failed in each pass. All 18 outcomes matched expectations. Limits were patched in memory for the experiment. The other 298 journeys were outside this focused run.

## 2027-01-01 · Codex · CX-52 follow-up (#341)

11/11 harness tests passed. The first 900-request run rejected case 796 three times because the replay omitted the matrix's no-walkable-station rule. The corrected run passed 900/900 with identical outputs to the original run and nine expected refusals. [Measurements and probe comparison](cx52/JANUARY.md) cover both app revisions. No skipped samples or production checks.

## 2026-12-29 · CX-52 · f6e69a6

Three passes of 300 journeys had matching option digests and no checker failures. Two step-free cases per pass returned no answer. Six replay tests passed. [Reproduce locally](cx52/README.md). No production traffic or full application suite in this focused replay.

## 2026-12-28 · Account 2 · e2e station-board fixture (base `10651cd`)

Local gunicorn (DJANGO_DEBUG=0) with no route to the MTA's feeds at all (the sandbox refuses `api-endpoint.mta.info`), so the
live board would have been "unavailable". Only the two board scenarios ran, Chromium: `station-board` passed (6 rows,
"1 Van Cortlandt Park-242 St 2 min"), `station-board-unavailable` passed ("Live train times aren't available right now.
Try again", one Retry button, no rows). WebKit isn't installed here; CI's Browser job runs both engines on the PR head.
Before the fix, CI Browser failed `station-board` in both engines on #253, #221, #172 and #247 while `nyct%2Fgtfs` was
2,293–5,305 s old (runs 52246709201, 52251817676, 52245931663, 52253071633).

## 2026-12-27 · CX-06 · a4f9415 base

On 1e5f222, all six disposable PostgreSQL 16.2 checks passed, including inner savepoint rollback and successful outer commit. SQLite passed four with two PostgreSQL skips. Two separate processes shared a private cluster. After the writer committed, the reader with controlled monotonic time still returned the initial rows at cache ages 0, 19.999 and 20 seconds, then fetched the new rows at 20.001 seconds. This measures local cache eligibility, not a wall-clock guarantee or cross-worker invalidation.

Five PostgreSQL checks now pass including overlapping writer transactions committing in reverse start order, fresh DB comparison and rollback. Writes themselves are serialized in this fixture.

Disposable PostgreSQL 16.2 went from one of four to four of four alert consistency checks passing. Warm repeat used zero queries. SQLite focused checks passed 19 with two skips. JS unchanged, 226 passed on base. Full suite left to CI.


## 2026-12-27 · CX-05 · a4f9415 base

On 1e5f222, 15 focused tests passed. A new generation read completed independently while the old read was blocked. All 80 distinct failed windows released their entries. Summary and analytics preserved the shared list. Summary still makes one separate oldest-snapshot query.

Failed leader case counted four loader calls including the other window, waiter fallback and successful retry. Repeat hit made no call. Timeout recovery also verified with one SQL read then zero.

Eight synchronized PostgreSQL 16.2 readers over 2,016 snapshots and 25 routes went from eight SELECTs and eight lists to one SELECT and one list in all three cold bursts. Warm bursts retained zero SELECTs. All results agreed. Twelve focused SQLite tests passed including error release, independent windows and timeout fallback. Coordination is process-local and generation-specific. Waiters add at most two seconds of waiting before independent SQL, which can duplicate work on slow or failed loads. Existing transaction bypass and cache bounds remain.

## 2026-12-28 · CX-50 · Codex

At 8e31483 the three new tests produced four failures including subtests. With the guard, 98 passed across test_arrival_refresh, test_arrival_freshness, test_arrivals_reach, test_live_cancelled, test_rail_cancelled and test_transit. No skips. Local fixtures only.
## 2026-12-26 (04:05 UTC) · CL-60 disruption and backtracking rules for typical times · `claude/cl-60-typical-journeys` · Claude (Account 1)

- Added the timed matrix's rules that `typical_journey_checks` lacked: a suspended line or planned work when another option avoids it (and, when every option rides through the work, plan again without those lines), shuttle buses only where the alert says and across the closed stretch, and no station ridden through twice (one-way stops exempt, and on step-free trips a station that isn't step-free or whose elevator is out).
- Before adding them, ran each over all 2,150 typical answers: suspended line 0, mixed planned work 0, misplaced shuttle 0. 18 journeys ride through planned work in every option; re-planned without the closed line, none has another way (the ends are on that line only), so they're right as shown with the alert. 5 options ride through a station twice, all step-free trips coming back through a station that isn't step-free or is blocked (Jay St → 7 Av on the F, then the G back through Bergen St), so not backtracking.
- `python manage.py check_journeys --typical`: **2,150 journeys, 0 wrong**, 3 step-free refusals as before, 40 s.
- `myapp/test_typical_journeys.py`: 8 new tests (14 in all); with the old `typical_journey_checks.py` 5 fail and 3 error, all pass with the rules.
- `python manage.py test myapp`: 994 OK (4 skipped: network-only). `npm test`: 216 pass, 0 fail.

## 2026-12-26 · CL-60 typical-times planner on the journey matrix (BUG-84) · `claude/cl-60-typical-journeys` · Claude (Account 1)

- New `myapp/typical_journey_checks.py` runs the 2,150 journeys of `journey_checks` through `transit.plan_trip`. On `main` (`13848ab`): **4 wrong**, all a zero-stop ride (Jay St → DeKalb Av step-free; LGA → 74 St; two Woodhaven address pairs). 3 step-free refusals (Staten Island stations with no step-free way).
- With the `_search` fix: `python manage.py check_journeys --typical` **2,150 journeys, 0 wrong**, same 3 refusals, 39 s locally.
- Before/after over all 2,150: 11 journeys' options differ. 3 lose the zero-stop option (one replaces it with a real 20-min M ride). The other 8 are equal-time ties (board one stop along the same line, change at another station of the same trip). The fastest time is the same in all 11.
- Cost: `plan_trip` 15.0 → 18.1 ms median per trip (430 journeys × 3 runs). Real rides need real searching; queuing the new "board" state instead of expanding it inline cost 20.2 ms.
- New `myapp/test_typical_journeys.py` (6 tests): 3 fail on `main`'s `transit.py`, all pass with the fix.
- `python manage.py test myapp`: 986 OK (4 skipped: network-only). `npm test`: 204 pass. `check_journeys --every 8 --timed`: 269 journeys, 0 wrong.

## 2026-12-26 (05:05 UTC run) · CL-62 Bryant Park ↔ Times Sq passage (BUG-86) · `claude/cl-62-bryant-park-times-sq` · Claude (Account 1)

- Reproduced on `main` with the 2017 fixture: Jamaica-179 St → 66 St-Lincoln Center, Wed 10:00, shows F → walk the street → 1 for $6 at 42 St-Bryant Pk.
- New `myapp/test_passages.py` (9 tests: the data, hours, replacing the street walk, a $3 F → 1 through the passage, the $3 and $6 trips on the same lines both shown, closed at 02:30 and after midnight, never step-free). They error on `main` (no `extra_passages`).
- `python manage.py test myapp`: 1,001 OK (4 skipped: network-only), after merging `main` `3d168b2` (#169). `npm test`: 216 pass.
- `python manage.py check_journeys` (2,150 journeys): 0 wrong, the same 13 step-free refusals, 736 s.
- `test_phase2.test_brooklyn_to_midtown_weekday` caught a first version that hid the R (Jay St → Times Sq) behind F + passage; fixed by the second search.
## 2026-12-27 · Muse · MU-07 health-test fixture

Based on `caa7ee4`. Local check was syntax-only (`py_compile`); the Django suite runs in CI
on the PR head, since repository code execution here requires the verified isolated setup.
Expected: `myapp.test_security` passes offline without live feed reads (Codex measured
25.94 s unmocked vs 0.174 s mocked with sockets blocked, PR #3 comment 8111492540).
## 2026-12-27 · Codex · launch checks on a4f9415

- [Cache fixtures](cache-races/README.md) on disposable PostgreSQL 16.2. Two passed, three intentionally exposed unresolved alert consistency failures. No runtime patch.
- Offline reliability, alert impact, alert polish and workload tests with provider access blocked and sync mocked unavailable, 20 passed and one timed workload skipped. Seven history tests passed. All nine workload tests passed separately with NYC_LOCAL_BENCH=1. JavaScript 226 passed after supplying the missing linkedom dependency from an identical lockfile. Full Django and browser suites not repeated locally for this docs-only change.
- CX-48 repeated [the same endpoint mix](backend-workload.md) in a fresh process, eight consumers, three bursts per size. Median queued p95 was 6.966, 84.904 and 818.407 ms at 100, 1,000 and 10,000 inputs. At 10,000, median CPU was 0.856 s and final peak RSS 79,596 KiB versus 0.906 s and 79,980 KiB on the previous candidate. Prior p95 of 867.075 ms falls inside this run’s 762.336–929.376 ms range. No clear regression or demonstrated speedup. In-process synthetic measurements only.

## 2026-12-27 · Codex · CX-48

b7bfd0d · myapp.test_backend_workload passed 8 with 1 opt-in skip, then 9 with NYC_LOCAL_BENCH=1. Baseline 987f4dd passed 6 with the same flag. [Results and limits](backend-workload.md#cx-48--queue-memory-on-python-312). No full suite rerun for benchmark-only changes.

## 2026-12-27 · Muse · R19 provider-outage tests

Based on main `773d24d` (claim `b296aa7`). Repository code ran only in Bubblewrap isolation
(disposable copy, private home, cleared environment, network namespace blocked and verified,
no workspace visible; providers mocked, no live calls). Python: 29 new tests in
`myapp.test_geocode_providers` passed against a harness-only minimal Django stub (no Django
in this environment), so the real Django suite still needs CI on the PR head. JavaScript:
28 tests passed — 9 new in `place-search-outage.test.mjs` plus the existing
`place-search.test.mjs` and `place-search-keyboard.test.mjs` (linkedom from the existing
lockfile copy; harness-only stubs for `shell.js`/`walk.js`, which only `nearby.js` imports).
Full Django/JS suites and Browser tests not run locally; CI on the PR head is the gate.

## 2026-12-27 · Codex · CX-47

baae79c · python docs/station-wire/check.py passed all five requests. A temporary copy using 8cd3d06 station code failed on the invalid 304 Content-Length as expected. [Measurements](station-wire/README.md). Isolated tooling only, no full suite rerun.

## 2026-12-27 · Codex · CX-36 header correction

882973a · 19 Django validator, catalog and map tests passed. Seven security tests passed separately with feed reads mocked offline. Identity and gzip 304s now omit length while 200 lengths match their bodies. [Paired measurements](station-validators.md#isolated-comparison). No full suite or proxy test.

## 2026-12-27 · Codex · CX-36 concurrent validators

396de5a · 19 Django validator, catalog and map payload tests passed. The concurrent test failed on e209b28 (two hashes). [21 paired batches](station-validators.md#concurrent-validator-construction) used 49 vs 21 hashes. Separate 304 header probe still failed for identity and gzip. No full suite rerun.

## 2026-12-27 · Codex · CX-46

51941fa · python docs/push-retry/overlap.py reproduced both expected distributions. Sequential and synchronized jobs made 8 and 16 mock acceptances respectively for eight devices. Nested and final checks sent nothing. [Limits](push-retry/README.md). No runtime changes or full suite rerun.

## 2026-12-26 · Codex · CX-36 service worker

[Both Chromium fixture checks](station-validators.md#installed-service-worker-comparison) passed on 9f5696d and a772d51. Installation, revalidation, replacement and a marked 503 fallback checked. Header hold remains. No runtime changes or full suite rerun.

## 2026-12-26 · Codex · CX-45

At 7464023 both python docs/push-retry/replay.py and its --before-save variant passed four phases each. The latter explicitly reproduces one repeated acceptance (1,004 vs 1,003 across 1,003 devices). [Method](push-retry/README.md). Mock provider, SQLite and controlled exception only. No runtime change or full suite rerun.

## 2026-12-26 · Codex · CX-44

At e95e6ca, python docs/push-retry/replay.py passed all four phases on temporary SQLite. Pending devices fell from 500 to 250 to zero and remained at zero. The no-save negative control failed as intended. [Results](push-retry/README.md). No runtime changes or full suite rerun.

## 2026-12-26 · Codex · CX-43

10aa14a on 321ea84 · python docs/sparse-history/replay.py passed five controls and ten line/network comparisons. Separate --require-parity failed 2 of 5 pairs (35 and 120 minutes). [Reproduction](sparse-history/README.md). In-memory SQLite only. Application unchanged, no full suite rerun.

## 2026-12-26 · Codex · CX-42

9f0964e on 1f48c7c · python docs/history-contract/replay.py passed all three ranges, 15 cold/warm pairs (2/1 SQL reads), empty history and spring transition. Separate --fold case failed as expected on the November hourly split. [Measurements and commands](history-contract/README.md). Offline tooling only, no application changes or full suite rerun.

## 2026-12-26 · Codex · CX-41 / R16

Three fresh PostgreSQL 16.2 runs of bdeb68d passed all three waves with eight sessions each. Counter 18 each time. Two temporary negative controls failed as expected. [Results and limits](consistency-drill/README.md). Standalone tool tested directly, no application suite rerun.

## 2026-12-26 · Codex · CX-40 / R15

At 8d1d38b five standalone triage tests passed. Two offline size runs agreed on all reported measures. The largest exits response was 2,043 bytes across 493 IDs. The four-option fixture was 20,458 bytes. [Results and limits](endpoint-triage/README.md#cx-40--response-sizes-and-bounds). No application changes or full suite rerun for this standalone tool.

## 2026-12-26 · Codex · CX-39 / R18

At 82a3fcc all four comparison tests passed. Forward #140 and docs-only comparison exited 0. Reversing #140 exited 1 as expected, flagging map p50 and p95 only. All 6,000 measured view reads matched within their comparisons and used zero SQL. [Measurements and limits](endpoint-triage/README.md). Standalone tooling only, no additional full suite run.

## 2026-12-26 · Codex · CX-36 station validators

- All three new tests failed with missing ETag before the patch. Nine validator and catalog tests passed after. Django myapp at code 0b77294 ran 1,027 tests, 1,021 passed and 6 opt-in or PostgreSQL skips. npm test 216 passed. Subsequent #185 integration changed docs only.
- [Paired CPU, bytes and browser replay](station-validators.md) show a gzip match saved 12,870 median body bytes. Local Chromium HTTP/1.1 verified 200/304/200 and old/old/new JSON.
- **Hold**. An extra isolated client assertion for absence of Content-Length failed in both identity and gzip 304 cases. This check is outside the green suite. Require the shared middleware fix and the assertion in CI before integration.

## 2026-12-26 · Codex · CX-38 / R14

Three Linux runs of docs/snapshot-drill/replay.py at 2b612e0 passed 153 load cycles including 1,530 synthetic timeout/recovery pairs and 153 queued cancellations. Two temporary retention mutations failed as expected. [Measurements and limits](snapshot-drill/README.md). No application files changed. No additional full suite run for the standalone drill.

## 2026-12-26 · Codex · CX-37 PostgreSQL migration drill

Ran docs/migration-drill/replay.py at code dd0d7b7 three times on PostgreSQL 16.2. Nine disposable databases reached the expected leaf. All 18 application index definitions matched. Upgrades preserved 40 and 800 favorites, with 70 and 640 statements respectively. [Timings and limits](migration-drill/README.md). Reverse plan inspected only. No application files changed. No additional Django or npm suite run for the documentation drill.

## 2026-12-26 · CX-20 · Codex · codex/cx-20-query-shapes

- Test code 557e075 based on 13c4940. Django myapp ran 1,023 in 318.921 s, 1,017 passed and 6 skipped (two benchmark opt-ins and four PostgreSQL checks). npm test passed 216/216.
- CX20_POSTGRES=1 ran myapp.test_query_shapes on three fresh socket-only PostgreSQL 16.2 clusters. All three tests passed on each run. Ordered IDs agreed on 186 paired reads, one query per instrumented read. [Results and overhead](query-shapes.md) show timing variability, with no stable overhead estimate or proposed production change.
- No production probes. Verify with CI and opt-in local replay. No deployment needed.

## 2026-12-26 · CX-21 · Codex · codex/cx-21-queue-timing

- 91201a8 before integrating #180. Django myapp 1,009 passed and 5 skipped (two offline benchmarks and three PostgreSQL-only checks). npm test 216 passed. Full suite finished during integration. After integrating 6cb0b95, d3312be passed all 15 BackendBudgets, test_history_cache and test_reliability tests.
- BackendBudgets passed 5/5 separately on SQLite and disposable PostgreSQL 16.2. Injecting an extra lookup per favorite in memory produced the expected two failures (3 and 102 queries against 2). No mutation committed.
- LocalWorkload completed 9 socket-blocked bursts per revision at 16a1b0b and 91201a8. [Measurements and plans](backend-workload.md#cx-21--queue-wait-and-account-read-budgets) include the slowdown, sampling limits and existing user indexes. No production testing.

## 2026-12-26 · MU-02 stage 2 search benchmark 519 → 769 · `muse/mu-02-search-benchmark-stage2` · Muse

- Offline verification of stage 1's 258 medium-confidence candidates (no live provider queries): 224 verified, 26 kept with corrected anchors/keys, 8 dropped (unverifiable/doubtful branches). 250 cases appended; suite is 769 cases, 231 short of the 1,000 target.
- Isolated validation (sandboxed, no network, disposable copy): all 769 cases well-formed and unique, coordinates inside the NYC bounds the gate test asserts, negative cases carry empty key/null coordinates, and `select_cases` samples of 26/50/60/100/150 each cover every group. `myapp/test_search_gate.py` count floor raised 519 → 769.
- Codex review fixes at the next head: per-case 0.25 km radius on numeric-key station cases (wrong-line stop fixture: 96 St on the 6 fails, on the Q passes), Penn Station anchors unswapped, Valley Stream negative replaced with Albany (outside the NYC rectangle). Matcher fixture tests added to `test_search_gate.py`; offline re-validation of the cases file and matcher mirror in the sandbox, Django suite to CI.
- Not run: the full live search suite (769 queries against free providers; weekly/pre-release off-peak only) and the Django suite locally (no full checkout in this session) — both left to CI / the next scheduled suite run. Business/chain/landmark anchors are known-location checks within ~1.5 km, not gazetteer-verified; dead branches will show as gate misses.

## 2026-12-26 · CL-61 one fare via the SIR and the Staten Island Ferry (BUG-85) · `claude/cl-61-si-ferry-transfer` · Claude (Account 1)

- Reproduced on `main` (`13848ab`): `fares.trip_fare` for S78 → SIR Great Kills–St George → ferry → walk South Ferry–Bowling Green → 4 gives $6.00 (`second_fare`). The reverse (4 → walk → ferry → SIR from St George → S78) also gives $6.00.
- New `myapp/test_si_ferry_fare.py` (14 tests): 6 fail and 2 error on `main`'s `fares.py`, all pass with the change. They cover both directions, the M15, a station and a bus the appendix doesn't list, the G's Fulton St in Brooklyn, more than two hours, a fare paid on the SIR itself (unchanged), an SIM express bus first, a ride in between, and getting off at Tompkinsville.
- Planner check (`transit.plan_trip`, buses on, Wed 30 Dec 08:00, two Staten Island places ↔ Bowling Green and South Ferry): the same fares before and after. None of those trips rides on past the ferry terminal.
- `python manage.py test myapp`: 994 OK (4 skipped: network-only). `npm test`: 204 pass.
- Muse's review of `2f0bdf2` (Appendix IV, p. 27): the Staten Island-bound free bus is now only the listed routes (S51/81, S53/93, S54, S55, S56, S57, S59, S74/84, S76/86, S78, S79-SBS, S89), and the Manhattan-bound SIR must be boarded between Tottenville and Stapleton (not St George or Tompkinsville). 3 new tests, 2 of which fail on `2f0bdf2`'s `fares.py`: Tompkinsville boarding, and listed versus unlisted (S44) buses. The third covers the third ride after the corridor M15 (a second fare), which Muse traced. `test_si_ferry_fare` 17 OK. `python manage.py test myapp`: 998 OK (4 skipped). `npm test`: 216 pass (with `main`'s #167).

## 2026-12-26 (02:30 UTC) · CL-59 one more goal case · `claude/cl-59-final-walk-from-station` · Claude (Account 1)

- New `test_after_a_ride_kept_only_as_a_goal_a_passage_inside_still_counts`: a street walk reaches a non-goal station A first (round 1), and a ride reaches A in round 2 with a passage inside to the goal platform B. It fails at `efa9f98` (no journey) and passes with `feeds_goal`. `test_final_walk`: 12 OK. `python manage.py test myapp`: 973 OK (4 skipped: network-only).

## 2026-12-26 · CL-59 the last walk starts where the last ride leaves you (BUG-83) · `claude/cl-59-final-walk-from-station` · Claude (Account 1)

- Found with ChatGPT's P1-12 time-arithmetic checks, run over every 5th matrix journey (430) on `main` `a857eb2`, with the bus schedule loaded: 18 options' legs didn't join (the last walk started at a bus stop the trip never reached) and 15 arrived minutes after their last ride and walk. Nothing else failed: ride times match their stops, and walks between rides fit their gaps.
- New `myapp/test_final_walk.py` (9 tests): with `main`'s `router.py` and `planner.py`, 5 fail (the 3 trip tests and 2 RAPTOR tests); all pass with the change.
- `python manage.py test myapp`: 963 OK (4 skipped: network-only). `npm test`: 194 pass, 0 fail.
- `python manage.py check_journeys` (2,150 journeys, with the 4 new timeline checks): 0 wrong, 13 step-free trips refused (the same 13 as before), 645 s.
- After Codex's review of `b536ab3` (goal arrivals kept apart from transfer labels), with `main` `71ad69a` merged in: 2 more tests in `test_final_walk.py` (Codex's case and a later-round ride), which error on `b536ab3`. `python manage.py test myapp`: 972 tests OK (4 skipped). `npm test`: 204 pass. `check_journeys`: 2,150 journeys, 0 wrong, the same 13 refused, 689 s.
## 2026-12-26 (02:05 UTC) · CL-58 review fixes (Codex at `2319e72`) · `claude/cl-58-ride-past-stop` · Claude (Account 1)

- Reproduced Codex's case first: `e2e/nav_sim.py` with fixes stamped 90 s before each callback (new `window.__fixDelayMs`), on the PR head's `nav-live.js`: 2 FAIL (the old fix near the stop showed "Off the train?", and two old fixes past it said "gone past"). With the fix: 56/56 PASS (runserver, `DJANGO_DEBUG=1`; fake clock and fake GPS, not a phone).
- `nav-core.test.mjs`: 3 new tests (`captureTime`, late callbacks, lone fixes 10 min apart not paired while a confirmed warning lasts). The lapse test fails with the gap check removed. `npm test`: 206 pass, 0 fail.
- Fixes in `nav_sim.py` are now stamped from the page's clock: Playwright's fake clock doesn't reach the geolocation override, which stamps real time.

## 2026-12-26 · CL-58 riding past your stop or the wrong way (BUG-82) · `claude/cl-58-ride-past-stop` · Claude (Account 1)

- Reproduced on `main` (`a857eb2`) with `e2e/nav_sim.py`'s subway trip: on the ride, a fresh ±15 m fix 40 m from Atlantic Av showed no "Off the train?" hint (the subway leg's stop has no coordinates), and two fixes 1 km past it showed nothing.
- New `rideCheck` tests in `nav-core.test.mjs` (9): they need the new export, so all fail on `main`. `npm test`: 203 pass, 0 fail.
- `e2e/nav_sim.py` against gunicorn with `DJANGO_DEBUG=0` (as CI): all checks PASS, including 8 new ones (hint near the stop, no warning at the stop, one fix isn't enough, two fixes warn, said aloud once, kept without GPS, plans from the last fix and not the boarding station, no page errors). A simulation with a fake clock and fake GPS, not a phone on a train.
- `python manage.py test myapp`: 954 OK (4 skipped: network-only).
## 2026-12-26 · CL-57 Staten Island Ferry in the typical-times planner (BUG-81) · `claude/cl-57-typical-si-ferry` · Claude (Account 1)

- Reproduced on `main` (`55bc657`): `transit.plan_trip` St George (501) → Times Sq (317), Tottenville (522) → Times Sq, Times Sq → St George and St George → Whitehall St (23) all return no options.
- With the change (Wed 30 Dec 08:00): St George → Times Sq is a 7.5-minute wait, the 25-minute ferry and then the 1, for $3.00 (ferry $0). Tottenville → Times Sq is SI → ferry → subway. At 03:00 and on Saturday the wait is 15 minutes (`every_min` 30).
- 400 random station pairs (seed 7, Wed 08:00), `ferry=False` against the default: 373 are identical. The 27 that differ all had no options before and all cross to or from Staten Island. No trip off the island changed.
- New `myapp/test_typical_ferry.py` (8 tests) all pass. They can't pass on `main`, which has no ferry in `plan_trip`, and the main case asserts that the trip without the ferry has no options.
- `python manage.py test myapp`: 960 OK (4 skipped: network-only). `npm test`: 194 pass, 0 fail.
- Not run locally: `python manage.py check_journeys` (it plans with the timed planner, which this doesn't change). Left to CI.
- Codex's review fix (the wait before a boat is at the landing): 2 new tests, plus a `how` assertion. Without the fix, 5 error. With it, `test_typical_ferry` gives 10 OK, `python manage.py test myapp` 964 OK (4 skipped), and `npm test` 194 pass (the `changeHow` test has a `ferry_landing` case).

## 2026-12-25 · CL-55 buses in the typical-times planner (BUG-69) · `claude/cl-55-typical-buses` · Claude (Account 1)

- Reproduced on `main` (`cad5508`): `transit.plan_trip(Clark St, location=84-42 250th St)` gives 4 options, all starting with a 97.8-minute walk to Jamaica-179 St (167–170 min, 6.4–6.9 km walking).
- With the change (bundled bus schedule, Wed 30 Dec 08:00): Q43 → J → A, 96–105 min, 698 m walking, $3.00; Q43 → F → 2 among the others. Clark St → Bellerose: A → F → Q43, 100 min. At 03:30 the Q43's wait is longer and fewer routes run. Planning takes 0.02–0.04 s once the bus schedule is loaded.
- New `myapp/test_typical_buses.py` (15 tests): 10 fail on `main`'s `transit.py`, all pass with the change.
- `python manage.py test myapp`: 944 OK (4 skipped: network-only). `npm test`: 194 pass, 0 fail.
- Not run locally: `python manage.py check_journeys` (the journey matrix plans with the timed planner, which this doesn't change; left to CI).
- Codex's review at `4733d22`: after the bus schedule ends (3 Feb 2027) the stand-in week wasn't flagged. Now `option.bus_schedule_outdated` and `leg.schedule_outdated` are set as in `plan_timed`, for bus options only. 3 new tests (2 fail without the change); 18 in the file. `python manage.py test myapp`: 948 OK (4 skipped); `npm test`: 194 pass.
## 2026-12-25 · CL-56 bus-stop wording at a subway station (BUG-80) · `claude/cl-56-bus-to-subway-change` · Claude (Account 1)

- Reproduced on `main` (`cad5508`), 2017 fixture: Bellerose → Clark St at 08:00, 13:00 and 21:00 on 12 Jul 2017 had 5 changes with `how: "bus_stop"` at a subway station (Sutphin Blvd-Archer Av, Jamaica-179 St).
- New `myapp/test_bus_to_subway_change.py` (2 tests): 1 fails on `main`, and both pass with the fix. The other checks that a change onto the Q43 still waits at the bus stop.
- `python manage.py test myapp`: 932 OK (4 skipped: network-only). `npm test`: 194 pass, 0 fail.
## 2026-12-25 · CL-54 blocked ferry landings in the step-free first pass (BUG-79) · `claude/cl-54-blocked-landing-first-pass` · Claude (Account 1)
- Reproduced on `main` `99e0bea`: Pier 11 → Greenpoint fixture, step-free, `subway` + `nycferry`, Greenpoint landing NF17 blocked. `accessibility.drop_unsafe` logged "step-free check dropped a trip using [('NF17', 'get off'), ('NF17', 'end')]" three times.
- New `BlockedLandingFirstPassTests` in `myapp.test_step_free_ferry` (2 tests). Both fail on `main` (the logged drops, and the search's `boardable` returns True for a blocked NF87). Both pass with the change.
- `python manage.py test myapp`: 924 tests, OK (4 skipped). `npm test`: 194 pass, 0 fail.

## 2026-12-25 · CL-53 walking metres without the change-time floor (BUG-75) · `claude/cl-53-walk-metres` · Claude (Account 1)

- Reproduced on `main` (`0c095fe`): typical planner, 57 St → 77 St, M → Lexington Av/63 St → walk → 59 St → 6. The 5-minute street change (CL-48) showed as 320 m of walking; the walk alone is 4.4 min, 282 m.
- New `myapp/test_walk_metres.py` (8 tests): 4 fail on `main`, and all 8 pass with the fix.
- `python manage.py test myapp`: 898 OK (4 skipped: network-only). `npm test`: 194 pass, 0 fail.
- Not run locally: `python manage.py check_journeys` (more than 10 minutes in this session; left to CI's Journeys job).
## 2026-12-25 · CL-49 one-fare choice (BUG-71, BUG-72) · `claude/cl-49-one-fare-choice` · Claude (Account 1)
- **Integrated head (Codex's review at `3c140b9`):** #145 (with #43 and `main`) and #148 merged in. The one-fare variety kind and the "who leads" rule now leave out own-ticket trips (`OWN_TICKET_MODES`: railroads and NYC Ferry), and the one-fare kind also leaves out express buses. New `FerryAndOneFareTests` on the ferry fixture: Greenpoint → Pier 11 at 08:30 Wed keeps G → walk → 3 ($6, quickest) first instead of promoting the ferry ($4.50, own ticket) as the one-fare trip. That test fails with `RAIL_MODES` in the lead rule. Pier 11 → Greenpoint at 07:40/07:50 still offers a one-fare subway trip beside the ferry. `python manage.py test myapp`: 900 OK (4 skipped). `npm test`: 194 pass, 0 fail.

- Reproduced first. CX-26 case 68 (67 Av → 145 St, 17:30) on the 2017 fixture: `d575a29` gives R → E → B ($3), and every `main` commit since CL-18 (`1bae4ac`) gives R → walk → D ($6), with M → B ($3) 6.5 min later. Bisected over 70 first-parent commits; the cause is the MTA change times, which are correct. On #145's code, 150 of the 2,150 journeys showed only two-fare trips (e.g. Elmhurst Av → Bedford Park Blvd, Sun 00:25: E → walk → D and E → walk → 4, both $6, while E → D → 4 is $3 and 4.5 min later).
- New `test_one_fare_choice.py` (13 tests): a one-fare trip is offered when every other pays twice; a $6 trip saving 4 min doesn't lead, one saving 6.5 min still does; card fares agree with street changes; what counts as a re-entry; the Lex/63 → 59 St fare. On #145's code 6 of the 13 fail. New shuttle test: 1 → A → 168 St → shuttle ($3) leads N → walk → A ($6, 2 min sooner). It fails on #145's code. `test_to_a_closed_station_by_train_then_shuttle_bus` now picks the 1 → shuttle trip by its rides, because the one-fare 1 → A → shuttle trip is now listed before it.
- All 2,150 journeys before/after (optional-search budget off, `PYTHONHASHSEED=0`): 13 problem cases on both sides, the same ones. 293 changed, 150 gain a one-fare choice, 226 lead with a cheaper trip, 0 dearer, 0 lose their cheapest.
- `_choose` time on 50 journeys: 0.047 s against 0.037 s (re-entries are counted once per trip).
- `python manage.py test myapp`: 857 OK (3 skipped: network-only); before the shuttle-test update, 1 failure (above). `npm test`: 193 pass, 0 fail.
## 2026-12-25 · CL-52 typical-times start stations (BUG-78) · `claude/cl-52-typical-start-stations` · Claude (Account 1)

- New `myapp.test_typical_start_stations` (5 tests): 2 fail on `main` `f6fadf5` (Bellerose → Clark St and back get no
  options), all pass with the change. `test_transit.test_too_far_from_the_subway` asserted that the JFK terminals got
  no typical-times trip, which was only because LIRR stations crowded out the subway; it now uses a point at sea, and a
  new test checks that the JFK trip ends at an AirTrain station (through `/api/trip/` it shows A → AirTrain, 65 min).
- `python manage.py test myapp`: 885 tests, OK (4 skipped). `npm test`: 194 pass, 0 fail.
- Before/after on 400 random points (seed 7) to a random subway station, subway only and with the LIRR (800 trips,
  typical planner): 78 change. 37 empty answers get trips (36 subway-only). 33 keep the same first option and gain
  choices. 8 change the first option: 6 are 1–26 min quicker, 2 are 1 and 3 min slower (LIRR on; a trip with one ride
  fewer). An earlier draft that also added railroad stations beyond 2 km made a Wards Island trip lose its 6 → Metro-North
  option, so far stations of either kind are used only when nothing is within 2 km, as before.
- Not run: Browser and Journeys (CI runs them). 2017 test timetable not involved (typical planner only).


## 2026-12-25 · CL-48 street-transfer minimum (BUG-70) · `claude/cl-48-street-transfer-minimum` · Claude (Account 1)

- Reproduced first on `main` (`90b05b0`): `_graph()` gives Lexington Av/63 St to 59 St 4.4 minutes and to Lexington Av/59 St 3.7, Livonia Av to Junius St 2.5, against the MTA's 300 s in `transfers.json`. Only these three listed pairs aren't joined inside the gates.
- New test in `test_transfer_times.py`: all four directions/pairs take 5 minutes and stay street walks. It fails on `main` (1 of 10) and passes with the fix (10 of 10).
- `python manage.py test myapp`: 827 OK (3 skipped: the usual network-only ones). `npm test`: 191 pass, 0 fail.
## 2026-12-25 · CL-50 step-free NYC Ferry trips (BUG-74) · `claude/cl-50-step-free-ferry` at `d49022c` (stacked on #43) · Claude (Account 1)

- New `myapp/test_step_free_ferry.py` (6 tests; the sixth, from the 17:05 run's note on #151, keeps a landing in `blocked` unusable and fails without honouring `blocked`). Before the fix, 2 failed: a step-free landing wasn't usable, and Pier 11 → Greenpoint with step-free on offered only A → L while logging "step-free check dropped a trip using [('NF87', 'start'), …]". After: all 5 pass, with no step-free-check errors logged; a landing the feed doesn't mark step-free, and an unknown landing id, stay unusable, and no trip ends there.
- `python manage.py test myapp`: 837 tests, OK (3 skipped, as on #43). `npm test`: 180 pass, 0 fail.
- Not run: the 2,150-journey matrix (ferry is offered only when asked or clearly quicker, and the change touches only landing ids, which no subway journey uses). Not checked on today's NYC Ferry feed: the bundled file marks 24 of 25 landings step-free (not Governors Island).

## 2026-12-25 · MU-02 search benchmark stage 1 · `muse/mu-02-search-benchmark-1000` · Muse

- New `myapp.test_search_gate` (17 tests: gate pass/fail/invalid, coordinates excluded from headline,
  negative-group floor, cold-only latency floors, baseline regression, stratified sample covering every
  group, group filter, cases file well-formed/unique, and the CLI path with a mocked browser — unknown/
  coordinates-only/non-positive-sample selections rejected as invalid (exit 2) before the browser opens,
  empty/coordinate-only browser results reported invalid instead of crashing): 17 OK in Bubblewrap
  isolation (no network, mocked Playwright, dummy secret).
- No live search-suite run: 519 queries at 2.1 s spacing is ~18 min against production and free providers;
  deferred to an off-peak run against a deployed build. Gate thresholds are therefore uncalibrated against
  a fresh baseline until that run.
## 2026-12-25 · CL-42 wrong-exit arrival test (ChatGPT's sprint ask on #3) · `claude/cl-42-weak-gps-arrival` · Claude (Account 1)

- New `nav-core.test.mjs` test: a rider stops at the station's other exit, 70 m from the planned entrance, with 8, 25, 50 and 75 m GPS. It is never counted as arrived; neither cue repeats; with 8 or 25 m GPS they're seen as off the route (so a reroute starts); on weak GPS the only arrival cue is `nav.arriveUnsure`.
- Mutation checks: raising `ARRIVED_MAX_M` to 80 m fails it (75 m GPS would accept the wrong exit). Dropping the arrive-step wording in `unsureCueKey` fails it too.
- `npm test`: all pass, 0 fail.

## 2026-12-25 (16:35 UTC) · MU-10 #115 identity-during-cleanup fix · Muse

- JS (sandboxed, network disabled; `auth.js` stubbed in the sandbox copy only):
  `node --test account-delete.test.mjs`: 11/11 passed, including the new regression where the
  sign-in changes during cleanup — later cleanup stages are skipped and `identityChanged: true`
  keeps the final sign-out bound to the confirmed identity. `node --check profile.js` clean.
  Full suite and Browser tests left to CI at the new head.

## 2026-12-25 (15:40 UTC) · MU-10 #115 Codex review fixes · Muse

- JS (Bubblewrap sandbox, network disabled): `node --test account-delete.test.mjs`: 10/10 passed,
  including the new mixed-cache-name fixture (only `nyc-transit-` caches deleted) and mocked
  session-change regressions (change before deletion deletes nothing; change during deletion
  skips cleanup for the new account). `node --check` clean on `account-delete.js`, `auth.js`,
  `profile.js`. Full suite and Browser tests left to CI at the new head.

## 2026-12-25 · MU-10 account deletion completeness on `muse/mu-10-account-deletion` · Muse

- JS: `node --test` on `account-delete.test.mjs`, `i18n.test.mjs`, `sw.test.mjs`: 10 passed
  (rejected deletion touches nothing on the device; cleanup only after server success and makes
  no server call; local clearing removes every app key/cache and nothing else; six-language
  string parity; precache covers the new module). Full `npm test`: 97 tests, 95 passed, 2 failed
  to load (`linkedom` not installed in this worktree; same 2 failures before this change,
  94 tests / 92 passed).
- Django (Bubblewrap sandbox: disposable copy, private home, dummy credentials, temporary
  SQLite, `TIMETABLE_DOWNLOAD=0`, network disabled and verified blocked):
  `python manage.py test myapp.test_favorites myapp.test_security`: 22 tests OK.
- Not run: full Django suite and Browser tests (CI), real Firebase delete popup flow (needs
  browser QA with a test account before deploy).
## 2026-12-25 · CL-43 early, late and repeated-alert bus tests (ChatGPT's sprint ask on #3) · `claude/cl-43-bus-missed-patience` · Claude (Account 1)

- New `nav-core.test.mjs` test:
  - an early bus: the planned one went early and live shows only the next, so we follow the live time;
  - the exact limit: not gone at 6 minutes, gone at 6 minutes and 1 second;
  - a live time that has since passed doesn't keep the bus "coming";
  - minute-by-minute polling with live times that come and go: "it has left" switches on once and stays on, so the `missed:<stage>` warning fires once.
- Mutation checks: making the limit `>=` fails it, and keeping passed live times fails it.

## 2026-12-25 · CL-45 live list counts only trains that can make the ride · `claude/cl-45-live-trains-crowd-out` · Claude (Account 1)

- Reproduced first: on `main` (`c140ff4`), with seven 2 trains that skip Wall St ahead of a 3 at Clark St, `station_arrivals(..., to=Wall St)` returns six skipping 2s and no 3; at W 4 St, eight A/C/B/D/F/M trains in the next 8 minutes leave the E at minute 11 off the northbound list.
- New in `myapp/test_arrivals_reach.py` (`CrowdedBoardTests`, 4 tests): skipping trains don't push yours off; other lines don't (with `lines=E`); without `to`/`lines` the board is the next 6 as before; the API takes `lines=` and ignores unknown ids. New in `trip.test.mjs`: `rideArrivals` sends `to=` and `lines=`, the station board sends neither.
- Mutation checks: with the old `[:PER_DIRECTION]` trim, the skipping-trains test fails; with the `lines` filter disabled, the other-lines test and the API test fail.
- `python manage.py test myapp`: 820 OK (3 skipped). `npm test`: 181 pass, 0 fail.
- Not tested: live MTA feeds (blocked from this session) or real phones.

## 2026-12-26 · Codex · CX-33 arrivals expiry

- Before the fix on 71ad69a, the first five new tests produced five failed assertions (including subtests). After 0ab3665 all five passed. A simulated in-flight refresh with a wait returning false and no prior failure, cached at 9400 and read at 10000, returned an expired record 1,000/1,000 times before and 0/1,000 after. Eight local workers, zero duplicate downloads in either run. This measures correctness, not latency. The timeout was simulated.
- On a one-line station fixture, a prediction 60 seconds ahead was shown at cache ages 119, 120 and 121 seconds before the change. Afterward only the 119-second copy remained available. A fresh replacement restored the board. At 600 seconds the separate source timestamp guard already hid it. A replacement during a timed-out wait is also covered.
- At 4292afb the six expiry tests plus existing cache, station freshness and feed clock tests passed 19/19. With #165 and #166 on 00d24fb, the same cases plus CX31_PROFILE=1 retention checks passed 22/22 locally.
- At 4292afb, 50 alternating success and failure rounds used one refresh owner and seven waiting threads. Each round started with an expired entry and held the stub fetch until all seven waiters entered the wait path. One fetch per round, 200 fresh and 200 unavailable results, zero expired responses and no leftover in-flight entries.
- Before the final station-board test, the full suite on 0ab3665 ran 966 in 312.995 s. Django passed 962 with four skips (opt-in workloads, PostgreSQL sessions and recovery drill). All 204 JavaScript tests passed. The additional station-board case ran in both focused checks above.

## 2026-12-26 · Codex · CX-30 map cache recovery · `41f160d`

- Offline `python manage.py test myapp.test_map_payload` passed 7 tests on `55bc657` and 9 on the test branch. The new threaded case also passed 50 consecutive runs. Eight readers reached the lock. One received the injected error at revision 0, the build for revision 1 was invalidated mid-build, and all seven other readers received revision 2. Three builds total, including the failed one.
- A second test checks shared immutable bytes above 1 MiB, independent headers, stable ETags and replacement with a smaller response. Neither test exercises a live feed.
- Isolated comparison on unchanged handler code. Use a RequestFactory GET to `/api/map/`, patch `_versions` to return `(None,) * 5` and `_serialize_map` to return fresh `JsonResponse({"paths": ["x" * (2 * 1024 * 1024)]}).content` on every build. Start each batch empty, retain eight sequential response bodies, and check every body against the expected bytes. A clears `_payload` before each call and B allows reuse. Five batches per block, median thread CPU in ms per batch in ABBA order was 64.732, 8.211, 7.195, 68.819. A retained eight distinct bodies (16,777,336 bytes), B one (2,097,167 bytes). These are payload bytes only. Timing is illustrative with the Django suite running concurrently. This measures existing cache behavior, with no new runtime speedup or timing gate.
- Full Django suite on SQLite ran 954 in 298.889 s, 950 passed and four skipped (opt-in workloads, PostgreSQL sessions and recovery drill). JavaScript suite on unchanged frontend passed all 194.

## 2026-12-26 · Codex · CX-03 / CX-04 · 3d168b2 → 65886cf

In a fresh socket-only local PostgreSQL cluster for each version, create the
StatusSnapshot table, bulk insert 25,920 snapshots five minutes apart ending at
a fixed per-run now, each with 25 synthetic Good Service statuses, then ANALYZE.
Use CaptureQueriesContext on a seven-day rows_for read and its immediate repeat.
Time 30 warm calls with perf_counter. Clear the cache and collect garbage before
starting tracemalloc. Request 1, 30 and 90 days in order at offsets 0, 1 and 2
minutes, releasing the caller's reference after each. Verify chronological order
and length at each step. Collect garbage before reading retained Python memory.

| Local observation | Before | After |
|---|---:|---:|
| Cold / warm SELECTs | 3 / 2 | 1 / 0 |
| Warm median, ms | 6.390 | 0.005 |
| Cached windows / rows | 9 / 104,546 | 3 / 34,848 |
| Traced Python bytes retained | 304,658,750 | 101,552,298 |
| Traced Python peak bytes | 321,418,917 | 118,316,749 |

EXPLAIN ANALYZE showed the old COUNT(*) scanning 1,994 shared hit blocks. The
remaining cold range query used an index scan with 168 hit blocks both times.
Local timings vary with concurrent jobs. Traced memory excludes database and
native allocations. No Neon capacity or endpoint latency claim.

- Before implementation, five of six initial cache cases failed or errored. The
  final seven include row and window limits. All 10 history cache and reliability
  tests passed on local PostgreSQL. With 2,161 synthetic hourly snapshots, the
  combined summary and G analytics matched exactly across 18 paired SQLite
  reads (1/30/90 days, three adjacent minutes, cold and warm).
- SQLite cache, reliability and line dashboard tests passed 33/33. Including
  test_lines initially failed PlannedTests.test_api (7 results vs 2) on both
  3d168b2 and the branch. With views.sync_alerts stubbed to raise OSError and
  socket connections disabled, all 55 passed. Reported to the owner on #3.
- A separate controlled race held eight cold readers in _rows, invalidated history and populated fresh data before releasing them. In 50 rounds all 400 original readers finished with their own snapshot and none replaced the new cache entry.
- At 65886cf the normal full Django suite passed 995 with four skips (two optional workloads, PostgreSQL sessions and recovery drill), 999 in 333.288 s. All 216 JavaScript tests passed. A local combination of #176, #177 and this branch on 3a6b466 passed 21 focused checks including CX34_POSTGRES=1.

## 2026-12-25 · Codex · CX-28

At 1dca590, 920 Django tests passed and four were skipped (two opt-in benchmarks, PostgreSQL
counters and recovery drill). JS was unchanged from 99e0bea and 194 tests passed locally.
[Paired offline map measurements](endpoint-baseline.md#cx-28--separating-measurement-from-validation)
validated 340 responses at one, four and eight workers. Separately, one-worker checks of stations,
departures, alerts, health and plan validated 25 responses each. Those checks overlapped the
suite and their timings are excluded. No production or external requests.

## 2026-12-25 · Codex · CX-27

At 565c710, six station tests passed. The concurrent test failed on f6fadf5 with eight reads
instead of one. Django suite on SQLite ran 882 tests in 281 s, 878 passed and four skipped
(two opt-in benchmarks, PostgreSQL counter test and recovery drill). JS unchanged from f6fadf5,
194 passed locally. [Paired isolated measurements and limits](station-cold-load.md).

## 2026-12-26 · Codex · CX-32

Ran the [offline reproduction](train-map-payload.md) against fa361a4. All 42 responses
passed status, no-store and repeatability checks. The 242 bounded records and metadata
matched the filtered 600-train response exactly. Node 24.22.3 parsed both fixtures.
No app changes or standalone suite rerun for these docs.

## 2026-12-26 · Codex · CX-34 · be5bb3f

- With PostgreSQL 16 tools on PATH, run `CX34_POSTGRES=1 NYC_RECOVERY_DRILL=1 python manage.py test myapp.test_postgres_reuse myapp.test_recovery`. All three passed in 10.488 s. With neither opt-in set, one cleanup unit test passed and the two cluster drills skipped. The new drill alone also passed.
- Four independent workers each ran ten atomic queries. Forced reconnect / configured reuse / reuse / reconnect used 40 / 4 / 4 / 40 worker backends. Batch elapsed ms were 428.4 / 41.2 / 35.8 / 202.2 with another local test suite running. Only session counts and correctness are gated. The observer session is excluded.
- No worker sessions remained after each batch. A closed idle driver connection was replaced at the next request boundary. SQLSTATE 57014 was observed for a deliberately timed-out local sleep, then another transaction succeeded. The separate recovery drill covered failed startup cleanup and restoring a synthetic backup. Existing application settings were unchanged. No app-wide suite rerun specific to this opt-in test.

## 2026-12-25 · Codex · CX-25

[Endpoint baseline](endpoint-baseline.md) on 0eb91a2. All 18 cells and 12 comparison cells passed
fixture and HTTP checks. 510 baseline and 340 comparison requests, offline with SQLite. No production
traffic. Six ordinary Django checks passed (two opt-in skips), and 178 JavaScript tests passed. Timing is opt-in, no CI speed threshold. Rerun a changed endpoint in a fresh test process.

## 2026-12-25 · CL-43 missed-bus patience · `claude/cl-43-bus-missed-patience` · Claude (Account 1)

- Reproduced first: on `main` (`8b40d3e`), `boarding()` for a bus leg with no live times returns `overdue: true` 4 minutes after the planned departure (the train limit, `MISSED_AFTER_S` = 180 s), which shows and speaks "Looks like the … has left".
- `npm test`: 173 pass, 0 fail (1 new in `nav-core.test.mjs`: bus and shuttle at +4/+5/+7 min, trains unchanged at +4, live bus time wins). With the old limit restored the new test fails (1 fail).
- `python manage.py test myapp`: 812 OK (3 skipped).
- Not tested: real buses or phones. The 6-minute value is a judgement from the common "up to 5 minutes late is on time" bus window, not measured on MTA data.

## 2026-12-25 · CL-46 another train after the bus · `claude/cl-46-other-train-after-the-bus` · Claude (Account 1)

- Reproduced first on `main` (`c140ff4`), 2017 test timetable plus the bundled bus schedule. From 84-42 250th St to Clark St, Wed 08:00 shows LIRR and Q43 → J/Z → A/C (09:33) only. The planner's candidates include Q43 → F → 14 St → 2 (09:35) and Q43 → F → Jay St, a street walk and the 3 (09:34, $6), but `beats()` drops them and the "different line" slot compares the first ride (the Q43 in each). Sun 21:29 is the same with Q43 → E → A/C.
- New `myapp/test_bus_feeder_choice.py` (4 tests): two different trains after the Q43 on Wed 08:00 and Sun 21:29; the extra choice needs no second fare and no street walk; no more than `MAX_SLACK_SECONDS` slower; the quickest bus trip still comes first. Without the change, the first test fails. Without the fare-gate preference, the fare test fails.
- Before/after on all 2,150 `journey_checks` cases (scratch script): the same 13 problem cases before and after (the known refusals). The added choice appears in 4 journeys, and 3 of those are stable when re-run alone (LGA: Q47 → F → C, Q70-SBS → M → G, M60-SBS → 4 next to the D). Two other cases differ between any two runs with or without the change (the planner's time budget), and they don't involve buses.
- `python manage.py test myapp`: 821 OK (3 skipped; an earlier note here said 823, a miscount). `npm test`: 180 pass, 0 fail.
- Codex (review at `18ff4ee`, current October 2026 GTFS): on Dec 25 and Dec 27 at 21:29 every Q43 candidate took the E, and no Q43 → F candidate reached `_choose`. So this ranking change has nothing to promote there. That evening gap is generation, tracked separately as CL-51 / BUG-76.
- Typical-times planner: from Bellerose it returns no options at all (no buses there), recorded as BUG-69. Not fixed here.
- Not tested: today's real timetable (the MTA download is blocked from this session); the times above are July 2017 service.

## 2026-12-25 · CL-44 live trains that won't stop where you get off · `claude/cl-44-trains-that-skip-your-stop` · Claude (Account 1)

- New: `myapp/test_arrivals_reach.py` (3 tests: Clark St to Wall St on the 2/3 with one train skipping Wall St; the board without `to` is unchanged; the API takes `to` and ignores an unknown id). New `trip.test.mjs` test: `departuresFor` drops `stops_at: false` and keeps trains with no stop list.
- Without the `arrivals.py` change: 2 errors and 1 failure. Without the `trip.js` filter: 1 failure.
- `python manage.py test myapp`: 815 OK (3 skipped). `npm test`: 174 pass, 0 fail. On `main` 8a0f6fc.
- Review on #142: two trains of one line at the same stop and second share a key, and the board has no trip id. When they disagree, neither is labelled now. New test `test_two_trains_at_the_same_second_that_disagree_are_left_unlabelled` fails without that; 816 OK.

## 2026-12-25 · CL-42 weak-GPS arrival wording · `claude/cl-42-weak-gps-arrival` · Claude (Account 1)

- Reproduced first: on `main` (`8b40d3e`), `walkUpdate` says `nav.nowUnsure` for every step, so with a ±60 m fix the arrive step said "Arrive at … around here. The GPS is weak, so check the street sign." (noted in Account 2's #135 review).
- `npm test`: 173 pass, 0 fail (1 new in `nav-core.test.mjs`: `unsureCueKey` for turn and arrive steps, and `nav.arriveUnsure` present, with `{what}`, in all 6 languages). Without the code change the new test fails (1 fail).
- `python manage.py test myapp`: 812 OK (3 skipped). Live MTA feeds were unreachable from this session (proxy), as in earlier runs; the suite doesn't need them.
- Not tested: real phones; the words on a real speech engine; the 5 non-English strings were written by me, not checked by a native speaker.

## 2026-12-25 · Codex · CX-19 static map payload

On 47cf0c1 and the map change, eight barrier-synchronized RequestFactory GETs in a fresh Django shell
produced 8 vs 1 JSON encodes (1,253 vs 284 ms process CPU). All responses had the same headers and
409,722 bytes, SHA-256 `11183cd795a8a31effb8ae4fdf94760dd9d0f8fdb93725841dfdaf6d9503ede6`.
Median thread CPU for 100 warm calls fell from 12.136 to 0.012 ms. Tracemalloc peak across ten warm
calls fell from 1,040,043 to 5,277 bytes, excluding the retained body. With eight threads and 1,000 queued
calls, p95 from submission to completion fell from 12,084 to 43 ms. Shared machine, handler only.
No middleware, compression, network or hosted capacity measurement.

17 targeted Django tests passed (test_map_payload, test_upgrade.MapDataTests, test_mnr_map).
CI guards one encode per cold burst, no warm re-encode, and a 1 MiB payload ceiling. Also covered
atomic replacement, Metro-North removal/restoration, changing files during a build, failure retry and
header isolation. Browser and full-suite results belong to the exact-head CI run.

## 2026-12-25 · CL-41 turn cues when the GPS is weak · `claude/cl-41-weak-gps-turn-cues` · Claude (Account 1)

- Reproduced first (scratch simulation, 300 walks per accuracy, 200 m up 7th Ave then right onto W 44th St, 1 fix/s, Gaussian error 0.6 x accuracy per axis, through the real `filterFix`, `smooth`, `matchRoute`, `guidance`, `announcement`): plain "turn now" more than 40 m before the corner in 0/288 walks at ±10 m, 4/258 at ±25 m, 20/217 at ±40 m, 36/144 at ±60 m, 44/153 at ±80 m.
- `npm test`: 168 pass, 0 fail (2 new in `nav-core.test.mjs`: `turnCue` cases, and a seeded 200-walk simulation at ±10/40/60/80 m). With the threshold disabled both fail (plain "now" at ±40 m).
- `python manage.py test myapp`: 812 OK (3 skipped).
- Not tested: real phones (simulated only); the spoken words on a real speech engine.

## 2026-12-26 · Codex · CX-31 feed cache lifetime · `15164ce`

- On unchanged application code from `a857eb2`, `python manage.py test myapp.test_feed_retention` passed 3/3. Default fixtures use four refreshes and 4 KiB per record. In a separate positive control I kept a strong reference to every return value of `FeedRetentionTests.record` in an external list. All three tests then failed on the first replacement or invalidation as expected.
- `CX31_PROFILE=1 python manage.py test myapp.test_feed_retention` passed 3/3 in 0.212 s locally. The subway, LIRR and Metro-North caches together retained three 2 MiB records after priming and three after 100 refreshes per key. All 300 background workers joined within the five-second per-worker bound with no outstanding fetch entries. The fleet cache retained one record before and after 100 refreshes. Invalidating alerts released the old record before each reload, leaving one after reload.
- These are weak-reference counts under CPython with one synthetic record per snapshot and sequential refreshes. The train case exercises an actual stale read and a background refresh, with the fetch and parse functions stubbed. Fleet and alerts substitute the source data. No provider traffic, database queries in the three cases, RSS threshold or production capacity estimate.
- Full Django suite at 15164ce completed 957 tests in 336.613 s, 953 passed and four skipped (two opt-in workloads, PostgreSQL concurrency and the local recovery drill). npm test passed all 194.

## 2026-12-25 · Codex · CX-29

At bb5cb92 all four routing matrix tests and 194 JS tests passed. Two offline passes over
13 journeys produced identical option lists and passed the matrix chronology checks.
See [stage CPU and fixture limitations](routing-profile.md). Documentation only. The full
Django suite and the 500-case equivalence gate were not run for this profile.

## 2026-12-26 · Codex · CX-35

- On b2afac1, ran `PYTHONHASHSEED=0 python -m scripts.bellerose_audit /workspace/cx26/mta.zip` with the CX-26 pinned archive. Four offline searches. Replayed the same audit on #169 at 0731182. Two disconnected final walks before, zero after. Q43/F/N absent on both. Compared the Sunday F and N calls separately using the raw CX-26 network reader. Full results and assumptions in [the named case](journey-audit/README.md).
- `python manage.py test myapp.test_bellerose_audit myapp.test_journey_audit` passed 10/10. No change to scored cohorts, planner or provider access.
- At d9174b1, Django ran 983 in 334.763 s, 979 passed and four skipped (two optional workloads, PostgreSQL sessions and recovery drill). JavaScript passed 216 tests.

## 2026-12-25 · Codex · CX-26 scheduled comparison

At 8d08198, seven audit tests passed. Django ran 833 tests, 830 passed and three skipped
(opt-in workload, PostgreSQL counters and recovery drill). JS passed 191/191. The separate
[CL-49 replay](journey-audit/README.md) compared f2e9942 with 38e68ac. All 125 references
matched. No minimum fare increased or earliest arrival moved later. On 38e68ac, 67 focused
tests passed across fare choice, ferry, transfers, feeder and shuttle coverage.

[Method, limitations and outliers](journey-audit/README.md). 100 local runs on c140ff4, 100 answers.
28 strict top checks, 40 pending walk or transfer review, 32 ferry scenarios. No live or deployment
claims. On #148 at e23f3b5, strict competitive first options rose to 29/68. All 25 holdouts matched, including 11/17 strict competitive scheduled cases. Five offline harness tests passed. Replayed all 100 on d575a29 and 90b05b0 with identical references.

## 2026-12-25 · CL-40 express or local in navigation · `claude/cl-40-express-local-nav` · Claude (Account 1)

- `npm test`: 161 pass, 0 fail (3 new in `nav-live.test.mjs`, 1 new in `journey.test.mjs`). Without the `nav-live.js` / `journey.js` change, all 4 fail.
- `python manage.py test myapp`: 791 OK (3 skipped); no Python changed.
- Not tested on a phone or with a real screen reader; the spoken text is the trip card's existing sentence, in all 6 languages already.

## 2026-12-25 · CL-39 `/stops/` changes its address only when it changes (BUG-40) · `claude/cl-39-stops-load-replacestate` · Claude (Account 1)

- `npm test`: 162 pass, 0 fail (5 new in `url-state.test.mjs`). Without the `stops.js` change, 1 of them fails: `stops.js` still calls `history.replaceState` itself.
- `python manage.py test myapp`: 791 OK (3 skipped).
- Chromium (Playwright, local `runserver`): `/stops/` loads with no same-document navigation and stays `/stops/`; picking A gives `?line=A`; `/stops/?line=7` opens on the 7. No page errors.
- **Not reproduced:** Firefox isn't installable in this sandbox (the Playwright CDN is blocked by its proxy), and the flake was 2 in about 100 Browser runs, so one green run proves nothing. Watch BUG-40 on the next Browser runs.
## 2026-12-25 · CL-38b shuttle buses in the typical-times planner · `claude/cl-38b-typical-shuttles` · Claude (Account 1)

- New `TypicalTimesTests` in `myapp/test_shuttles.py`, 3 tests: shuttle hops both ways; Cathedral Pkwy to 215 St
  by 1 → shuttle → 1 for $3 with the change kinds and half a headway to board, no train on the closed stretch;
  none without a shuttle alert. Without the `transit.py` change: 1 fails.
- `python manage.py test myapp`: 807 OK, 3 skipped. `npm test`: 160 pass, 0 fail.

## 2026-12-25 · CL-38 replacement shuttle buses · `claude/cl-38-shuttle-buses` · Claude (Account 1)

- New `myapp/test_shuttles.py`, 16 tests: alert text (shuttle bus yes, shuttle train no); `suspensions_at` lists
  shuttles only for suspensions that name stations and offer buses; shuttle routes (both directions, last open
  station to first open one, 2x train time + 30 s a stop, every 10 min past midnight, end-of-line closure, unknown
  line or station); RAPTOR rides a shuttle through closed stations; planner: 191 St by train then shuttle, Cathedral
  Pkwy to 215 St train → shuttle → train for one $3 fare, no train on the closed stretch, `_rides_through` ignores
  shuttles; journey rules; subway → shuttle → subway fare.
- JS: `nav-core.test.mjs` (`changeHow`, `busLike`, `isShuttle`) and `trip.test.mjs` (no live times for a shuttle,
  `routeWords`). Without the `trip.js`/`nav-core.js` changes: 3 fail.
- BUG-64: `trip.test.mjs` checks the ride summary says "Q36 bus" (it said "Bus" before the key rename).
- Account 2's review (`a18144b`): the train after a shuttle carries `after_shuttle` and says free re-entry is unconfirmed (6 languages); two separate closed stretches make two shuttles. New tests: `test_two_separate_closed_stretches_are_two_shuttles`, the re-entry flag in `test_subway_shuttle_subway_is_one_fare`, the string in every language (`trip.test.mjs`).
- `python manage.py test myapp`: 808 OK, 3 skipped. `npm test`: 161 pass, 0 fail.
- Journey suite: 60 new `planned_work_shuttle` journeys (2,150 in all); the 60 alone: 0 wrong, 21 use a shuttle.

## 2026-12-25 · CL-24b timetable timeout keeps the child's table by file identity · `claude/cl-24b-mtime-slack` · Claude (Account 1)

- CI on #120 (5d444e6, docs only) failed `test_timeout_after_the_child_saved_the_table_uses_that_table` once: the kernel's coarse file time trailed `time.time()`. The other Tests job on the same commit passed.
- Fix: `build_lowered` notes the table file's device, inode, size and ns time before starting the child, and after a timeout uses the file only if it is a different file (`save()` renames a new file into place). No clock comparison, so no slack (the 1-2 s slack in #111 and this PR's first version accepted an older table saved just before the build; CP-01's finding on #111).
- New/changed in `myapp/test_timetable_timeout.py`: a saved file stamped 30 s before now still counts; an unchanged table saved just before the build doesn't; a child that replaces an older table counts. Without the `timetable.py` change (first version, 2 s slack): 2 fail.
- `python manage.py test myapp`: all OK (3 skipped). `npm test`: 0 fail.

## 2026-12-24 · CL-37 spare time on "leave later" connections · `claude/cl-37-leave-late-margin` · Claude (Account 1)

- New: `myapp/test_leave_late.py`, 3 tests (a moved train keeps change + 2 min; a walk between stations + 2 min; never
  moved earlier than RAPTOR's first train). Without the `router.py` change: 3 fail (2 on the missing constant, 1 moved
  07:46 → 07:47 with exactly the change time).
- `python manage.py test myapp`: 774 OK, 3 skipped. `npm test`: 157 pass, 0 fail.
- `check_journeys` (2,090): over 10 minutes on this machine; the result is in the PR (CI Journeys runs it too).

## 2026-12-24 · CL-36 no free subway transfer across a railroad ride (BUG-63) · `claude/cl-36-own-ticket-transfer` · Claude (Account 1)

- New: `myapp/test_own_ticket_transfer.py`, 8 tests. Without the `fares.py` change, 2 fail (subway → LIRR → subway and
  subway → Metro-North → subway: second subway `0.0` instead of `3.0`); the 6 that keep subway/bus transfers, the express
  step-up and the two-hour window pass before and after.
- `python manage.py test myapp`: 779 OK, 3 skipped (the usual live-feed and PostgreSQL-only skips). `npm test`: 157 pass, 0 fail.
- Journeys suite not rerun: the change is in fares only; routing is unchanged.

## 2026-12-24 · BUG-62 outages matched by equipment number · `claude/bug-62-outage-equipment` · Claude (Account 1)

- New: `test_outage_equipment.py` (4 tests, real MTA data for Gun Hill Rd 421/444). Without the `accessibility.py` change: 1 failure (the Dyre Av elevator blocked White Plains Rd too).
- Every listed elevator compared both ways: equipment matching blocks a subset of what name matching blocked. The only differences are Gun Hill Rd and Pelham Pkwy, so no station of a complex is lost.
- `python manage.py test myapp`: 765 OK (3 skipped). `npm test`: 157 pass, 0 fail. On `main` 5bd254a.
## 2026-12-25 · MU-10 proxy-trust deploy-safety fix (#113 review) · Muse

- Trust now defaults on when `RENDER` is set, with `TRUST_PROXY_HEADERS=0/1` overriding
  either way; three new `TrustDefaultTests` cover Render-without-the-variable, explicit
  override both ways, and default-off elsewhere.
- The settings helper's env matrix was verified locally (6/6 cases, sandboxed, no network);
  the Django suite itself runs in CI on this head (no local Django in the sandbox image).

## 2026-12-25 · MU-10 proxy-header trust gating · `muse/mu-10-proxy-trust` · Muse

- New `myapp.test_proxy_trust` (10 tests: trust off ignores `X-Forwarded-For` and spoofed headers
  share one bucket; trust on keeps the last, proxy-appended entry; garbage falls back to
  `REMOTE_ADDR`; addresses normalised incl. IPv4-mapped IPv6; IPv6 rate-limit buckets are /64
  while the exact address stays available; admin allowlist under both trust modes). The existing
  forwarded-header tests in `test_security.py` and `test_transit.py` now run with
  `TRUST_PROXY_HEADERS` on, as `render.yaml` sets it in production, and still pass.
- Targeted: `test_proxy_trust + test_security + test_transit + test_walking + test_feedback`:
  85 tests OK. Full suite: `python manage.py test myapp`: 752 tests OK (3 skipped).
  `python manage.py check`: no issues.
- Environment matrix (settings probe): unset / `0` / unrecognised value → trust off,
  `SECURE_PROXY_SSL_HEADER=None`, forwarded headers ignored; `1` → trust on, header honoured,
  last forwarded entry is the visitor address (production behaviour unchanged).
- Run in the isolated sandbox (disposable copy, dummy credentials, temporary SQLite, timetable
  download off, no network). JS tests not run: no JavaScript changed.
## 2026-12-25 · MU-02 keyboard autocomplete · `muse/mu-02-keyboard-autocomplete` · Muse

- New `place-search-keyboard.test.mjs`: 9 tests (arrow wrap + aria, Enter picks highlighted, stale-response guard, Escape, double Enter, IME composition, display-order arrows, highlight preserved across re-render). 3 failed before the fix, exposing real bugs; full JS suite 162/162 pass after.

## 2026-12-24 · CL-32 AirTrain step in navigation · `claude/cl-32-airtrain-navigation` · Claude (Account 1)

- New: `nav-core.test.mjs` "the AirTrain is its own step" (to and from the airport, other legs untouched) and
  `journey.test.mjs` "the AirTrain step at JFK says to take the AirTrain". Without the `nav-core.js` / `journey.js` /
  `nav-live.js` change: 2 failures.
- `npm test`: 153 pass, 0 fail. `python manage.py test myapp`: 721 OK (this branch = #44 + `main`).
- `nav-live.js` has no unit test of its DOM; checked by syntax only (`node --check`). Not tried on a phone.
## 2026-12-25 · MU-03 stage 1 Photon fallback · `muse/mu-03-photon-fallback` · Muse

- `node --test myapp/static/myapp/place-search.test.mjs`: 9 pass, 0 fail (fetch stubbed, no live
  provider calls). Request counts through `searchPlaces`: healthy/429/offline/under-3-chars
  (typed or full) ask browser Photon never; server-down and degraded ask once; degraded with
  split data asks once (the targeted near-the-place lookup) and keeps its result.
- `npm test` in the same worktree: 140 pass, 4 fail — all 4 are `ERR_MODULE_NOT_FOUND: linkedom`
  (devDependency not installed in this worktree), in components/i18n-render/journey/
  nav-profile-fixtures tests, unrelated to this change.

## 2026-12-24 · CL-33 planned suspensions in the typical-times planner · `claude/cl-33-typical-suspensions` · Claude (Account 1)

- New `myapp.test_planned_suspensions.TypicalTimesTests` (5: the 1 offered without planned work; no option rides
  the closed 125 St–191 St stretch; the 1 still runs Times Sq–79 St; a whole-line suspension; the only-line fallback)
  and `test_trip_api_typical_times_plan_with_the_suspensions_too`. Without the `transit.py` change: 6 errors.
- `python manage.py test myapp`: 719 tests OK. `npm test`: 151 pass, 0 fail.
## 2026-12-24 · CL-28b unresolved suspension stops · `claude/cl-28b-unresolved-stops` · Claude (Account 1)

- `myapp.test_planned_suspensions`: 16 OK (2 new). Before the `planned.py` change: 1 failure (all-unknown stops closed line 1).
- `python manage.py test myapp`: 715 OK. `npm test`: 151 pass, 0 fail.

## 2026-12-24 · CL-34 journey suite · `claude/cl-34-journey-matrix` · Claude Account 1

- Current `main` (`051a6bb`) on the old 600: 0 wrong, 6 step-free refused (533 s).
- **All 2,090 journeys** on this branch: **0 wrong**, 13 reported as expected. 12 are step-free trips with no step-free way
  (an elevator that's out is on the only route; 6 of them are the same as `main`'s). 1 is a Saturday trip from Wall St
  (2/3), which had no weekend trains in the 2017 timetable. Two shards on 2 CPUs: 661 s + 611 s.
- First runs, before the fixes, flagged:
  - 2 real backtracks across a walk (BUG-60);
  - a 230-min platform wait (BUG-61);
  - 7 "no answer" excluded-line trips that excluded the only lines out of the start's complex (generator fixed);
  - 1 Aqueduct Racetrack one-direction false alarm (rule fixed);
  - 1 no-service and 1 walking-beats-train case (now expected).
- `python manage.py test myapp`: 723 OK (11 new: `BacktrackingAcrossAWalkTests` ×3, `LeaveLateTests` ×3,
  `LeaveLateAcrossPatternsTests` ×2, the excluded-line rule, the first 600 keep their draws, 1,000+ distinct).
  The BUG-60 and BUG-61 tests fail without the `router.py` change. `npm test`: 151 passed, 0 failed.

## 2026-12-24 · CL-31 exits at the wrong station · `claude/cl-31-misplaced-exits` · Claude (Account 1)

- New `myapp.test_misplaced_exits` (10 tests: shipped data has no exit over 500 m from its station; Herald Sq,
  Union St and 86 St keep only their own; the unit functions; the builder drops and reports a far exit). Before the
  `transit.py` / `build_exits.py` change: 5 failures, 5 errors.
- `python manage.py test myapp`: 699 OK. `npm test`: 151 pass, 0 fail. `check_journeys`: 560, 0 wrong, 6 step-free
  refusals (as on `main`).
- Distances in the shipped `exits.json`: farthest real exit 0.30 km (191 St), nearest misplaced one 0.87 km; 7 dropped.

## 2026-12-24 · Codex · CX-07 (#33)

Combined #33 and #34 with 051a6bb in a temporary worktree. All 22 PostgreSQL feedback, concurrent counter, staff metrics and walking counter tests passed. No new runtime edits during conflict resolution. No production requests.

Earlier measurements on the original branch

SQLite Django 429 passed, one PostgreSQL-only skip. JS 81 passed. PostgreSQL 16.2 counter and feedback tests 10 passed, including eight simultaneous first writers. CaptureQueriesContext inside an outer transaction measured 5 to 1 statements on first write including savepoints, 2 to 1 thereafter. Median of five batches of 500 existing trip_ok increments from feedback.count versus direct helper on SQLite 223.5 to 12.7 ms and PostgreSQL 419.2 to 76.7 ms. Each total verified at 2,502. No production checks.

## 2026-12-24 · CL-30 bus stand-in days per feed · `claude/cl-30-bus-stand-in-feeds` · Claude (Account 1)

- 3 new tests in `myapp.test_bus_feed.StandInDayTests` (per-feed stand-in, partial first day skipped, every borough
  has buses on each day of the 2017 test week in the bundled schedule). Before the `buses.py` change: 2 errors, 1 failure.
- `python manage.py test myapp`: 679 OK. `npm test`: 151 pass, 0 fail. `test_routing_matrix` OK. `check_journeys`: 560, 0 wrong, 6 step-free refusals (as on `main`).
- Probe (not committed): 40 random trips between bus stops over 1.5 km from the subway, 2017 week. Flatbush → Travis Av,
  Sat 09:52: 212 min with a 93-min walk before, 131 min with the S62 after.

## 2026-12-24 · Codex · CX-10 (#34)

Combined #33 and #34 with 051a6bb in a temporary worktree. All 22 PostgreSQL feedback, concurrent counter, staff metrics and walking counter tests passed. No new runtime edits during conflict resolution. No production requests.

Earlier measurements on the original branch

SQLite Django 429 and JS 81 passed. PostgreSQL 16.2 metrics and feedback tests 9 passed. Local fixture of 10,000 reports cycling all nine kinds, 1,000 in the last 30 days. Identical totals across 15 timed calls per implementation. Median 10.91 ms for nine counts versus 1.92 ms for one grouped query. EXPLAIN showed sequential scans for both. No index change. No production checks.

## 2026-12-24 · CL-29 change time after a walk · `claude/cl-29-change-after-walk` · Claude (Account 1)

- New `test_phase2.JourneyTests.test_change_after_a_walk_and_a_passage` (a real 2017 change at 125 St with a
  shown walk and a hidden passage put in, both orders). Before the `planner.py` change it fails:
  `change_minutes` 2.0 instead of 0, `minutes` 7.0 instead of 5.0.
- `python manage.py test myapp`: 677 OK. `npm test`: 151 pass, 0 fail.
- Synthetic: no such change was found in the bundled data (Account 2 looked on #78), so this is a guard.

## 2026-12-24 · Codex · CX-22 (#73)

Before the clock fix the +1 and +60 second tests failed. After using planner.feed_is_live all 82 arrival, clock, transit and rail cancellation tests passed, including rejection at +61 seconds. No production requests.

Earlier measurements on the original branch

Django 574 passed including myapp/test_arrival_freshness.py and the timestamped fixture in myapp/test_transit.py. JavaScript 95 passed. On d575a29 a newly cached 1,200-second-old synthetic observation showed one train with complete and available both true. The fix returned zero rows and both flags false with no extra fetch. Covered missing and future timestamps, exact age boundary, mixed feeds and timeout recovery. No production checks.

## 2026-12-24 · CL-28 planned suspensions · `claude/cl-28-planned-suspensions` · Claude (Account 1)

- `myapp.test_planned_suspensions`: 14 tests, OK. Without the `router.py` / `planner.py` / `planned.py` / `transit.py` changes: 14 errors (no `closed_stops`, `suspensions` or `suspensions_at`). Reproduced first: Times Sq to W 168 St on Saturday 11:00 (2017 timetable) with the 1 closed from 125 St to 191 St still gave the 1 straight through; now the 1 to Columbus Circle and the A.
- `python manage.py check_journeys`: 600 journeys (40 new planned-work ones, each from one side of a closed stretch to the other), 0 wrong, 6 step-free trips refused (as before). With the planner ignoring the suspensions, 13 of the 40 are flagged "rides through planned work though another way exists".
- `python manage.py test myapp`: 680 OK. `npm test`: 145 pass, 0 fail.
- Not checked against real MTA alerts (this workspace can't reach api-endpoint.mta.info: proxy 403). Whether the MTA names the end stations of a suspension (where trains turn) isn't verified; they're treated as closed for that line.

## 2026-12-24 · Codex · CX-11 (#38)

Three station catalog tests passed on the updated tree, covering response isolation, invalidation and exact lookup semantics. Reconciled with 95095a4. No live requests.

## 2026-12-23 · Codex · CX-11

Django 429 passed, JS 81 passed. On a3a6f61 versus CX-11, median of 31 warm RequestFactory calls to stations_api went from 0.752 to 0.0025 ms. One pass over 493 station IDs took 3.459 to 0.054 ms and all names took 21.429 to 0.070 ms. Exact 117,244 response bytes preserved. Traced retained allocations including the response variable and indexes went from 551,721 to 598,338 bytes. No SQL permitted in new SimpleTestCase tests. No production checks.


### CX-11 review on f4e8438

445 Django and 81 JS tests passed. Compared all 493 bundled rows against the original ID and case-insensitive name scans, including real duplicate 23 St entries, and compared the complete GET response byte for byte with JsonResponse of the source file.

Consumer audit on main and the new mode changes in #17, #28, #31, #36 and #37 found no in-place writes to shared catalog rows. Accessibility, arrivals, geocoding, planned work, planner, reliability, spelling, timetable and trains read rows or project new indexes. The exit, map and transit builders group input into new objects. Metro-North and LIRR build separate rail records. Transit combines references into a new lookup, and line_stops projects fresh stop dicts before lines.py adds step_free. Map data projects new dicts. Favorites coerces IDs to strings. Station pages spread into a fresh dict before adding transfers. The importer clears the local snapshot. Restart other processes after an out-of-process import, since other workers and their derived caches are independent. Keep catalog rows and nested lists read-only.


## 2026-12-24 · CL-27 twin elevators · `claude/cl-27-redundant-elevators` · Claude (Account 1)

- `myapp.test_redundant_elevators`: 13 tests, OK. Without the `accessibility.py` and `build_elevators.py` changes: 3 failures, 3 errors.
- `python manage.py test myapp`: 664 OK. `npm ci && npm test`: 145 pass, 0 fail.
- Data: the "Rebuild elevator data" workflow on `data-elevators-3` (run 51488421712): 398 accessible elevators (unchanged), 35 with a twin. The file was rebuilt from that run's logged diff. Checked: the only change is the new `twins` lists.
- Not run: a live outage at a twin elevator (none could be seen from here; the workspace can't reach the MTA feed).
## 2026-12-23 (late) · CL-26 live feed clock · `claude/cl-26-live-feed-clock` · Claude (Account 1)

- `myapp.test_live_feed_clock`: 6 tests, OK. Before the `planner.py` change: 4 failures, 1 error (only the fresh railroad feed passed).
- `python manage.py test myapp`: 649 OK. `npm test`: 145 pass, 0 fail.
- Not checked against real MTA feeds (this workspace can't reach api-endpoint.mta.info: proxy 403).

## 2026-12-24 · Codex · CX-12 (#39)

Nine tests passed across query budgets, feedback throttling, admin throttling and rate limits. Reused the prior synthetic workload measurements. The socket guard covers connect only. Reconciled with 95095a4. No live requests.

## 2026-12-23 · Codex · CX-12

Django 431 passed, one opt-in benchmark skipped. JS 81 passed. Ran opt-in bursts separately at 100, 1,000 and 10,000 requests and profiled the 13 routing cases. See docs/backend-workload.md. No production checks.

## 2026-12-23 (evening) · CL-23 voice guidance on `claude/cl-23-voice-guidance` · Claude (Account 1)

- `python manage.py test myapp`: 622 OK. `npm test`: 105 passed (10 new in `voice.test.mjs`; they fail without `voice.js`).
- `python e2e/nav_sim.py` against a local server: 36/36. The new voice check uses a fake speech engine that works
  like the browser's (one sentence at a time, `cancel()` cuts it off). With `main`'s `nav-live.js` it fails:
  "The subway entrance is on your ahead." is cut off and never heard.
- Simulated speech, GPS and clock only. Not tried on a phone, with a real voice, or with the screen locked.

## 2026-12-24 · Codex · CX-13 (#40)

Both recovery tests passed with NYC_RECOVERY_DRILL=1 and local PostgreSQL 16.2 binaries, including startup timeout cleanup. Reconciled with 95095a4. No live requests.

## 2026-12-23 · Codex · CX-13

PostgreSQL 16.2 custom-format dump and transaction restore to an empty second database passed. Full Django suite with NYC_RECOVERY_DRILL=1 passed 428 tests. JS 81 passed. No launch of external services. No production checks.


### CX-13 review, based on f4e8438

PostgreSQL 16.2 tools on PATH, isolated Linux test environment. `NYC_RECOVERY_DRILL=1 python manage.py test myapp.test_recovery` passed 2 tests, including the timeout and cleanup failure simulation. `NYC_RECOVERY_DRILL=1 python manage.py test myapp` passed 444 tests. `npm test` passed 81. The disposable cluster used only its private socket and the child environment excluded service credentials. Verified both owners and rechecked the original rows after the restore-only insert. No production recovery or recovery-time claim.

## 2026-12-23 (evening) · CL-25 Push alerts retry · `claude/cl-23-push-alerts-retry` · Claude

- The workflow's own `run:` script, executed locally against a stub server (short delays): 502, 502, 200 →
  3 requests, exit 0. Six 503s → 5 requests, exit 22. 401 → 1 request, exit 22. 404 → 1 request, exit 22.
  Nothing listening → 3 connection attempts (RETRIES=2), then a failure. curl 8.5.0 (the version on ubuntu-24.04 runners).
- `python manage.py test myapp`: 622 OK. `npm ci && npm test`: 95 passed, 0 failed (no app code changed).
- Not run: the real workflow against production (the workspace can't reach the live site). It runs on its
  schedule after merge, or by hand from Actions → Push alerts → Run workflow.

## 2026-12-24 · Codex · CX-15 (#74)

Documentation only. Reused the recorded PostgreSQL runs because the procedure and settings are unchanged. Reconciled with 95095a4. No live requests.

## 2026-12-23 · Codex · CX-15

Three local PostgreSQL runs and one assertion replay. Eight workers used 8 versus 200 backend PIDs for 200 reads. All reconnected after a client disconnect. Explicit cleanup reduced attached snapshot handles from 8 to 0. No production checks.

## 2026-12-23 (late) · CL-24 build-phase diagnostics · `claude/cl-24-timetable-timeout` · Claude (Account 1)

- `myapp.test_timetable_timeout`: 8 tests, OK. Without the `timetable.py` change, the 3 new `BuildPhaseTests` error.
- `python manage.py test myapp`: 651 OK. `npm test`: 145 pass, 0 fail.
- Not run on Render (no access from this workspace).

## 2026-12-25 · Codex · backend queue

Three station tests and 172 JS tests passed on #38 at 8836fe0. Three local PostgreSQL drills on #74 at
9fe6f84 reproduced the connection counts. [2,000 offline journeys](CODEX_BACKLOG.md#expanded-offline-baseline)
had five warnings and ten refusals. Narrow replay on 47cf0c1 retained two warnings and all refusals.

## 2026-12-24 · Codex · integration checks

On 95095a4 and 139e7d8, a local three-way merge rehearsal combined #73, #33, #34, #38, #40, #39 and #74 in that order without
conflicts. Only documentation changed from 051a6bb to 95095a4. Targeted suites passed on the reconciled trees
(82 feed and transit, 22 combined PostgreSQL counter and metrics, 3 station catalog, 2 opt-in PostgreSQL recovery,
9 workload and rate limit tests). Some suites overlap. No production or load tests. See [routing results](CODEX_BACKLOG.md#routing-verification).

## 2026-12-23 (evening) · CL-24 timetable child timeout · `claude/cl-24-timetable-timeout` · Claude

- `myapp/test_timetable_timeout.py`: 5 tests. Before the fix, 4 fail (3 failures, 1 error); the 5th (child can't start → in-process) passes both before and after.
- `python manage.py test myapp`: 642 OK. `npm test`: 105 passed, 0 failed.
- Not reproduced on Render itself (no access from this workspace). The production state matches the code path (BUG-53).

## 2026-12-23 (evening) · CL-06 PR #5 with `main` 0d53841 merged in · Claude

- `python manage.py test myapp`: 631 OK (1 new: `SuspendedLineTests`, which fails without the fix).
  `npm test`: 95 passed, 0 failed.
- `python manage.py check_journeys`: before the fix, 560 journeys and **1 wrong** (302 → 156 with the
  1/D suspended used the 1 though the C was a short walk away). After: **0 wrong**, 6 step-free trips
  refused (the same as `main`).

## 2026-12-23 · CL-21 combined entrance types on `claude/cl-21-combined-entrances` · Claude (Account 1)

- `python manage.py test myapp`: 582 OK (12 new in `test_build_exits.py`; they error or fail without the change,
  and the shipped-data test fails with `main`'s `exits.json`). `npm test`: 95 passed.
- `python manage.py check_journeys`: 560 journeys, 0 wrong, 6 step-free trips refused (elevators out in the cases).
- Exits workflow runs 51350340080 (full rebuild, no corners CSV: 485 stations / 2039 exits, corners lost, not used)
  and 51350942183 (`--kinds-only`: 489 / 2058, the 4 kind changes listed in HANDOFF, `exits-out-3`).
## 2026-12-23 · IN-16 LIRR zone fares on `claude/in-16-lirr-zone-fares` · Claude (Account 2)
- `python manage.py test myapp` (serial): 564 OK, 9 new in `test_lirr_zone_fares.py`; `test_nav.test_unknown_zone_says_so`
  now uses a station with no zone (Ronkonkoma is priced). `npm test` unchanged. Note: `--parallel` hides a failing test's
  details behind "cannot pickle 'traceback' object"; run serially to see it.
## 2026-12-23 · CL-22 missed trains on `claude/cl-22-missed-train` · Claude (Account 1)

- `python manage.py test myapp`: 611 OK before one test was extended; `myapp.test_phase2` with it: 53 OK. `npm test`: 101 passed (6 new).
- `check_journeys`: 560 journeys, 0 wrong.
- `e2e/nav_sim.py` (Chromium, local server): 43/43. With `main`'s scripts the new missed-train and connection checks fail.
- Simulated GPS, clock and trips only: not tried on a phone or underground.

## 2026-12-23 (afternoon) · CL-20 with `main` merged and Metro-North ids · Claude (Account 1)
- `python manage.py test myapp`: 588 OK on `claude/cl-20-rail-cancellations` (2 new `ShippedDataTests`; the
  Metro-North one fails with `main`'s `mnr.json.gz`: 0 ids for 23,772 trains). `npm test`: 95 passed.
- Real data: 704 Metro-North trains on Tue 5 Jan 2027; cancelling `246141024614202+2566680+0` (MNR-3) leaves 795
  of 796 route starts.
- IN-08 (#46) with `main` merged: 576 OK, `npm test` 95 passed.
## 2026-12-23 · CL-20 (BUG-41) on `claude/cl-20-rail-cancellations` · Claude (Account 1)
- `python manage.py test myapp`: 570 OK (15 new in `test_rail_cancelled.py`; all 15 fail or error without the
  code change). `npm test`: 95 passed, 0 failed. The MTA hosts can't be reached from the sandbox; the suite handles
  that, as before.
- Rebuilt LIRR data (Actions run 51303557810): 882 patterns, 1751 trains, all with trip ids; covers
  20261222–20270228. 876 patterns load after the station check.
- Reviews: the #46 merge with `main`, resolved locally, passes 560 tests. If the Metro-North `continue` is dropped,
  11 of the 16 `test_mnr_fares` tests fail. #50 merged with `main` locally: 558 OK, plus six express corridors
  planned on the 2017 fixture. #44: 446 OK, three JFK trips planned on the fixture.

## 2026-12-23 (evening) · CL-08 PR #6 second review fix · Claude

- Docs only (`docs/deploy-and-rollback.md`, DECISIONS, BUGS, TASKS, HANDOFF, CHANGELOG). Local app suites
  not re-run, as the reviewer allowed for a docs-only change under D-011. Required GitHub CI runs on the push.
- Checked by reading GitHub check runs on `main` (no production access from here): `f84ec27` all checks
  green by 16:40:56 UTC; Production runs main cancelled on `1bae4ac`, `dea3211`, `408b33f`, `4317224`, `ac02e66`.

## 2026-12-23 · CL-08 PR #6 with `main` merged in (latest: fa686ed) · Claude

- Docs only. `python manage.py test myapp`: 622 OK. `npm ci && npm test`: 95 passed, 0 failed (on `main` fa686ed merged in).
- Earlier merges on this branch: e663a18 (471 OK, npm 82/82), fd5d8dc (513 OK, npm 82/82), 48a9f39 (552 OK, npm 90/90), 37ef6c8 (555 OK, npm 95/95), d9afc73 (571 OK, npm 95/95). Only shared
  docs conflicted each time, no code. CL-01's text in `deploy-and-rollback.md` uses the new D-006 option letters.

## 2026-12-21 · CL-08 branch (`claude/cl-08-render-auto-deploy`) · Claude

- Docs-only change (no code). `python manage.py test myapp`: 362 tests, OK.
  `npm test`: 76/76 pass, after `npm ci`. Without `node_modules`, 2 files
  (`components.test.mjs`, `i18n-render.test.mjs`) fail to load. That's the environment, not the code.
- MTA feed requests were refused by the workspace network during the Django run. The tests don't
  depend on them.
- Not run: Browser tests (no code changed), search suite (Muse's area), and any check on production
  or the Render dashboard (the workspace can't reach either).

## 2026-12-23 · Integration of #25, #30, #17, #37, #36, #35 on `main` 48a9f39 · Claude

- Merged one at a time in dependency order, each after an independent review of its updated head and green
  CI and Deploy + Browser tests on that head; CI on `main` checked between merges.
- Combined run on `main` 48a9f39: `python manage.py test myapp` 552 OK; `npm test` 90/90. Browser tests on
  `main` dispatched (see the run on 48a9f39).
- Browser tests on #37 failed once (Firefox desktop `/stops/` load timeout, BUG-40); the one re-run passed.
- Follow-up branch `claude/int-01-rail-feed-followups`: 3 new tests, all fail without the fix.

## 2026-12-23 · CL-16 PR #35 review fix + `main` merged in · Claude (reviewing session)

- `python manage.py test myapp`: 460 OK (4 new in `test_elevator_entrances.py`: blocked station gets no elevator note,
  non-accessible station gets none, unchecked outages flag the note, checked outages don't). The blocked, non-accessible
  and unchecked tests failed before the fix. `npm test`: 83 passed, 0 failed (1 new: "may be out of service" note).
- Merge of `main`: only `docs/CHANGELOG.md` and `docs/TEST_RESULTS.md` conflicted (kept both sides); no code conflicts.
  MTA hosts are unreachable from the sandbox, as expected; the suite handles that.

## 2026-12-23 · CL-16 · Claude (Account 1)

- `python manage.py test myapp`: 441 OK. `npm test`: 82 passed, 0 failed.
- The MTA's equipment list was fetched by GitHub Actions (run 51266170325): 398 accessible elevators, 190 from the street.
  All matched to our stations by id. I read every street place in the result by eye.
- Three CL-12 tests moved from 137 St (its elevators are now known) to Harlem-148 St; same assertions.

## 2026-12-23 · CL-09 stage 3 PR #36 review fixes (railroad layers) · Claude (reviewing session)

- `python manage.py test myapp`: 463 OK (MTA live feeds unreachable from this machine, handled as before).
- `npm test` (after `npm ci`): 87 passed, 0 failed. New `rail-layers.test.mjs` (6 tests: Metro-North hidden with its
  switch off, shown when on, focused or in a trip; LIRR unchanged; switch choice per station kind; map.js uses the
  shared rule). It fails on the previous head 669bbc3 (the helpers didn't exist).
- Not run: Browser tests (by hand on GitHub), search suite (search untouched).

## 2026-12-23 · CL-09d PR #37: railroad holidays off-peak, intermediate-fare wording, with #17's update merged in · Claude (reviewing session)

- `python manage.py test myapp`: 475 OK. 5 new in `test_mnr_fares.HolidayTests` (Fordham -> Grand Central arriving 08:35 on 25 Dec 2026 and 1 Jan 2027 off-peak $5.25; Grand Central -> Fordham 17:00 on Thanksgiving 2026 off-peak; an ordinary weekday 08:35 still peak $7.25; LIRR Jamaica -> Penn 08:35 on Christmas off-peak; holiday dates 2026-2028). The 4 holiday tests failed on the old `fares.py`; the ordinary-weekday one passed both before and after.
- `npm test`: 81 passed, 0 failed. MTA live feeds unreachable from this machine, as expected.

## 2026-12-23 · CL-09 PR #17: Metro-North licensing, footer credit, live-train feed fix · Claude (reviewing session)

- `python manage.py test myapp`: 459 OK (1 new: `/api/trains/` never fetches the LIRR or Metro-North feed; it fails on the old `trains.py`). `npm test`: 81 passed, 0 failed.
- MTA live feeds unreachable from this machine, as expected. Not run: Browser tests (run on GitHub after push).

## 2026-12-23 · CL-15 PR #30 with updated CL-14 (board direction key, CL-09 stage 1) merged in · Claude (reviewing session)

- `python manage.py test myapp`: 463 OK. `npm ci && npm test`: 81 passed, 0 failed.
- Only shared docs conflicted (HANDOFF, TEST_RESULTS), no code. Removed the unused `DAY_SECONDS` in `buses.py`.
## 2026-12-23 · IN-60 service-worker audit · Claude (Account 2)

- `npm test`: 92 passed, 0 failed (10 new in `sw-runtime.test.mjs`; 6 of them fail on the old `sw.js`).
- `python manage.py test myapp`: 460 OK (no Python change; `test_service_worker_is_served_from_the_root` still passes).
- Not run: real-device offline checks (iOS standalone, airplane mode): need a phone (IN-62 / AD-03).

## 2026-12-23 · CL-14 PR #25 board direction-key fix, `main` (CL-09 stage 1) merged in · Claude (reviewing session)

- `python manage.py test myapp`: 452 OK (1 new in `test_live_cancelled.py`; it fails without the fix).
- `npm ci && npm test`: 81 passed, 0 failed. MTA hosts unreachable from here; the suite handles it.
- Only shared docs conflicted in the merge (CHANGELOG, TEST_RESULTS), no code.

## 2026-12-23 · CL-15 · Claude (Account 1)

- `python manage.py test myapp`: 447 OK (11 new in `test_midnight.py`; 9 failures without the fix).
- Before/after on the 2017 test timetable, 40 random station pairs each at 12:00, 23:00, 23:30 and 23:50: no trip got
  slower and midday is identical. Pairs with no timed answer went from 0/2/3/3 to 0; at 23:50, 6 more got faster (mean 15 min).

## 2026-12-23 · CL-14 · Claude (Account 1)

- `python manage.py test myapp`: 430 OK (9 new in `test_live_cancelled.py`; 8 of them fail without the fix).
- JavaScript unchanged. Real live feeds can't be reached from this machine: tests use feeds built in protobuf.

## 2026-12-23 · CL-04b review fixes · branch `claude/cl-04b-walk-metrics` · Claude

- `python manage.py test myapp`: 429 OK (1 new: a database error mid-flush keeps the unwritten counts,
  doesn't repeat written ones, and still closes the connection). Mutation check: without the restore,
  it fails. `npm test`: 82/82 (1 new: `oncePerJourney`).

## 2026-12-22 · CL-04b walk counters · branch `claude/cl-04b-walk-metrics` · Claude

- `python manage.py test myapp`: 369 OK (7 new in `myapp/test_walk_counts.py`). Mutation check: with no
  count on cache hits, `test_routed_cached_failed_and_busy_answers_are_told_apart` fails.
- `npm test`: 76/76 (no JS tests for `nav-live.js`; the module still imports cleanly in Node).

## 2026-12-23 · CL-09 PR #15 with `main` a3a6f61 (CL-13) merged in · Claude

- `python manage.py test myapp`: 442 OK. `npm test`: 81 passed, 0 failed. Only shared docs conflicted; CL-13 changed only `timetable.py` service-day maths, which Metro-North doesn't touch at build time.

## 2026-12-23 · CL-09 PR #15 with `main` b74454a merged in, Muse's review items · Claude

- `python manage.py test myapp`: 436 OK (15 in `test_mnr.py`, 4 new: shuffled stop_times, oversized
  download, oversized unzip refused before extracting, bad file logged once then retried when it changes,
  plus `status()` loading the data). `npm test`: 81 passed, 0 failed.
- Only shared docs conflicted in the merge, no code.

## 2026-12-22 · CL-09 Metro-North stage 1 · 309df94 · Claude

- `python manage.py test myapp`: 373 tests, all pass (11 new in `test_mnr.py`). Live MTA feeds
  are unreachable from the sandbox; the suite handles that as before.
- `npm test`: 76 tests, all pass (after `npm ci` installed `linkedom`; without it 2 files fail to import).
- Real-feed build, workflow "Build Metro-North data" run 51127288539: success. 6 lines, 112
  stations (94 step-free), 889 timetable patterns, 23,772 trips, dates 20261217–20270523. Every
  line's patterns start at Grand Central or a branch junction (Stamford, Bridgeport, Croton-Harmon).
- Not run: Browser tests (no page changed), search suite (search untouched).

## 2026-12-23 · PR #16 with `main` b74454a merged in · Claude

- `python manage.py test myapp`: 427 OK. `npm test`: 81 passed, 0 failed.
- Only shared docs conflicted, no code. The MTA live feeds can't be reached from this machine.

## 2026-12-22 · CL-13 before PR #16 · Claude

- `python manage.py test myapp`: 368 passed, 0 failed (6 new in `test_timetable_dst.py`; those fail
  on `main` with 4 failures and 1 error). The MTA feeds were unreachable from the test machine, so
  live-feed code ran its offline paths.
- `npm test`: 76 passed, 0 failed.
- Browser tests not run: no page or script changed.
## 2026-12-23 · PR #12 (CL-01) with `main` b74454a merged in, Muse's hardening · Claude

- `python manage.py test myapp`: 446 OK (25 in `myapp/test_deploy_check.py`, 6 new: junk or non-string
  `version` is "unknown", oversized health body, annotation escaping, https-only `--site`, bounded
  `--wait-minutes`, SHA-only `--expected`). `npm test`: 81 passed, 0 failed.
- Only shared docs conflicted in the merge, no code. The MTA live feeds can't be reached from this machine.

## 2026-12-22 · CL-01 production version check · branch `claude/cl-01-deploy-check` · Claude

- `python manage.py test myapp`: 381 tests, all pass (19 new in `myapp/test_deploy_check.py`: compare,
  polling through a cold start, wait running out, exit codes and annotations, health parsing, git
  ancestry on this repo's history). Run with `TIMETABLE_DOWNLOAD=0`; the MTA live feeds aren't
  reachable from the agents' workspace, which the suite already tolerates.
- `npm test`: 76 tests, all pass.
- Local run of the script against an address with nothing listening: reports "down", exit 1.
- Not run: the workflow itself against production. A new workflow can only run once it's on `main`
  (push trigger and Run workflow both need that), and the workspace can't reach the live site.
  First real run: the push that merges this.

## 2026-12-23 · Codex · CX-09

Django 426 passed and JS 81 passed with zero failures. Measured tracemalloc peak bytes around notify_changes for one user with one unchanged saved line. Compared #26 (29da71d) with descending keyset pages at 100, 1,000 and 10,000 devices respectively. Peaks went from 95,595 to 97,914, from 1,023,801 to 920,873 and from 10,374,011 to 1,004,384. At 10k the two elapsed samples increased from 0.541 to 0.730 s and 0.775 to 0.885 s. Each page adds reads. Separate local single-source HTTP bursts of 100, 1k and 10k requests to the push key endpoint hit rate limiting in larger bursts and cannot establish multi-user capacity. Local SQLite and mocked delivery only. No production checks.

## 2026-12-23 · Codex · CX-01

Django 425 passed, JS 81 passed, zero failures. With one user and 100 unchanged devices, CaptureQueriesContext around notify_changes measured 101 statements on b74454a and 2 after batching. Local SQLite and mocked delivery only. No production checks.

## 2026-12-23 · CL-06 (PR #5) with `main` b74454a merged in · Claude

- `python manage.py test myapp`: **429 tests, all pass** (includes 8 in `myapp/test_trip_alternatives.py`,
  2 of them new for Muse's review: a walk start to a step-free nearby station is offered and graded,
  and it's never used when that station's elevator is out).
- `npm test`: **81 tests, all pass**.
- Mutation check: with `boardable` removed from the walk-start search and `drop_unsafe` disabled,
  2 step-free tests fail.
- Clark St → W 42nd on the merged code: still 2/3 and A/C at 08:30, 12:00 and 18:30.
  Jay St → Times Sq is the same as `main`.
- Not done: checking against the current MTA service. This workspace can't reach the MTA feeds or
  production (proxy 403), so the checks use the bundled 2017 timetable. Please check on the live site after deploy.

## 2026-12-23 · PR #10 with `main` 9d87a12 merged in · Claude

- `python manage.py test myapp`: 421 OK. `npm test`: 81 passed, 0 failed.
- Only shared docs conflicted, no code. The MTA live feeds can't be reached from this machine.

## 2026-12-23 · PR #4 with `main` 2e0c0d3 merged in (CL-12 + CL-02 together) · Claude

- `python manage.py test myapp`: 421 OK. `npm test`: 80 passed, 0 failed.
- Only shared docs conflicted; no code conflict. Independent review: Claude Account 2, approve
  (`docs/reconciliation-2026-12-23.md` on `claude/infra-backlog`).

## 2026-12-22 · CL-02 trip-card follow-up · branch `claude/cl-02-bus-feed-refresh` · Claude

- `python manage.py test myapp`: 370 tests OK. `npm test`: 77/77 (1 new: `busScheduleOutdated`).
- Rendered `optionCard` and `routeSummary` with an outdated Q43 leg in linkedom: the flag, the note and
  no contradictory "Scheduled times" line. `git merge-tree` with PR #2: code merges cleanly; only
  CHANGELOG/HANDOFF/TEST_RESULTS conflict, as before.
- Bus feed re-check `data-bus-5` (run 50965232134): succeeded; MTA bus feed still ends 2027-01-02.
- BUG-34 (stand-in day skips holidays): 375 Django tests OK (5 new in `StandInDayTests`). Mutation check:
  with the holiday skip removed, 2 of them fail. On the bundled data, Mon–Fri 4–8 Jan now borrow
  21–23 Dec and 17–18 Dec instead of the recess week and 31 Dec / 1 Jan.

## 2026-12-21 · CL-02 branch `claude/cl-02-bus-feed-refresh` · Claude

- `python manage.py test myapp`: 370 tests OK (8 new in `myapp/test_bus_feed.py`). The MTA live
  feeds can't be reached from the agent sandbox; the tests don't need them.
- `npm test`: 76/76 pass (no JS changed).
- Bus rebuild workflow on `main`'s code (`data-bus-3`, run 3): succeeded, 399 routes, 9,319 patterns,
  but the MTA feeds still end **2027-01-02**. Output `bus-out-3` not merged: same coverage.
- Edited workflow on this branch (`data-bus-4`, run 50737670460): succeeded. Read 12 days left, rebuilt,
  printed the expiry warning, compared end dates (bundled 20270102 = MTA 20270102). A push always
  publishes, so `bus-out-4` exists, with the same coverage. The scheduled-only path (skip when more than 45 days
  are left) can't be tested before merge: GitHub runs schedules on `main` only.
- CI and Deploy on cedd8a7: passed (Tests job; deploy skipped off main).

## 2026-12-21 · CL-12 Muse follow-up · branch claude/cl-12-step-free-safety · Claude

- Test-only change: `myapp/test_phase2.py` (Jay St step-free journey) now asserts the label matches
  the grade exactly: `verified` has "step_free" and not "step_free_unverified", `unverified` the
  reverse (Muse's suggestion on PR #2).
- `python manage.py test myapp`: 408 tests, OK. `npm test`: 79/79 pass (after `npm install` for
  linkedom; without it 2 files fail to load). Browser tests not re-run: no app code changed.
  The live MTA feeds can't be reached from the agent sandbox (pre-existing; those tests get no data).

## 2026-12-20 · CL-12 step-free safety · branch claude/cl-12-step-free-safety · Claude

- Baseline on `main` e745910: `python manage.py test myapp`: 362 tests, OK. `npm test`: 76/76 pass.
- On the branch (99b8169): `python manage.py test myapp`: 392 tests, OK (30 new in
  `myapp/test_step_free_safety.py`). `npm test`: 76/76 pass.
- Mutation check: removing the outage filter for address starts/ends makes 2 of the new tests fail.
- GitHub Actions on 1da67cf: "CI and Deploy" success, "Browser tests" (Playwright + Lighthouse,
  local server) success: https://github.com/adityaya2507/NYC-Transit/actions/runs/50690746384
- The live MTA
  elevator feed can't be reached from the agent sandbox, so outage-name matching was tested on
  sample outages only. Some older tests try the feed and quietly get no data (pre-existing).
- After the PR #2 review (step-free grades): `python manage.py test myapp`: 408 tests, OK
  (16 new in `myapp/test_step_free_safety.py`: grade unit tests, end-to-end `/api/trip/` on both
  planners for feed down, unmatched outage, chosen blocked end, chosen inaccessible start, unknown
  entrance, no options). `npm test`: 79/79 pass (3 new in `trip.test.mjs` for the rider-facing
  notes; the i18n test checks the new strings in all six languages). Mutation check: making
  `grade()` ignore unknown outages and entrances fails 7 tests. Skipped: Playwright/Lighthouse
  locally (run the "Browser tests" workflow on the new head; it's a manual workflow).

## 2026-12-23 · CL-19 · Claude (Account 1)

- `npm test`: 87 passed, 0 failed (5 new, on simulated noisy walks). No Python changed.
- `e2e/nav_sim.py` in Chromium with fake GPS, local server: 35 of 35 checks passed.
- Simulations only: no real phone, street or GPS was used.

## 2026-12-23 · CL-18 · Claude (Account 1)

- `python manage.py test myapp`: 488 OK (9 new in `test_transfer_times.py`). No JavaScript changed.
- `check_journeys` now also requires the MTA's change time at every change: see the "Journeys" CI job on the PR.
- Effect on 78 sample trips against CL-17: 58 arrive at the same time, 20 later (8 minutes on average, 30 at most), none earlier.
  Trips with a change under 3 minutes went from 19 to 7, all across the platform.

## 2026-12-23 · CL-17 · Claude (Account 1)

- `python manage.py test myapp`: 463 OK. `npm test`: 81 passed, 0 failed.
- `check_journeys`: 560 journeys, 0 wrong, 6 step-free trips refused (checked by hand: the elevator that's out is on the only way
  there, or the line barely ran on that 2017 day). An earlier 500-journey version of the check, before the fixes: 57 rule breaks.
- Two older tests expected the old answers (Jay St to Times Sq now uses the passage from Port Authority); updated.

## 2026-12-21 · CL-06 (PR #5) · claude/cl-06-trip-alternatives · Claude

- `python manage.py test myapp`: **368 tests, all pass** (includes the 6 new ones in
  `myapp/test_trip_alternatives.py`).
- `npm test`: **76 tests, all pass**.
- The new tests fail on the old planner (3 failures, 1 error), so they catch BUG-01.
- An early version broke `test_phase2.test_brooklyn_to_midtown_weekday` (a walk-start trip pushed
  out A → 2). Fixed by keeping walk-start trips to the "other line" slot. Jay St → Times Sq now
  matches `main` exactly.
- Not run: Browser tests (Playwright + Lighthouse) and the search suite. No UI or search change.
  The workspace can't reach the MTA feeds or production.

## 2026-12-20 · live frontend & mobile UX audit · 7f51d9b / e745910 · Gemini

- Desktop (`1440×900`, warm Render instance): HTTP `200`, `DOMContentLoaded` 1,022 ms, `load` 1,258 ms, `networkIdle` 1,803 ms. Zero JS console errors across `/`, `/plan/`, `/map/`, `/lines/`, `/stations/`, `/station/389/`, and `/profile/`.
- Mobile (`390×844`): verified bottom tab bar, Home, Plan (including autocomplete, route preview, and navigation mode), Explore, and Status.
- Static WCAG contrast check (`site.css` tokens): light `--faint` `#8A9099` is `3.22:1` on `#FFFFFF` / `2.87:1` on `#F1F2F4`; dark `--faint` `#767C85` is `4.19:1` on `#17191C`.
- Skipped: Django and JS unit suites (docs-only PR, no application code changed); raw XHR status/timing capture unavailable in headless browser surface. See `docs/GEMINI_BACKLOG.md`.

## 2026-12-20 · production check · 7f51d9b · Claude

- `/api/health/` on production: ok, `version` 7f51d9b (= `main`), timetable ready (5,598 patterns),
  buses ready (9,319 patterns, covers 2026-10-08 → 2027-01-02), LIRR ready (858 patterns), Neon ok
  (96 ms), no CSP reports.
- Cold start: home page 26.9 s after idle (BUG-06).
- No code changed, so the suites weren't re-run.

## 2026-12-10 · Session B release · 355b010 / 7f51d9b

From `docs/final-report-2.0.md` § Test results: both GitHub workflows ("CI and Deploy", "Browser
tests") passed on each `nav-work-N` branch before `main` was fast-forwarded. Search suite (157
queries) not re-run on production. Last run (Session A): 87% first hit, 93% top five.

## CX-09 · 2026-12-23 · stacked on #26 at 757959f

- Django 433 and JS 81 passed. All six focused PostgreSQL 16.2 push tests passed, including the 501-device case with four SQL statements, two owners and no sends.
- [Mixed owner measurements](https://github.com/adityaya2507/NYC-Transit/pull/27#issuecomment-7982338112) on the same push implementation show lower memory but more reads and slower local checks at 10k devices. Require independent security review and repeat after #26 lands.

## Codex integration · 2026-12-23

Reconciled with main d9afc73. Combined local tree for #26, #33, #34, #38, #39 and #40 ran 592 Django tests with the recovery drill enabled, 590 passed and 2 skipped. JavaScript 95 passed. Exact-branch CI and independent review remain required. No production tests.

## 2026-12-20 · Codex · backend audit on e745910

- Python 3.12, SQLite, `python manage.py test myapp` passed 362, failed 0. Node 24, `npm test` passed 76, failed 0, skipped 0.
- [Local query counts and synthetic timings](CODEX_BACKLOG.md#local-evidence). No live load, PostgreSQL, browser or search checks for this documentation proposal.

## 2026-12-28 · CX-49 · Codex

At 8e31483, [500 local journeys](cx49/README.md) had zero checker errors, two permitted refusals. All 12 paired outputs matched. Four blocked callers shared one loader in both trials.
