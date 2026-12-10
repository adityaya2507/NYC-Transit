# NYC Transit Hub 2.0: progress checklist

The assignment is in `docs/assignment-2.0.md`. This file is the hand-over between work
sessions: each session reads it first, works on the next unfinished items, and updates it
before ending (status, commit, what was tested, what is left).

Status words: **done** (implemented and tested), **needs physical test** (implemented, only
simulated), **partial**, **blocked** (needs credentials, money, data or a person), **not started**.

## Standing rules (from Aditya)

- Commit only as `adityaya2507 <ab.mahajan25@gmail.com>`: `git -c user.name=adityaya2507 -c user.email=ab.mahajan25@gmail.com commit ...`. No co-author or session lines.
- Pull and rebase before every push. Push to a fresh branch `nav-work-N` (next unused number), wait for both workflows ("CI and Deploy" and "Browser tests") to pass, then fast-forward main: `git merge-base --is-ancestor origin/main HEAD && git push origin HEAD:main`. Never push main in the same command that waits on CI.
- Deploy: Render dashboard → nyc-transit-hub → Manual Deploy → Deploy latest commit, then verify on https://nyc-transit-hub-bwtw.onrender.com (`/api/health/` shows the version). If no browser is available, leave main merged and note "deploy pending" here.
- Never type passwords or keys; never sign up for anything; free services only; no paid services, payments, ads or recurring AI costs without approval. Never commit secrets.
- `myapp/urls.py`: only add lines, never rearrange.
- Keep the current typography and neutral design system; no new full redesign except the route-preview redesign the assignment asks for.
- Don't mark anything done unless implemented and tested. Don't deploy untested work.
- Never fabricate live data; never invent platform numbers, car positions or station layouts.

## Session plan

Work is split in two, around the usage reset:

- **Session A (10 Dec, from 00:00):** route-preview redesign (addendum), search query parsing and the 150-query suite.
- **Session B (scheduled, 10 Dec 04:45 ET):** everything still not done below, in the order listed, then the final progress report.

## Checklist

