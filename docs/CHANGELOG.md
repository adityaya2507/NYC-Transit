# Changelog

What changed for users, newest first. Add a line under "Unreleased" with your PR. When Aditya
deploys, move those lines under the deployed commit and date.

## Unreleased

- Docs (CL-07): cold starts measured and options compared (`docs/cold-starts.md`, proposal D-009). The
  push-alerts schedule runs about every 6 hours, not every 10 minutes (BUG-35), and the timetable
  is rebuilt after every wake (BUG-36). No change for users yet.
- Docs: multi-agent coordination files (AGENTS.md, docs/TASKS.md, BUGS.md, DECISIONS.md, HANDOFF.md,
  TEST_RESULTS.md, CHANGELOG.md, ROADMAP.md).

## 7f51d9b · deployed (live on 2026-12-20)

Session B release (details in `docs/final-report-2.0.md`): route preview with walking drawn as
blue dots; trip assistant (plain-English requests); routing preferences (no buses / LIRR / ferry,
max walking); commute card both ways; offline last plans; step-free outage notes; Staten Island
Ferry layer; next stops while riding; express/local steps; feedback form; security pass (CSP
enforced, /admin/ guarded); start-up timetable build in a child process.

## Before 7f51d9b

Buses, LIRR and ferry in the planner, live buses on the map, fares, walking kept in the app,
search improvements, line dashboards, analytics, planned work, profile and data export, PWA,
rate limiting: see `git log` and `docs/progress-2.0.md`.
