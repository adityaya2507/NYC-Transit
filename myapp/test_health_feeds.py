"""A2-18: /api/health/ never waits for the MTA's feeds (Codex on #3 8137366756; review of #253)."""
import threading
import time
from unittest.mock import patch

from django.test import SimpleTestCase

from . import arrivals
from .test_transit import fake_feed

READY = {"ready": True, "loading": False, "error": None, "patterns": 1}
FEED = next(iter(arrivals.FEEDS))


class HealthFeedSnapshotTests(SimpleTestCase):
    def setUp(self):
        self.enterContext(patch.multiple(arrivals, _cache={}, _fetching={}, _failed={}))
        self.enterContext(patch("myapp.timetable.status", return_value=dict(READY)))
        self.enterContext(patch("myapp.buses.status", return_value=dict(READY)))
        self.enterContext(patch("myapp.lirr.status", return_value=dict(READY)))
        self.enterContext(patch("myapp.views.database_health", return_value={
            "ok": True, "error": None, "provider": "sqlite", "latency_ms": 0.0, "old_database_configured": False}))
        self.release = threading.Event()
        self.addCleanup(self.release.set)
        self.downloads = []

    def hung(self, feed):
        self.downloads.append(feed)
        self.release.wait(5)
        raise OSError("still down")

    def wait_for(self, condition):
        for _ in range(100):
            if condition():
                return True
            time.sleep(0.02)
        return False

    def test_health_answers_at_once_while_every_feed_hangs(self):
        with patch("myapp.arrivals.fetch_feed", side_effect=self.hung):
            t0 = time.monotonic()
            response = self.client.get("/api/health/")
            took = time.monotonic() - t0
        self.assertEqual(response.status_code, 200)
        self.assertLess(took, 1.0)  # it used to wait FEED_TIMEOUT_SECONDS (10 s) for a hung feed
        ages = response.json()["feed_ages"]
        self.assertEqual(set(ages), set(arrivals.FEEDS))
        self.assertTrue(all(v is None for v in ages.values()))  # unknown, never guessed

    def test_a_fresh_cached_feed_reports_its_age_without_a_download(self):
        now = time.time()
        arrivals._cache[FEED] = (now - 5, {"timestamp": int(now - 12), "index": {}})
        with patch("myapp.arrivals.fetch_feed", side_effect=self.hung):
            ages = self.client.get("/api/health/").json()["feed_ages"]
        self.assertIn(ages[FEED], (12, 13))
        self.assertNotIn(FEED, self.downloads)

    def test_concurrent_calls_start_one_download_even_before_the_thread_runs(self):
        started = []
        with patch("myapp.arrivals.threading.Thread.start", lambda thread: started.append(thread)):  # never runs
            results = [arrivals.refresh_in_background(FEED) for _ in range(4)]
        self.assertEqual(results, [True, False, False, False])
        self.assertEqual(len(started), 1)
        self.assertIn(FEED, arrivals._fetching)  # reserved under the lock before the thread ran

    def test_a_thread_that_cannot_start_gives_the_reservation_back(self):
        now = time.time()
        old = (now - 31, {"timestamp": int(now - 40), "index": {}})
        arrivals._cache[FEED] = old
        with patch("myapp.arrivals.threading.Thread.start", side_effect=RuntimeError("can't start new thread")):
            response = self.client.get("/api/health/")
            self.assertFalse(arrivals.refresh_in_background(FEED))
        self.assertEqual(response.status_code, 200)  # health still answers, bus status included
        self.assertIn("buses", response.json())
        self.assertIn(response.json()["feed_ages"][FEED], (40, 41))  # the old age stays
        self.assertNotIn(FEED, arrivals._fetching)  # nothing left reserved
        self.assertIs(arrivals._cache[FEED], old)
        # ...so the next call can try again, and a real download then replaces the copy
        with patch("myapp.arrivals.fetch_feed", return_value=fake_feed([], now)):
            self.assertTrue(arrivals.refresh_in_background(FEED))
            self.assertTrue(self.wait_for(lambda: arrivals._cache[FEED] is not old))
        self.assertNotIn(FEED, arrivals._fetching)

    def test_a_stale_copy_is_refreshed_by_one_download_in_the_background(self):
        now = time.time()
        arrivals._cache[FEED] = (now - 31, {"timestamp": int(now - 40), "index": {}})
        with patch("myapp.arrivals.fetch_feed", side_effect=self.hung):
            ages = self.client.get("/api/health/").json()["feed_ages"]
            self.assertIn(ages[FEED], (40, 41))
            self.assertTrue(self.wait_for(lambda: FEED in self.downloads))
            self.assertFalse(arrivals.refresh_in_background(FEED))  # one already under way
            # trips and boards still get the stale copy under the usual expiry rule while it runs
            self.assertEqual(arrivals.feed_data(FEED)["timestamp"], int(now - 40))
        self.assertEqual(self.downloads.count(FEED), 1)  # the other feeds, with no copy at all, download once each
