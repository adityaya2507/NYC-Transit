"""Station boards must not advertise old or undated observations as current."""
from unittest.mock import patch

from django.test import SimpleTestCase

from . import arrivals, planner

NOW = 1_800_000_000
STATION = {"id": "fixture", "lines": ["1"], "gtfs_stop_ids": ["101"]}


def payload(stamp, route="1"):
    return {"timestamp": stamp, "index": {"101N": [(NOW + 60, route, "102")]}}


class StationFreshnessTests(SimpleTestCase):
    def test_download_time_cannot_mask_stale_or_invalid_observations(self):
        feed = arrivals.FEED_FOR_ROUTE["1"]
        for stamp in (NOW - planner.LIVE_MAX_AGE_SECONDS - 1, 0, None, NOW + 61):
            with self.subTest(stamp=stamp), patch.object(arrivals, "_cache", {feed: (NOW, payload(stamp))}), \
                    patch.object(arrivals, "time") as clock, patch.object(arrivals, "fetch_feed") as fetch:
                clock.time.return_value = NOW
                board = arrivals.station_arrivals(STATION)
                self.assertFalse(board["complete"])
                self.assertFalse(board["available"])
                self.assertFalse(any(board["arrivals"].values()))
                fetch.assert_not_called()

    def test_clock_skew_matches_planner_for_small_positive_offsets(self):
        for offset in (1, 60):
            with self.subTest(offset=offset), patch.object(arrivals, "feed_data", return_value=payload(NOW + offset)):
                board = arrivals.station_arrivals(STATION, now=NOW)
                self.assertTrue(board["complete"])
                self.assertTrue(board["available"])
                self.assertEqual(len(board["arrivals"]["N"]), 1)

    def test_mixed_feeds_keep_only_current_observations(self):
        station = dict(STATION, lines=["1", "A"])
        feeds = {arrivals.FEED_FOR_ROUTE["1"]: payload(NOW - planner.LIVE_MAX_AGE_SECONDS),
                 arrivals.FEED_FOR_ROUTE["A"]: payload(NOW - planner.LIVE_MAX_AGE_SECONDS - 1, "A")}
        with patch.object(arrivals, "feed_data", side_effect=feeds.__getitem__):
            board = arrivals.station_arrivals(station, now=NOW)
        self.assertFalse(board["complete"])
        self.assertTrue(board["available"])
        self.assertEqual([row["route"] for row in board["arrivals"]["N"]], ["1"])

    def test_recovery_after_provider_timeout(self):
        with patch.object(arrivals, "feed_data", side_effect=[TimeoutError(), payload(NOW)]):
            self.assertFalse(arrivals.station_arrivals(STATION, now=NOW)["available"])
            self.assertTrue(arrivals.station_arrivals(STATION, now=NOW)["complete"])
