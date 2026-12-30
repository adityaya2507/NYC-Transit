"""CX-25. Run one opt-in cell per fresh Django test process. See docs/endpoint-baseline.md."""
import json
import math
import os
import statistics
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from unittest import skipUnless
from unittest.mock import patch

from django.db import connection, connections
from django.test import RequestFactory, SimpleTestCase, TransactionTestCase
from django.urls import resolve

from . import arrivals, mta, timetable, views
from .models import ServiceAlert

WORKER_COUNTS = (1, 4, 8)
WARM_REQUESTS = 24
ALERT_COUNT = 50
BARRIER_TIMEOUT_SECONDS = 60
DEPARTURE_SECONDS = 240
PATHS = {
    "stations": "/api/stations/",
    "departures": "/api/arrivals/?station=174",
    "plan": "/api/trip/?from=174&to=317&depart=1499886000",
    "map": "/api/map/",
    "alerts": "/api/alerts/",
    "health": "/api/health/",
}


def valid(name, data):
    # A fast fallback or empty fixture must not look like a successful run.
    if name == "plan":
        return data["basis"] == "timetable" and bool(data["options"])
    if name == "departures":
        return data["complete"] and bool(data["arrivals"]["N"])
    if name == "health":
        return data["database"]["ok"] and data["ok"]
    if name == "alerts":
        return data["count"] == ALERT_COUNT and not data["warning"]
    return bool(data["stations"]) and (name != "map" or bool(data["shapes"]))


def summary(rows):
    times = sorted(r[0] for r in rows)
    queries = [r[1] for r in rows]
    return dict(n=len(rows), median=round(statistics.median(times), 3),
                p95=round(times[math.ceil(.95 * len(times)) - 1], 3),
                p99=round(times[math.ceil(.99 * len(times)) - 1], 3),
                sql=[min(queries), max(queries)], errors=sum(not r[2] for r in rows))


def checked_samples(name, samples):
    rows = []
    for ms, queries, status, body in samples:
        ok = status == 200 and valid(name, json.loads(body))
        rows.append((ms, queries, ok))
    return rows


def collect_runs(name, workers, run_worker):
    with ThreadPoolExecutor(workers) as pool:
        jobs = [pool.submit(run_worker) for _ in range(workers)]
    # Workers and connection cleanup must finish before any fixture validation.
    return [checked_samples(name, job.result()) for job in jobs]


class BaselineTests(SimpleTestCase):
    def test_validation_runs_after_every_worker_has_finished(self):
        workers = 4
        gate = threading.Barrier(workers, timeout=BARRIER_TIMEOUT_SECONDS)
        threads = set()

        def worker():
            threads.add(threading.current_thread())
            gate.wait()
            return [(1, 0, 200, b'{"stations":[1]}')]

        def decode(body):
            self.assertEqual(len(threads), workers)
            self.assertFalse(any(t.is_alive() for t in threads))
            return json.JSONDecoder().decode(body.decode())

        with patch.object(json, "loads", side_effect=decode) as decoder:
            self.assertEqual(collect_runs("stations", workers, worker), [[(1, 0, True)]] * workers)
            self.assertEqual(decoder.call_count, workers)

    def test_validation_keeps_measurements_and_rejects_bad_responses(self):
        samples = [
            (1.5, 2, 200, b'{"stations":[1],"shapes":[1]}'),
            (2, 0, 200, b'{"stations":[1],"shapes":[]}'),
            (3, 4, 503, b"unavailable"),
        ]
        self.assertEqual(checked_samples("map", samples),
                         [(1.5, 2, True), (2, 0, False), (3, 4, False)])
        with self.assertRaises(json.JSONDecodeError):
            checked_samples("map", [(1, 0, 200, b"bad json")])

    def test_tails_and_error_count(self):
        rows = [(i, i % 2, i > 1) for i in range(1, 101)]
        self.assertEqual(summary(rows[::-1]), dict(n=100, median=50.5, p95=95, p99=99,
                                                   sql=[0, 1], errors=1))

    def test_rejects_fallback_and_incomplete_data(self):
        self.assertFalse(valid("plan", {"basis": "typical", "options": [{}]}))
        self.assertFalse(valid("departures", {"complete": False}))
        self.assertFalse(valid("map", {"stations": [{}], "shapes": {}}))


@skipUnless(os.getenv("CX25_ENDPOINT") in PATHS, "offline benchmark only")
class EndpointBaseline(TransactionTestCase):
    def test_local_cell(self):
        import resource

        self.assertEqual(connection.vendor, "sqlite")
        name = os.environ["CX25_ENDPOINT"]
        workers = int(os.environ.get("CX25_WORKERS", "1"))
        self.assertIn(workers, WORKER_COUNTS)
        ServiceAlert.objects.bulk_create([
            ServiceAlert(alert_id=str(i), header="Fixture", routes="Z") for i in range(ALERT_COUNT)
        ])
        self.addCleanup(mta.forget_alerts)
        mta.forget_alerts()
        gate = threading.Barrier(workers, timeout=BARRIER_TIMEOUT_SECONDS)
        blocked = threading.Event()

        def offline(*args, **kwargs):
            blocked.set()
            raise AssertionError("network disabled")

        def feed(*args, **kwargs):
            now = time.time()
            return {"timestamp": now, "index": {"A41N": [(now + DEPARTURE_SECONDS, "A", "A02")]}}

        def run_worker():
            factory = RequestFactory()
            rows = []
            count = 0

            def track(execute, sql, params, many, context):
                nonlocal count
                count += 1
                return execute(sql, params, many, context)

            try:
                with connection.execute_wrapper(track):
                    for repeats in (1, WARM_REQUESTS // workers):
                        gate.wait()
                        for _ in range(repeats):
                            count = 0
                            start = time.perf_counter_ns()
                            request = factory.get(PATHS[name])
                            response = resolve(request.path).func(request)
                            ms = (time.perf_counter_ns() - start) / 1e6
                            # Keep at most WARM_REQUESTS + workers bodies across the cell.
                            # Decoding here can stall a different worker inside its timed view.
                            rows.append((ms, count, response.status_code, response.content))
                            del response
                return rows
            except Exception:
                gate.abort()
                raise
            finally:
                connections.close_all()

        with patch("socket.socket.connect", offline), patch("socket.getaddrinfo", offline), \
                patch.object(views, "refresh_if_stale", lambda: None), \
                patch.object(arrivals, "feed_data", feed), patch.object(arrivals, "feed_age", lambda _: 0), \
                patch.object(arrivals, "refresh_in_background", lambda *a, **k: False):  # health downloads nothing (A2-18)
            if name in ("plan", "health"):
                from .journey_checks import load_timetable
                table = load_timetable()
                self.enterContext(patch.object(timetable, "current", lambda *a, **k: table))
                self.enterContext(patch.object(timetable, "status", lambda: {"ready": True}))
            runs = collect_runs(name, workers, run_worker)
        cold = summary([run[0] for run in runs])
        warm = summary([row for run in runs for row in run[1:]])
        print("CX25", json.dumps(dict(endpoint=name, workers=workers, cold=cold, warm=warm,
                                      peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)))
        self.assertFalse(blocked.is_set())
        self.assertEqual(cold["errors"] + warm["errors"], 0)
