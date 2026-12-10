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
| A1 | Route preview: Explore / Preview / Navigation map modes, unrelated layers dimmed | not started | Session A |
| A2 | Route preview sidebar: summary, Start button, vertical timeline, segment highlight/zoom, compact alternatives with trade-offs | not started | Session A |
| A3 | Mobile bottom sheet (collapsed / half / full), one-handed Start | not started | Session A |
| A4 | Route styling: MTA colours, distinct bus colour (no red), transfer markers, arrows, bounds fit for sidebar/sheet | not started | Session A |
| A5 | Before/after screenshots: desktop planner, mobile planner, selected journey, walking nav | not started | Session A |
| S1 | Search: generic "name + place" split (Shake Shack Madison Square Park, MTA headquarters 2 Broadway), intersections, postal codes | not started | Session A |
| S2 | Search: transit access on results, map-based destination pick | not started | |
| S3 | Search: 150+ query regression suite (first / top-5 accuracy, p50 / p95, provider failures mocked) | not started | Session A |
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
