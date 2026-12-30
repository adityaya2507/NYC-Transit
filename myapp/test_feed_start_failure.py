"""CX-51: recover from a background thread that could not start."""
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import arrivals


class FeedStartFailureTests(SimpleTestCase):
    FEED = "1"
    TIMEOUT = 3

    def setUp(self):
        self.old = {"index": {}}
        self.snapshot = (100, self.old)
        self.now = self.snapshot[0] + arrivals.FEED_TTL_SECONDS + 1
        state = patch.multiple(arrivals, _cache={self.FEED: self.snapshot}, _fetching={}, _failed={})
        state.start()
        self.addCleanup(state.stop)

    def test_failed_start_signals_waiters_and_keeps_original_age(self):
        reserved = []

        def fail():
            reserved.append(arrivals._fetching[self.FEED])
            raise RuntimeError("cannot start thread")

        with patch.object(threading.Thread, "start", side_effect=fail), patch.object(arrivals, "fetch_feed") as fetch:
            self.assertIs(arrivals.feed_data(self.FEED, now=self.now), self.old)
            fetch.assert_not_called()
        self.assertTrue(reserved[0].is_set())
        self.assertNotIn(self.FEED, arrivals._fetching)
        self.assertIs(arrivals._cache[self.FEED], self.snapshot)
        self.assertFalse(arrivals._failed)

    def test_retry_shares_one_refresh_with_concurrent_readers(self):
        started, release = threading.Event(), threading.Event()
        fresh = {"index": {"new": []}}

        def download(feed):
            started.set()
            release.wait(self.TIMEOUT * 2)
            return b"fixture"

        with patch.object(threading.Thread, "start", side_effect=RuntimeError):
            self.assertIs(arrivals.feed_data(self.FEED, now=self.now), self.old)
        with patch.object(arrivals, "fetch_feed", side_effect=download) as fetch, \
                patch.object(arrivals, "parse_feed_full", return_value=fresh):
            try:
                self.assertIs(arrivals.feed_data(self.FEED, now=self.now), self.old)
                self.assertTrue(started.wait(self.TIMEOUT))
                running = arrivals._fetching[self.FEED]
                with ThreadPoolExecutor(max_workers=8) as pool:
                    readers = [pool.submit(arrivals.feed_data, self.FEED, self.now) for _ in range(32)]
                    for reader in readers:
                        self.assertIs(reader.result(timeout=self.TIMEOUT), self.old)
                self.assertFalse(running.is_set())
            finally:
                release.set()
            self.assertTrue(running.wait(self.TIMEOUT))
            self.assertIs(arrivals.feed_data(self.FEED), fresh)
            fetch.assert_called_once_with(self.FEED)
            self.assertNotIn(self.FEED, arrivals._fetching)
