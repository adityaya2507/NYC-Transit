`timetable_2017.json.gz` is the MTA subway timetable from mid-2017 (MTA static GTFS,
public data), compiled with `myapp.timetable.compile_gtfs`. It's only used by the tests
(myapp/test_phase2.py) so routing can be checked against a real, full timetable without
downloading anything. The live site downloads the current timetable from the MTA.

`mnr_gtfs/` is a hand-made six-station Metro-North-shaped GTFS (two lines, three trips, no
shapes.txt) for `myapp/test_mnr.py`. Stop ids and names follow the real feed's style, but the
times are invented: it tests the build, not the schedule.

- `nycferry_gtfs/`: a tiny NYC Ferry-style feed (2 routes, 4 landings) for `test_nycferry.py`. Its fare is a test value, not the real price.
