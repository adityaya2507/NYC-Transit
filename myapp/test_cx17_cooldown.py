"""CX-17: two threads arriving together must reserve the refresh cooldown once."""
import threading
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import views


class CooldownReservationTests(SimpleTestCase):
    def _race(self, last_attempt):
        barrier = threading.Barrier(2)
        real_monotonic = views.time.monotonic

        def slow_monotonic():
            try:
                barrier.wait(timeout=1)  # force both threads to the gate together
            except threading.BrokenBarrierError:
                pass  # with the lock, only one thread reaches the clock; that is the fix
            return real_monotonic()

        with patch.object(views, "_last_attempt", last_attempt), \
                patch.object(views, "_last_warning", None), \
                patch.object(views.time, "monotonic", side_effect=slow_monotonic), \
                patch.object(views, "sync_alerts") as refresh, \
                patch.object(views, "route_statuses", return_value={}), \
                patch.object(views.reliability, "record"), \
                patch.object(views.push, "check_soon") as check:
            threads = [threading.Thread(target=views.refresh_if_stale) for _ in range(2)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=10)
        return refresh.call_count, check.call_count

    def test_cold_start_refreshes_once(self):
        self.assertEqual(self._race(None), (1, 1))

    def test_expired_cooldown_refreshes_once(self):
        self.assertEqual(self._race(views.time.monotonic() - views.CACHE_SECONDS - 1), (1, 1))
