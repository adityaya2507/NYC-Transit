"""Railroad feeds (LIRR, Metro-North) stay out of the subway-only live paths: the planner's live
trips and the reliability measurements (follow-up from the PR #17 merge review)."""
import time
from datetime import date, datetime
from unittest import mock

from django.test import SimpleTestCase

from myapp import arrivals, planner, reliability
from myapp.timetable import NEW_YORK


class PlannerLiveFeedsTests(SimpleTestCase):
    def test_railroad_feeds_are_neither_fetched_nor_counted_missing(self):
        now = datetime(2026, 12, 23, 9, 0, tzinfo=NEW_YORK)
        with mock.patch("myapp.arrivals.feed_data", side_effect=OSError("down")) as feed_data:
            result = planner._live_trips(date(2026, 12, 23), now)
        fetched = {call.args[0] for call in feed_data.call_args_list}
        missing = result[-1]
        self.assertTrue(fetched)
        self.assertFalse(set(arrivals.RAIL_FEEDS) & fetched)
        self.assertFalse(set(arrivals.RAIL_FEEDS) & set(missing))


class ReliabilityFeedsTests(SimpleTestCase):
    def test_observed_headways_ignore_railroad_feeds(self):
        now = time.time()
        trains = [(now + 60 + i * 300, "MNR-1", "1") for i in range(reliability.MIN_TRAINS_FOR_HEADWAY + 2)]
        stops = {"101N": trains}
        cache = {arrivals.MNR_FEED: (now, {"index": stops}), arrivals.LIRR_FEED: (now, {"index": stops})}
        self.assertEqual(reliability._observed_headways(now, cache), {})

    def test_measure_fetches_subway_feeds_only(self):
        with mock.patch("myapp.arrivals.feed_data", side_effect=OSError("down")) as feed_data:
            try:
                reliability.measure()
            except Exception:  # noqa: BLE001 - only which feeds were asked for matters here
                pass
        fetched = {call.args[0] for call in feed_data.call_args_list}
        self.assertFalse(set(arrivals.RAIL_FEEDS) & fetched)
