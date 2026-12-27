from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from threading import Barrier
from unittest import skipUnless

from django.db import connection, connections
from django.test import TestCase, TransactionTestCase

from .daily_counters import increment_daily_count
from .models import DailyCount


DAY = date(2026, 12, 23)
WRITERS = 8


class DailyCounterTests(TestCase):
    def test_one_statement_on_insert_and_increment(self):
        with self.assertNumQueries(1):
            increment_daily_count(DAY, "trip_ok")
        with self.assertNumQueries(1):
            increment_daily_count(DAY, "trip_ok", 5)
        increment_daily_count(DAY, "trip_none", 2)
        increment_daily_count(DAY + timedelta(days=1), "trip_ok", 3)
        self.assertCountEqual(DailyCount.objects.values_list("count", flat=True), [6, 2, 3])

    def test_invalid_increment_never_writes(self):
        with self.assertNumQueries(0):
            for invalid in (0, -1, 1.5):
                with self.assertRaises(ValueError):
                    increment_daily_count(DAY, "trip_ok", invalid)


@skipUnless(connection.vendor == "postgresql", "Requires independent PostgreSQL sessions")
class ConcurrentCounterTests(TransactionTestCase):
    def test_racing_first_writes(self):
        ready = Barrier(WRITERS)

        def write(n):
            try:
                connection.ensure_connection()
                ready.wait(timeout=10)
                increment_daily_count(DAY, "walk_busy", n)
            finally:
                connections.close_all()

        increments = range(1, WRITERS + 1)
        with ThreadPoolExecutor(max_workers=WRITERS) as pool:
            list(pool.map(write, increments))
        self.assertEqual(DailyCount.objects.get().count, sum(increments))


class CounterIntegrationTests(TestCase):
    def test_validated_write_budget_and_failure_signal(self):
        from unittest.mock import patch
        from django.db import OperationalError
        from . import feedback

        with self.assertNumQueries(0):
            self.assertFalse(feedback.count("invalid", DAY))
            self.assertFalse(feedback.count("walk_busy", DAY, 0))
        with self.assertNumQueries(2):
            self.assertTrue(feedback.count("walk_busy", DAY, 3))
            self.assertTrue(feedback.count("walk_busy", DAY, 2))
        self.assertEqual(DailyCount.objects.get().count, 5)
        with patch.object(feedback, "increment_daily_count", side_effect=OperationalError):
            with self.assertRaises(OperationalError):
                feedback.count("walk_busy", DAY)
