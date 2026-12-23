# Bus timetable renewal (the bundled schedule ends 2 Jan 2027)

**Watch:** `bus-data.yml` runs every day (09:23 UTC, often later). While the bundled `myapp/data/bus.json.gz` has
more than 45 days left it stops at once. Now it downloads the MTA's six bus GTFS feeds every day, and when their last
service date is later than ours it publishes a branch `bus-out-<YYYYMMDD>` (the new last date). Check with
`git ls-remote --heads origin 'bus-out-2027*'` or the run log line `bundled ends 20270102, MTA feed ends …`.
As of 23 Dec the MTA feed also ends 20270102 (run 51385396114).

**When a `bus-out-2027…` branch appears** (it holds a rebuilt `bus.json.gz` and `lirr.json.gz`; use only `bus.json.gz`
unless the LIRR file is also meant to change):
1. Branch from `main` (`claude/bus-renewal-<date>`), `git checkout origin/bus-out-<date> -- myapp/data/bus.json.gz`.
2. **Coverage:** `python manage.py build_bus_data --covers myapp/data/bus.json.gz` prints `<first> <last> <days left>`:
   the first date must be on or before today and the last later than 20270102. `/api/health/` `buses.covers` will show
   the same after deploy.
3. **Service dates:** every service has a start/end or calendar dates; no gap in the first two weeks of January (the
   `bus-data.yml` "Check the Q43 and Q46" step prints services and their date range; Q43, Q46, B63, M15, Bx12 and
   S79-SBS must each have patterns).
4. **Boarding rules:** the file keeps `no_pickup` / `no_dropoff` once #50 is in (about 2,000 patterns each).
5. **Routing:** `python manage.py test myapp` (above all `test_bus_feed`, `test_express_bus`, `test_bus_warm_start`),
   `npm test`, and CI's Journeys. Plan a few bus trips by hand on a January date (bus-only on Staten Island and in the
   Bronx, a multimodal Queens trip): `bus_schedule_outdated` must be absent.
6. Open the PR with the run id, the covers line and the test results. **Aditya authorizes the merge**, then a deploy.

**If no newer feed exists by 30 Dec:** tell Aditya at once. After 2 Jan the planner uses a stand-in week from the old
schedule and marks bus legs `bus_schedule_outdated` (trips say the times are approximate). That is honest but less
accurate; nothing breaks.
