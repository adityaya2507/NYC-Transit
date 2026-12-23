# Tasks

The live task board. Claim a task **before** you start it (status, owner, date, branch, files),
and push that change first. Statuses: `open` · `in progress` · `in review` (PR open) ·
`blocked` (say on what) · `done`.

IDs: `CL-` Claude · `MU-` Muse · `AD-` Aditya (needs a person: accounts, keys, approvals,
physical tests) · `GP-` ChatGPT (review/strategy). Older checklist IDs (A1, S1, B1…) are in
`docs/progress-2.0.md` and are referenced where a task continues one.

Last updated: 2026-12-23 by Claude (CL-09b claimed: Metro-North stage 2).

## Claude: routing, navigation, map rendering, modes, infrastructure, deploys

| ID | Task | Status | Owner / date | Branch | Expected files |
|---|---|---|---|---|---|
| CL-01 | **Production vs main check.** Production `/api/health/` `version` = `7f51d9b` = `main` HEAD on 2026-12-20. No discrepancy. Add a CI step that compares them after each deploy | open | Claude | `claude/cl-01-deploy-check` | `.github/workflows/` (deploy job only; coordinate with Muse on permissions), `docs/deploy-and-rollback.md` |
| CL-02 | **Bus timetable expires 2027-01-02** (health: `buses.covers` = 20261008–20270102, built Dec 9). Rebuild from the newest MTA bus GTFS, rebuild automatically when a feed's end date gets close, warn in health | open | Claude | `claude/cl-02-bus-feed-refresh` | `myapp/buses.py`, feed build scripts, `myapp/views.py` (health) |
| CL-03 | **Map engine evaluation:** MapLibre GL + OpenFreeMap vs self-hosted NYC PMTiles vs current Leaflet + OSM raster tiles. Compare cost, licence, performance (Lighthouse on /map/ and /plan/), offline, effort. Doc only, then a decision proposal | in progress | Claude, 2026-12-20 | `claude/cl-03-map-engine-eval` | `docs/map-engine-evaluation.md`, `docs/DECISIONS.md` |
| CL-04 | **Self-hosted pedestrian routing evaluation** (Valhalla, GraphHopper, OSRM foot, on Render vs a small VPS) vs the public router used now: cost, accuracy on NYC walks, licence, rate limits, memory. Doc + proposal only | open | Claude | `claude/cl-04-walk-router-eval` | `docs/walking-router-evaluation.md`, `docs/DECISIONS.md` |
| CL-05 | **Self-hosted geocoding infrastructure evaluation** (Pelias / Photon / Nominatim self-hosted: hosting cost, memory, update process, speed). Accuracy and provider terms are Muse's (MU-02, MU-03); write one shared doc | open | Claude (+ Muse for accuracy) | `claude/cl-05-geocoder-infra-eval` | `docs/geocoding-evaluation.md` |
| CL-06 | **Trip alternatives sometimes show one option** (BUG-01) | open | Claude | | `myapp/planner.py`, `transit.py` |
| CL-07 | **Cold starts:** first visit after 15 min idle takes 25–40 s (free Render). Options doc: keep-warm pinger vs paid instance vs lighter start-up. Paid needs AD approval | open | Claude | | `docs/performance-and-costs.md`, start-up code |
| CL-08 | **Render auto-deploy not firing** after green CI (BUG-07). Find the cause (Render setting vs deploy hook), document the fix | open | Claude | | `docs/deploy-and-rollback.md`, `render.yaml` |
| CL-09 | New modes with real data (continues M1): Metro-North, PATH, NYC Ferry GTFS into the planner, then Citi Bike (GBFS). One mode per PR | in review: PR #15 (Metro-North stage 1: data build only, not in the planner yet). Next: stage 2 planner + zone fares, stage 3 map; then PATH, NYC Ferry, Citi Bike | Claude, 2026-12-22 | `claude/cl-09-metro-north` | `myapp/mnr.py` (new), `myapp/management/commands/build_mnr_data.py` (new), `myapp/management/commands/build_transit_data.py` (shared rail-line builder; LIRR output unchanged), `.github/workflows/mnr-data.yml` (new, read-only), `myapp/test_mnr.py` (new), `myapp/testdata/mnr_gtfs/` (new) |
| CL-09b | **Metro-North stage 2:** in both planners (offered like the LIRR: unasked only when clearly quicker), Grand Central / Harlem-125 St / Marble Hill links to the subway, step-free from the feed, fares: own ticket with **no price** (the GTFS has no fare tables). Map layer is stage 3 | in progress | Claude, 2026-12-23 | `claude/cl-09b-mnr-planner` (stacked on #15) | `myapp/transit.py`, `planner.py`, `fares.py`, `static/myapp/components.js`, `trip.js`, `i18n.js`, `i18n-nav.js` (claimed in HANDOFF), `.github/workflows/mnr-data.yml`, `myapp/test_mnr_planner.py` (new) |
| CL-09d | **Metro-North in-city fares:** CityTicket $7.25 peak / $5.25 off-peak and the $3.50 Bronx intermediate fare, from official MTA sources; two tickets on a change of direction; `omny_total` keeps railroad tickets out of the OMNY figure; trips leaving the city stay unpriced | in review | Claude (Account 2), 2026-12-23 | `claude/cl-09d-mnr-city-fares` (stacked on #17) | `myapp/fares.py`, `static/myapp/trip.js`, `static/myapp/i18n-nav.js`, `myapp/test_mnr_fares.py` (new), `docs/metro-north-fares.md` |
| IN-06 | **NYC Ferry stage 1:** network, timetable and published fares from NYC Ferry's official GTFS (data only; planner is stage 2) | in review | Claude (Account 2), 2026-12-23 | `claude/in-06-nyc-ferry-data` (stacked on #15) | `myapp/nycferry.py` (new), `management/commands/build_nycferry_data.py` (new), `.github/workflows/nycferry-data.yml` (new), `myapp/test_nycferry.py` (new), `myapp/testdata/nycferry_gtfs/` (new) |
| IN-06b | **NYC Ferry stage 2: trip planning.** Landings join per trip (like buses); offered when asked (`modes=...,nycferry`) or when it saves 10+ min; published timetable only on days it covers; own ticket (feed fare, free changes within 120 min), kept out of `omny_total`; leg screens in 6 languages | in review | Claude (Account 2), 2026-12-23 | `claude/in-06b-nyc-ferry-planner` (stacked on #31) | `myapp/planner.py`, `myapp/fares.py`, `myapp/transit.py`, `myapp/nycferry.py`, `static/myapp/{components,trip,map,i18n,i18n-nav}.js`, `myapp/test_nycferry_planner.py` (new) |
| IN-05 | **PATH: blocked.** The official PATH GTFS (Port Authority, via rapid.nationalrtap.org) checked on 23 Dec ends 13–14 Nov 2026: no current schedule to plan with, and no fares or step-free data. Re-check weekly; build when a current feed appears | blocked: no current official schedule | Claude (Account 2), 2026-12-23 | | |
| CL-10 | Navigation fixes from Aditya's iPhone tests (AD-03) | blocked: on AD-03 | Claude | | `journey.js`, `walk.js`, `nav-*.js` |
| CL-11 | Bus: live data features once the key works (continues B1): occupancy, missed-bus recovery | open | Claude | | `bustime.py`, `journey.js` |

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
