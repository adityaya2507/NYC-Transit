"""Committed alert cache boundaries."""
import sys
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from django.db import connection, connections, transaction
from django.test import TransactionTestCase

from myapp import mta
from myapp.models import ServiceAlert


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
        if connection.vendor != 'postgresql':
            self.skipTest('Requires PostgreSQL concurrent readers')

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
