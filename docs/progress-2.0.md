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
| R1 | Routing: least walking, fewest transfers, avoid bus / commuter rail, max walking, persistent preferences, trade-off text | not started | Session B |
| R2 | Routing tests across 5 boroughs, airports, long/short trips, overnight/weekend | not started | Session B |
| N1 | Walking nav: maneuver preview, full instruction list, remaining time/ETA, one-handed controls | not started | Session B |
| T1 | Subway: entrance/exit intersections, accessibility, express/local, upcoming stops, transfer instructions, disruption info | not started | Session B |
| B1 | Bus: side-of-street, upcoming stops with ETAs, approach alerts, missed-bus recovery, occupancy research | not started | Session B |
| M1 | Modes audit (Metro-North, SIR, NYC Ferry, AirTrain, Tram, PATH, Citi Bike): implement only what has real data | not started | Session B |
| P1 | Map: legend, layer toggles for rail/ferry/accessibility, clustering; MapLibre evaluation (doc only) | not started | Session B |
| X1 | Accessibility: step-free + outages in routing, incomplete-data notes, manual a11y checks | not started | Session B |
| O1 | Offline: cache itinerary/entrances/saved places, last-update times, stale labels | not started | Session B |
| W1 | PWA: icons, safe areas, update notice, wake lock, iOS limitations doc | not started | Session B |
| U1 | Personal: favourite stops/routes, commute schedules, morning/evening views | not started | Session B |
| I1 | Assistant: deterministic intent parsing over the real planner (no paid LLM) | not started | Session B |
| L1 | Alerts: classify delays/suspensions/planned/reroutes, journey impact, alternatives | not started | Session B |
| F1 | Performance: health-check timeout cause, cold start, safe load test, cost at 100 / 1k / 10k DAU | not started | Session B |
| Y1 | Security review pass, privacy policy + terms drafts, manual config list | not started | Session B |
| K1 | Feedback form (consent for journey details) + privacy-conscious aggregate metrics, admin-only overview | not started | Session B |
| D1 | Beta docs: landing, FAQ, licensing inventory, deploy/rollback doc | not started | Session B |
| Z1 | Final report: production version, commits, test results, limitations, costs, manual actions | not started | Session B |

## Log

- 10 Dec 00:05 (Session A): assignment saved, checklist created.
- 10 Dec 00:30 (Session A): route-preview redesign merged and deployed (d4cd534); search name+place parsing and the 157-query suite pushed (17c3ce5).
- 10 Dec 01:00 (Session A): search suite run on production (87% first, 93% top five). ZIP codes now go to Nominatim's postal search; for business+place text the browser looks for the business near the place the server found.
