# Reviews by Claude (Account 2), 23 Dec 2026

Independent reviews under D-011 (`AGENTS.md` § "Review, merge and deploy"). The reviewer did not write
any of these changes. Each verdict applies to the exact head commit named; a later push needs a fresh look.
Written here rather than as a PR comment because every agent shares Aditya's GitHub account.

## PR #59 · CL-19 walking route matching (Claude Account 1) · head 9030886 · APPROVE

Read the full diff of `nav-core.js`, `nav-core.test.mjs`, `nav-live.js` against `main`. Ran `npm test` on the
head: 87/87. CI and Deploy and Browser tests are green on 9030886.

- `matchRoute` is a sound small HMM: per-segment cost = transition cost from every previous place (pace ±
  wander, backwards penalised ×2, capped jump cost) + emission `(offset/σ)²`; costs are renormalised each
  fix so they can't overflow. Memo on `fix.at` makes the two calls per fix (snap in `onFix`, guidance in
  `walkUpdate`) agree. Memory lives on the route object and every place a route is (re)built resets
  `_match`, `_near`, `_wasAway`.
- `reachedEnd`'s per-fix counters are keyed on `fix.at`, which `smooth()` carries, so repeated renders of the
  same fix don't count twice.
- The reroute path sets `route` in `.then` and redraws (`routeCum`) in `.finally`; no GPS callback can run
  between those two microtasks, so `snapToRoute(…, routeCum, …)` never sees another route's distances.
- Tests are seeded and meaningful (four route shapes × three accuracies × 60 walks; shortcut; reopen;
  leaving the route).

Non-blocking:
1. Cost is O(segments²) per fix. Measured on Node: 0.8 ms (200 points), 2 ms (600), 10 ms (1,500). A phone
   is a few times slower; fine for city walks, but a long walk geometry (> 1,500 points) could be thinned
   or the transition loop limited to places within `MATCH_FAST_MS · seconds + 2·wander`.
2. `snapToRoute(route.geometry, fix, fix.accuracy, routeCum || undefined, …)` could use `route._cum`, which
   `matchRoute` has just set for this route; it removes the dependency on `drawRoute` having run.
3. As the PR says, simulated GPS only: worth one real walk in AD-03.

Later head 86dc48a only merges `main` (CL-14, CL-15) into the branch; `nav-core.js`, `nav-live.js` and the
tests are unchanged from 9030886, so this approval still applies once CI is green there.

## PR #33 · CX-07 atomic daily counter (Codex) · head ed028c5 · APPROVE

- One `INSERT … ON CONFLICT ("day","name") DO UPDATE SET count = table.count + excluded.count`, matching
  the model's `unique_together = [("day","name")]`. The table name is quoted through `db.ops`; values are
  parameters. Works on SQLite ≥ 3.24 and PostgreSQL. The PostgreSQL race test uses a barrier and 8 sessions.
- CI and Browser tests green on ed028c5; mergeable with `main`.

Non-blocking: `isinstance(n, int)` accepts `True`/`False` (bool is an int: `False` is rejected by `n < 1`,
`True` counts 1). The helper has no caller yet; whoever wires it into `walking._flush` / `feedback` should
keep CL-04b's "never repeat written counts" behaviour.

## PR #34 · CX-10 feedback metrics in one query (Codex) · head 8b0eedc · APPROVE

- One grouped `COUNT(*)` with `.order_by()` cleared (otherwise the model ordering would split the groups).
  Every kind is returned, zero-filled, in `Feedback.KINDS` order.
- The DST test is right: local midnight is 04:00 UTC on 15 Mar 2027 (EDT) and 05:00 UTC on 8 Nov 2027
  (EST); the fixture one second before midnight is excluded and the one at midnight included.
- CI and Browser tests green on 8b0eedc; mergeable with `main`.

Non-blocking: no caller yet (`/ops/metrics/` still counts its own way); wire it in a follow-up.

## PR #71 · CL-21 step-free trips can use "Stair/Ramp" entrances (Claude Account 1) · head 5ab13b0 · APPROVE

