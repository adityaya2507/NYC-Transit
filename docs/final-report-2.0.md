# NYC Transit Hub 2.0: final report (Session B, 10 Dec 2026)

## Production version

`main` is at the Session B release (code: 355b010, plus the docs commit that carries this report).
Every commit on it passed both GitHub workflows ("CI and Deploy" and "Browser tests") on its
`nav-work-N` branch before `main` was fast-forwarded.

**Deploy pending.** This scheduled run had no browser on Aditya's computer (Render's Manual Deploy
needs it) and no network access to the live site, so production still runs the last build deployed
by hand (Session A's route-preview release; `/api/health/` → `version` shows which). Nothing was
verified on production in this run.

## Commits (Session B, oldest first)

| Commit | Item | What |
|---|---|---|
| e388381 | R1 | Routing preferences: leave out buses / LIRR / ferry, walk at most N m (over-limit options marked, never hidden), kept on the device |
| 145ea10 | R2 | Routing matrix: 5 boroughs, JFK, LGA, overnight, weekend, ferry, SIR; same-spot trips need no ride (bug fixed) |
| 5f5340a | N1 | Full turn list of the current walk; "All steps" stays open while the sheet redraws (bug fixed) |
| 1cd58d3 | T1 | Express / local from the published stopping patterns |
| 1550808 | B1/T1 | Coming stops with estimated times while riding |
| 5b546b1 | P1 | Staten Island Ferry layer, key rows for walk/bus/ferry/entrances |
| 298a38b | X1 | Step-free trips say when elevator outages couldn't be checked |
| ef81514 | O1 | Last plans kept on the device for offline use; precache completeness test (nav-settings.js was missing) |
| 48b71e2 | W1 | "New version: Reload / Later" bar; PWA and iOS limits doc |
| b449b6b | U1 | Commute card: outbound mornings, return from noon, "Other way" |
| 7343034 | I1 | Trip assistant: requests in words → the planner's own options (fixed rules, no AI cost) |
| db53429 | L1 | Alert impact on a trip: at your stops / on your line / elsewhere; "reduced" kind |
| a33a4bc | F1 | Timetable built in a niced child process; load test; cost estimates |
| e94512a | Y1 | Security review pass, manual config list, privacy + terms drafts |
| 355b010 | K1 | Report a problem (consent for the trip), daily counters, staff-only /ops/metrics/ |
| (docs) | D1, M1, Z1 | Modes audit, licensing, deploy/rollback, beta copy + FAQ, progress, this report |

Branches used: nav-work-39 … nav-work-46.

## Test results

| Suite | Result |
|---|---|
| Django tests (`manage.py test myapp`) | **362 passed** (324 at the start of the session; +38: routing prefs 11, routing matrix 4 with 13 city-wide cases, subway detail 4, accessibility 4, alert impact 4, performance 4, feedback 7) |
| Node unit tests (`npm test`) | **76 passed** (63 at the start; new: assistant, feedback, sw precache, routing prefs, express/local, saved plans, commute, turn list, coming stops) |
| Navigation simulations (`e2e/nav_sim.py`, headless phone, fake GPS) | **35/35** locally (24 at the start; new: turn list, list stays open, offline saved plan, 4 assistant checks, feedback consent) |
| Browser tests in CI (Chromium, WebKit, Firefox; axe; journeys) | passed on every branch nav-work-39…45; new scenarios `map-layers`, `update-notice` |
| Real timetable build in CI through the new child process | ready, 6,510 patterns |
| Load test (our server only, 1 worker × 8 threads) | 0 errors; pages p95 ≤ 34 ms at 20 concurrent; trips p95 205–450 ms at 20 concurrent (typical-times engine); timed planner 0.19 s median / 0.41 s p95 CPU per trip |
| `pip-audit -r requirements.txt` | no known vulnerabilities |
| Search suite (157 queries) | not re-run: needs production after deploy and access to the providers (last run, Session A: 87% first / 93% top five) |

## Status

**Done and verified by tests:** A1, A2, A4, A5, S3 (Session A); R1, R2, T1, P1, O1, I1, L1, F1, Y1, K1.

**Implemented, needs a physical test:** A3 (bottom sheet on a real iPhone), N1 (walk with the turn
list on real streets), W1 (home-screen install, update bar, wake lock on iPhone), X1 (VoiceOver /
TalkBack pass).

**Partial:** S1 (intersections rely on providers), S2 (map pick unchanged), B1 (live bus data
blocked), M1 (Metro-North, NYC Ferry, PATH, Citi Bike not built), U1 (favourite bus stops / routes
and commute times not built), D1 (landing copy written, page not built until privacy/terms are
approved), X1 (manual a11y checks).

**Blocked:** live bus times and occupancy (MTA Bus Time key: needs a sign-up); AirTrain JFK and the
Roosevelt Island Tram (no published per-trip data; would be invented); production deploy and
verification in this run (no browser, no network to the site).

**Not started:** Metro-North, NYC Ferry, PATH, Citi Bike and cycling routing; bus detours (not in
the subway alerts feed); favourite routes.

## Estimated monthly costs (details: docs/performance-and-costs.md)

| Daily active users | Estimate | Main items |
|---|---|---|
| 100 | **$0–27** (≈ $8 recommended) | Render $7 instance (no sleeping), bandwidth ~$1, Neon free |
| 1,000 | **≈ $65–90** | Render 1 CPU $25, bandwidth ~$13, Neon ~$15–25, own walking router ~$10–20, tiles moved off OSM |
| 10,000 | **≈ $250–450** | Render 2 CPU $85, Pro workspace + ~900 GB bandwidth ~$156 (a free CDN cuts most), Neon ~$30–60, routing ~$20–40, own geocoder ~$40–80 |

Nothing was upgraded or bought.

## What Aditya needs to do

1. **Deploy:** Render → nyc-transit-hub → Manual Deploy → Deploy latest commit. Then check
   `/api/health/` (`version` = the newest `main` commit, `timetable.ready: true` within a few
   minutes) and open `/plan/`: plan a trip, open the browser console, confirm no CSP errors.
2. **Re-run the search suite** against production (`python e2e/search_suite.py https://nyc-transit-hub-bwtw.onrender.com`) and update S1/S3 in the checklist.
3. **Security settings** (docs/security-and-performance.md): `PUSH_RUN_TOKEN` on Render + the same
   GitHub secret; `ADMIN_ENABLED=0` unless needed; restrict the Firebase browser key to the site's
   domain; Firebase authorized domains; require both checks on `main` in GitHub rules.
4. **To see feedback and counters:** create a staff user once (`python manage.py createsuperuser` in
   Render's Shell), sign in at `/admin/`, then open `/ops/metrics/`. (Keep `/admin/` enabled, or set
   `ADMIN_ALLOWED_IPS`, while you use it.)
5. **Optional, needs your sign-up:** an MTA Bus Time key as `MTA_BUS_TIME_KEY` on Render (live bus
   times).
6. **Physical tests on an iPhone:** docs/navigation-testing-checklist.md (walk + subway trip), the
   route-preview sheet, home-screen install, the update bar after the next deploy, VoiceOver on the
   planner.
7. **Review before publishing:** docs/privacy-policy-draft.md, docs/terms-of-use-draft.md, and the
   items marked "check" in docs/licensing.md (MTA developer terms, Firebase free-tier limits).
8. **Before promoting the beta:** move map tiles off tile.openstreetmap.org (OpenFreeMap is free, no key).
