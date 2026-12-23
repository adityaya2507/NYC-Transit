"""CL-20 (BUG-41): a LIRR or Metro-North train the live feed cancels is never planned.

The railroads' live trip ids are their static GTFS trip ids, so the compiled timetable keeps those ids
(`ids`, beside `trips`) and the planner leaves out exactly the cancelled train. Uses the Metro-North
fixture feed (testdata/mnr_gtfs: H1 12:00 and H2 13:00 on line 1, R1 12:05 on line 2, weekdays).
"""
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase
from google.transit import gtfs_realtime_pb2

from myapp import arrivals, lirr, mnr, planner, timetable
from myapp.test_mnr_planner import FIXTURE, WEEKDAY_IN_FIXTURE, _WithMetroNorth

CANCELED, SCHEDULED = 3, 0
NOON, ONE_PM, FIVE_PAST_NOON = 12 * 3600, 13 * 3600, 12 * 3600 + 300
STAMP = WEEKDAY_IN_FIXTURE.strftime("%Y%m%d")


def rail_feed(*trips, timestamp=None):
    """Raw railroad feed bytes. trips: (trip id, route id, start date, relationship, [(stop id, epoch)])."""
    m = gtfs_realtime_pb2.FeedMessage()
    m.header.gtfs_realtime_version = "2.0"
    m.header.timestamp = int(timestamp or time.time())
    for trip_id, route_id, start_date, relationship, stops in trips:
        update = m.entity.add(id=trip_id).trip_update
        update.trip.trip_id, update.trip.route_id, update.trip.start_date = trip_id, route_id, start_date
        update.trip.schedule_relationship = relationship
        for stop_id, when in stops:
            stop = update.stop_time_update.add(stop_id=stop_id)
            stop.arrival.time = stop.departure.time = when
    return m.SerializeToString()


def starts(routes, route):
    return sorted(s for r in routes if r.route == route for s in r.starts)


class CompileTests(SimpleTestCase):
    def test_each_train_keeps_its_trip_id_beside_its_start(self):
        table = mnr.compile_feed(FIXTURE)
        found = {}
        for p in table["patterns"]:
            self.assertEqual(set(p["ids"]), set(p["trips"]))
            for service, ids in p["ids"].items():
                self.assertEqual(len(ids), len(p["trips"][service]))
                found.update(zip(ids, p["trips"][service]))
        self.assertEqual(found, {"H1": NOON, "H2": ONE_PM, "R1": FIVE_PAST_NOON})

    def test_ids_stay_in_step_when_several_trains_share_a_pattern(self):
        rows = {
            "trips.txt": "route_id,service_id,trip_id,trip_headsign,direction_id\n1,WK,LATE,X,0\n1,WK,EARLY,X,0\n",
            "stop_times.txt": "trip_id,arrival_time,departure_time,stop_id,stop_sequence\n"
                              "LATE,09:00:00,09:00:00,1,1\nLATE,09:10:00,09:10:00,4,2\n"
                              "EARLY,08:00:00,08:00:00,1,1\nEARLY,08:10:00,08:10:00,4,2\n",
            "calendar.txt": "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n"
                            "WK,1,1,1,1,1,0,0,20261201,20270301\n",
        }
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in rows.items():
                Path(tmp, name).write_text(text)
            (pattern,) = lirr.compile_feed(Path(tmp))["patterns"]
        self.assertEqual((pattern["trips"]["WK"], pattern["ids"]["WK"]), ([8 * 3600, 9 * 3600], ["EARLY", "LATE"]))

    def test_a_file_built_before_trip_ids_still_loads_with_none(self):
        raw = mnr.compile_feed(FIXTURE)
        for p in raw["patterns"]:
            del p["ids"]
        self.assertEqual(timetable.Timetable(raw).trip_starts(), {})


class ParseTests(SimpleTestCase):
    def test_a_cancelled_railroad_train_is_reported_by_its_trip_id(self):
        for stops in ([("1", 1000), ("4", 1600)], []):  # the feed may or may not list its stops
            data = arrivals.parse_feed_full(rail_feed(("H1", "1", STAMP, CANCELED, stops)), "MNR-", "MN")
            self.assertEqual(data["rail_cancelled"], [{"id": "H1", "route": "MNR-1", "date": STAMP}])
            self.assertEqual((data["trips"], data["cancelled"], data["index"]), ([], [], {}))

    def test_a_running_railroad_train_is_not_cancelled(self):
        data = arrivals.parse_feed_full(rail_feed(("H1", "1", STAMP, SCHEDULED, [("1", 1000), ("4", 1600)])), "MNR-", "MN")
        self.assertEqual(data["rail_cancelled"], [])

    def test_subway_feeds_report_none(self):
        data = arrivals.parse_feed_full(rail_feed(("061000_2..S01R", "2", STAMP, CANCELED, [])))
        self.assertEqual((data["rail_cancelled"], len(data["cancelled"])), ([], 1))