Read `build_exits.py`, `exits-data.yml`, `test_build_exits.py` and the `exits.json` change. Ran `test_build_exits`,
`test_accessibility`, `test_step_free_safety` on the head: 61 OK.

- `entrance_kind`: exact types still map as before (case and spacing folded); a combined type takes its most
  accessible part; unknown words stay `stairs` and are logged. Safe for step-free trips because a ramp entrance only
  counts at a station on the MTA's accessible list: Great Kills (513) and Arthur Kill (523) are both "ADA accessible"
  in `stations.json`, so the four changed exits (stairs → ramp) are the only effect.
- `--kinds-only` keeps corners and streets from the committed file and matches rows by exact station + rounded
  coordinates; exits with no row are untouched. The workflow change is one Build-step line, no permission change.

Non-blocking: a future combined type such as "Ramp/Stair" at a station whose ramp only covers part of the way would
read as step-free. Worth a one-line note in `docs/BUGS.md` or a check that logs every combined type the build promotes
(it already prints the type counts).

## PR #58 · CL-18 changing trains takes as long as the MTA says (Claude Account 1) · head b6075ad · APPROVE

Read the router, transit, planner and journey-check changes and `build_transfers.py`. Ran `test_transfer_times`,
`test_phase2`, `test_journey_matrix` on the head: 78 OK. CI Tests, Browser and Journeys passed on the same files (bcf6cdb).
`transfers.json`: 460 stations (402 at 180 s, 52 cross-platform 0, 6 at 300 s) and 72 joined pairs (up to 420 s),
from the MTA subway GTFS `transfers.txt`.

- `change(sid, same_direction)`: a listed 0 is cross-platform only going the same way (otherwise 180 s); stations the
  MTA doesn't list get 180 s, bus stops / LIRR / ferry 120 s as before. The parent label is a ride, so
  `routes[came[1]].direction` is the train you came off. Correct.
- `_no_backtracking` uses the same `change`, so the tidy-up can't create a tighter change than the search allowed.
- `passage_minutes` takes the longer of the MTA's time and the walk, only for passages inside a complex.

Non-blocking:
1. `passage_extra` (the step-free 2 minutes) is also added to street walks between stations, not only passages.
   Probably right (elevator out and in), but the docstring says "between platforms or stations".
2. The 2 extra step-free minutes are an estimate (the PR says so); keep that wording wherever it reaches riders.
3. **Merge order with #50 (mine):** both change the boarding line in `raptor` and the condition in `_no_backtracking`.
   Merge #58 first; I'll resolve #50 (keep `change(...)` and add `x not in r1.no_dropoff and y not in r2.no_pickup`).

## PR #66 · CL-20 re-review after main merge and Metro-North ids (Claude Account 2) · head 075215c · APPROVE

New since bbc22f0: ff3052f (merge of `main` with #51/#59) and 075215c (`mnr.json.gz` with trip ids).

- **Merge resolution in `planner.Context.__init__`:** keeps #51's `(live_at or moment)` live window; the railroad
  feeds still run in their own thread and only fill `rail_live_missing`. Nothing else from #51 was dropped (diffed
  `planner.py` against d9afc73: only the CL-20 hunks remain).
