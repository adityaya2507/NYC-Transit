"""Batch C, Claude 2 items 2-6 (#3, 8125779964): the subway timetable build on small made-up GTFS feeds.

2. an empty calendar.txt with explicit calendar_dates exceptions runs on exactly those dates;
3. two trips leaving at the same time for different places both survive;
4. a 25:10 trip of one service day and a 01:10 trip of the next stay two trips;
5. rebuilding after a route is removed leaves no ghost departures;
6. three identical builds give the same table (apart from the build time).
Stops: the 1 line, 137 St (115), 125 St (116), 116 St (117), 103 St (119)."""
import csv
import tempfile
from datetime import date
from pathlib import Path

from django.test import SimpleTestCase

from . import timetable

STOPS = ["115N", "116N", "117N", "119N"]  # GTFS ids (the N/S suffix is dropped when matched to stations)
H = 3600


def feed(trips, calendar=(), dates=()):
    """trips: [(trip id, route id, service, [(stop id, "HH:MM:SS")...], headsign)]."""
    folder = Path(tempfile.mkdtemp())

    def write(name, header, rows):
        with open(folder / name, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(rows)
    write("trips.txt", ["route_id", "service_id", "trip_id", "trip_headsign"],
          [(route, service, tid, sign) for tid, route, service, _, sign in trips])
    write("stop_times.txt", ["trip_id", "arrival_time", "departure_time", "stop_id", "stop_sequence"],
          [(tid, clock, clock, stop, n) for tid, _, _, stops, _ in trips for n, (stop, clock) in enumerate(stops, 1)])
    write("calendar.txt", ["service_id", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
                           "start_date", "end_date"], calendar)
    if dates:
        write("calendar_dates.txt", ["service_id", "date", "exception_type"], dates)
    return folder


def run(_, start, stops=STOPS):
    """Stops a minute apart, from `start` seconds."""
    return [(s, f"{(start + i * 60) // H:02d}:{(start + i * 60) % H // 60:02d}:00") for i, s in enumerate(stops)]


WEEKDAY = ("WKD", "1", "1", "1", "1", "1", "0", "0", "20270101", "20270331")


class CalendarExceptionTests(SimpleTestCase):
    def test_an_empty_calendar_with_exceptions_runs_on_exactly_those_dates(self):
        table = timetable.Timetable(timetable.compile_gtfs(feed(
            [("t1", "1", "HOL", run(None, 10 * H), "South Ferry")],
            dates=[("HOL", "20270101", "1"), ("HOL", "20270118", "1"), ("HOL", "20270118", "2")])))
        self.assertEqual(table.services["HOL"]["days"], "0000000")
        self.assertTrue(table.runs("HOL", date(2027, 1, 1)))
        self.assertFalse(table.runs("HOL", date(2027, 1, 18)))  # added and removed: removed wins
        self.assertFalse(table.runs("HOL", date(2027, 1, 8)))  # an ordinary Friday
        self.assertFalse(table.covers(date(2027, 1, 2)))

    def test_a_removed_date_takes_a_weekday_service_off(self):
        table = timetable.Timetable(timetable.compile_gtfs(feed(
            [("t1", "1", "WKD", run(None, 10 * H), "South Ferry")], calendar=[WEEKDAY], dates=[("WKD", "20270118", "2")])))
        self.assertTrue(table.runs("WKD", date(2027, 1, 19)))
        self.assertFalse(table.runs("WKD", date(2027, 1, 18)))  # MLK Day removed
        self.assertFalse(table.runs("WKD", date(2027, 1, 16)))  # a Saturday


class SameTimeTests(SimpleTestCase):
    def test_two_trips_at_the_same_time_for_different_places_both_survive(self):
        table = timetable.compile_gtfs(feed([
            ("t1", "1", "WKD", run(None, 10 * H, STOPS), "South Ferry"),
            ("t2", "1", "WKD", run(None, 10 * H, STOPS[:2]), "125 St"),  # short-turn, same departure
        ], calendar=[WEEKDAY]))
        found = sorted((len(p["stops"]), p["trips"]["WKD"]) for p in table["patterns"])
        self.assertEqual(found, [(2, [10 * H]), (4, [10 * H])])

    def test_two_identical_trips_are_kept_as_two_departures(self):
        # GTFS may list a train twice (two trip ids, same stops and times); both are kept, as the feed says
        table = timetable.compile_gtfs(feed([("t1", "1", "WKD", run(None, 10 * H), "SF"),
                                             ("t2", "1", "WKD", run(None, 10 * H), "SF")], calendar=[WEEKDAY]))
        self.assertEqual([p["trips"]["WKD"] for p in table["patterns"]], [[10 * H, 10 * H]])


class PastMidnightTests(SimpleTestCase):
    def test_a_25_10_trip_and_the_next_days_01_10_trip_stay_two_trips(self):
        table = timetable.Timetable(timetable.compile_gtfs(feed([
            ("late", "1", "WKD", run(None, 25 * H + 600), "SF"),  # 25:10 on Monday's service
            ("early", "1", "WKD", run(None, 1 * H + 600), "SF"),  # 01:10 on Tuesday's
        ], calendar=[WEEKDAY])))
        tuesday = date(2027, 1, 19)
        starts = table.starts_for(tuesday)[0]
        # both leave at 01:10 Tuesday by the clock: the late Monday train and Tuesday's own
        self.assertEqual(starts.count(1 * H + 600), 2, starts)

    def test_the_late_trip_is_not_counted_on_a_day_with_no_service_the_night_before(self):
        table = timetable.Timetable(timetable.compile_gtfs(feed([
            ("late", "1", "WKD", run(None, 25 * H + 600), "SF"),
        ], calendar=[WEEKDAY])))
        self.assertEqual(table.starts_for(date(2027, 1, 18))[0].count(1 * H + 600), 0)  # Sunday had no service


class RebuildTests(SimpleTestCase):
    def test_a_rebuild_after_a_route_is_removed_has_no_ghost_departures(self):
        folder = Path(tempfile.mkdtemp())
        path = folder / "timetable.json.gz"
        two = feed([("t1", "1", "WKD", run(None, 10 * H), "SF"), ("t2", "2", "WKD", run(None, 11 * H), "SF")],
                   calendar=[WEEKDAY])
        timetable.save(timetable.compile_gtfs(two), path)
        self.assertEqual({p["route"] for p in timetable._read(path)["patterns"]}, {"1", "2"})
        one = feed([("t1", "1", "WKD", run(None, 10 * H), "SF")], calendar=[WEEKDAY])
        timetable.save(timetable.compile_gtfs(one), path)  # same path, same folder
        self.assertEqual({p["route"] for p in timetable._read(path)["patterns"]}, {"1"})


class RepeatBuildTests(SimpleTestCase):
    def test_three_identical_builds_give_the_same_table(self):
        source = feed([("t1", "1", "WKD", run(None, 10 * H), "SF"), ("t2", "1", "WKD", run(None, 9 * H), "SF"),
                       ("t3", "2", "WKD", run(None, 11 * H), "SF")], calendar=[WEEKDAY])
        builds = []
        for _ in range(3):
            table = timetable.compile_gtfs(source)
            table.pop("built")
            builds.append(table)
        self.assertEqual(builds[0], builds[1])
        self.assertEqual(builds[1], builds[2])
