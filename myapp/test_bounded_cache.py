"""CX-16: non-history caches are bounded by entries, retained bytes and age, and survive key churn without a cliff."""
import gc
import os
import subprocess
import sys
import threading
import weakref
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from django.test import RequestFactory, SimpleTestCase, TransactionTestCase

from myapp import bustime, lines, mta, planned, schedule, timetable, views
from myapp.bounded_cache import BoundedCache, approx_size

CHURN_KEYS = 5000
THREADS = 8


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class BoundedCacheTests(SimpleTestCase):
    def test_key_churn_keeps_the_newest_and_a_hot_key_without_a_cliff(self):
        cache = BoundedCache(50, 10 ** 9, 3600)
        cache["hot"] = "value"
        for i in range(CHURN_KEYS):
            cache[i] = i
            self.assertEqual(cache.get("hot"), "value")  # read between writes: never dropped wholesale
            self.assertLessEqual(len(cache), 50)
        self.assertEqual(len(cache), 50)
        self.assertNotIn(0, cache)
        self.assertIn(CHURN_KEYS - 1, cache)
        self.assertEqual(cache.stats()["evicted"], CHURN_KEYS + 1 - 50)

    def test_retained_bytes_stay_within_budget_under_churn(self):
        budget = 64 * 1024
        cache = BoundedCache(10 ** 6, budget, 3600)
        for i in range(CHURN_KEYS):
            cache[i] = "x" * (i % 2000)
            self.assertLessEqual(cache.retained_bytes(), budget)
        expected = sum(approx_size("x" * (i % 2000)) for i in range(CHURN_KEYS) if i in cache)
        self.assertEqual(cache.retained_bytes(), expected)

    def test_an_answer_bigger_than_the_budget_is_not_kept(self):
        cache = BoundedCache(10, 1000, 3600)
        cache["small"] = "a"
        cache["big"] = "b" * 5000
        self.assertNotIn("big", cache)
        self.assertIn("small", cache)  # refusing it evicts nothing else
        self.assertEqual(cache.stats()["refused"], 1)

    def test_replacing_a_key_counts_its_bytes_once(self):
        cache = BoundedCache(10, 10 ** 6, 3600)
        cache["k"] = "a" * 1000
        cache["k"] = "a" * 10
        self.assertEqual(cache.retained_bytes(), approx_size("a" * 10))
        self.assertEqual(len(cache), 1)

    def test_entries_expire_on_read_and_on_write(self):
        clock = Clock()
        cache = BoundedCache(10, 10 ** 6, 60, clock=clock)
        cache["old"] = 1
        cache["older"] = 2
        clock.now += 30
        cache["new"] = 3
        clock.now += 31  # "old" and "older" are 61 s old, "new" 31 s
        self.assertNotIn("old", cache)
        self.assertIsNone(cache.get("old"))
        with self.assertRaises(KeyError):
            cache["old"]
        cache["newest"] = 4  # a write sweeps every expired entry, read or not
        self.assertEqual(len(cache), 2)
        self.assertEqual(cache.retained_bytes(), approx_size(3) + approx_size(4))

    def test_a_cached_none_is_told_apart_from_a_miss(self):
        cache = BoundedCache(10, 10 ** 6, 60)
        missing = object()
        cache["k"] = None
        self.assertIsNone(cache.get("k", missing))
        self.assertIs(cache.get("absent", missing), missing)

    def test_approx_size_counts_shared_objects_once_and_survives_cycles(self):
        shared = ["x" * 1000]
        once = approx_size({"a": shared})
        twice = approx_size({"a": shared, "b": shared})
        self.assertLess(twice - once, 200)  # only the extra key and slot, not another 1 KB string
        loop = []
        loop.append(loop)
        self.assertGreater(approx_size(loop), 0)

    def test_concurrent_writers_and_readers_keep_the_books_straight(self):
        cache = BoundedCache(100, 200 * 1024, 3600)
        errors = []

        def work(n):
            try:
                for i in range(2000):
                    cache[(n, i % 300)] = "v" * (i % 500)
                    cache.get((n, (i * 7) % 300))
            except Exception as exc:  # noqa: BLE001 - the test reports any failure
                errors.append(exc)
        threads = [threading.Thread(target=work, args=(n,)) for n in range(THREADS)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        stats = cache.stats()
        self.assertLessEqual(stats["entries"], 100)
        self.assertLessEqual(stats["bytes"], 200 * 1024)
        self.assertEqual(stats["bytes"], sum(size for _, size, _ in cache._items.values()))


class ImportTests(SimpleTestCase):
    def test_importing_starts_with_empty_caches_and_no_threads(self):
        root = Path(__file__).resolve().parent.parent
        code = (
            "import threading, django; django.setup(); before = threading.active_count();"
            "from myapp import bustime, lines, planned, schedule;"
            "sizes = [len(c) for c in (bustime._cache, bustime._details, lines._pattern_cache, lines._diagram_cache,"
            " planned._answers, schedule._services_cache)];"
            "print(sizes, threading.active_count() - before)"
        )
        env = {**os.environ, "DJANGO_SETTINGS_MODULE": "nyctransit.settings"}
        out = subprocess.run([sys.executable, "-c", code], cwd=root, env=env, capture_output=True, text=True,
                             timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr[-2000:])
        self.assertEqual(out.stdout.strip().splitlines()[-1], "[0, 0, 0, 0, 0, 0] 0")


class LinePatternChurnTests(SimpleTestCase):
    def setUp(self):
        lines._pattern_cache.clear()
        self.addCleanup(lines._pattern_cache.clear)
        self.table = SimpleNamespace(built=1.0)
        self.builds = []

    def build(self, route, today):
        self.builds.append((route, today))
        return {"route": route, "day": today.isoformat()}

    def test_a_hot_line_is_built_once_while_many_days_churn(self):
        day = date(2027, 1, 4)
        with patch.object(timetable, "current", return_value=self.table), \
                patch.object(lines, "_service_patterns", side_effect=self.build):
            for i in range(lines.PATTERN_CACHE_ENTRIES * 3):
                lines.service_patterns("A", day)
                lines.service_patterns("Q", day + timedelta(days=i + 1))
        self.assertEqual(self.builds.count(("A", day)), 1)  # the old dict was emptied at 201 keys: built 3 times
        self.assertLessEqual(len(lines._pattern_cache), lines.PATTERN_CACHE_ENTRIES)

    def test_a_day_old_entry_is_built_again(self):
        clock = Clock()
        day = date(2027, 1, 4)
        with patch.object(lines._pattern_cache, "_clock", clock), \
                patch.object(timetable, "current", return_value=self.table), \
                patch.object(lines, "_service_patterns", side_effect=self.build):
            lines.service_patterns("A", day)
            clock.now += lines.PATTERN_CACHE_SECONDS + 1
            lines.service_patterns("A", day)
        self.assertEqual(self.builds, [("A", day), ("A", day)])


def snapshot(serial, rows=()):
    alerts = mta.AlertSnapshot(rows)
    alerts.serial = serial
    return alerts


class Row:
    """Stands in for a ServiceAlert: weak-referenceable, with a description of its own."""

    def __init__(self, n):
        self.description = "d" * 4096 + str(n)


class PlannedAnswerTests(SimpleTestCase):
    """BUG-113: answers are kept per alert read (its serial), never per `id()` of the list, and keep no rows alive."""

    def setUp(self):
        planned._answers.clear()
        self.addCleanup(planned._answers.clear)

    def ask(self, alerts, body):
        request = RequestFactory().get("/api/planned/?borough=Queens")
        with patch.object(views, "refresh_if_stale", return_value=None), \
                patch.object(planned, "all_alerts", return_value=alerts), \
                patch.object(planned, "_planned_body", return_value=body):
            return planned.planned_api(request).content

    def test_an_answer_from_an_older_alert_read_is_not_served_even_at_the_same_address(self):
        with patch("builtins.id", lambda obj: 42):  # every alert list "at the same address", as after a refresh
            self.assertEqual(self.ask(snapshot(1), '{"days": ["old"]}'), b'{"days": ["old"]}')
            self.assertEqual(self.ask(snapshot(2), '{"days": ["new"]}'), b'{"days": ["new"]}')

    def test_the_same_alert_read_still_reuses_its_answer(self):
        alerts = snapshot(1)
        self.ask(alerts, '{"days": ["first"]}')
        self.assertEqual(self.ask(alerts, '{"days": ["second"]}'), b'{"days": ["first"]}')

    def test_a_list_read_inside_a_transaction_is_never_kept(self):
        self.ask([], '{"days": ["first"]}')
        self.assertEqual(self.ask([], '{"days": ["second"]}'), b'{"days": ["second"]}')
        self.assertEqual(len(planned._answers), 0)

    def test_old_alert_reads_are_not_kept_alive_across_refreshes(self):
        # Codex's reproduction on #326: 25 refreshes of 64 rows each; only the latest read may stay alive.
        firsts, latest = [], None
        for n in range(25):
            latest = snapshot(n + 1, [Row(n * 64 + i) for i in range(64)])
            firsts.append(weakref.ref(latest[0]))
            self.ask(latest, "{}")
        gc.collect()
        self.assertEqual(sum(ref() is not None for ref in firsts), 1)
        self.assertLess(planned._answers.retained_bytes(), 64 * 1024)

    def test_many_distinct_query_strings_stay_within_budget(self):
        alerts = snapshot(1)
        factory = RequestFactory()
        with patch.object(views, "refresh_if_stale", return_value=None), \
                patch.object(planned, "all_alerts", return_value=alerts), \
                patch.object(planned, "_planned_body", side_effect=lambda r, w: "x" * 100_000):
            for i in range(500):
                planned.planned_api(factory.get(f"/api/planned/?borough=Queens&n={i}"))
        self.assertLessEqual(planned._answers.retained_bytes(), planned.ANSWERS_BYTES)
        self.assertLessEqual(len(planned._answers), planned.ANSWERS_KEPT)


class AlertSnapshotTests(TransactionTestCase):
    def test_each_shared_read_gets_a_new_serial(self):
        first, second = mta.all_alerts(), mta.all_alerts()  # tests read afresh each call (no TTL)
        self.assertIsInstance(first, mta.AlertSnapshot)
        self.assertNotEqual(first.serial, second.serial)


class ServicesCacheTests(SimpleTestCase):
    def setUp(self):
        schedule._services_cache.clear()
        self.addCleanup(schedule._services_cache.clear)

    def test_a_new_table_at_an_old_tables_address_gets_its_own_services(self):
        old, new = timetable.Timetable.__new__(timetable.Timetable), timetable.Timetable.__new__(timetable.Timetable)
        old.services, new.services = "old", "new"
        day = date(2027, 1, 4)
        with patch.object(timetable, "_active_services", side_effect=lambda services, d: {services}), \
                patch("builtins.id", lambda obj: 7):
            self.assertEqual(schedule._services(old, day), {"old"})
            self.assertEqual(schedule._services(new, day), {"new"})
            self.assertEqual(schedule._services(new, day), {"new"})

    def test_the_cache_does_not_keep_an_old_table_alive(self):
        class Table:
            services = "s"
        table = Table()
        alive = weakref.ref(table)
        with patch.object(timetable, "_active_services", return_value={"s"}):
            schedule._services(table, date(2027, 1, 4))
        del table
        gc.collect()
        self.assertIsNone(alive())


class BusTimeCacheTests(SimpleTestCase):
    def setUp(self):
        bustime._cache.clear()
        self.addCleanup(bustime._cache.clear)
        self.fetched = []

    def fetch(self, stop_id):
        self.fetched.append(stop_id)
        return {}

    def test_a_stop_answer_expires_after_cache_seconds(self):
        clock = Clock()
        with patch.object(bustime._cache, "_clock", clock), \
                patch.object(bustime, "fetch_stop", side_effect=self.fetch), \
                patch.object(bustime, "visits", return_value=[]):
            bustime.arrivals("503094")
            clock.now += bustime.CACHE_SECONDS - 1
            bustime.arrivals("503094")
            clock.now += 2
            bustime.arrivals("503094")
        self.assertEqual(self.fetched, ["503094", "503094"])

    def test_stop_churn_keeps_a_busy_stop(self):
        with patch.object(bustime, "fetch_stop", side_effect=self.fetch), \
                patch.object(bustime, "visits", return_value=[]):
            for i in range(CHURN_KEYS):
                bustime.arrivals("busy")
                bustime.arrivals(str(100000 + i))
        self.assertEqual(self.fetched.count("busy"), 1)  # the old dict was emptied at 2,001 stops
        self.assertLessEqual(len(bustime._cache), bustime.CACHE_STOPS)
