"""CL-26: the planner only treats a live feed as current when the feed itself says it is.

Before, `_live_trips` and `_rail_cancellations` took a feed stamped in the future as fresh (a negative age is
never "older than 5 minutes") and, for an undated feed, used the time we downloaded it instead. A board and a
trip could then disagree about the same feed, and a trip could rest on predictions of unknown age.
"""
from datetime import date
from unittest import mock

from django.test import SimpleTestCase

from myapp import planner

NOW = 1_800_000_000


def subway_payload(stamp):
    return {"timestamp": stamp, "trips": [], "cancelled": []}


class FeedIsLiveTests(SimpleTestCase):
    def test_the_rule(self):
        cases = [
            (NOW, True),
            (NOW - planner.LIVE_MAX_AGE_SECONDS, True),
            (NOW - planner.LIVE_MAX_AGE_SECONDS - 1, False),
            (NOW + 1, True),  # a feed clock a little ahead of ours is clock skew, not the future
            (NOW + planner.LIVE_CLOCK_SKEW_SECONDS, True),
            (NOW + planner.LIVE_CLOCK_SKEW_SECONDS + 1, False),
            (NOW + 900, False),
            (0, False),
            (None, False),
        ]
        for stamp, live in cases:
            with self.subTest(stamp=stamp):
                self.assertIs(planner.feed_is_live({"timestamp": stamp}, NOW), live)
        self.assertFalse(planner.feed_is_live(None, NOW))
        self.assertFalse(planner.feed_is_live({}, NOW))


class SubwayLiveTripsTests(SimpleTestCase):
    def live(self, stamp):
        with mock.patch("myapp.arrivals.feed_data", return_value=subway_payload(stamp)), \
                mock.patch("myapp.arrivals.feed_age", return_value=0):  # "just downloaded"
            _trips, _cutoff, _cancelled, used, missing = planner._live_trips(date(2027, 1, 13), NOW)
        return used, missing

    def test_a_feed_dated_15_minutes_ahead_is_not_live(self):
        used, missing = self.live(NOW + 900)
        self.assertEqual(used, [])
        self.assertTrue(missing)

    def test_an_undated_feed_is_not_live_even_if_just_downloaded(self):
        used, missing = self.live(0)
        self.assertEqual(used, [])
        self.assertTrue(missing)

    def test_small_clock_skew_still_counts(self):
        used, missing = self.live(NOW + 5)
        self.assertTrue(used)
        self.assertEqual(missing, [])


class RailCancellationsTests(SimpleTestCase):
    def cancellations(self, stamp):
        payload = {"timestamp": stamp, "rail_cancelled": [{"id": "T1", "route": "1", "date": "20270113"}]}
        loaded = mock.Mock(current=mock.Mock(return_value=object()))
        with mock.patch.object(planner, "lirr_timetable", loaded), mock.patch.object(planner, "mnr_timetable", loaded), \
                mock.patch("myapp.arrivals.feed_data", return_value=payload), \
                mock.patch("myapp.arrivals.feed_age", return_value=0):
            return planner._rail_cancellations(NOW)

    def test_future_and_undated_railroad_feeds_are_missing_not_trusted(self):
        for stamp in (NOW + 900, 0):
            with self.subTest(stamp=stamp):
                found, missing = self.cancellations(stamp)
                self.assertEqual(found, {})
                self.assertEqual(len(missing), 2)

    def test_a_fresh_railroad_feed_gives_its_cancellations(self):
        found, missing = self.cancellations(NOW - 30)
        self.assertEqual(missing, [])
        self.assertEqual(len(found), 2)
