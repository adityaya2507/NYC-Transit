"""A2-18: /api/health/ never waits for the MTA's feeds (Codex on #3, 8137366756)."""
import threading
import time
from unittest.mock import patch

from django.test import SimpleTestCase

from . import arrivals

READY = {"ready": True, "loading": False, "error": None, "patterns": 1}


class HealthFeedSnapshotTests(SimpleTestCase):
    def setUp(self):
        self.enterContext(patch.multiple(arrivals, _cache={}, _fetching={}, _failed={}))
        self.enterContext(patch("myapp.timetable.status", return_value=dict(READY)))
        self.enterContext(patch("myapp.buses.status", return_value=dict(READY)))
        self.enterContext(patch("myapp.lirr.status", return_value=dict(READY)))
        self.enterContext(patch("myapp.views.database_health", return_value={
            "ok": True, "error": None, "provider": "sqlite", "latency_ms": 0.0, "old_database_configured": False}))
        self.release = threading.Event()
        self.calls = []

    def slow_feed(self, feed):
        self.calls.append(feed)
        self.release.wait(5)
        raise OSError("still down")

    def tearDown(self):
        self.release.set()

    def test_health_answers_at_once_while_every_feed_hangs(self):
        with patch("myapp.arrivals.feed_data", side_effect=self.slow_feed):
            t0 = time.monotonic()
            response = self.client.get("/api/health/")
            took = time.monotonic() - t0
        self.assertEqual(response.status_code, 200)
        self.assertLess(took, 1.0)  # it used to wait FEED_TIMEOUT_SECONDS (10 s) for a hung feed
        ages = response.json()["feed_ages"]
        self.assertEqual(set(ages), set(arrivals.FEEDS))
        self.assertTrue(all(v is None for v in ages.values()))  # unknown, never guessed

    def test_a_cached_feed_reports_its_age_without_a_download(self):
        now = time.time()
        feed = next(iter(arrivals.FEEDS))
        arrivals._cache[feed] = (now - 5, {"timestamp": int(now - 12), "index": {}})
        with patch("myapp.arrivals.fetch_feed", side_effect=AssertionError("no download for a fresh copy")):
            with patch("myapp.arrivals.feed_data", side_effect=self.slow_feed):
                ages = self.client.get("/api/health/").json()["feed_ages"]
        self.assertIn(ages[feed], (12, 13))
        self.assertNotIn(feed, self.calls)  # fresh: no refresh started for it

    def test_a_due_refresh_starts_once_in_the_background(self):
        feed = next(iter(arrivals.FEEDS))
        arrivals._fetching[feed] = threading.Event()  # a download already under way
        self.assertFalse(arrivals.refresh_in_background(feed))
        del arrivals._fetching[feed]
        with patch("myapp.arrivals.feed_data", side_effect=self.slow_feed):
            self.assertTrue(arrivals.refresh_in_background(feed))
            for _ in range(50):
                if self.calls:
                    break
                time.sleep(0.02)
        self.assertEqual(self.calls, [feed])
