# Changelog

What changed for users, newest first. Add a line under "Unreleased" with your PR. When Aditya
deploys, move those lines under the deployed commit and date.

## Unreleased

- NYC Ferry in trip planning: when the ferry is clearly quicker (or you ask for it), trips can ride NYC Ferry's
  boats on their published timetable, with the ferry ticket ($5.00, free changes between ferry routes within
  2 hours) shown on its own, apart from the subway fare.
- Metro-North fares inside the city: trips between Grand Central or Harlem-125 St and the Bronx show the CityTicket
  price ($7.25 peak, $5.25 off-peak), and Bronx-to-Bronx trips the $3.50 fare. Trips beyond the city still say
  "Metro-North ticket" with no price.
- Metro-North in trip planning (CL-09 stage 2): trips to and from Metro-North stations, and Metro-North
  offered like the LIRR when it's clearly quicker, changing at Grand Central, Harlem-125 St or Marble Hill.
  The card says "Metro-North ticket" with no price: the MTA's Metro-North data has no fares. Appears once
  the built data (`mnr-out-*` branch) is merged.
- NYC Ferry data build (IN-06 stage 1): compiles NYC Ferry's official GTFS (routes, landings, timetable and the fares
  the feed publishes). No change riders can see yet.
- Metro-North data build (CL-09 stage 1, PR #15): compiles the MTA Metro-North GTFS (6 lines,
  112 stations) for the planner. No change riders can see yet.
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
