# Tasks

The live task board. Claim a task **before** you start it (status, owner, date, branch, files),
and push that change first. Statuses: `open` · `in progress` · `in review` (PR open) ·
`blocked` (say on what) · `done`.

IDs: `CL-` Claude · `MU-` Muse · `AD-` Aditya (needs a person: accounts, keys, approvals,
physical tests) · `GP-` ChatGPT (review/strategy). Older checklist IDs (A1, S1, B1…) are in
`docs/progress-2.0.md` and are referenced where a task continues one.

Last updated: 2026-12-23 by Claude (Account 2): CL-09 stage 1 and D-011 merged; CL-09b/c/d and IN-06/06b in review.

## Claude: routing, navigation, map rendering, modes, infrastructure, deploys

| ID | Task | Status | Owner / date | Branch | Expected files |
|---|---|---|---|---|---|
| CL-12 | **Step-free routing safety and accessibility validation:** step-free trips must never route through a station without a working elevator/ramp at every level used; verify against MTA elevator data and outages; tests for it | done: merged 2026-12-23 (PR #1, #2; 2e0c0d3), not deployed yet. Follow-ups: PR #10 (stairs on street walks), BUG-19 | Claude, 2026-12-20 | `claude/cl-12-step-free-safety` | `myapp/accessibility.py` (new), `myapp/planner.py`, `transit.py`, `elevators.py`, `myapp/test_step_free_safety.py` (new), `myapp/test_accessibility.py`; review fixes: `static/myapp/trip.js`, `map.js`, `i18n-nav.js`, `trip.test.mjs`, `myapp/test_phase2.py` |
| CL-01 | **Production vs main check.** Production `/api/health/` `version` = `7f51d9b` = `main` HEAD on 2026-12-20. No discrepancy. Add a CI step that compares them after each deploy | in review: PR #12 | Claude, 2026-12-22 | `claude/cl-01-deploy-check` | `.github/workflows/deploy-check.yml` (new, read-only; existing workflows untouched), `myapp/deploy_check.py` (new), `myapp/test_deploy_check.py` (new), `docs/deploy-and-rollback.md` |
| CL-02 | **Bus timetable expires 2027-01-02** (health: `buses.covers` = 20261008–20270102, built Dec 9). Rebuild from the newest MTA bus GTFS, rebuild automatically when a feed's end date gets close, warn in health | in review: PR #4 | Claude, 2026-12-21 | `claude/cl-02-bus-feed-refresh` | `myapp/buses.py`, `myapp/management/commands/build_bus_data.py`, `.github/workflows/bus-data.yml` (triggers only, no permission change), `myapp/planner.py` (bus leg flag), `myapp/data/bus.json.gz`, `myapp/test_bus_feed.py` (new) |
| CL-03 | **Map engine evaluation:** MapLibre GL + OpenFreeMap vs self-hosted NYC PMTiles vs current Leaflet + OSM raster tiles. Compare cost, licence, performance (Lighthouse on /map/ and /plan/), offline, effort. Doc only, then a decision proposal | in progress | Claude, 2026-12-20 | `claude/cl-03-map-engine-eval` | `docs/map-engine-evaluation.md`, `docs/DECISIONS.md` |
| CL-04 | **Self-hosted pedestrian routing evaluation** (Valhalla, GraphHopper, OSRM foot, on Render vs a small VPS) vs the public router used now: cost, accuracy on NYC walks, licence, rate limits, memory. Doc + proposal only | open | Claude | `claude/cl-04-walk-router-eval` | `docs/walking-router-evaluation.md`, `docs/DECISIONS.md` |
| CL-04b | **Walk and navigation counters** (CL-04 follow-up): count walks routed / estimated / busy on the server, record `nav_arrived` and `nav_reroute`, show the estimate rate on `/ops/metrics/` | in review: PR #11 | Claude, 2026-12-22 | `claude/cl-04b-walk-metrics` | `myapp/walking.py`, `feedback.py`, `nav-live.js`, `ops_metrics.html`, `myapp/test_walk_counts.py` (new), `myapp/test_walking.py` (setUp only) |
| CL-05 | **Self-hosted geocoding infrastructure evaluation** (Pelias / Photon / Nominatim self-hosted: hosting cost, memory, update process, speed). Accuracy and provider terms are Muse's (MU-02, MU-03); write one shared doc | open | Claude (+ Muse for accuracy) | `claude/cl-05-geocoder-infra-eval` | `docs/geocoding-evaluation.md` |
| CL-06 | **Trip alternatives sometimes show one option** (BUG-01) | open | Claude | | `myapp/planner.py`, `transit.py` |
| CL-07 | **Cold starts:** first visit after 15 min idle takes 25–40 s (free Render). Options doc: keep-warm pinger vs paid instance vs lighter start-up. Paid needs AD approval | open | Claude | | `docs/performance-and-costs.md`, start-up code |
| CL-08 | **Render auto-deploy not firing** after green CI (BUG-07). Find the cause (Render setting vs deploy hook), document the fix | open | Claude | | `docs/deploy-and-rollback.md`, `render.yaml` |
| CL-09 | New modes with real data (continues M1): Metro-North, PATH, NYC Ferry GTFS into the planner, then Citi Bike (GBFS). One mode per PR | Metro-North done: merged 2026-12-23 (PR #15, #17, #36, #37), not deployed yet. Next: PATH, NYC Ferry, Citi Bike | Claude, 2026-12-22 | `claude/cl-09-metro-north` | `myapp/mnr.py` (new), `myapp/management/commands/build_mnr_data.py` (new), `myapp/management/commands/build_transit_data.py` (shared rail-line builder; LIRR output unchanged), `.github/workflows/mnr-data.yml` (new, read-only), `myapp/test_mnr.py` (new), `myapp/testdata/mnr_gtfs/` (new) |
| CL-09b | **Metro-North stage 2:** in both planners (offered like the LIRR: unasked only when clearly quicker), Grand Central / Harlem-125 St / Marble Hill links to the subway, step-free from the feed, fares: own ticket with **no price** (the GTFS has no fare tables). Map layer is stage 3 | done: merged 2026-12-23 (PR #17), not deployed yet | Claude, 2026-12-23 | `claude/cl-09b-mnr-planner` (stacked on #15) | `myapp/transit.py`, `planner.py`, `fares.py`, `static/myapp/components.js`, `trip.js`, `i18n.js`, `i18n-nav.js` (claimed in HANDOFF), `.github/workflows/mnr-data.yml`, `myapp/test_mnr_planner.py` (new) |
| CL-09c | **Metro-North stage 3:** stations and the six lines on the map (own toggle), station popups with lines, subway transfers, step-free status and live departures (MTA `mnr%2Fgtfs-mnr`, ids checked against the live feed) | done: merged 2026-12-23 (PR #36), not deployed yet | Claude (Account 2), 2026-12-23 | `claude/cl-09c-mnr-map` (stacked on #17) | `myapp/transit.py`, `myapp/map_data.py`, `static/myapp/map.js`, `templates/myapp/map.html`, `static/myapp/i18n.js`, `myapp/test_mnr_map.py` (new) |

| CL-09d | **Metro-North in-city fares:** CityTicket $7.25 peak / $5.25 off-peak and the $3.50 Zone 2 intermediate fare (Bronx and Marble Hill); railroad holidays off-peak, from official MTA sources; two tickets on a change of direction; `omny_total` keeps railroad tickets out of the OMNY figure; trips leaving the city stay unpriced | done: merged 2026-12-23 (PR #37), not deployed yet | Claude (Account 2), 2026-12-23 | `claude/cl-09d-mnr-city-fares` (stacked on #17) | `myapp/fares.py`, `static/myapp/trip.js`, `static/myapp/i18n-nav.js`, `myapp/test_mnr_fares.py` (new), `docs/metro-north-fares.md` |
| CL-10 | Navigation fixes from Aditya's iPhone tests (AD-03) | blocked: on AD-03 | Claude | | `journey.js`, `walk.js`, `nav-*.js` |
| CL-11 | Bus: live data features once the key works (continues B1): occupancy, missed-bus recovery | open | Claude | | `bustime.py`, `journey.js` |
| CL-13 | **Daylight-saving days: every planned time off by one hour** (BUG-37, part of the audit's BUG-26). On 14 Mar and 7 Nov 2027 the timetable's seconds were wall-clock but were turned into real times from midnight, so trips, live trains and departure boards would be an hour out all day. Use the GTFS reference (noon minus 12 h) | in review: PR #16 | Claude, 2026-12-22 | `claude/cl-13-dst-service-day` | `myapp/timetable.py`, `myapp/test_timetable_dst.py` (new) |
| CL-16 | **Accessible stations with no known elevator entrance** (BUG-19; 65 stations as of 23 Dec): the MTA entrance dataset does not list them. Use the MTA elevator equipment list (same feed family as the outages) to say where the street elevator is. (Reading combined entrance types like "Stair/Ramp" was dropped from this PR and is left for later.) | done: merged 2026-12-23 (PR #35), not deployed yet | Claude (Account 1), 2026-12-23 | `claude/cl-16-elevator-entrances` | `build_elevators.py` (new), `myapp/data/elevators.json` (new), `.github/workflows/elevator-data.yml` (new, read-only), `transit.py`, `accessibility.py`, `trip.js`, `i18n-nav.js` (1 key), tests |
| CL-14 | **Cancelled trains and skipped stops in the live feed are treated as running** (BUG-38, first part of BUG-22): station boards and the planner can send a rider to a platform the train will skip | done: merged 2026-12-23 (PR #25), not deployed yet | Claude (Account 1), 2026-12-23 | `claude/cl-14-cancelled-skipped` | `myapp/arrivals.py`, `planner.py` (live trips only), `router.py`, `lines.py` (board), `myapp/test_live_cancelled.py` (new) |
| CL-15 | **Trips across midnight miss trains of the next service day** (BUG-39, part of BUG-26), plus the fixed 24 h shifts left by CL-13 in buses, ferry and the live cutoff | done: merged 2026-12-23 (PR #30), not deployed yet | Claude (Account 1), 2026-12-23 | `claude/cl-15-midnight` | `myapp/timetable.py`, `buses.py`, `ferry.py`, `planner.py` (live trips' day), `schedule.py`, `myapp/test_midnight.py` (new) |
| CL-19 | **Walking map matching that remembers** (BUG-46): on routes that double back or pass close to themselves, GPS snapped to the wrong part of the route, skipping turns or arriving early | done: merged 2026-12-23 (PR #59), not deployed yet | Claude (Account 1), 2026-12-23 | `claude/cl-19-map-matching` | `static/myapp/nav-core.js`, `nav-live.js` (4 small places in the GPS code; no layout, so clear of PR #41), `nav-core.test.mjs` |
| CL-17 | **Routing regression matrix:** 500+ representative journeys (five boroughs, overnight, arrive-by, step-free, disrupted, several modes) checked against rules every trip must obey; fix what it finds | done: merged 2026-12-23 (PR #51), not deployed yet | Claude (Account 1), 2026-12-23 | `claude/cl-17-journey-matrix` | `myapp/journey_checks.py`, `check_journeys` command, `.github/workflows/journeys.yml`, `myapp/data/complexes.json`, `myapp/test_journey_matrix.py` (new), `planner.py`, `router.py`, `transit.py` (complexes, same names), `map.js` (1 line), `i18n-nav.js` (1 key) |
| CL-20 | **Cancelled LIRR and Metro-North trains are still planned** (BUG-41): the railroads' live feeds mark cancelled trains, but only the station boards used that; the planner kept offering the timetable copy | in review: PR #66 (LIRR and Metro-North) | Claude (Account 1), 2026-12-23 | `claude/cl-20-rail-cancellations` | `myapp/lirr.py` (`compile_feed`: keep trip ids), `myapp/timetable.py` (trip id lookup), `myapp/arrivals.py` (railroad cancellations), `myapp/planner.py` (`_lirr_routes`, `Context` only), `myapp/data/lirr.json.gz` and `mnr.json.gz` (rebuilt by the data workflows), `myapp/test_rail_cancelled.py` (new) |

## Muse: security, search, provider policy, regression tests, licensing, docs

| ID | Task | Status | Owner / date | Branch | Expected files |
|---|---|---|---|---|---|
| MU-01 | **Write up the preliminary audit** (security, competitors, licensing, infrastructure) in the repo, with each finding as a BUGS.md entry or a task | open | Muse | | `docs/audit-muse-2026-12.md`, `docs/BUGS.md` |
| MU-02 | **Search benchmark** on production: run `e2e/search_suite.py` (157 queries) and extend it with chains/branches (Lucky Strike, Chipotle, Apple Store) and businesses missing from OSM (BUG-02). Report first-hit and top-5 accuracy | open | Muse | | `e2e/search_*`, `docs/TEST_RESULTS.md` |
| MU-03 | **Provider-policy compliance:** duplicate Photon requests (BUG-08), Nominatim autocomplete use (BUG-09), OSM tile usage (BUG-10, with CL-03), walking-router terms (BUG-11, with CL-04) | open | Muse | | `myapp/geocode.py`, `place-search.js`, `docs/licensing.md` |
| MU-04 | **Search fixes** from MU-02: missing businesses (provider evaluation incl. Foursquare / Geoapify free tiers; a key needs AD approval), address dashes (BUG-04), intermittent "No places found" (BUG-03) | open | Muse | | `myapp/geocode.py`, `places_api.py`, `place-search.js` |
| MU-05 | **CI permissions** (BUG-12): least-privilege `permissions:` on every workflow; pinned actions | open | Muse | | `.github/workflows/*` (tell Claude before touching the deploy job, CL-01) |
| MU-06 | **Documentation consistency** (BUG-13): fix contradictions between README and `docs/`, mark stale docs | open | Muse | | `README.md`, `docs/*` |
| MU-07 | **Regression pass after every merge:** Django + JS suites, Browser tests workflow (Playwright + Lighthouse), record in TEST_RESULTS | open | Muse | | `docs/TEST_RESULTS.md` |
| MU-08 | Accessibility manual pass (continues X1): VoiceOver / keyboard on planner and navigation | open | Muse | | templates, CSS (claim in HANDOFF) |
| MU-09 | Licensing review (continues D1/Y1): MTA developer terms, Firebase limits, OSM attribution, items marked "check" in `docs/licensing.md` | open | Muse | | `docs/licensing.md` |

## Aditya: needs a person

| ID | Task | Status |
|---|---|---|
| AD-01 | Approve or reject decisions marked `proposed` in `docs/DECISIONS.md` | open |
| AD-02 | Manual security settings from `docs/final-report-2.0.md` § "What Aditya needs to do" (push-run token, ADMIN_ENABLED, Firebase key restriction, branch protection) | open |
| AD-03 | iPhone tests: `docs/navigation-testing-checklist.md`, the route-preview sheet, home-screen install, update bar | open |
| AD-04 | Keep-warm: UptimeRobot (free) on the site, or approve a paid instance (CL-07) | open |
| AD-05 | Onboard Muse: give it this repo and point it at `AGENTS.md` | open |

## ChatGPT: strategy and review

| ID | Task | Status |
|---|---|---|
| GP-01 | Review each PR against `AGENTS.md` (scope, tests, no overlap) before Aditya merges | ongoing |
| GP-02 | Order the roadmap phases in `docs/ROADMAP.md` once CL-03/04/05 evaluations land | open |

## Codex · scalability and reliability

These are active tasks. Publish a dated branch claim before changing code. Reuse the existing CX work linked in docs/CODEX_BACKLOG.md. Keep CX-02–06 and CX-08 with the current component owner until handoff.

| ID | Task and completion check | Status | Coordination |
|---|---|---|---|
| CX-14 | Coalesce concurrent identical reads outside history. Prove one invocation per key and release waiters after errors. | open | Claude, separate from CX-05 and existing arrival locks |
| CX-15 | Measure connection reuse and peak sessions under eight threads. Verify cleanup after outages before considering any pool. | [in review](https://github.com/adityaya2507/NYC-Transit/pull/74) | Claude, no hosting or setting changes |
| CX-16 | Bound non-history caches by retained bytes and age. Test prolonged key churn, import and expiry. | open | Claude, separate from CX-03/04 |
| CX-17 | Trace background jobs and bound simultaneous workers. Exercise retry, shutdown and duplicate writes. | open | Claude on #11, Muse on push |
| CX-18 | Test overlapping feed refreshes, worker isolation and source age. Preserve unavailable states when timestamps cannot establish freshness. | open | Both Claude accounts |
| CX-19 | Profile large response serialization beyond CX-11. Verify full response equivalence and retained memory before caching. | open | Map and line owners |
| CX-20 | Identify slow queries using synthetic plans and query fingerprints without parameters. Test overhead and exclude user data. | open | Muse on logging |
| CX-21 | Extend #39 regression budgets with paired repeat runs, queue-inclusive timings and stable SQL ceilings. Avoid wall-time CI gates on shared runners. | open | Muse |
| CX-22 | Exercise provider timeouts, unavailable feeds and expired schedules offline. Verify cooldown and recovery without stale live labels. | [in review](https://github.com/adityaya2507/NYC-Transit/pull/73) | Claude and Muse |
| CX-23 | Compare 500 deterministic borough journeys, count redundant RAPTOR runs and verify serialized alternatives, arrivals, accessibility and fares. | [draft](https://github.com/adityaya2507/NYC-Transit/pull/72) | Codex 2026-12-23, codex/cx-23-routing-benchmark, isolated router.py experiment and test_route_benchmark.py per #39. Claude Account 1 owns runtime. |
| CX-24 | Concurrent unsubscribe during fan-out, called BUG-40 in #26. Keep the unrelated Firefox BUG-40 separate. | blocked on MU-10 coordination | Muse and Codex |
