"""Local view workloads only. No host or source URLs are accepted."""
import json
import math
import os
import time
from concurrent.futures import ThreadPoolExecutor
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import OperationalError
from django.test import RequestFactory, SimpleTestCase, TestCase
from django.urls import resolve

from . import account, views
from .models import Favorite, PushSubscription

# One view request per synthetic user. Keep the mix deterministic.
PATHS = ("/api/stations/",) * 4 + ("/api/map/",) + ("/api/push/key/",) * 3 + (
    "/api/exits/167/", "/api/line/A/",
)
SIZES = (100, 1000, 10000)
WORKERS = 8
REPEATS = 3
PERCENTILES = (50, 95, 99)


def request_once(index):
    path = PATHS[index % len(PATHS)]
    started = time.perf_counter()
    match = resolve(path)
    response = match.func(RequestFactory().get(path), **match.kwargs)
    if response.status_code != 200 or not response.content:
        raise AssertionError((path, response.status_code))
    return (time.perf_counter() - started) * 1000


class BackendBudgets(TestCase):
    def test_local_reads(self):
        with self.assertNumQueries(0):
            for i in range(len(PATHS)):
                request_once(i)

    def test_account_export_query_count(self):
        user = get_user_model().objects.create(username="fixture")
        for i in range(20):
            Favorite.objects.create(user=user, kind=Favorite.ROUTE, name=str(i))
            PushSubscription.objects.create(user=user, endpoint=f"https://example.invalid/{i}")
        with self.assertNumQueries(2):
            report = account.export(user)
        self.assertEqual(len(report["favorites"]), 20)
        self.assertEqual(len(report["alert_devices"]), 20)

    @patch("myapp.favorites.firebase_auth.verify_id_token", return_value={"sub": "reader"})
    def test_existing_account_read_budgets(self, verify):
        # Include the real user lookup. First sign-in and profile changes are writes.
        user = get_user_model().objects.create(username="reader")
        other = get_user_model().objects.create(username="other")
        Favorite.objects.create(user=other, kind=Favorite.ROUTE, name="A")
        PushSubscription.objects.create(user=other, endpoint="https://example.invalid/other")
        names, endpoints = [], []
        for size in (0, 1, 100):
            for i in range(len(names), size):
                names.append(f"Station {i}")
                endpoints.append(f"https://example.invalid/device/{i}")
                Favorite.objects.create(user=user, kind=Favorite.STATION, name=names[-1])
                PushSubscription.objects.create(user=user, endpoint=endpoints[-1])

            for path, queries in (("/api/favorites/", 2), ("/api/me/", 3)):
                with self.subTest(path=path, size=size):
                    request = RequestFactory().get(path, HTTP_AUTHORIZATION="Bearer fixture")
                    with self.assertNumQueries(queries):
                        response = resolve(path).func(request)
                    self.assertEqual(response.status_code, 200)
                    data = json.loads(response.content)
                    self.assertEqual([f["name"] for f in data["favorites"]], names)
                    if path == "/api/me/":
                        self.assertCountEqual([d["endpoint"] for d in data["alert_devices"]], endpoints)
        self.assertEqual(verify.call_count, 6)

    def test_database_outage_is_unhealthy_without_exposing_exception_text(self):
        with patch("django.db.connection.cursor", side_effect=OperationalError("private fixture")):
            status = views.database_health()
        self.assertFalse(status["ok"])
        self.assertEqual(status["error"], "OperationalError")
        self.assertNotIn("private fixture", str(status))

    def test_failed_refresh_cools_down_without_live_success(self):
        with patch.object(views, "_last_attempt", None), patch.object(views, "_last_warning", None), \
                patch.object(views, "sync_alerts", side_effect=TimeoutError("fixture")) as refresh, \
                patch.object(views.push, "check_soon") as notify:
            with self.assertNumQueries(1):
                first = views.refresh_if_stale()
                second = views.refresh_if_stale()
            self.assertIn("no saved data", first)
            self.assertEqual(first, second)
            refresh.assert_called_once()
            notify.assert_not_called()


@skipUnless(os.environ.get("NYC_LOCAL_BENCH") == "1", "Opt-in local benchmark")
class LocalWorkload(SimpleTestCase):
    def test_bursts(self):
        import resource  # Linux reports peak RSS in KiB

        with patch("socket.socket.connect", side_effect=AssertionError("network disabled")), \
                ThreadPoolExecutor(max_workers=WORKERS) as pool:
            list(pool.map(request_once, range(len(PATHS))))
            for n in SIZES:
                for trial in range(REPEATS):
                    self.measure(pool, n, trial, resource)

    def measure(self, pool, n, trial, resource):
        def timed(i, submitted):
            wait = (time.perf_counter() - submitted) * 1000
            service = request_once(i)
            return service, (time.perf_counter() - submitted) * 1000, wait

        wall = time.perf_counter()
        cpu = time.process_time()
        futures = [pool.submit(timed, i, time.perf_counter()) for i in range(n)]
        samples = [future.result() for future in futures]
        elapsed = time.perf_counter() - wall
        used = time.process_time() - cpu

        def percentiles(column):
            times = sorted(sample[column] for sample in samples)
            return [round(times[math.ceil(n * p / 100) - 1], 3) for p in PERCENTILES]

        print(n, trial + 1, "service ms", percentiles(0), "queued ms", percentiles(1),
              "wait ms", percentiles(2), "req/s", round(n / elapsed), "CPU s", round(used, 3),
              "peak KiB", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, flush=True)
