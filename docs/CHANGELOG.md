# Changelog

What changed for users, newest first. Add a line under "Unreleased" with your PR. When Aditya
deploys, move those lines under the deployed commit and date.

## Unreleased

- NYC Ferry on the map: a layer with the routes and landings; tap a landing for its next boats (published timetable).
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
- Trips, live trains and departure boards keep the right time on daylight-saving days (14 Mar and
  7 Nov 2027); they would have been an hour out all day (CL-13, PR #16).
- Step-free trips warn that the street walk to or from a station may include steps, until the walking router can avoid them (BUG-32, PR into #2).
- Trips with buses say "Bus times estimated" once the MTA bus schedule we have runs out (CL-02, PR #4).
- After the bus schedule runs out, estimated bus times come from an ordinary week, not from Christmas or New Year's Day (BUG-34, PR #4).
- Buses (CL-02): `/api/health/` says how many days the bus schedule has left (`buses.days_left`,
  `expiring`, `expired`); bus legs whose times come from a stand-in week are marked
  `schedule_outdated`; a daily GitHub job publishes the next MTA bus schedule for review as soon as the MTA does.
- Step-free trips (CL-12): never use a station whose accessible elevator is out (now or scheduled
  during the trip), also from or to an address and on the typical-times planner. Never name a
  stairway as the entrance. Say "outages not checked" when the MTA feed is down or stale.
- Step-free trips are only labelled "Step-free" when verified (PR #2 review): otherwise "Step-free
  not verified" (outages unknown, or no known elevator/ramp entrance) or "Not step-free" (a station
  you picked can't be used without stairs now), with a line saying why. Verified trips come first.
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
