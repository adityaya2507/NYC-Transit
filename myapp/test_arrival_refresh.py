"""CX-50: invalid downloads must not replace or re-date a good snapshot."""
from threading import Event
from unittest.mock import patch

from django.test import SimpleTestCase

from . import arrivals
from .test_transit import fake_feed


class ArrivalRefreshTests(SimpleTestCase):
    now = 1_800_000_000
    feed = arrivals.FEED_FOR_ROUTE["1"]

    def setUp(self):
        self.enterContext(patch.multiple(arrivals, _cache={}, _fetching={}, _failed={}))
        self.enterContext(patch.object(arrivals, "time")).time.return_value = self.now
        self.fetch = self.enterContext(patch.object(arrivals, "fetch_feed"))

    def refresh(self, raw):
        self.fetch.return_value = raw
        ready = arrivals._fetching[self.feed] = Event()
        arrivals._refresh(self.feed, ready)
        self.assertTrue(ready.is_set())
        self.assertNotIn(self.feed, arrivals._fetching)

    def test_invalid_refresh_preserves_snapshot_and_original_expiry(self):
        incomplete = arrivals.gtfs_realtime_pb2.FeedMessage()
        incomplete.header.timestamp = self.now
        blank = arrivals.gtfs_realtime_pb2.FeedMessage()
        blank.header.gtfs_realtime_version = ""
        for raw in (b"", incomplete.SerializePartialToString(), blank.SerializeToString(), b"\xff"):
            with self.subTest(raw=raw):
                stamp = self.now - 31
                snapshot = (stamp, {"timestamp": stamp, "index": {"101N": [(self.now + 60, "1", "102")]}})
                arrivals._cache[self.feed] = snapshot
                self.refresh(raw)
                self.assertIs(arrivals._cache[self.feed], snapshot)
                self.assertEqual(arrivals.feed_age(self.feed), 31)
                self.assertEqual(arrivals._failed[self.feed], self.now)
                with self.assertRaises(OSError):
                    arrivals.feed_data(self.feed, now=stamp + arrivals.STALE_SERVE_SECONDS)

    def test_cold_failure_retries_and_accepts_valid_empty_service(self):
        self.fetch.side_effect = [b"", fake_feed([], self.now)]
        with self.assertRaises(OSError):
            arrivals.feed_data(self.feed)
        self.assertNotIn(self.feed, arrivals._cache)
        self.assertEqual(arrivals.feed_data(self.feed)["index"], {})
        self.assertEqual(self.fetch.call_count, 2)

    def test_valid_empty_full_dataset_clears_old_predictions(self):
        arrivals._cache[self.feed] = (self.now - 31, {"index": {"101N": [(self.now + 60, "1", "102")]}})
        self.refresh(fake_feed([], self.now))
        self.assertEqual(arrivals._cache[self.feed][1]["index"], {})
        self.assertEqual(arrivals.feed_age(self.feed), 0)
