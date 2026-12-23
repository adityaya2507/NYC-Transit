"""CL-14 (BUG-38): cancelled trains and skipped stops in the MTA's live feed are never shown or boarded."""
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase
from google.transit import gtfs_realtime_pb2

from . import arrivals, lines, planner, router, schedule, timetable

NORMAL, SKIPPED, NO_DATA = 0, 1, 2
CANCELED = 3
DAY = date(2017, 7, 12)
RUNNING_ID, CANCELLED_ID = "060000_2..S01R", "061000_2..S01R"  # 10:00 and 10:10
TEN, TEN_PAST = 10 * 3600, 10 * 3600 + 600


def feed(*trips):
    """Raw feed bytes. trips: (trip id, relationship, [(stop id, epoch, relationship)])"""
    m = gtfs_realtime_pb2.FeedMessage()
    m.header.gtfs_realtime_version = "2.0"
    m.header.timestamp = 1000
    for trip_id, relationship, stops in trips:
        update = m.entity.add(id=trip_id).trip_update
        update.trip.trip_id, update.trip.route_id, update.trip.start_date = trip_id, "2", DAY.strftime("%Y%m%d")
        update.trip.schedule_relationship = relationship
        for stop_id, when, stop_relationship in stops:
            stop = update.stop_time_update.add(stop_id=stop_id, schedule_relationship=stop_relationship)
            stop.arrival.time = stop.departure.time = when
    return m.SerializeToString()


class ParseTests(SimpleTestCase):
    def test_a_skipped_stop_is_not_an_arrival_or_a_place_to_board(self):
        data = arrivals.parse_feed_full(feed((RUNNING_ID, NORMAL, [("227S", 2000, NORMAL), ("228S", 2100, SKIPPED), ("230S", 2200, NORMAL)])))
        self.assertNotIn("228S", data["index"])
        self.assertEqual([s[0] for s in data["trips"][0]["stops"]], ["227S", "230S"])
        self.assertEqual(data["cancelled"], [])

    def test_when_the_last_stops_are_skipped_the_train_heads_for_the_last_one_it_makes(self):
        data = arrivals.parse_feed_full(feed((RUNNING_ID, NORMAL, [("227S", 2000, NORMAL), ("228S", 2100, NORMAL), ("230S", 2200, SKIPPED)])))
        self.assertEqual(data["trips"][0]["last"], "228")
        self.assertEqual(data["index"]["227S"], [(2000, "2", "228")])

    def test_a_cancelled_trip_is_reported_as_cancelled_only(self):
        stops = [("227S", 2000, NORMAL), ("230S", 2200, NORMAL)]
        for listed in (stops, []):  # the feed may or may not list its stops
            data = arrivals.parse_feed_full(feed((CANCELLED_ID, CANCELED, listed)))
            self.assertEqual((data["index"], data["trips"]), ({}, []))
            self.assertEqual(data["cancelled"], [{"id": CANCELLED_ID, "route": "2", "dir": "S", "origin": TEN_PAST, "date": "20170712"}])

    def test_a_trip_that_skips_every_stop_counts_as_cancelled(self):
        data = arrivals.parse_feed_full(feed((RUNNING_ID, NORMAL, [("227S", 2000, SKIPPED), ("230S", 2200, SKIPPED)])))
        self.assertEqual(data["trips"], [])
        self.assertEqual(len(data["cancelled"]), 1)

    def test_other_stop_states_still_count_as_service(self):
        data = arrivals.parse_feed_full(feed((RUNNING_ID, NORMAL, [("227S", 2000, NORMAL), ("230S", 2200, NO_DATA)])))
        self.assertIn("230S", data["index"])


