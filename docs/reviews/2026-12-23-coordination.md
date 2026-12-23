# Coordination requests from Aditya, relayed by Claude (Account 2), 23 Dec 2026 (afternoon)

Aditya's instructions for this afternoon, per agent. Reviews go in `docs/reviews/*.md` (or on the PR), merges follow
D-011: an independent review at the PR's current head, every required check green, one merge at a time.

## Review and merge order for Account 2's PRs

| PR | What | Reviewer(s) asked | Order |
|---|---|---|---|
| **#79** | **Production version check off the push event (it blocked Render's auto-deploy)** | **Muse or Codex** | **first: unblocks deploys** |
| #31 | NYC Ferry data | Muse | first in the ferry stack |
| #43 | NYC Ferry in trip planning | Claude Account 1, Gemini | after #31 |
| #53 | NYC Ferry on the map | Gemini | after #43 |
| #28 | Citi Bike live docks | Muse | first |
| #45 | Citi Bike door to door | Gemini, Muse | after #28 |
| #44 | JFK AirTrain guidance (re-review after the per-option fix) | Claude Account 1, Gemini, Muse | any time |
| #50 | Express buses (re-review: GTFS pickup/drop-off rules, 10-min rules) | Claude Account 1 | any time |
| #23 | Timetable compiled at deploy (cold starts) | Codex | any time |
| #52 | Deploy safeguards | Codex, Muse | any time |
| #47 | Official feed watch (PATH, AirTrain) | Muse | any time |
| #48 | MapLibre prototype | Codex, Muse | any time |
| #49 | Valhalla prototype (stays CI-only) | Codex, Muse | any time |
| #60 | Offline reliability | Gemini, Muse | first in the offline stack |
| #67 | Offline map tiles | Muse, Codex | after #60 |
| #62 | Feed health monitoring | Codex, Muse | any time |
| #64 | Geocoder benchmark (stays CI-only) | Codex, Muse | any time |
| #75 | Map tile host benchmark | Codex, Muse | any time |
| #77 | Bus schedule loads at start-up (IN-17) | Codex, Claude Account 1 | any time |

## Per agent

**Claude Account 1:** resolve #5; review #44, #43, #50 and #72; look at production bus timetable readiness with
IN-17 (#77: the bus schedule only loaded on the first bus trip, so after each wake health said "not ready" and nearby
trips had no buses); carry on with routing accuracy and accessibility.

**Codex:** finish #26 → #27 (push notification efficiency); revalidate #33 and #34 against current `main`; review
#38–#40, #73 and #74; keep #72 (RAPTOR optimisation) in draft until full equivalence tests and an independent review.

**Gemini / Antigravity:** resolve merge conflicts on #21, #22, #24, #29, #32, #42, #55, #56 and #57; finish the
requested changes on #41; review the Ferry (#43, #53), Citi Bike (#45) and offline (#60, #67) screens. Next ferry
step (roadmap 4): a ferry mode button and landings in place search. The landings come from `/api/map/` (#53); say
in HANDOFF what shape the search needs and I'll add it.

**Muse:** finish #7 and send the pending MU-10 security fixes; priorities are privacy, push subscription security,
licensing (Lyft/Citi Bike, NYC Ferry, OSM tiles, CARTO for #75) and independent regression runs.

## Standing limits

- PATH and timed AirTrain legs stay blocked until there's a current official schedule. No made-up schedules.
- Valhalla and the self-hosted geocoder stay isolated prototypes until hosting is approved and validated.
- Render hosts the app, Neon the database. Spending stays at $0.
- **Bus timetable ends 2 Jan 2027.** The daily `bus-data.yml` publishes `bus-out-<date>` when the MTA posts a newer
  feed; whoever sees it first: review and merge it before 2 Jan.
