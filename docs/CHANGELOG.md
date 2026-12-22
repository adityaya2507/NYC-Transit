# Changelog

What changed for users, newest first. Add a line under "Unreleased" with your PR. When Aditya
deploys, move those lines under the deployed commit and date.

## Unreleased

- Trips with buses say "Bus times estimated" once the MTA bus schedule we have runs out (CL-02, PR #4).
- After the bus schedule runs out, estimated bus times come from an ordinary week, not from Christmas or New Year's Day (BUG-34, PR #4).
- Buses (CL-02): `/api/health/` says how many days the bus schedule has left (`buses.days_left`,
  `expiring`, `expired`); bus legs whose times come from a stand-in week are marked
  `schedule_outdated`; a daily GitHub job publishes the next MTA bus schedule for review as soon as the MTA does.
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