class PlannerRoutesTests(_WithMetroNorth):
    def routes(self, *cancelled, day=WEEKDAY_IN_FIXTURE):
        return planner._lirr_routes(day, mnr, "mnr", cancelled=list(cancelled))

    def test_the_cancelled_train_is_left_out_and_no_other(self):
        before = self.routes()
        after = self.routes({"id": "H1", "route": "MNR-1", "date": STAMP})
        self.assertIn(NOON, starts(before, "MNR-1"))
        self.assertNotIn(NOON, starts(after, "MNR-1"))
        self.assertEqual(starts(after, "MNR-1"), [s for s in starts(before, "MNR-1") if s != NOON])
        self.assertEqual(starts(after, "MNR-2"), starts(before, "MNR-2"))

    def test_the_shared_timetable_lists_are_not_changed(self):
        self.routes({"id": "H1", "route": "MNR-1", "date": STAMP})
        self.assertIn(NOON, starts(self.routes(), "MNR-1"))

    def test_another_days_cancellation_does_not_touch_today(self):
        # Tomorrow's 12:00 train sits far beyond today's clock (only trains before 04:00 are carried over).
        tomorrow = (WEEKDAY_IN_FIXTURE + timedelta(days=1)).strftime("%Y%m%d")
        self.assertIn(NOON, starts(self.routes({"id": "H1", "route": "MNR-1", "date": tomorrow}), "MNR-1"))

    def test_a_trip_not_running_that_day_is_ignored(self):
        saturday = WEEKDAY_IN_FIXTURE + timedelta(days=4)
        self.assertEqual(saturday.weekday(), 5)
        self.assertEqual(self.routes({"id": "H1", "route": "MNR-1", "date": saturday.strftime("%Y%m%d")}), self.routes())

    def test_unknown_ids_change_nothing(self):
        self.assertEqual(starts(self.routes({"id": "nope", "route": "MNR-1", "date": STAMP}), "MNR-1"), starts(self.routes(), "MNR-1"))

    def test_a_cancellation_without_a_date_means_the_day_planned(self):
        self.assertNotIn(NOON, starts(self.routes({"id": "H1", "route": "MNR-1", "date": ""}), "MNR-1"))


class ContextTests(_WithMetroNorth):
    """The planner's live context reads the railroad feeds itself, apart from the subway's."""

    MOMENT = datetime(2026, 12, 22, 11, 0, tzinfo=timetable.NEW_YORK)  # a fixture weekday, before the 12:00 train
    NOW = MOMENT.timestamp()

    def context(self, rail_data):
        subway = ([], {}, {}, ["nyct%2Fgtfs"], [])

        def feed_data(feed, now=None):
            if feed not in rail_data:
                raise OSError("down")
            return rail_data[feed]

        with mock.patch.object(planner, "_live_trips", return_value=subway), \
                mock.patch.object(arrivals, "feed_data", side_effect=feed_data), \
                mock.patch.object(planner.lirr_timetable, "current", return_value=None), \
                mock.patch.object(planner.time, "time", return_value=self.NOW):
            return planner.Context(timetable.Timetable({"built": "", "services": {}, "patterns": []}), self.MOMENT)

    def test_a_train_cancelled_today_is_not_planned(self):
        data = arrivals.parse_feed_full(rail_feed(("H1", "1", STAMP, CANCELED, []), timestamp=self.NOW), "MNR-", "MN")
        ctx = self.context({arrivals.MNR_FEED: data})
        self.assertNotIn(NOON, starts(ctx.routes, "MNR-1"))
        self.assertIn(ONE_PM, starts(ctx.routes, "MNR-1"))
        self.assertEqual(ctx.rail_live_missing, [])

    def test_a_railroad_feed_that_is_down_is_not_missing_subway_data(self):
        ctx = self.context({})
        self.assertEqual(ctx.live_missing, [])
        self.assertEqual(ctx.rail_live_missing, [arrivals.MNR_FEED])
        self.assertIn(NOON, starts(ctx.routes, "MNR-1"))  # no cancellations known: the timetable as it is

    def test_a_stale_railroad_feed_is_not_trusted(self):
        data = arrivals.parse_feed_full(rail_feed(("H1", "1", STAMP, CANCELED, []), timestamp=self.NOW - 3600), "MNR-", "MN")
        ctx = self.context({arrivals.MNR_FEED: data})
        self.assertEqual(ctx.rail_live_missing, [arrivals.MNR_FEED])
        self.assertIn(NOON, starts(ctx.routes, "MNR-1"))


class ShippedDataTests(SimpleTestCase):
    """The data files the site ships must carry a trip id for every train, or nothing can be dropped."""

    def assert_every_train_has_its_id(self, path):
        table = timetable.Timetable(timetable._read(path))
        trains = sum(len(v) for p in table.patterns for v in p["trips"].values())
        self.assertGreater(trains, 0)
        self.assertEqual(len(table.trip_starts()), trains)

    def test_lirr_file_has_trip_ids(self):
        self.assert_every_train_has_its_id(lirr.BUNDLED_PATH)

    def test_metro_north_file_has_trip_ids(self):
        self.assert_every_train_has_its_id(mnr.BUNDLED_PATH)
