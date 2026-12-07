`timetable_2017.json.gz` is the MTA subway timetable from mid-2017 (MTA static GTFS,
public data), compiled with `myapp.timetable.compile_gtfs`. It's only used by the tests
(myapp/test_phase2.py) so routing can be checked against a real, full timetable without
downloading anything. The live site downloads the current timetable from the MTA.
