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
