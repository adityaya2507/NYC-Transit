"""Walk answers are counted for /ops/metrics/ (CL-04 follow-up): routed vs estimate vs busy, server-side only."""
import time
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase

from . import feedback, walking
from .models import DailyCount
from .test_walking import GRAND_CENTRAL, OSRM_SAMPLE, TIMES_SQ


class WalkCountTests(TestCase):
    def setUp(self):
        walking._answers.clear()
        walking._tally.clear()
        walking._flushed[0] = time.time()
        walking._health.update(failures=0, paused_until=0.0)
        cache.clear()

    def walk(self, **extra):
        return self.client.get("/api/walk/", {"from": TIMES_SQ, "to": GRAND_CENTRAL}, **extra).json()

    def test_routed_cached_failed_and_busy_answers_are_told_apart(self):
        with patch.object(walking, "fetch", return_value=OSRM_SAMPLE):
            self.walk(); self.walk()  # one from the router, one from the cache: both routed
        walking._answers.clear()
        with patch.object(walking, "fetch", side_effect=OSError("down")):
            self.assertTrue(self.walk()["estimated"])
        with patch.object(walking, "fetch", side_effect=walking.RouterBusy("busy")):
            self.assertTrue(self.walk()["estimated"])
        self.assertEqual(dict(walking._tally), {"walk_routed": 2, "walk_estimated": 1, "walk_busy": 1})

    def test_a_visitor_over_the_limit_counts_as_busy(self):
        with patch.object(walking, "RATE_LIMIT", 0), patch.object(walking, "fetch") as fetch:
            self.assertTrue(self.walk()["estimated"])
        fetch.assert_not_called()
        self.assertEqual(dict(walking._tally), {"walk_busy": 1})

    def test_a_paused_router_raises_busy_not_a_failure(self):
        walking._health["paused_until"] = time.time() + 60
        with self.assertRaises(walking.RouterBusy):
            walking.fetch((40.758, -73.9855), (40.7527, -73.9772))

    def test_counts_are_written_in_one_go_and_the_tally_starts_again(self):
        walking._tally.update({"walk_routed": 5, "walk_busy": 2})
        with patch("django.db.connection.close"):  # the real flush closes its own thread's connection
            walking._flush()
        self.assertEqual({r.name: r.count for r in DailyCount.objects.all()}, {"walk_routed": 5, "walk_busy": 2})
        self.assertEqual(dict(walking._tally), {})

    def test_a_database_failure_keeps_unwritten_counts_and_still_closes(self):
        walking._tally.update({"walk_routed": 5, "walk_busy": 2})
        real = feedback.count
        calls = []

        def flaky(name, n=1):
            calls.append(name)
            if len(calls) == 2:
                raise RuntimeError("database down")
            return real(name, n=n)

        with patch.object(feedback, "count", side_effect=flaky), patch("django.db.connection.close") as close:
            walking._flush()  # must not raise
        close.assert_called_once()
        written = {r.name: r.count for r in DailyCount.objects.all()}
        self.assertEqual(len(written), 1)  # the first counter went in...
        first = next(iter(written))
        self.assertEqual(dict(walking._tally), {k: v for k, v in {"walk_routed": 5, "walk_busy": 2}.items() if k != first})
        with patch("django.db.connection.close"):  # ...and the next flush writes only the rest, once
            walking._flush()
        self.assertEqual({r.name: r.count for r in DailyCount.objects.all()}, {"walk_routed": 5, "walk_busy": 2})
        self.assertEqual(dict(walking._tally), {})

    def test_the_flush_waits_for_its_interval_and_runs_off_the_request(self):
        with patch.object(walking.threading, "Thread") as thread:
            walking.note("walk_routed")
            thread.assert_not_called()
            walking._flushed[0] = time.time() - walking.COUNT_FLUSH_SECONDS
            walking.note("walk_routed")
            thread.assert_called_once()
            self.assertIs(thread.call_args.kwargs["target"], walking._flush)

    def test_browsers_cant_send_walk_counts(self):
        for name in feedback.SERVER_EVENTS:
            r = self.client.post("/api/event/", f'{{"name": "{name}"}}', content_type="application/json")
            self.assertEqual(r.status_code, 400)
        self.assertFalse(DailyCount.objects.exists())

    def test_the_overview_shows_the_estimate_rate(self):
        User.objects.create_user("ops", password="pw-12345678", is_staff=True)
        self.client.login(username="ops", password="pw-12345678")
        feedback.count("walk_routed", n=6); feedback.count("walk_estimated"); feedback.count("walk_busy", n=3)
        r = self.client.get("/ops/metrics/")
        self.assertContains(r, "40.0%")  # 4 of 10 walks were estimates
        self.assertContains(r, "30.0%")  # 3 of 10 because of the shared router's limit