class PlannerTests(SimpleTestCase):
    def table(self):
        return timetable.Timetable({
            "built": "test", "services": {"W": {"days": "1111111", "start": "", "end": "", "add": [], "remove": []}},
            "patterns": [{"route": "2", "dir": "S", "stops": ["A", "B"], "offsets": [0, 300], "trips": {"W": [TEN, TEN_PAST]}}],
        })

    def starts(self, **options):
        return [s for r in router.build_routes(self.table(), DAY, **options) for s in r.starts]

    def test_the_timetable_copy_of_a_cancelled_train_is_dropped(self):
        self.assertEqual(self.starts(), [TEN, TEN_PAST])
        self.assertEqual(self.starts(cancelled={("2", "S"): {TEN_PAST}}), [TEN])
        self.assertEqual(self.starts(cancelled={("2", "N"): {TEN_PAST}}), [TEN, TEN_PAST])

    def test_a_pattern_left_with_no_trains_disappears(self):
        self.assertEqual(router.build_routes(self.table(), DAY, cancelled={("2", "S"): {TEN, TEN_PAST}}), [])

    def test_live_trips_hands_cancelled_trains_to_the_router(self):
        now = timetable.midnight_epoch(DAY) + TEN
        data = {**arrivals.parse_feed_full(feed((CANCELLED_ID, CANCELED, []))), "timestamp": now}
        empty = {"index": {}, "trips": [], "vehicles": {}, "cancelled": [], "timestamp": now}
        with patch("myapp.arrivals.feed_data", side_effect=lambda f: data if f == "nyct%2Fgtfs" else empty):
            _, cutoff, cancelled, _, missing = planner._live_trips(DAY, now)
            self.assertEqual((cutoff, cancelled, missing), ({}, {("2", "S"): {TEN_PAST}}, []))
            # the same id dated yesterday is last night's train, not today's
            _, _, tomorrow, _, _ = planner._live_trips(date(2017, 7, 13), now)
            self.assertEqual(tomorrow, {("2", "S"): {TEN_PAST - timetable.DAY_SECONDS}})


class StationBoardTests(SimpleTestCase):
    """The line page's departure board mixes live rows with timetable rows after the last live train."""

    def board(self, *trips, direction="S"):
        table = timetable.Timetable(timetable._read(Path(__file__).parent / "testdata" / "timetable_2017.json.gz"))
        now = int(datetime(2017, 7, 12, 10, 0, tzinfo=timetable.NEW_YORK).timestamp())
        data = {**arrivals.parse_feed_full(feed(*trips)), "timestamp": now}
        with patch("myapp.timetable.current", return_value=table), patch("myapp.arrivals.feed_data", return_value=data):
            planned = schedule.departures(["2"], direction, "334", now, lines.BOARD_HORIZON_SECONDS)
            return planned, lines.board("2", "334", now=now)

    def test_a_cancelled_train_is_not_listed_as_scheduled(self):
        planned, before = self.board()
        shown = lambda b: [r["at"] for r in b["departures"]["S"]]
        first = planned[0]
        self.assertIn(first["at"], shown(before))
        hundredths = first["origin"] * 100 // 60
        _, after = self.board((f"{hundredths:06d}_2..S01R", CANCELED, []))
        self.assertNotIn(first["at"], shown(after))
        self.assertTrue(shown(after))

    def test_a_cancelled_train_only_hides_the_timetable_row_going_its_own_way(self):
        planned, before = self.board()
        shown = lambda b, way: [r["at"] for r in b["departures"][way]]
        first = planned[0]  # southbound
        self.assertIn(first["at"], shown(before, "S"))
        hundredths = first["origin"] * 100 // 60
        # a northbound train cancelled with the same route, start time and date is a different train
        _, after = self.board((f"{hundredths:06d}_2..N01R", CANCELED, []))
        self.assertIn(first["at"], shown(after, "S"))
        # ...while a northbound cancellation still hides its own northbound timetable row
        north_first = self.board(direction="N")[0][0]
        self.assertIn(north_first["at"], shown(before, "N"))
        _, north_after = self.board((f"{north_first['origin'] * 100 // 60:06d}_2..N01R", CANCELED, []))
        self.assertNotIn(north_first["at"], shown(north_after, "N"))
