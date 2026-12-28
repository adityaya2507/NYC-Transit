"""Batch B, Claude 2 check 4 (#3 8125187966): a train that skips one intermediate stop is still a train to
every stop it does make; a cancelled train is no train at all. Live feed faked, 2017 timetable fixture."""
from datetime import date
from unittest.mock import patch

from django.test import SimpleTestCase
from google.transit import gtfs_realtime_pb2

from . import arrivals, planner, router, timetable
from . import transit as tr

NORMAL, SKIPPED, CANCELED = 0, 1, 3
DAY = date(2017, 7, 12)
MIDNIGHT = timetable.midnight_epoch(DAY)
TEN = 10 * 3600
TRIP_ID = "060000_2..S01R"  # 10:00 southbound 2
STOPS = ["228S", "229S", "230S", "231S"]  # four 2-train stops in a row, southbound
BY_GTFS = {g: s["id"] for s in tr.catalog()["stations"] for g in s["gtfs_stop_ids"]}


def sid(stop_id):
    return BY_GTFS[stop_id.rstrip("NS")]


def feed(relationship, skipped=()):
    m = gtfs_realtime_pb2.FeedMessage()
    m.header.gtfs_realtime_version = "2.0"
    m.header.timestamp = MIDNIGHT + TEN
    update = m.entity.add(id=TRIP_ID).trip_update
    update.trip.trip_id, update.trip.route_id, update.trip.start_date = TRIP_ID, "2", DAY.strftime("%Y%m%d")
    update.trip.schedule_relationship = relationship
    for n, stop_id in enumerate(STOPS):
        stop = update.stop_time_update.add(stop_id=stop_id, schedule_relationship=SKIPPED if stop_id in skipped else NORMAL)
        stop.arrival.time = stop.departure.time = MIDNIGHT + TEN + 120 * (n + 1)
    return m.SerializeToString()


def live(raw):
    now = MIDNIGHT + TEN
    data = {**arrivals.parse_feed_full(raw), "timestamp": now}
    empty = {"index": {}, "trips": [], "vehicles": {}, "cancelled": [], "timestamp": now}
    with patch("myapp.arrivals.feed_data", side_effect=lambda f: data if f == "nyct%2Fgtfs" else empty):
        trips, _cutoff, cancelled, _used, _missing = planner._live_trips(DAY, now)
    return trips, cancelled


def reachable(trips, board, alight):
    """Can the live trains alone carry a rider from `board` to `alight`?"""
    empty = timetable.Timetable({"built": "test", "services": {}, "patterns": []})
    routes = router.build_routes(empty, DAY, live_trips=trips)
    found = router.raptor(routes, router.index_routes(routes), {}, [(board, 0)], {alight: 0}, TEN)
    return bool(found)


class SkippedStopVersusCancelledTrainTests(SimpleTestCase):
    def test_skipping_one_stop_keeps_the_train_for_every_other_stop(self):
        trips, cancelled = live(feed(NORMAL, skipped=("229S",)))
        self.assertEqual(cancelled, {})
        self.assertEqual(len(trips), 1)
        self.assertEqual(trips[0]["stops"], [sid("228S"), sid("230S"), sid("231S")])
        self.assertTrue(reachable(trips, sid("228S"), sid("230S")))  # past the skipped stop
        self.assertTrue(reachable(trips, sid("228S"), sid("231S")))  # to the end
        self.assertFalse(reachable(trips, sid("228S"), sid("229S")))  # not to the skipped stop
        self.assertFalse(reachable(trips, sid("229S"), sid("231S")))  # nor from it

    def test_a_cancelled_train_serves_nothing_and_its_timetable_copy_goes(self):
        trips, cancelled = live(feed(CANCELED))
        self.assertEqual(trips, [])
        self.assertEqual(set(cancelled), {("2", "S")})
        self.assertFalse(reachable(trips, sid("228S"), sid("231S")))

    def test_skipping_every_stop_is_treated_as_a_cancellation(self):
        trips, cancelled = live(feed(NORMAL, skipped=tuple(STOPS)))
        self.assertEqual(trips, [])
        self.assertEqual(set(cancelled), {("2", "S")})