| # | Item | Status | Notes |
|---|---|---|---|
| A1 | Route preview: Explore / Preview / Navigation map modes, unrelated layers dimmed | done | `body[data-map-mode]`; network lines faded to 10%, other stations hidden, live buses/stops/entrances and other lines' trains off in preview; eye button brings them back. Commit d4cd534, deployed. |
| A2 | Route preview sidebar: summary, Start button, vertical timeline, segment highlight/zoom, compact alternatives with trade-offs | done | Summary (time, leave/arrive, fare, walking, changes, live/scheduled, advisories, Start + Share), full timeline, map-pin button per step zooms to it, hover highlights; other ways as compact cards with "4 min slower · $2.90 less · 300 m less walking"; least-walking / fewest-changes labels. Browser tests assert summary + Start + timeline. |
| A3 | Mobile bottom sheet (collapsed / half / full), one-handed Start | done | Sheet opens at ~300 px with the summary; Start sticks to the bottom of the sheet; mode tabs/quick picks hidden in preview. Needs a real-iPhone check (physical). |
| A4 | Route styling: MTA colours, distinct bus colour (no red), transfer markers, arrows, bounds fit for sidebar/sheet | done | Buses #0B7A75 everywhere (was the A/C/E blue, sometimes GTFS red); arrows + line labels on each ride; white change rings with tooltips; other options grey underneath; fit uses the sheet's resting height. Dark/light tile filters toned down (raster OSM, no paid styles). |
| A5 | Before/after screenshots: desktop planner, mobile planner, selected journey, walking nav | done | Sent to Aditya 10 Dec (preview server with real planner output). |
| S1 | Search: generic "name + place" split (Shake Shack Madison Square Park, MTA headquarters 2 Broadway), intersections, postal codes | partial | Name+place split done and unit-tested (no hard-coded cases); intersections and ZIP codes rely on the providers, measured by the suite. |
| S2 | Search: transit access on results, map-based destination pick | partial | Nearest station + distance on every server result. Map pick already exists (right-click / long-press menu); not changed. |
| S3 | Search: 150+ query regression suite (first / top-5 accuracy, p50 / p95, provider failures mocked) | done | `e2e/search_cases.json` (157 queries, 17 groups) + `e2e/search_suite.py` (calls the box's own `searchPlaces`); failures mocked in unit tests. Production run 10 Dec 00:50 (f47e616): first 136/157 (87%), top five 146/157 (93%), median 0.49 s, p95 1.29 s; the server's Photon was rested (refused from Render) on 144 queries, covered by the browser's Photon. Misses: ZIP codes 0/5, name+place 4/8, shops 5/10. ZIP codes and browser-side name+place fixed afterwards; re-run the suite after deploy. |
| R1 | Routing: least walking, fewest transfers, avoid bus / commuter rail, max walking, persistent preferences, trade-off text | done | e388381. `avoid=bus,rail,ferry` and `max_walk` (200–3,000 m) in both engines; options over the walk limit are marked and sorted last, never hidden; "Leave out" + "Walk at most" in Options, kept in Navigation settings on the device. Least walking / fewest transfers / cheapest labels and trade-off text already existed (A2). Tests: `test_routing_prefs` (11), `trip.test.mjs`. Deployed: deploy pending. |
| R2 | Routing tests across 5 boroughs, airports, long/short trips, overnight/weekend | done | 145ea10. `test_routing_matrix`: 13 cases (all boroughs, JFK, LGA, airport↔airport, Sunday 2:30 a.m., weekend, ferry, SIR, bus-only areas) on the real 2017 timetable + bus schedule; every option must be rideable. Found and fixed: two addresses at the same spot planned a 26-min ride. |
| N1 | Walking nav: maneuver preview, full instruction list, remaining time/ETA, one-handed controls | done (needs physical test) | 5f5340a. Next-turn preview, ETA, remaining distance/time and thumb-reach controls existed; added the full turn list of the current walk (passed/next/ahead, distances in the rider's units) and fixed "All steps" closing on every redraw. `nav-core.test.mjs`, nav simulation checks. Real-street iPhone walk still needed (docs/navigation-testing-checklist.md). |
| T1 | Subway: entrance/exit intersections, accessibility, express/local, upcoming stops, transfer instructions, disruption info | done | 1cd58d3, 1550808. Entrances/exits with corners, step-free doors, transfer instructions and advisories existed; added express/local from the published stopping patterns (never guessed), and the next stops with times while riding. Best-car/platform guidance: no reliable open data, deliberately not shown. Tests: `test_subway_detail` (incl. the 2 running local overnight), `nav-core.test.mjs`. |
| B1 | Bus: side-of-street, upcoming stops with ETAs, approach alerts, missed-bus recovery, occupancy research | partial | 1550808. Side of street, stop list with scheduled times, "bus in 2 min" / "your stop next" alerts and "Missed it?" re-plan existed; added the coming stops with times on the bus. Live bus times and occupancy: **blocked** (MTA Bus Time key needs a sign-up; occupancy is only in Bus Time's SIRI for some routes). |
| M1 | Modes audit (Metro-North, SIR, NYC Ferry, AirTrain, Tram, PATH, Citi Bike): implement only what has real data | partial | b8757de `docs/modes-audit.md`. Supported and tested: subway, SIR, local/SBS buses, LIRR, Staten Island Ferry, walking. Not started (needs data builds / fare research): Metro-North, NYC Ferry, PATH, Citi Bike, cycling. **Blocked:** AirTrain JFK and the Tram (no published per-trip data; times would be invented). |
| P1 | Map: legend, layer toggles for rail/ferry/accessibility, clustering; MapLibre evaluation (doc only) | done | 5b546b1. Legend, LIRR/step-free/bus/entrance layers, bus clustering and the MapLibre evaluation (`docs/map-engine.md`) existed; added a Staten Island Ferry layer (remembered) and key rows for walk/bus/ferry/entrances. Browser scenario `map-layers`. |
| X1 | Accessibility: step-free + outages in routing, incomplete-data notes, manual a11y checks | partial | 298a38b. Outage-aware step-free routing existed; trips now say when outages couldn't be checked (feed down or typical-times fallback) and what step-free data can't cover. `test_accessibility` (4, incl. an outage moving the trip). axe scans run in Browser tests. **Needs physical test:** VoiceOver/TalkBack and switch-control pass by a person. |
| O1 | Offline: cache itinerary/entrances/saved places, last-update times, stale labels | done | ef81514. Last 5 plans kept on the device (12 h) and shown with "No connection: plan from 10:41"; cleared with history. Every module the offline pages import is now precached (nav-settings.js was missing: the planner could break offline), enforced by `sw.test.mjs`. Nav simulation check. |
| W1 | PWA: icons, safe areas, update notice, wake lock, iOS limitations doc | done (needs physical test) | 48b71e2. Icons/manifest/safe areas/wake lock existed; added the "new version: Reload / Later" bar (browser scenario `update-notice`) and `docs/pwa-and-ios.md`. Home-screen install on a real iPhone not checked. |
| U1 | Personal: favourite stops/routes, commute schedules, morning/evening views | partial | b449b6b. Commute card runs outbound in the morning and back from noon, with "Other way" (`trip.test.mjs`). Not done: favourite bus stops and favourite routes (saved stations and lines exist), saved commute times. |
| I1 | Assistant: deterministic intent parsing over the real planner (no paid LLM) | done | 7343034. `assistant.js` fixed rules for all 8 example requests; applied with the planner's own controls (`/plan/?ask=`), places still go through the search for the rider to pick; typed on the home page too. `assistant.test.mjs` (5), 4 nav-simulation checks. No AI service, no cost. |
| L1 | Alerts: classify delays/suspensions/planned/reroutes, journey impact, alternatives | done | db53429. Kinds incl. new "reduced"; each alert on a trip is "at your stops" / "on your line" / "elsewhere on your line" (yours first, opened), and a card flag when a suspension/skip/reroute hits your stops; the "avoids disruptions" alternative existed. `test_alert_impact` (4). Elevator outages are in X1; bus detours aren't in the subway alerts feed (not started). |
| F1 | Performance: health-check timeout cause, cold start, safe load test, cost at 100 / 1k / 10k DAU | done | a33a4bc. Cause: start-up compile competing with the web process on 0.1 CPU; the subway timetable now builds in a niced child process (`test_performance`; CI built the real timetable this way: 6,510 patterns). `e2e/load_test.py` (our server only) results and cost table in `docs/performance-and-costs.md`. |
| Y1 | Security review pass, privacy policy + terms drafts, manual config list | done | e94512a. Review table and manual steps in `docs/security-and-performance.md` (pip-audit clean); `docs/privacy-policy-draft.md`, `docs/terms-of-use-draft.md` (for review, not published). Corrected the old "location never sent to the server" line. |
| K1 | Feedback form (consent for journey details) + privacy-conscious aggregate metrics, admin-only overview | done | 355b010. "Report a problem" (planner + Profile), trip attached only when ticked (rounded ~100 m, rides only), no account/IP stored; daily counters only; staff-only `/ops/metrics/` and admin lists. Migration 0008 (adds tables only). `test_feedback` (7), `feedback.test.mjs`, nav-simulation check. |
| D1 | Beta docs: landing, FAQ, licensing inventory, deploy/rollback doc | partial | b8757de. `docs/licensing.md`, `docs/deploy-and-rollback.md`, `docs/beta-landing.md` (copy + FAQ). The landing page isn't built as a page yet: it should link the privacy/terms once reviewed. |
| Z1 | Final report: production version, commits, test results, limitations, costs, manual actions | done | `docs/final-report-2.0.md` (and the Claude Doc if reachable). |

Also from Session A, still **partial**: S1 (intersections rely on the providers) and S2 (transit access done; map pick unchanged). The search suite must be re-run against production after the deploy; this session had no network access to the live site or the search providers.

## Log

- 10 Dec 00:05 (Session A): assignment saved, checklist created.
- 10 Dec 00:30 (Session A): route-preview redesign merged and deployed (d4cd534); search name+place parsing and the 157-query suite pushed (17c3ce5).
- 10 Dec 01:00 (Session A): search suite run on production (87% first, 93% top five). ZIP codes now go to Nominatim's postal search; for business+place text the browser looks for the business near the place the server found.
- 10 Dec 04:45–07:30 (Session B, scheduled run): R1–K1 implemented as separate commits with tests; D1 docs. Every push went to a fresh `nav-work-39`…`nav-work-46` branch and main was fast-forwarded only after both workflows passed. **Deploy pending:** this run had no browser on Aditya's computer (Render's Manual Deploy needs it) and no network access to the live site, so production still runs the last deployed build.
- Tests at the end of Session B: Django 362 passed; Node 76 passed; navigation simulations 35/35 locally; browser scenarios map-layers and update-notice pass locally (trip and station-board need the MTA feeds, which this container can't reach; they pass in CI).
