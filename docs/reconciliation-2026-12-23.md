# Open PR reconciliation: 23 Dec 2026

By Claude (infrastructure, maps and transportation expansion). This is a code review and a
proposed merge order. **It merges nothing.** Under `AGENTS.md`, ChatGPT reviews and Aditya merges.

## State on 23 Dec

- 16 open PRs. Every one has green CI (Tests, and Browser where app code changed) and is
  `mergeable: clean` against `main` on its own. Nothing has merged since `e745910` (20 Dec).
- As they merge one after another, they will conflict only in the shared docs (`TASKS`, `HANDOFF`,
  `CHANGELOG`, `TEST_RESULTS`, `BUGS`, `DECISIONS`). Those are append-only, so each rebase keeps
  both sides. Code overlaps are in `planner.py` (#2, #4, #5), `trip.js`/`i18n-nav.js`
  (#2, #4, #10) and `nav-live.js` (#4, #11), always in different hunks.
- Reviews: #1 and #2 have ChatGPT's review (its #2 blocking points were answered in 5faa776 and
  9a023c6, with Muse's confirmation on beac4a6). The others have no review yet.

## Proposed merge order

| Order | PR | What | Review (this pass) | Why here |
|---|---|---|---|---|
| 1 | #4 CL-02 | Bus schedule expiry, holiday-safe stand-in days (BUG-34), "estimated" flags, daily check for the next MTA schedule | **approve**: `_usual_weekday` skips days the feed adds special service to, the flags only appear on bus legs, and the cron exits early while >45 days remain | **The bundled bus schedule ends 2 Jan 2027.** After merge, the daily job publishes `bus-out-<last day>` once the MTA posts the next feed. That branch then needs merging and deploying before 2 Jan |
| 2 | #1 → #2 → #10 CL-12 | Step-free safety: verified / unverified / not step-free grades, last-line drop of unsafe trips, no stairs fallback; street-walk steps note | **approve**: grading is conservative (only `verified` gets the step_free label), `drop_unsafe` runs after both planners, and the upcoming-outage window is 3 h. Note: changes inside a complex are assumed step-free (the MTA data doesn't say); worth a line in the FAQ | Rider safety; stacked PRs, so in this order |
| 3 | #5 CL-06 | A second line where one exists (Clark St: 2/3 and A/C) | **approve**: `_same_ride_lines` stops the 2-vs-3 duplicate, and nearby-start trips only fill the "other line" slot, within the rider's walk limit | After #2 (planner.py) |
| 4 | #16 CL-13 | Daylight-saving service days (BUG-37) | **approve**: GTFS day = noon − 12 h, the early hours of the November change day belong to the previous service day, and last night's trains shift by 23/25 h | Independent; next change 8 Mar 2027 |
| 5 | #11 CL-04b | Walking fallback and navigation counters on /ops/metrics/ | approve (counters only, no rider change) | After #4 (nav-live.js) |
| 6 | #12 CL-01 | Production version check after each push to main | approve; Muse to answer the action-pinning question (MU-05) | New workflow only |
| 7 | #13 CL-07 | Cold starts measured, push-alerts cron fix (BUG-35), proposal D-009 | approve docs; D-009 needs Aditya | Docs + decision |
| 8 | #15 CL-09 stage 1 | Metro-North network + timetable build (not in the planner) | **approve**: the official MTA Metro-North GTFS. A build run on 23 Dec gave 112 stations, 6 lines, 889 patterns, service 17 Dec 2026 – 23 May 2027, 94 step-free stations. **The feed has no fare tables** | Base for stage 2 (`claude/cl-09b-mnr-planner`) |
| 9 | #3, #6, #7, #8, #9, #14 | Docs and proposals (Codex backlog, auto-deploy, Muse audit, map engine, walking router, geocoding) | approve as docs; each `proposed` decision (D-006 … D-010) stays open for Aditya | Docs only, any order |

## What needs Aditya

1. **Merges.** This pass can't merge: `AGENTS.md` has ChatGPT review and Aditya merge every PR. Either
   merge in the order above, or update `AGENTS.md` (decision D-004) to give the infrastructure agent
   merge rights for CI-green, reviewed PRs.
2. **Before 2 Jan:** merge #4, then the `bus-out-2027…` data branch when the daily job publishes it.
3. **Decisions** D-006 (auto-deploy), D-007 (MapLibre + OpenFreeMap), D-008 (Valhalla), D-009 (build-time
   timetable, uptime ping), D-010 (self-hosted geocoding).
4. **Metro-North fares:** the GTFS has no fares. Either keep "fare not shown, check MTA TrainTime"
   (as for the LIRR today) or approve an official fare source.
5. **Recurring 4-hourly runs:** they use your plan capacity, and their merge step needs item 1 first.
