"""History cache contract with real commits and a controlled in-flight read."""
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from django.db import transaction
from django.test import TransactionTestCase

from . import reliability as history
from .models import StatusSnapshot

NOW = datetime(2026, 12, 25, 15, tzinfo=timezone.utc)


class HistoryCacheTests(TransactionTestCase):
    def setUp(self):
        history._cache.clear()
        self.addCleanup(history._cache.clear)
        self.snap = StatusSnapshot.objects.create(taken_at=NOW, statuses={"G": "Good Service"})

    def test_cold_then_warm_and_external_writer_expiry(self):
        with self.assertNumQueries(1):
            initial = history.rows_for(7, NOW)
        StatusSnapshot.objects.filter(pk=self.snap.pk).update(statuses={"G": "Delays"})
        with self.assertNumQueries(0):
            self.assertIs(history.rows_for(7, NOW), initial)
        with self.assertNumQueries(1):
            rows = history.rows_for(7, NOW + timedelta(seconds=history.CACHE_SECONDS))
        self.assertEqual(rows[0][1], {"G": "Delays"})

    def test_committed_measurements_replace_primed_rows(self):
        history.rows_for(7, NOW)
        with patch.object(history, "measure", return_value=({"G": 123}, {}, {})):
            history._measure_into(self.snap.pk)
        self.assertEqual(history.rows_for(7, NOW)[0][1][history.HEADWAY_KEY], {"G": 123})

    def test_record_commit_and_prune(self):
        StatusSnapshot.objects.create(taken_at=NOW - timedelta(days=91), statuses={})
        later = NOW + history.SNAPSHOT_EVERY
        self.assertEqual(len(history.rows_for(90, later)), 1)
        with transaction.atomic():
            history.record({"G": {"status": "Delays"}}, now=later, headways={})
            self.assertEqual(len(history.rows_for(90, later)), 2)
        self.assertEqual(StatusSnapshot.objects.count(), 2)
        rows = history.rows_for(90, later)
        self.assertEqual([stamp for stamp, _ in rows], [NOW, later])

    def test_rollback_cannot_publish_uncommitted_history(self):
        with transaction.atomic():
            StatusSnapshot.objects.filter(pk=self.snap.pk).update(statuses={})
            self.assertEqual(history.rows_for(7, NOW)[0][1], {})
            transaction.set_rollback(True)
        self.assertEqual(history.rows_for(7, NOW)[0][1], self.snap.statuses)

    def test_older_inflight_read_cannot_refill_after_measurement(self):
        read = history._rows

        def overlapping(since):
            old = read(since)
            with patch.object(history, "measure", return_value=({"G": 456}, {}, {})):
                history._measure_into(self.snap.pk)
            return old

        with patch.object(history, "_rows", side_effect=overlapping):
            history.rows_for(7, NOW)
        self.assertEqual(history.rows_for(7, NOW)[0][1][history.HEADWAY_KEY], {"G": 456})

    def test_minute_rollover_drops_overlapping_windows(self):
        for minute in range(3):
            for days in (1, 30, 90):
                history.rows_for(days, NOW + timedelta(minutes=minute))
        self.assertEqual(len(history._cache), 3)

    def test_bounds_evict_oldest_without_truncating_oversize_results(self):
        with patch.object(history, "MAX_HISTORY_ROWS", 2):
            for days in (1, 7, 30):
                history.rows_for(days, NOW)
            self.assertEqual(list(history._cache), [7, 30])
            oversized = [(NOW, {})] * 3
            with patch.object(history, "_rows", return_value=oversized):
                self.assertEqual(history.rows_for(90, NOW), oversized)
            self.assertNotIn(90, history._cache)
        with patch.object(history, "MAX_HISTORY_WINDOWS", 2):
            history.rows_for(90, NOW)
            self.assertEqual(list(history._cache), [30, 90])

    def test_overlapping_reads(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event

        for failure in (False, True):
            with self.subTest(failure=failure), ThreadPoolExecutor(2) as pool:
                history._invalidate_history()
                started, release, waiting = Event(), Event(), Event()
                shared = [(NOW, {"G": "Delays"})]

                def read(since):
                    if since == NOW - timedelta(days=1):
                        return []
                    if not started.is_set():
                        started.set()
                        if not release.wait(5):
                            raise AssertionError("blocked reader")
                        if failure:
                            raise RuntimeError("offline")
                    return shared

                with patch.object(history, "_rows", side_effect=read) as query:
                    first = pool.submit(history.rows_for, 7, NOW)
                    try:
                        self.assertTrue(started.wait(5))
                        self.assertEqual(history.rows_for(1, NOW), [])
                        event = history._history_pending[history._history_generation, 7]
                        wait = event.wait

                        def observe(timeout):
                            waiting.set()
                            return wait(timeout)

                        with patch.object(event, "wait", side_effect=observe):
                            second = pool.submit(history.rows_for, 7, NOW)
                            self.assertTrue(waiting.wait(5))
                    finally:
                        release.set()
                    if failure:
                        with self.assertRaises(RuntimeError):
                            first.result(timeout=5)
                    else:
                        self.assertIs(first.result(timeout=5), shared)
                    self.assertIs(second.result(timeout=5), shared)
                    self.assertEqual(query.call_count, 3 if failure else 2)
                    self.assertFalse(history._history_pending)
                    if failure:
                        self.assertIs(history.rows_for(7, NOW), shared)
                        self.assertIs(history.rows_for(7, NOW), shared)
                        self.assertEqual(query.call_count, 4)

    def test_timed_out_waiter_reads_without_publishing(self):
        from threading import Event

        history.rows_for(1, NOW)
        key = (history._history_generation, 7)
        with patch.dict(history._history_pending, {key: Event()}), \
                patch.object(history, "_HISTORY_WAIT_SECONDS", 0):
            with self.assertNumQueries(1):
                self.assertEqual(len(history.rows_for(7, NOW)), 1)
            self.assertNotIn(7, history._cache)
        with self.assertNumQueries(1):
            retry = history.rows_for(7, NOW)
        with self.assertNumQueries(0):
            self.assertIs(history.rows_for(7, NOW), retry)

    def test_new_generation_never_waits_for_obsolete_read(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event

        started, release = Event(), Event()
        old, new = [(NOW, {"G": "Delays"})], [(NOW, {"G": "Good Service"})]

        def read(since):
            if started.is_set():
                return new
            started.set()
            if not release.wait(5):
                raise AssertionError("old read stalled")
            return old

        with patch.object(history, "_rows", side_effect=read) as query, ThreadPoolExecutor(1) as pool:
            first = pool.submit(history.rows_for, 7, NOW)
            try:
                self.assertTrue(started.wait(5))
                pending = history._history_pending[history._history_generation, 7]
                history._invalidate_history()
                with patch.object(pending, "wait", side_effect=AssertionError("joined obsolete read")):
                    self.assertIs(history.rows_for(7, NOW), new)
            finally:
                release.set()
            self.assertIs(first.result(timeout=5), old)
            self.assertIs(history.rows_for(7, NOW), new)
            self.assertEqual(query.call_count, 2)
            self.assertFalse(history._history_pending)

    def test_serializers_preserve_shared_history(self):
        from copy import deepcopy

        rows = history.rows_for(7, NOW)
        before = deepcopy(rows)
        with self.assertNumQueries(1):  # summary also looks up the earliest snapshot
            history.summary(7, NOW, route="G", bucket="hour")
        with self.assertNumQueries(0):
            history.analytics("G", 7, NOW)
            self.assertIs(history.rows_for(7, NOW), rows)
        self.assertEqual(rows, before)

    def test_distinct_failed_windows_release_every_entry(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        group = Barrier(8, timeout=5)

        def fail(since):
            group.wait()
            raise RuntimeError("offline")

        def attempt(days):
            with self.assertRaisesRegex(RuntimeError, "offline"):
                history.rows_for(days, NOW)

        with patch.object(history, "_rows", side_effect=fail), ThreadPoolExecutor(8) as pool:
            list(pool.map(attempt, range(1, 81)))
        self.assertFalse(history._history_pending)
        self.assertFalse(history._cache)
