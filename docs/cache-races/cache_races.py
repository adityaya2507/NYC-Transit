"""Opt-in PostgreSQL launch checks. See README.md for the expected failures."""
import sys
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from django.db import connection, connections, transaction
from django.test import TransactionTestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from myapp import mta, reliability
from myapp.models import ServiceAlert, StatusSnapshot


def replace(alert_id):
    mta.save_alerts([{"alert_id": alert_id, "header": "fixture"}])


def ids():
    return [alert.alert_id for alert in mta.all_alerts()]


class AlertReadBoundaries(TransactionTestCase):
    def setUp(self):
        # The test command normally forces TTL=0. Use normal cache behavior.
        self.enterContext(patch.object(sys, "argv", ["manage.py", "shell"]))
        self.addCleanup(mta.forget_alerts)
        replace("initial")

    def test_sequential_commit(self):
        self.assertEqual(ids(), ["initial"])
        with self.assertNumQueries(0):
            self.assertEqual(ids(), ["initial"])
        replace("replacement")
        self.assertEqual(ids(), ["replacement"])

    def test_cold_fill_racing_commit(self):
        select = ServiceAlert.objects.all

        def read_then_commit():
            before = list(select())
            replace("replacement")
            return before

        with patch.object(ServiceAlert.objects, "all", side_effect=read_then_commit):
            ids()
        self.assertEqual(ids(), ["replacement"])

    def test_rollback_cannot_publish(self):
        with transaction.atomic():
            replace("temporary")
            self.assertEqual(ids(), ["temporary"])
            transaction.set_rollback(True)
        self.assertEqual(ids(), ["initial"])

    def test_reader_during_outer_transaction(self):
        def separate_reader():
            try:
                return ids()
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=1) as pool:
            with transaction.atomic():
                replace("replacement")
                self.assertEqual(pool.submit(separate_reader).result(timeout=5), ["initial"])
            self.assertEqual(ids(), ["replacement"])


class HistoryMisses(TransactionTestCase):
    def test_same_window(self):
        now = timezone.now()
        data = {str(i): "Good Service" for i in range(25)}
        StatusSnapshot.objects.bulk_create(
            (StatusSnapshot(taken_at=now - reliability.SNAPSHOT_EVERY * i, statuses=data)
             for i in range(2016)), batch_size=500
        )
        self.addCleanup(reliability._invalidate_history)

        def read(barrier):
            try:
                connection.ensure_connection()
                with CaptureQueriesContext(connection) as queries:
                    barrier.wait()
                    rows = reliability.rows_for(7, now)
                return len(queries), rows
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=8) as pool:
            for trial in range(3):
                reliability._invalidate_history()
                for mode in ("cold", "warm"):
                    barrier = Barrier(8, timeout=15)
                    results = list(pool.map(read, [barrier] * 8))
                    reference = results[0][1]
                    self.assertEqual(len(reference), 2016)
                    self.assertEqual(reference[0][1], data)
                    for _, rows in results:
                        self.assertEqual(rows, reference)
                    count = sum(n for n, _ in results)
                    copies = len({id(rows) for _, rows in results})
                    print(trial, mode, "queries", count, "lists", copies)
                    if mode == "warm":
                        self.assertEqual((count, copies), (0, 1))
