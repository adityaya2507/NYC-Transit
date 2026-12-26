"""Expiry at the handoff between a refresh owner and its waiters."""
from unittest.mock import Mock, patch

from django.test import SimpleTestCase

from . import arrivals


FEED = "nyct%2Fgtfs-g"
NOW = 10_000
LIMIT = arrivals.STALE_SERVE_SECONDS


class FeedExpiryTests(SimpleTestCase):
    def setUp(self):
        self.old = {"timestamp": NOW - LIMIT}
        self.waiter = Mock()
        self.waiter.wait.return_value = False
        self.fetch = Mock(side_effect=OSError("offline"))
        cache = {FEED: (NOW - LIMIT, self.old)}
        self.enterContext(patch.multiple(arrivals, _cache=cache, _failed={},
                                         _fetching={FEED: self.waiter}, fetch_feed=self.fetch))

    def test_timeout_cannot_serve_expired_copy_without_recorded_failure(self):
        for age in (LIMIT, LIMIT + 1, 5 * LIMIT):
            with self.subTest(age=age):
                arrivals._cache[FEED] = (NOW - age, self.old)
                with self.assertRaises(OSError):
                    arrivals.feed_data(FEED, now=NOW)
        self.fetch.assert_not_called()
        self.assertIs(arrivals._fetching[FEED], self.waiter)

    def test_just_inside_limit_still_serves_without_blocking(self):
        self.assertIs(arrivals.feed_data(FEED, now=NOW - 1), self.old)
        self.waiter.wait.assert_not_called()
        self.fetch.assert_not_called()

    def test_failed_synchronous_refresh_at_limit_releases_owner(self):
        arrivals._fetching.clear()
        with self.assertRaises(OSError):
            arrivals.feed_data(FEED, now=NOW)
        self.assertNotIn(FEED, arrivals._fetching)
        self.fetch.assert_called_once_with(FEED)

    def test_replacement_wins_even_if_wait_reports_timeout(self):
        fresh = {"timestamp": NOW}

        def replace(timeout):
            arrivals._cache[FEED] = (NOW, fresh)
            return False

        self.waiter.wait.side_effect = replace
        self.assertIs(arrivals.feed_data(FEED, now=NOW), fresh)
        self.fetch.assert_not_called()

    def test_recheck_clock_after_wait_before_accepting_replacement(self):
        def replace(timeout):
            arrivals._cache[FEED] = (NOW, {"timestamp": NOW})
            return True

        self.waiter.wait.side_effect = replace
        with patch.object(arrivals, "time") as clock:
            clock.time.side_effect = [NOW, NOW + LIMIT]
            with self.assertRaises(OSError):
                arrivals.feed_data(FEED)

    def test_station_board_hides_expired_wait_then_recovers(self):
        station = {"id": "fixture", "lines": ["G"], "gtfs_stop_ids": ["101"]}
        self.assertEqual(arrivals.FEED_FOR_ROUTE["G"], FEED)
        with patch.object(arrivals, "time") as clock:
            clock.time.return_value = NOW
            for age, available in ((LIMIT - 1, True), (LIMIT, False), (LIMIT + 1, False), (0, True)):
                with self.subTest(age=age):
                    data = {"timestamp": NOW - age, "index": {"101N": [(NOW + 60, "G", "102")]}}
                    arrivals._cache[FEED] = (NOW - age, data)
                    board = arrivals.station_arrivals(station)
                    self.assertEqual(board["available"], available)
                    self.assertEqual(board["complete"], available)
                    self.assertEqual(len(board["arrivals"]["N"]), int(available))
        self.fetch.assert_not_called()