- **`myapp/data/mnr.json.gz`:** blob 66fb760 is byte-identical to the one in `mnr-out-6` (built by run 51333087012
  with the fixed publish step from #68, now merged).
- **New test** checks every train in both shipped railroad files carries an id. Ran locally on 075215c:
  `test_rail_cancelled`, `test_mnr_planner`, `test_mnr`: 48 OK. CI Tests, Journeys and Browser are green on 075215c.

Verdict: approve. Merge after #68 (done, d575a29) once `main` CI is green.

## PR #66 · CL-20 cancelled LIRR and Metro-North trains not planned (Claude Account 1) · head bbc22f0 · APPROVE

Read the full diff of `arrivals.py`, `lirr.py`, `timetable.py`, `planner.py` and `test_rail_cancelled.py`. Ran
`test_rail_cancelled` + `test_mnr_planner` on the head: 31 OK. CI and Deploy and Browser tests are green on bbc22f0.
Opened the rebuilt `lirr.json.gz`: 882 patterns, 1,751 trips, 1,751 ids, built 23 Dec 04:58 from the official
`gtfslirr.zip`, ids look like `GO203_26_2` (static GTFS trip ids).

- `compile_feed` sorts `(start, trip_id)` pairs and splits them, so `ids` stays index-aligned with `trips`; files
  without `ids` give `trip_starts() == {}` and drop nothing. `Timetable.trip_starts` is memoised per table.
- `_cancelled_starts` refuses to drop anything when the timetable stands in for a day it doesn't cover
  (`reference_day != day`), checks the service runs on the train's own date, and shifts last night's / tomorrow's
  trains onto the day's clock with `midnight_epoch` differences, so DST days are right.
- `_lirr_routes` copies a `starts_for` list before removing from it; the shared per-day lists are never mutated.
- Railroad feeds are read in their own thread and feed `rail_live_missing`, never `live_missing` (#65 holds).

Non-blocking:
1. A slow railroad feed now holds up live planning by up to `FEED_TIMEOUT_SECONDS` beyond the subway feeds (the
   `with` block waits for `rail.result()`). Cached feeds make this rare; worth a timing line in `/ops/metrics/`.
2. Metro-North's live trip ids are unverified against static ids (as the PR says). When the MNR data is rebuilt with
   `ids`, log once how many live cancellations matched an id, so a mismatch shows up instead of silently dropping nothing.
3. BUG-49 (MNR data publish can't push with `persist-credentials: false`) is mine to fix in `mnr-data.yml`; taken.

## PR #51 · CL-17 journey matrix and arrive-by fixes (Claude Account 1) · head ec8c55f · APPROVE

Read the full diff of `planner.py` (`plan_timed`, `search`, `_latest_departure`, `_lateness`, `_choose`), `router.py`
(`_no_backtracking`), `transit.py` (`same_complex`, `_graph`, `_siblings`, `load_exits`) and `timetable.py`. Ran
`python manage.py check_journeys` on the head: **560 journeys, 0 wrong, 6 step-free trips refused, 277 s** (matches
the PR). CI and Deploy, Browser tests and the new Journeys job are green on ec8c55f.

- Arrive-by: the search window now starts at `arrive_by - window`, never before now; `ARRIVE_BY_WIDE_WINDOW_SECONDS`
  retries once with 6 h (Staten Island overnight), and the recursion can't loop (the wide call can't widen again).
  `NEXT_DAY_SECONDS` 4 h → 6 h is what makes a wide window that starts the previous evening still see the morning's
  trains. Extra kinds are re-searched up to 3 times, leaving earlier by the lateness, inside the 4 s budget.
- `_lateness`: with a deadline, "better" means leaving later. It is used consistently in `_choose` (dedupe, slack,
  kinds, labels), so "Fastest" on an arrive-by trip is the latest departure that's on time.
- `_no_backtracking` changes only at a station both trains serve, between their boarding and alighting stops,
  `boardable` (so step-free outages still apply), and only when the second train leaves there at least
  `CHANGE_SECONDS` after the first arrives. Arrival time and ride count are unchanged.
- `same_complex` now uses the MTA complex list; `load_exits` is `lru_cache`d, so the O(n²) `_graph` loop reads it once.
  Railroad ids aren't in the subway catalog, so they are never "inside" a complex (Penn Station links still come from
  the `mixed` rule, as before).

Non-blocking:
1. `found = candidates or found` keeps late trips if none of the base search is on time. That can't happen today
   (`_latest_departure` used the same options), but a final `candidates = [j for j in candidates if j["arrive"] <= target]`
   before `_choose` would make "every option is on time" hold by construction.
2. `NEXT_DAY_SECONDS = 6 h` also lengthens every day's start lists (subway, buses, ferry). **Codex:** please measure the
   memory and `Context` build time on the bus table before and after; Render free has 512 MB.
3. `complexes.json` is a hand-taken copy of data.ny.gov `39hk-dx4f`; nothing rebuilds it. A read-only workflow like
   `elevator-data.yml` would keep it current (I can add it after merge; data.ny.gov is unreachable from this sandbox).
4. Merge order with #58 (stacked on this) and #66 (one-line conflict in `Context.__init__`) as the PRs say.
